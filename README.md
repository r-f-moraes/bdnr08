# Pipeline de preparación de datos — Proyecto Cine
### Bases de Datos No Relacionales · FIng UdelaR · edición 2026

Prepara los datos del proyecto a partir de **TMDB** y los deja como **CSVs normalizados**,
particionados en ~20 **recortes** (uno por grupo de estudiantes), con:

- verificación de **densidad de red** de cada recorte (para que el análisis de grafos
  del Escenario B — comunidades, centralidad — dé resultados interesantes), y
- **ratings sintéticos por perfil de carga** (para que la contención de escritura del
  Escenario A sea medible en los datos, no solo enunciada).

Los CSVs son intencionalmente planos (sin embeber nada): los estudiantes parten de ahí y
deciden cómo modelar en documental, grafo y RDF. **Esa transformación es el ejercicio.**

---

## Estructura del proyecto

```
tmdb_pipeline/
├── recortes.csv           ← LA GRILLA que define los recortes para cada grupo
├── scripts/
│   ├── fetch_tmdb.py       ← paso 1: descarga desde TMDB
│   ├── build_csvs.py       ← paso 2: JSON crudo → CSVs normalizados
│   ├── make_recortes.py    ← paso 3: partición por recorte + densidad de red
│   ├── gen_ratings.py      ← paso 4: ratings sintéticos por perfil de carga
│   └── synth_raw.py         ← opcional: datos sintéticos para probar sin TMDB
├── data/
│   ├── raw/                ← JSON crudo descargado (paso 1)
│   ├── csv/                ← CSVs normalizados globales (paso 2)
│   └── recortes/<id>/      ← CSVs por recorte + ratings (pasos 3-4)
└── reports/               ← densidad.csv y reportes de ratings
```

---

## Requisitos

```bash
pip install requests networkx
export TMDB_API_KEY=tu_api_key      # https://www.themoviedb.org/settings/api
```

> **Dónde correrlo:** el paso 1 (descarga) necesita acceso de red a TMDB, así que se
> corre en tu máquina o en Claude Code — no en el chat de Claude. Los pasos 2-4 son
> locales y corren en cualquier lado.

---

## Paso 0 — Definí la grilla de recortes

Editá **`recortes.csv`**. Cada fila es un recorte (= un grupo) con sus filtros de TMDB:

| columna | qué es |
|---|---|
| `recorte_id` | identificador (R01, R02, …) |
| `label` | nombre legible del recorte |
| `eje` | region / epoca / genero / mixto (solo documental, para tu referencia) |
| `with_original_language` | código ISO 639-1 (ko, es, ja, fr…) o vacío |
| `with_origin_country` | código ISO 3166-1 (KR, AR, JP, FR) o vacío |
| `release_year_gte` / `release_year_lte` | rango de años |
| `with_genres` | IDs de género TMDB (coma = AND, pipe `\|` = OR) o vacío |
| `max_movies` | tope de películas del recorte |
| `notas` | recordatorios (p.ej. "puede ser ralo") |

Viene una grilla de ejemplo con 20 recortes mezclando ejes (región / época / género /
mixto). Ajustala a gusto. IDs de género frecuentes: 27 Horror, 878 Sci-Fi, 18 Drama,
35 Comedy, 80 Crime, 16 Animation, 37 Western, 99 Documentary, 10749 Romance, 28 Action.

---

## Paso 1 — Descargar de TMDB

```bash
cd scripts
python fetch_tmdb.py --recortes ../recortes.csv --out ../data/raw
```

Descarga **por recorte** (con sus filtros, ordenando por `vote_count` desc). Esto:
- evita el límite de 10.000 resultados por consulta de `/discover`, y
- garantiza que cada recorte traiga películas bien conectadas (buenas para el grafo).

Salida: un JSON por película con créditos en `data/raw/movies/<id>.json` y un índice
`data/raw/recorte_index.csv` (qué película cayó en qué recorte). **Cachea**: si una
película ya está bajada, no la repite — podés cortar y retomar.

---

## Paso 2 — CSVs normalizados

```bash
python build_csvs.py --raw ../data/raw --out ../data/csv
```

