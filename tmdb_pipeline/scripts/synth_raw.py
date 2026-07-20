#!/usr/bin/env python3
"""
synth_raw.py — Genera un cache 'crudo' sintético con la MISMA forma que produce
fetch_tmdb.py, para probar build_csvs.py y make_recortes.py sin tocar la API real.

Crea películas con elenco compartido dentro de cada recorte (para que la red de
colaboración tenga estructura) y algo de solapamiento entre recortes.
"""
import os, json, random, argparse, csv
random.seed(7)

GENRES = [{"id":27,"name":"Horror"},{"id":878,"name":"Science Fiction"},
          {"id":18,"name":"Drama"},{"id":35,"name":"Comedy"},{"id":80,"name":"Crime"},
          {"id":16,"name":"Animation"},{"id":37,"name":"Western"},{"id":99,"name":"Documentary"},
          {"id":10749,"name":"Romance"},{"id":28,"name":"Action"}]
LANGS=["ko","es","ja","fr","hi","en","it"]

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--recortes",required=True)
    ap.add_argument("--out",required=True)
    ap.add_argument("--movies-per-recorte",type=int,default=120)
    ap.add_argument("--actors-per-recorte",type=int,default=90)
    args=ap.parse_args()
    movies_dir=os.path.join(args.out,"movies"); os.makedirs(movies_dir,exist_ok=True)
    json.dump({"genres":GENRES},open(os.path.join(args.out,"genres.json"),"w",encoding="utf-8"))

    recortes=list(csv.DictReader(open(args.recortes,encoding="utf-8")))
    mid=1000; pid=5000; index=[]
    global_actor_pool=[]  # para solapar algo entre recortes

    for row in recortes:
        # pool de actores del recorte + algunos globales
        local=[]
        for _ in range(args.actors_per_recorte):
            pid+=1; local.append(pid)
        if global_actor_pool:
            local += random.sample(global_actor_pool, min(15,len(global_actor_pool)))
        global_actor_pool += local[:20]

        lang=row["with_original_language"] or random.choice(LANGS)
        y0=int(row["release_year_gte"] or 1980); y1=int(row["release_year_lte"] or 2020)
        gids=[int(g) for g in (row["with_genres"] or "").split(",") if g] or [random.choice(GENRES)["id"]]

        for _ in range(args.movies_per_recorte):
            mid+=1
            k=random.randint(4,9)
            cast=random.sample(local,min(k,len(local)))
            year=random.randint(y0,y1)
            movie={
                "id":mid,"title":f"Peli {mid}","original_title":f"Peli {mid}",
                "release_date":f"{year}-0{random.randint(1,9)}-15","runtime":random.randint(80,160),
                "original_language":lang,"budget":random.randint(0,50_000_000),
                "revenue":random.randint(0,300_000_000),
                "vote_average":round(random.uniform(4,9),1),"vote_count":max(5,int(random.lognormvariate(4.5,1.6))),
                "overview":f"Sinopsis sintética de la película {mid}.",
                "genres":[{"id":g,"name":next(x['name'] for x in GENRES if x['id']==g)} for g in gids],
                "credits":{
                    "cast":[{"id":a,"name":f"Actor {a}","gender":random.choice([1,2]),
                             "known_for_department":"Acting","character":f"Personaje {i}","order":i}
                            for i,a in enumerate(cast)],
                    "crew":[{"id":local[0],"name":f"Actor {local[0]}","gender":1,
                             "known_for_department":"Directing","department":"Directing","job":"Director"}]
                },
                "keywords":{"keywords":[{"id":1,"name":"synthetic"}]}
            }
            json.dump(movie,open(os.path.join(movies_dir,f"{mid}.json"),"w",encoding="utf-8"),ensure_ascii=False)
            index.append((row["recorte_id"],mid))

    with open(os.path.join(args.out,"recorte_index.csv"),"w",newline="",encoding="utf-8") as f:
        w=csv.writer(f); w.writerow(["recorte_id","movie_id"]); w.writerows(index)
    print(f"Sintético: {mid-1000} películas, índice con {len(index)} filas.")

if __name__=="__main__":
    main()
