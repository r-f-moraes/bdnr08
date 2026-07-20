#!/usr/bin/env python3
"""
fetch_tmdb.py — Descarga películas + créditos desde TMDB, organizado POR RECORTE.

Por qué por recorte: la API /discover de TMDB devuelve como máximo 500 páginas
(10.000 resultados) por consulta. Al bajar cada recorte con sus propios filtros
(idioma / país de origen / rango de años / géneros) y ordenar por vote_count desc, garantizamos
que cada recorte tenga películas bien conectadas (buenas para el grafo) y que
el total quede acotado a ~decenas de miles.

USO (en tu máquina, con red abierta):
    export TMDB_API_KEY=xxxxxxxx
    pip install requests
    python fetch_tmdb.py --recortes ../recortes.csv --out ../data/raw

Escribe un JSON por película en data/raw/movies/<id>.json (con credits embebidos)
y un índice data/raw/recorte_index.csv (recorte_id, movie_id) para saber qué
película cayó en qué recorte. Cachea: si el archivo ya existe, no lo vuelve a bajar.

NOTA: este script NO corre en el entorno de Claude (sin acceso de red a TMDB).
Está pensado para ejecutarse en tu equipo o en Claude Code.
"""
import os, sys, csv, json, time, argparse, urllib.parse
import requests

API = "https://api.themoviedb.org/3"
KEY = os.environ.get("TMDB_API_KEY", "")
SESSION = requests.Session()
SLEEP = 0.05  # ~20 req/s, conservador

def _get(path, **params):
    params["api_key"] = KEY
    for attempt in range(5):
        r = SESSION.get(f"{API}{path}", params=params, timeout=30)
        if r.status_code == 429:  # rate limit
            wait = int(r.headers.get("Retry-After", "2"))
            time.sleep(wait + 1); continue
        r.raise_for_status()
        time.sleep(SLEEP)
        return r.json()
    r.raise_for_status()

def discover_ids(row, cap):
    """Itera /discover para un recorte hasta cap películas, ordenadas por vote_count."""
    ids = []
    base = {"sort_by": "vote_count.desc", "include_adult": "false"}
    if row["with_original_language"]:
        base["with_original_language"] = row["with_original_language"]
    if row.get("with_origin_country"):
        base["with_origin_country"] = row["with_origin_country"]
    if row["release_year_gte"]:
        base["primary_release_date.gte"] = f'{row["release_year_gte"]}-01-01'
    if row["release_year_lte"]:
        base["primary_release_date.lte"] = f'{row["release_year_lte"]}-12-31'
    if row["with_genres"]:
        base["with_genres"] = row["with_genres"]  # coma = AND, pipe = OR en TMDB
    page = 1
    while len(ids) < cap and page <= 500:
        data = _get("/discover/movie", page=page, **base)
        results = data.get("results", [])
        if not results:
            break
        ids.extend(r["id"] for r in results)
        if page >= data.get("total_pages", 1):
            break
        page += 1
    return ids[:cap]

def fetch_movie(mid, out_movies):
    path = os.path.join(out_movies, f"{mid}.json")
    if os.path.exists(path):
        return  # cache
    data = _get(f"/movie/{mid}", append_to_response="credits,keywords")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recortes", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if not KEY:
        sys.exit("Falta TMDB_API_KEY en el entorno.")
    out_movies = os.path.join(args.out, "movies")
    os.makedirs(out_movies, exist_ok=True)

    # géneros (una vez)
    genres = _get("/genre/movie/list")
    with open(os.path.join(args.out, "genres.json"), "w", encoding="utf-8") as f:
        json.dump(genres, f, ensure_ascii=False)

    index_rows = []
    with open(args.recortes, encoding="utf-8") as f:
        recortes = list(csv.DictReader(f))

    for row in recortes:
        cap = int(row["max_movies"] or 1500)
        print(f"[{row['recorte_id']}] {row['label']} … ", end="", flush=True)
        ids = discover_ids(row, cap)
        print(f"{len(ids)} películas")
        for mid in ids:
            fetch_movie(mid, out_movies)
            index_rows.append((row["recorte_id"], mid))

    with open(os.path.join(args.out, "recorte_index.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["recorte_id", "movie_id"]); w.writerows(index_rows)
    print(f"\nListo. {len(set(m for _,m in index_rows))} películas únicas en {out_movies}")

if __name__ == "__main__":
    main()