Produce 7 tablas planas en `data/csv/`:

| archivo | columnas |
|---|---|
| `movies.csv` | movie_id, title, original_title, release_date, year, runtime, original_language, budget, revenue, vote_average, vote_count, overview |
| `people.csv` | person_id, name, gender, known_for_department |
| `genres.csv` | genre_id, name |
| `movie_genres.csv` | movie_id, genre_id |
| `cast.csv` | movie_id, person_id, character, cast_order |
| `crew.csv` | movie_id, person_id, department, job |
| `keywords.csv` | movie_id, keyword_id, keyword |

---

## Paso 3 — Recortes + verificación de densidad

```bash
python make_recortes.py --csv ../data/csv --index ../data/raw/recorte_index.csv \
    --recortes ../recortes.csv --out ../data/recortes --report ../reports/densidad.csv
```

Emite `data/recortes/<recorte_id>/` con los CSVs restringidos a ese recorte, y
`reports/densidad.csv` con métricas de la red de colaboración de actores (co-participación
sobre el elenco principal) y una señal **PASA / REVISAR** por recorte.

**Si un recorte sale REVISAR** (componente gigante o grado medio por debajo del umbral):
ampliá su rango de años, quitá filtros de género, subí `max_movies`, o fusionalo con otro
antes de asignarlo. Recortes típicamente ralos: documental, cine mudo, western, nichos.

Umbrales calibrables al inicio del script: `MIN_LARGEST_COMP`, `MIN_AVG_DEGREE`, `TOP_BILLING`.

---

## Paso 4 — Ratings sintéticos por perfil de carga

TMDB solo da el rating agregado (`vote_average`, `vote_count`), no ratings de usuario.
Este paso sintetiza ratings individuales con la distribución de escritura de cada perfil,
para que la contención (documentos "calientes") sea **medible**. Corrélo una vez por grupo,
con el perfil que le asignaste:

```bash
python gen_ratings.py --movies ../data/recortes/R10/movies.csv --profile B \
    --out ../data/recortes/R10 --seed 42
```

| Perfil | Volumen | Concentración | Implicancia de diseño |
|---|---|---|---|
| **A** streaming | bajo | moderada | embeber un agregado es viable |
| **B** social | alto | fuerte (hotspots, ráfagas) | conviene SEPARAR ratings |
| **C** editorial | casi nulo | — | ratings irrelevantes |

Salida en la carpeta del recorte: `ratings.csv` (user_id, movie_id, rating, rated_at) y
`users.csv`; más un reporte de concentración en `reports/`. El campo `rated_at` permite
analizar la distribución temporal de escrituras (en B, las ráfagas sobre películas
populares son el argumento más fuerte para separar los ratings). Parámetros por perfil
(`base`, `alpha`, ventana temporal) calibrables al inicio del script.

---

## Probar todo sin TMDB (opcional)

Para validar los pasos 2-4 sin tocar la API, generá un cache sintético con la misma forma:

```bash
cd scripts
python synth_raw.py --recortes ../recortes.csv --out ../data/raw
python build_csvs.py --raw ../data/raw --out ../data/csv
python make_recortes.py --csv ../data/csv --index ../data/raw/recorte_index.csv \
    --recortes ../recortes.csv --out ../data/recortes --report ../reports/densidad.csv
python gen_ratings.py --movies ../data/csv/movies.csv --profile B --out ../data/test_B --seed 1
```

---

## Qué se le entrega a cada grupo

La carpeta `data/recortes/<su_recorte_id>/` con los CSVs (incluido `ratings.csv` si su
perfil los tiene). A partir de ahí construyen el modelo documental (Escenario A) y el de
grafos (Escenario B). **El perfil de carga A/B/C se comunica en la consigna** — en los datos
solo se refleja el volumen/forma de los ratings.

## Resumen de la secuencia

```
0. editar recortes.csv
1. fetch_tmdb.py      → data/raw/         (necesita red + API key)
2. build_csvs.py      → data/csv/
3. make_recortes.py   → data/recortes/<id>/ + reports/densidad.csv   → revisar señales
4. gen_ratings.py     → data/recortes/<id>/ratings.csv (por grupo, según perfil)
```
