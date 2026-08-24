#!/usr/bin/env python3
"""
gen_ratings.py — Genera ratings INDIVIDUALES de usuario (que TMDB no expone),
con la distribución de escritura que corresponde a cada PERFIL DE CARGA.

Motivación: en el Escenario A, la decisión "rating embebido vs separado" depende
de cuántas escrituras caen sobre cada película y cuán concentradas están. TMDB
solo da el agregado (vote_average, vote_count); acá sintetizamos el detalle para
que el perfil de carga se manifieste en los DATOS, no solo en la consigna, y los
grupos puedan MEDIR la contención (documentos "calientes") en vez de solo razonarla.

Perfiles (tuneables abajo):
  A  streaming / consumo masivo : pocas escrituras, ~proporcionales a la popularidad
  B  comunidad social (Letterboxd): muchas escrituras, MUY concentradas en populares,
                                     con ráfagas temporales -> hotspots de escritura
  C  editorial / backend        : ratings casi inexistentes

Entrada: un movies.csv (global o de un recorte) que tenga columnas movie_id y vote_count.
Salida (en --out): users.csv, ratings.csv (user_id,movie_id,rating,rated_at) y un
reporte de concentración reports/ratings_<perfil>.txt

USO:
    python gen_ratings.py --movies ../data/recortes/R10/movies.csv --profile B \
        --out ../data/recortes/R10 --seed 42
"""
import os, csv, math, random, argparse, statistics, datetime

# ---- parámetros por perfil (calibrables) ----
PROFILES = {
    "A": dict(base=3.0,  alpha=1.0, burst=False, half_star=True,
              label="streaming: pocas escrituras, lecturas dominan"),
    "B": dict(base=25.0, alpha=1.7, burst=True,  half_star=True,
              label="social: muchas escrituras concentradas en populares (hotspots)"),
    "C": dict(base=0.3,  alpha=0.6, burst=False, half_star=True,
              label="editorial: ratings casi inexistentes"),
}
WINDOW_DAYS = 365          # ventana temporal de los rated_at
USER_POOL_DIVISOR = 8      # tamaño del pool de usuarios ~ total_ratings / divisor

def poisson(lmbda, rng):
    """Muestreo Poisson: Knuth para lambda chico, normal-approx para grande."""
    if lmbda <= 0: return 0
    if lmbda < 30:
        L = math.exp(-lmbda); k = 0; p = 1.0
        while True:
            k += 1; p *= rng.random()
            if p <= L: return k - 1
    return max(0, int(round(rng.gauss(lmbda, math.sqrt(lmbda)))))

def clip_rating(x, half_star):
    x = max(0.5, min(10.0, x))  # escala 0-10
    step = 0.5 if half_star else 1.0
    return round(round(x/step)*step, 1)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--movies", required=True)
    ap.add_argument("--profile", required=True, choices=list(PROFILES))
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    P = PROFILES[args.profile]
    rng = random.Random(args.seed)

    with open(args.movies, encoding="utf-8") as f:
        movies = [r for r in csv.DictReader(f)]
    if not movies:
        raise SystemExit("movies.csv vacío")

    # popularidad relativa: vote_count / mediana -> el film mediano tiene w_norm=1
    vcs = [float(m.get("vote_count") or 0) for m in movies]
    med = statistics.median([v for v in vcs if v > 0] or [1.0]) or 1.0

    # lambda de ratings por película según perfil
    plan = []
    for m in movies:
        vc = float(m.get("vote_count") or 0)
        w = (vc / med) if med else 0.0
        lam = P["base"] * (w ** P["alpha"])
        n = poisson(lam, rng)
        plan.append((m, n))

    total = sum(n for _, n in plan)
    n_users = max(50, total // USER_POOL_DIVISOR)
    users = [f"u{100000+i}" for i in range(n_users)]

    now = datetime.datetime(2026, 1, 1)
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(os.path.join(os.path.dirname(args.out) or ".", "..", "reports"), exist_ok=True)

    ratings_path = os.path.join(args.out, "ratings.csv")
    with open(ratings_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["user_id", "movie_id", "rating", "rated_at"])
        for m, n in plan:
            if n == 0: continue
            mid = m["movie_id"]
            base_mean = float(m.get("vote_average") or 6.5)# escala 0-10 
            # centro temporal: para B, ráfaga por película (hotspot); si no, disperso
            if P["burst"]:
                burst_center = rng.uniform(0, WINDOW_DAYS)
                burst_sigma = rng.uniform(1, 10)  # días: ráfaga corta = contención
            raters = rng.sample(users, min(n, len(users)))
            for u in raters:
                val = clip_rating(rng.gauss(base_mean, 0.8), P["half_star"])
                if P["burst"]:
                    day = max(0, min(WINDOW_DAYS, rng.gauss(burst_center, burst_sigma)))
                else:
                    day = rng.uniform(0, WINDOW_DAYS)
                ts = now + datetime.timedelta(days=day, seconds=rng.randint(0, 86399))
                w.writerow([u, mid, val, ts.strftime("%Y-%m-%d %H:%M:%S")])

    with open(os.path.join(args.out, "users.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["user_id"])
        for u in users: w.writerow([u])

    # ---- reporte de concentración (evidencia de que el perfil se refleja) ----
    counts = sorted((n for _, n in plan), reverse=True)
    nz = [c for c in counts if c > 0]
    top1 = sum(counts[:max(1, len(counts)//100)])
    top10 = sum(counts[:max(1, len(counts)//10)])
    rep_dir = os.path.join(os.path.dirname(ratings_path), "..", "..", "reports")
    os.makedirs(rep_dir, exist_ok=True)
    rep_path = os.path.join(rep_dir, f"ratings_{os.path.basename(os.path.normpath(args.out))}_{args.profile}.txt")
    lines = [
        f"Perfil {args.profile} — {P['label']}",
        f"Películas: {len(movies)}  |  con al menos 1 rating: {len(nz)}",
        f"Total de ratings: {total}",
        f"Ratings por película (con datos): media={statistics.mean(nz) if nz else 0:.1f} "
        f"mediana={statistics.median(nz) if nz else 0:.0f} máx={max(counts) if counts else 0}",
        f"Concentración: top 1% de películas = {100*top1/total if total else 0:.1f}% de los ratings; "
        f"top 10% = {100*top10/total if total else 0:.1f}%",
        f"Usuarios sintéticos: {n_users}",
        "",
        "Lectura: en B esperás alta concentración (hotspots) -> fuerte argumento para "
        "SEPARAR ratings del documento de película. En A la concentración es menor y el "
        "volumen bajo -> embeber un agregado es viable. En C casi no hay ratings.",
    ]
    open(rep_path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\n-> {ratings_path}\n-> {rep_path}")

if __name__ == "__main__":
    main()
