#!/usr/bin/env python3
"""
build_csvs.py — Transforma el JSON crudo de TMDB en CSVs NORMALIZADOS.

Salida (data/csv/): tablas planas, sin embeber nada. Los estudiantes parten de
acá y deciden ellos cómo modelar (embedding vs referencing en documental,
nodos/aristas en grafo, triples en RDF). Ese es el ejercicio.

    movies.csv        movie_id,title,original_title,release_date,year,runtime,
                      original_language,budget,revenue,vote_average,vote_count,overview
    people.csv        person_id,name,gender,known_for_department
    genres.csv        genre_id,name
    movie_genres.csv  movie_id,genre_id
    cast.csv          movie_id,person_id,character,cast_order
    crew.csv          movie_id,person_id,department,job
    keywords.csv      movie_id,keyword_id,keyword

USO:
    python build_csvs.py --raw ../data/raw --out ../data/csv
"""
import os, csv, json, argparse

def year_of(date):
    return date[:4] if date else ""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    movies_dir = os.path.join(args.raw, "movies")

    # géneros
    gpath = os.path.join(args.raw, "genres.json")
    if os.path.exists(gpath):
        genres = {g["id"]: g["name"] for g in json.load(open(gpath, encoding="utf-8")).get("genres", [])}
    else:
        genres = {}

    people = {}          # person_id -> (name, gender, dept)
    genres_seen = set()

    fm = open(os.path.join(args.out, "movies.csv"), "w", newline="", encoding="utf-8")
    fmg = open(os.path.join(args.out, "movie_genres.csv"), "w", newline="", encoding="utf-8")
    fc = open(os.path.join(args.out, "cast.csv"), "w", newline="", encoding="utf-8")
    fcr = open(os.path.join(args.out, "crew.csv"), "w", newline="", encoding="utf-8")
    fk = open(os.path.join(args.out, "keywords.csv"), "w", newline="", encoding="utf-8")
    wm = csv.writer(fm); wm.writerow(["movie_id","title","original_title","release_date","year","runtime","original_language","budget","revenue","vote_average","vote_count","overview"])
    wmg = csv.writer(fmg); wmg.writerow(["movie_id","genre_id"])
    wc = csv.writer(fc); wc.writerow(["movie_id","person_id","character","cast_order"])
    wcr = csv.writer(fcr); wcr.writerow(["movie_id","person_id","department","job"])
    wk = csv.writer(fk); wk.writerow(["movie_id","keyword_id","keyword"])

    n = 0
    for fn in os.listdir(movies_dir):
        if not fn.endswith(".json"): continue
        m = json.load(open(os.path.join(movies_dir, fn), encoding="utf-8"))
        mid = m["id"]
        wm.writerow([mid, m.get("title",""), m.get("original_title",""), m.get("release_date",""),
                     year_of(m.get("release_date","")), m.get("runtime","") or "",
                     m.get("original_language",""), m.get("budget",0), m.get("revenue",0),
                     m.get("vote_average",0), m.get("vote_count",0),
                     (m.get("overview","") or "").replace("\n"," ").strip()])
        for g in m.get("genres", []):
            genres.setdefault(g["id"], g["name"]); genres_seen.add(g["id"])
            wmg.writerow([mid, g["id"]])
        cr = m.get("credits", {})
        for c in cr.get("cast", []):
            pid = c["id"]; people.setdefault(pid, (c.get("name",""), c.get("gender",""), c.get("known_for_department","")))
            wc.writerow([mid, pid, (c.get("character","") or "").replace("\n"," "), c.get("order","")])
        for c in cr.get("crew", []):
            pid = c["id"]; people.setdefault(pid, (c.get("name",""), c.get("gender",""), c.get("known_for_department","")))
            wcr.writerow([mid, pid, c.get("department",""), c.get("job","")])
        for k in m.get("keywords", {}).get("keywords", []):
            wk.writerow([mid, k["id"], k["name"]])
        n += 1

    for f in (fm,fmg,fc,fcr,fk): f.close()

    with open(os.path.join(args.out, "people.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["person_id","name","gender","known_for_department"])
        for pid,(name,gender,dept) in sorted(people.items()):
            w.writerow([pid,name,gender,dept])
    with open(os.path.join(args.out, "genres.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["genre_id","name"])
        for gid,name in sorted(genres.items()):
            w.writerow([gid,name])

    print(f"{n} películas · {len(people)} personas · {len(genres)} géneros → {args.out}")

if __name__ == "__main__":
    main()
