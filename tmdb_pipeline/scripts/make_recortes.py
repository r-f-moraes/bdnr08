#!/usr/bin/env python3
"""
make_recortes.py — Parte los CSVs globales en un subconjunto por recorte y
verifica la DENSIDAD DE RED de colaboración de cada uno.

Para cada recorte emite en data/recortes/<recorte_id>/ el mismo conjunto de CSVs
normalizados, restringido a las películas de ese recorte (y las personas/géneros
que aparecen). Además calcula métricas de la red de co-participación entre actores
(dos actores conectados si comparten al menos una película, usando solo el elenco
principal cast_order < TOP_BILLING) y produce reports/densidad.csv con una
señal PASA/REVISAR por recorte.

Por qué importa: el análisis de comunidades y centralidad (Escenario B) solo da
resultados interesantes si el recorte tiene una componente gigante razonable y
grado medio suficiente. Recortes muy chicos o fragmentados (p.ej. documental,
cine mudo, western) pueden quedar ralos: este script los marca para que los
ajustes ANTES de asignarlos a un grupo.

USO:
    pip install networkx
    python make_recortes.py --csv ../data/csv --index ../data/raw/recorte_index.csv \
        --recortes ../recortes.csv --out ../data/recortes --report ../reports/densidad.csv
"""
import os, csv, argparse, itertools
from collections import defaultdict
import networkx as nx

TOP_BILLING = 10          # solo elenco principal para la red de colaboración
MIN_LARGEST_COMP = 150    # nodos en la componente gigante para que comunidades sean interesantes
MIN_AVG_DEGREE = 4.0      # grado medio mínimo razonable

def load_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--index", required=True)
    ap.add_argument("--recortes", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", required=True)
    args = ap.parse_args()

    movies = {r["movie_id"]: r for r in load_csv(os.path.join(args.csv,"movies.csv"))}
    cast = load_csv(os.path.join(args.csv,"cast.csv"))
    crew = load_csv(os.path.join(args.csv,"crew.csv"))
    mgen = load_csv(os.path.join(args.csv,"movie_genres.csv"))
    people = {r["person_id"]: r for r in load_csv(os.path.join(args.csv,"people.csv"))}
    genres = {r["genre_id"]: r for r in load_csv(os.path.join(args.csv,"genres.csv"))}

    cast_by_movie = defaultdict(list)
    for r in cast: cast_by_movie[r["movie_id"]].append(r)
    crew_by_movie = defaultdict(list)
    for r in crew: crew_by_movie[r["movie_id"]].append(r)
    gen_by_movie = defaultdict(list)
    for r in mgen: gen_by_movie[r["movie_id"]].append(r)

    # índice recorte -> movie_ids
    rec_movies = defaultdict(set)
    for r in load_csv(args.index):
        rec_movies[r["recorte_id"]].add(r["movie_id"])

    labels = {r["recorte_id"]: r["label"] for r in load_csv(args.recortes)}

    os.makedirs(os.path.dirname(args.report), exist_ok=True)
    rep = open(args.report, "w", newline="", encoding="utf-8")
    wrep = csv.writer(rep)
    wrep.writerow(["recorte_id","label","peliculas","personas","aristas_colab",
                   "grado_medio","componentes","comp_gigante","densidad","señal"])

    for rid, mids in rec_movies.items():
        mids = [m for m in mids if m in movies]
        outdir = os.path.join(args.out, rid)
        os.makedirs(outdir, exist_ok=True)

        # --- emitir CSVs del recorte ---
        pids = set()
        def dump(name, header, rows):
            with open(os.path.join(outdir,name),"w",newline="",encoding="utf-8") as f:
                w=csv.writer(f); w.writerow(header)
                for row in rows: w.writerow(row)

        dump("movies.csv",
             ["movie_id","title","year","original_language","runtime","revenue","vote_average","vote_count","overview"],
             [[m, movies[m]["title"], movies[m]["year"], movies[m]["original_language"],movies[m]["runtime"],
               movies[m]["revenue"], movies[m]["vote_average"], movies[m]["vote_count"], movies[m]["overview"]]
              for m in mids])
        cast_rows=[]
        for m in mids:
            for c in cast_by_movie.get(m,[]):
                cast_rows.append([m,c["person_id"],c["character"],c["cast_order"]]); pids.add(c["person_id"])
        dump("cast.csv",["movie_id","person_id","character","cast_order"],cast_rows)
        crew_rows=[]
        for m in mids:
            for c in crew_by_movie.get(m,[]):
                crew_rows.append([m,c["person_id"],c["department"],c["job"]]); pids.add(c["person_id"])
        dump("crew.csv",["movie_id","person_id","department","job"],crew_rows)
        dump("movie_genres.csv",["movie_id","genre_id"],
             [[m,g["genre_id"]] for m in mids for g in gen_by_movie.get(m,[])])
        dump("people.csv",["person_id","name","known_for_department"],
             [[p,people[p]["name"],people[p]["known_for_department"]] for p in pids if p in people])
        used_g = {g["genre_id"] for m in mids for g in gen_by_movie.get(m,[])}
        dump("genres.csv",["genre_id","name"],[[g,genres[g]["name"]] for g in used_g if g in genres])

        # --- red de colaboración (solo elenco principal) ---
        G = nx.Graph()
        for m in mids:
            principals = [c["person_id"] for c in cast_by_movie.get(m,[])
                          if str(c["cast_order"]).isdigit() and int(c["cast_order"]) < TOP_BILLING]
            for a,b in itertools.combinations(set(principals),2):
                if G.has_edge(a,b): G[a][b]["w"]+=1
                else: G.add_edge(a,b,w=1)
        n_nodes=G.number_of_nodes(); n_edges=G.number_of_edges()
        avg_deg=(2*n_edges/n_nodes) if n_nodes else 0
        comps=list(nx.connected_components(G)) if n_nodes else []
        giant=max((len(c) for c in comps),default=0)
        density=nx.density(G) if n_nodes>1 else 0
        ok = giant>=MIN_LARGEST_COMP and avg_deg>=MIN_AVG_DEGREE
        signal = "PASA" if ok else "REVISAR"
        wrep.writerow([rid,labels.get(rid,""),len(mids),n_nodes,n_edges,
                       f"{avg_deg:.1f}",len(comps),giant,f"{density:.4f}",signal])
        print(f"[{rid}] {labels.get(rid,'')[:28]:28s} pelis={len(mids):5d} nodos={n_nodes:5d} "
              f"grado_medio={avg_deg:4.1f} comp_gigante={giant:5d} -> {signal}")

    rep.close()
    print(f"\nReporte de densidad: {args.report}")
    print("Recortes marcados REVISAR: ampliá su rango, bajá filtros, o fusioná con otro antes de asignarlos.")

if __name__ == "__main__":
    main()
