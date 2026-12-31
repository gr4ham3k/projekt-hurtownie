import os
from flask import Flask, jsonify, request
from flask_cors import CORS
from psycopg2 import errors as pg_errors
from psycopg2.extras import RealDictCursor
from db import query_all, query_one, execute, get_conn

app = Flask(__name__)
CORS(app)


# =========================
# Pomocnicze walidatory
# =========================

def parse_int(name, default=None, min_val=None, max_val=None):
    raw = request.args.get(name, "").strip()
    if raw == "":
        return default
    try:
        val = int(raw)
    except ValueError:
        return default
    if min_val is not None:
        val = max(min_val, val)
    if max_val is not None:
        val = min(max_val, val)
    return val


def parse_bool_arg(name, default=False):
    raw = request.args.get(name, "").strip().lower()
    if raw == "":
        return default
    return raw in ("1", "true", "yes", "tak", "on")


def validate_track_payload(data, partial=False):
    if not isinstance(data, dict):
        return None, "Nieprawidłowy format JSON."

    cleaned = {}

    if not partial or "track_name" in data:
        name = str(data.get("track_name") or "").strip()
        if not name:
            return None, "Nazwa utworu jest wymagana."
        cleaned["track_name"] = name[:255]

    if not partial and "spotify_track_id" in data and data["spotify_track_id"]:
        sp_id = str(data["spotify_track_id"]).strip()[:22]
        if sp_id:
            cleaned["spotify_track_id"] = sp_id

    if "album_id" in data:
        val = data["album_id"]
        if val in (None, ""):
            cleaned["album_id"] = None
        else:
            try:
                cleaned["album_id"] = int(val)
            except (TypeError, ValueError):
                return None, "Nieprawidłowe ID albumu."

    if "explicit" in data:
        cleaned["explicit"] = bool(data["explicit"])
    elif not partial:
        cleaned["explicit"] = False

    int_ranges = {
        "popularity": (0, 100, "Popularność musi być liczbą całkowitą z zakresu 0–100."),
        "duration_ms": (1000, 3_600_000, "Czas trwania musi mieścić się w zakresie 1 000 – 3 600 000 ms."),
    }
    for field, (lo, hi, msg) in int_ranges.items():
        if field in data:
            val = data[field]
            if val in (None, ""):
                cleaned[field] = None
            else:
                try:
                    num = int(float(val))
                except (TypeError, ValueError):
                    return None, msg
                if not (lo <= num <= hi):
                    return None, msg
                cleaned[field] = num
        elif not partial:
            cleaned[field] = 50 if field == "popularity" else 180000

    float_ranges = {
        "danceability": (0.0, 1.0, "Danceability musi być w zakresie 0–1."),
        "energy": (0.0, 1.0, "Energy musi być w zakresie 0–1."),
        "valence": (0.0, 1.0, "Valence musi być w zakresie 0–1."),
        "tempo": (1.0, 300.0, "Tempo (BPM) musi być w zakresie 1–300."),
    }
    for field, (lo, hi, msg) in float_ranges.items():
        if field in data:
            val = data[field]
            if val in (None, ""):
                cleaned[field] = None
            else:
                try:
                    num = float(val)
                except (TypeError, ValueError):
                    return None, msg
                if not (lo <= num <= hi):
                    return None, msg
                cleaned[field] = num

    return cleaned, None


# =========================
# Health & Słowniki (filtry)
# =========================

@app.get("/api/health")
def health():
    row = query_one(
        """
        SELECT
            (SELECT COUNT(*) FROM fact_chart_ranking) AS fact_rows,
            (SELECT COUNT(*) FROM dim_track) AS tracks_count,
            (SELECT COUNT(*) FROM dim_market) AS markets_count,
            (SELECT COUNT(*) FROM genre) AS genres_count,
            (SELECT MIN(year) FROM dim_date) AS min_year,
            (SELECT MAX(year) FROM dim_date) AS max_year;
        """
    )
    return jsonify({"status": "ok", **row})


@app.get("/api/filters")
def get_filters():
    markets = query_all(
        """
        SELECT region_code, region_name, market_type
        FROM dim_market
        ORDER BY CASE WHEN market_type = 'global' THEN 0 ELSE 1 END,
                 region_name ASC;
        """
    )
    genres = query_all(
        "SELECT genre_id, genre_name FROM genre ORDER BY genre_name ASC;"
    )
    charts = query_all(
        "SELECT chart_id, chart_name FROM dim_chart ORDER BY chart_name ASC;"
    )
    trends = query_all(
        "SELECT trend_id, trend_name FROM dim_trend ORDER BY trend_name ASC;"
    )
    years = [
        r["year"]
        for r in query_all("SELECT DISTINCT year FROM dim_date ORDER BY year DESC;")
    ]
    return jsonify(
        {
            "markets": markets,
            "genres": genres,
            "charts": charts,
            "trends": trends,
            "years": years,
            "months": list(range(1, 13)),
        }
    )


# =========================
# CRUD dim_track
# =========================

@app.get("/api/tracks")
def list_tracks():
    search = request.args.get("search", "").strip()
    min_pop = parse_int("min_popularity", default=None, min_val=0, max_val=100)
    explicit_param = request.args.get("explicit", "").strip().lower()
    sort_key = request.args.get("sort", "popularity_desc").strip()
    limit = parse_int("limit", default=25, min_val=1, max_val=100)
    offset = parse_int("offset", default=0, min_val=0)

    sort_sql_map = {
        "popularity_desc": "t.popularity DESC NULLS LAST, t.track_id ASC",
        "popularity_asc": "t.popularity ASC NULLS LAST, t.track_id ASC",
        "name_asc": "LOWER(t.track_name) ASC, t.track_id ASC",
        "id_desc": "t.track_id DESC",
    }
    order_sql = sort_sql_map.get(sort_key, sort_sql_map["popularity_desc"])

    conditions, params = [], []

    if search:
        conditions.append(
            """(
                t.track_name ILIKE %s
                OR EXISTS (
                    SELECT 1
                    FROM bridge_track_artist bta
                    JOIN artist ar ON ar.artist_id = bta.artist_id
                    WHERE bta.track_id = t.track_id
                      AND ar.artist_name ILIKE %s
                )
            )"""
        )
        like_term = f"%{search}%"
        params.extend([like_term, like_term])

    if min_pop is not None:
        conditions.append("t.popularity >= %s")
        params.append(min_pop)

    if explicit_param in ("true", "1", "tak"):
        conditions.append("t.explicit = TRUE")
    elif explicit_param in ("false", "0", "nie"):
        conditions.append("COALESCE(t.explicit, FALSE) = FALSE")

    where_sql = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    total_row = query_one(
        f"SELECT COUNT(*) AS total FROM dim_track t {where_sql};",
        tuple(params),
    )

    data_sql = f"""
        WITH page AS (
            SELECT t.track_id, t.spotify_track_id, t.track_name, t.album_id,
                   t.popularity, t.explicit, t.duration_ms,
                   t.danceability::float8 AS danceability,
                   t.energy::float8 AS energy,
                   t.valence::float8 AS valence,
                   t.tempo::float8 AS tempo
            FROM dim_track t
            {where_sql}
            ORDER BY {order_sql}
            LIMIT %s OFFSET %s
        )
        SELECT p.*,
               a.album_name,
               COALESCE((
                   SELECT STRING_AGG(DISTINCT ar.artist_name, ', ' ORDER BY ar.artist_name)
                   FROM bridge_track_artist bta
                   JOIN artist ar ON ar.artist_id = bta.artist_id
                   WHERE bta.track_id = p.track_id
               ), '') AS artists,
               COALESCE((
                   SELECT STRING_AGG(DISTINCT g.genre_name, ', ' ORDER BY g.genre_name)
                   FROM bridge_track_genre btg
                   JOIN genre g ON g.genre_id = btg.genre_id
                   WHERE btg.track_id = p.track_id
               ), '') AS genres
        FROM page p
        LEFT JOIN album a ON a.album_id = p.album_id
        ORDER BY {order_sql.replace('t.', 'p.')};
    """
    items = query_all(data_sql, tuple(params + [limit, offset]))

    return jsonify(
        {
            "items": items,
            "total": total_row["total"],
            "limit": limit,
            "offset": offset,
        }
    )


@app.get("/api/tracks/<int:track_id>")
def get_track(track_id: int):
    row = query_one(
        """
        SELECT t.*, a.album_name,
               t.danceability::float8 AS danceability,
               t.energy::float8 AS energy,
               t.valence::float8 AS valence,
               t.tempo::float8 AS tempo
        FROM dim_track t
        LEFT JOIN album a ON a.album_id = t.album_id
        WHERE t.track_id = %s;
        """,
        (track_id,),
    )
    if not row:
        return jsonify({"error": "Nie znaleziono utworu."}), 404
    return jsonify(row)


@app.post("/api/tracks")
def create_track():
    data = request.get_json(silent=True)
    cleaned, err = validate_track_payload(data, partial=False)
    if err:
        return jsonify({"error": err}), 400

    try:
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    "SELECT COALESCE(MAX(track_id), 0) + 1 AS next_id FROM dim_track;"
                )
                new_id = cur.fetchone()["next_id"]
                sp_id = cleaned.get("spotify_track_id") or f"custom_{new_id}"

                cur.execute(
                    """
                    INSERT INTO dim_track (
                        track_id, spotify_track_id, track_name, album_id, explicit,
                        popularity, duration_ms, danceability, energy, valence, tempo
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING track_id, spotify_track_id, track_name, album_id, explicit,
                              popularity, duration_ms,
                              danceability::float8 AS danceability,
                              energy::float8 AS energy,
                              valence::float8 AS valence,
                              tempo::float8 AS tempo;
                    """,
                    (
                        new_id,
                        sp_id[:22],
                        cleaned["track_name"],
                        cleaned.get("album_id"),
                        cleaned.get("explicit", False),
                        cleaned.get("popularity", 50),
                        cleaned.get("duration_ms", 180000),
                        cleaned.get("danceability"),
                        cleaned.get("energy"),
                        cleaned.get("valence"),
                        cleaned.get("tempo"),
                    ),
                )
                created = cur.fetchone()
                conn.commit()
        return jsonify(created), 201
    except pg_errors.UniqueViolation:
        return jsonify({"error": "Utwór o takim spotify_track_id już istnieje."}), 409
    except pg_errors.ForeignKeyViolation:
        return jsonify({"error": "Podane album_id nie istnieje w tabeli album."}), 400


@app.put("/api/tracks/<int:track_id>")
def update_track(track_id: int):
    data = request.get_json(silent=True)
    cleaned, err = validate_track_payload(data, partial=True)
    if err:
        return jsonify({"error": err}), 400
    if not cleaned:
        return jsonify({"error": "Brak pól do aktualizacji."}), 400

    sets, params = [], []
    for col, val in cleaned.items():
        sets.append(f"{col} = %s")
        params.append(val)
    params.append(track_id)

    try:
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    f"""
                    UPDATE dim_track
                    SET {', '.join(sets)}
                    WHERE track_id = %s
                    RETURNING track_id, spotify_track_id, track_name, album_id, explicit,
                              popularity, duration_ms,
                              danceability::float8 AS danceability,
                              energy::float8 AS energy,
                              valence::float8 AS valence,
                              tempo::float8 AS tempo;
                    """,
                    tuple(params),
                )
                updated = cur.fetchone()
                if not updated:
                    conn.rollback()
                    return jsonify({"error": "Nie znaleziono utworu."}), 404
                conn.commit()
        return jsonify(updated)
    except pg_errors.UniqueViolation:
        return jsonify({"error": "Naruszono unikalność spotify_track_id."}), 409
    except pg_errors.ForeignKeyViolation:
        return jsonify({"error": "Podane album_id nie istnieje."}), 400


@app.delete("/api/tracks/<int:track_id>")
def delete_track(track_id: int):
    try:
        count = execute("DELETE FROM dim_track WHERE track_id = %s;", (track_id,))
    except pg_errors.ForeignKeyViolation:
        return (
            jsonify(
                {
                    "error": (
                        "Nie można usunąć utworu, ponieważ występuje w tabeli faktów "
                        "fact_chart_ranking (historia rankingów Spotify)."
                    )
                }
            ),
            409,
        )
    if count == 0:
        return jsonify({"error": "Nie znaleziono utworu."}), 404
    return jsonify({"deleted": track_id})


# =========================
# Zapytania analityczne OLAP (8 zapytań, pełna parametryzacja)
# =========================

# Q1: Top utwory wg regionu, listy, okresu i opcjonalnego gatunku (Grupowanie + Slice & Dice)
@app.get("/api/analytics/top-tracks")
def q1_top_tracks():
    region = request.args.get("region", "Global").strip() or "Global"
    chart = request.args.get("chart", "top200").strip() or "top200"
    year = parse_int("year", default=None)
    month_from = parse_int("month_from", default=1, min_val=1, max_val=12)
    month_to = parse_int("month_to", default=12, min_val=1, max_val=12)
    if month_from > month_to:
        month_from, month_to = month_to, month_from
    genre = request.args.get("genre", "").strip()
    limit = parse_int("limit", default=15, min_val=1, max_val=50)

    conditions = [
        "m.region_code = %s",
        "c.chart_name = %s",
        "d.month BETWEEN %s AND %s",
    ]
    params = [region, chart, month_from, month_to]

    if year is not None:
        conditions.append("d.year = %s")
        params.append(year)

    if genre:
        conditions.append(
            """EXISTS (
                SELECT 1
                FROM bridge_track_genre btg
                JOIN genre g ON g.genre_id = btg.genre_id
                WHERE btg.track_id = f.track_id AND g.genre_name = %s
            )"""
        )
        params.append(genre)

    where_sql = " AND ".join(conditions)
    order_sql = (
        "total_streams DESC NULLS LAST, avg_position ASC"
        if chart == "top200"
        else "days_on_chart DESC, avg_position ASC"
    )
    params.append(limit)

    rows = query_all(
        f"""
        WITH track_stats AS (
            SELECT f.track_id,
                   SUM(f.streams)::bigint AS total_streams,
                   MIN(f.chart_position) AS best_position,
                   SUM(f.chart_position)::numeric AS pos_sum,
                   COUNT(*) AS pos_count,
                   COUNT(DISTINCT f.date_id) AS days_on_chart
            FROM fact_chart_ranking f
            JOIN dim_date d ON d.date_id = f.date_id
            JOIN dim_market m ON m.market_id = f.market_id
            JOIN dim_chart c ON c.chart_id = f.chart_id
            WHERE {where_sql}
            GROUP BY f.track_id
        ),
        track_artists AS (
            SELECT bta.track_id,
                   STRING_AGG(DISTINCT ar.artist_name, ', ' ORDER BY ar.artist_name) AS artists
            FROM bridge_track_artist bta
            JOIN artist ar ON ar.artist_id = bta.artist_id
            WHERE bta.track_id IN (SELECT track_id FROM track_stats)
            GROUP BY bta.track_id
        ),
        track_genres AS (
            SELECT btg.track_id,
                   STRING_AGG(DISTINCT g.genre_name, ', ' ORDER BY g.genre_name) AS genres
            FROM bridge_track_genre btg
            JOIN genre g ON g.genre_id = btg.genre_id
            WHERE btg.track_id IN (SELECT track_id FROM track_stats)
            GROUP BY btg.track_id
        )
        SELECT MIN(t.track_name) AS track_name,
               COALESCE(ta.artists, 'Nieznany') AS artists,
               COALESCE(NULLIF(STRING_AGG(DISTINCT tg.genres, ', '), ''), '-') AS genres,
               SUM(ts.total_streams)::bigint AS total_streams,
               MIN(ts.best_position) AS best_position,
               ROUND(SUM(ts.pos_sum) / NULLIF(SUM(ts.pos_count), 0), 2)::float8 AS avg_position,
               MAX(ts.days_on_chart) AS days_on_chart,
               ROUND(AVG(t.danceability)::numeric, 2)::float8 AS avg_danceability,
               ROUND(AVG(t.energy)::numeric, 2)::float8 AS avg_energy,
               ROUND(AVG(t.valence)::numeric, 2)::float8 AS avg_valence
        FROM track_stats ts
        JOIN dim_track t ON t.track_id = ts.track_id
        LEFT JOIN track_artists ta ON ta.track_id = ts.track_id
        LEFT JOIN track_genres tg ON tg.track_id = ts.track_id
        GROUP BY LOWER(TRIM(t.track_name)), COALESCE(ta.artists, 'Nieznany')
        ORDER BY {order_sql}
        LIMIT %s;
        """,
        tuple(params),
    )
    return jsonify(rows)


# Q2: Zwijanie i rozwijanie (ROLLUP / Drill-down): Rok -> Kwartał -> Miesiąc
@app.get("/api/analytics/streams-rollup")
def q2_streams_rollup():
    region = request.args.get("region", "Global").strip() or "Global"
    chart = request.args.get("chart", "top200").strip() or "top200"
    year = parse_int("year", default=None)
    granularity = request.args.get("granularity", "rollup").strip()

    conditions = ["m.region_code = %s", "c.chart_name = %s"]
    params = [region, chart]

    if year is not None:
        conditions.append("d.year = %s")
        params.append(year)

    where_sql = " AND ".join(conditions)

    granularity_having = {
        "year": "HAVING GROUPING(d.year) = 0 AND GROUPING(d.quarter) = 1 AND GROUPING(d.month) = 1",
        "quarter": "HAVING GROUPING(d.year) = 0 AND GROUPING(d.quarter) = 0 AND GROUPING(d.month) = 1",
        "month": "HAVING GROUPING(d.year) = 0 AND GROUPING(d.quarter) = 0 AND GROUPING(d.month) = 0",
    }.get(granularity, "")

    rows = query_all(
        f"""
        SELECT
            CASE
                WHEN GROUPING(d.year) = 1 THEN 'Suma całkowita'
                WHEN GROUPING(d.quarter) = 1 THEN 'Rok'
                WHEN GROUPING(d.month) = 1 THEN 'Kwartał'
                ELSE 'Miesiąc'
            END AS level,
            CASE
                WHEN GROUPING(d.year) = 1 THEN 'RAZEM'
                WHEN GROUPING(d.quarter) = 1 THEN d.year::text
                WHEN GROUPING(d.month) = 1 THEN d.year::text || ' • Q' || d.quarter::text
                ELSE d.year::text || '-' || LPAD(d.month::text, 2, '0')
            END AS period,
            d.year,
            d.quarter,
            d.month,
            SUM(f.streams)::bigint AS total_streams,
            ROUND(SUM(f.streams)::numeric / NULLIF(COUNT(DISTINCT f.date_id), 0), 0)::bigint AS avg_daily_streams,
            COUNT(DISTINCT f.date_id) AS active_days,
            COUNT(DISTINCT f.track_id) AS unique_tracks,
            COUNT(*) AS entries
        FROM fact_chart_ranking f
        JOIN dim_date d ON d.date_id = f.date_id
        JOIN dim_market m ON m.market_id = f.market_id
        JOIN dim_chart c ON c.chart_id = f.chart_id
        WHERE {where_sql}
        GROUP BY ROLLUP (d.year, d.quarter, d.month)
        {granularity_having}
        ORDER BY d.year NULLS LAST, d.quarter NULLS LAST, d.month NULLS LAST;
        """,
        tuple(params),
    )
    return jsonify(rows)


# Q3: Selekcja wymiaru + profil muzyczny audio (Selection + Drill-down + Filter)
@app.get("/api/analytics/audio-profile")
def q3_audio_profile():
    group_by = request.args.get("group_by", "genre").strip()
    region = request.args.get("region", "").strip()
    chart = request.args.get("chart", "top200").strip() or "top200"
    year = parse_int("year", default=None)
    quarter = parse_int("quarter", default=None, min_val=1, max_val=4)
    limit = parse_int("limit", default=15, min_val=1, max_val=50)

    group_configs = {
        "genre": (
            "JOIN bridge_track_genre btg ON btg.track_id = ff.track_id JOIN genre g ON g.genre_id = btg.genre_id",
            "g.genre_name",
            "g.genre_id, g.genre_name",
        ),
        "market": (
            "JOIN dim_market dm ON dm.market_id = ff.market_id",
            "dm.region_name",
            "dm.market_id, dm.region_name",
        ),
        "artist": (
            "JOIN bridge_track_artist bta ON bta.track_id = ff.track_id JOIN artist ar ON ar.artist_id = bta.artist_id",
            "ar.artist_name",
            "ar.artist_id, ar.artist_name",
        ),
        "explicit": (
            "",
            "CASE WHEN COALESCE(t.explicit, FALSE) THEN 'Explicit' ELSE 'Clean' END",
            "COALESCE(t.explicit, FALSE)",
        ),
    }
    if group_by not in group_configs:
        group_by = "genre"

    extra_join, dim_expr, group_expr = group_configs[group_by]

    conditions = ["c.chart_name = %s"]
    params = [chart]

    if year is not None:
        conditions.append("d.year = %s")
        params.append(year)

    if quarter is not None:
        conditions.append("d.quarter = %s")
        params.append(quarter)

    if region and group_by != "market":
        conditions.append("m.region_code = %s")
        params.append(region)
    else:
        # Nie mieszaj Global z pojedynczymi krajami (brak podwójnego zliczania)
        conditions.append("m.market_type = 'country'")

    where_sql = " AND ".join(conditions)
    order_sql = (
        "total_streams DESC NULLS LAST, avg_position ASC"
        if chart == "top200"
        else "entries DESC, avg_position ASC"
    )
    params.append(limit)

    rows = query_all(
        f"""
        WITH fact_filtered AS (
            SELECT f.track_id, f.market_id, f.streams, f.chart_position
            FROM fact_chart_ranking f
            JOIN dim_date d ON d.date_id = f.date_id
            JOIN dim_market m ON m.market_id = f.market_id
            JOIN dim_chart c ON c.chart_id = f.chart_id
            WHERE {where_sql}
        )
        SELECT {dim_expr} AS dimension_value,
               COUNT(DISTINCT t.track_id) AS unique_tracks,
               COUNT(*) AS entries,
               SUM(ff.streams)::bigint AS total_streams,
               ROUND(AVG(ff.chart_position), 2)::float8 AS avg_position,
               ROUND(AVG(t.danceability)::numeric, 3)::float8 AS avg_danceability,
               ROUND(AVG(t.energy)::numeric, 3)::float8 AS avg_energy,
               ROUND(AVG(t.valence)::numeric, 3)::float8 AS avg_valence,
               ROUND(AVG(t.tempo)::numeric, 1)::float8 AS avg_tempo_bpm,
               ROUND(AVG(t.duration_ms)::numeric / 1000.0, 0)::int AS avg_duration_sec
        FROM fact_filtered ff
        JOIN dim_track t ON t.track_id = ff.track_id
        {extra_join}
        GROUP BY {group_expr}
        ORDER BY {order_sql}
        LIMIT %s;
        """,
        tuple(params),
    )
    return jsonify(rows)


# Q4: Porównanie rynków dla gatunku — udział % w rynku i lokalny hit (Slice & Dice)
@app.get("/api/analytics/markets-by-genre")
def q4_markets_by_genre():
    genre = request.args.get("genre", "pop").strip() or "pop"
    chart = request.args.get("chart", "top200").strip() or "top200"
    year = parse_int("year", default=None)
    month_from = parse_int("month_from", default=1, min_val=1, max_val=12)
    month_to = parse_int("month_to", default=12, min_val=1, max_val=12)
    if month_from > month_to:
        month_from, month_to = month_to, month_from
    include_global = parse_bool_arg("include_global", default=False)
    sort_by = request.args.get("sort_by", "share_pct").strip()
    limit = parse_int("limit", default=20, min_val=1, max_val=70)

    market_sql = "" if include_global else "AND m.market_type = 'country'"
    year_sql = "AND d.year = %s" if year is not None else ""

    order_map = {
        "share_pct": "genre_share_pct DESC NULLS LAST, genre_streams DESC NULLS LAST",
        "genre_streams": "genre_streams DESC NULLS LAST, entries DESC",
        "avg_position": "avg_position ASC, entries DESC",
    }
    if chart != "top200" and sort_by == "genre_streams":
        order_sql = "entries DESC, avg_position ASC"
    else:
        order_sql = order_map.get(sort_by, order_map["share_pct"])

    params = [chart, month_from, month_to]
    if year is not None:
        params.append(year)
    params.extend([genre, limit])

    rows = query_all(
        f"""
        WITH fact_period AS (
            SELECT f.market_id, m.region_name, f.track_id, f.streams, f.chart_position
            FROM fact_chart_ranking f
            JOIN dim_date d ON d.date_id = f.date_id
            JOIN dim_market m ON m.market_id = f.market_id
            JOIN dim_chart c ON c.chart_id = f.chart_id
            WHERE c.chart_name = %s
              AND d.month BETWEEN %s AND %s
              {year_sql}
              {market_sql}
        ),
        market_totals AS (
            SELECT market_id,
                   SUM(streams)::bigint AS market_total_streams,
                   COUNT(*) AS market_total_entries
            FROM fact_period
            GROUP BY market_id
        ),
        genre_facts AS (
            SELECT fp.*
            FROM fact_period fp
            JOIN bridge_track_genre btg ON btg.track_id = fp.track_id
            JOIN genre g ON g.genre_id = btg.genre_id
            WHERE g.genre_name = %s
        ),
        genre_stats AS (
            SELECT market_id,
                   region_name,
                   SUM(streams)::bigint AS genre_streams,
                   COUNT(*) AS entries,
                   COUNT(DISTINCT track_id) AS unique_tracks,
                   ROUND(AVG(chart_position), 2)::float8 AS avg_position
            FROM genre_facts
            GROUP BY market_id, region_name
        ),
        top_track_per_market AS (
            SELECT DISTINCT ON (gf.market_id)
                   gf.market_id,
                   t.track_name AS top_track
            FROM genre_facts gf
            JOIN dim_track t ON t.track_id = gf.track_id
            GROUP BY gf.market_id, t.track_id, t.track_name
            ORDER BY gf.market_id,
                     SUM(COALESCE(gf.streams, 0)) DESC,
                     COUNT(*) DESC,
                     AVG(gf.chart_position) ASC
        )
        SELECT gs.region_name,
               gs.genre_streams,
               mt.market_total_streams,
               ROUND(
                   CASE
                       WHEN COALESCE(mt.market_total_streams, 0) > 0
                           THEN (COALESCE(gs.genre_streams, 0)::numeric / mt.market_total_streams) * 100
                       ELSE (gs.entries::numeric / NULLIF(mt.market_total_entries, 0)) * 100
                   END,
                   2
               )::float8 AS genre_share_pct,
               gs.unique_tracks,
               gs.entries,
               gs.avg_position,
               COALESCE(tt.top_track, '-') AS top_track
        FROM genre_stats gs
        JOIN market_totals mt ON mt.market_id = gs.market_id
        LEFT JOIN top_track_per_market tt ON tt.market_id = gs.market_id
        ORDER BY {order_sql}
        LIMIT %s;
        """,
        tuple(params),
    )
    return jsonify(rows)


# Q5: Obracanie (PIVOT): Sezonowość gatunków Q1–Q4 + kwartał szczytowy i zmiana Q4 vs Q1
@app.get("/api/analytics/genre-quarter-pivot")
def q5_genre_quarter_pivot():
    region = request.args.get("region", "Global").strip() or "Global"
    chart = request.args.get("chart", "top200").strip() or "top200"
    year = parse_int("year", default=None)
    metric = request.args.get("metric", "streams").strip()
    limit = parse_int("limit", default=15, min_val=1, max_val=30)

    if chart == "viral50" and metric == "streams":
        metric = "entries"

    agg_map = {
        "streams": (
            "COALESCE(SUM(f.streams) FILTER (WHERE d.quarter = {q}), 0)::bigint",
            "COALESCE(SUM(f.streams), 0)::bigint",
        ),
        "entries": (
            "COUNT(*) FILTER (WHERE d.quarter = {q})",
            "COUNT(*)",
        ),
        "tracks": (
            "COUNT(DISTINCT f.track_id) FILTER (WHERE d.quarter = {q})",
            "COUNT(DISTINCT f.track_id)",
        ),
    }
    tpl, total_expr = agg_map.get(metric, agg_map["streams"])
    year_sql = "AND d.year = %s" if year is not None else ""
    params = [region, chart]
    if year is not None:
        params.append(year)
    params.append(limit)

    rows = query_all(
        f"""
        WITH pivoted AS (
            SELECT g.genre_name,
                   {tpl.format(q=1)} AS q1,
                   {tpl.format(q=2)} AS q2,
                   {tpl.format(q=3)} AS q3,
                   {tpl.format(q=4)} AS q4,
                   {total_expr} AS total
            FROM fact_chart_ranking f
            JOIN dim_date d ON d.date_id = f.date_id
            JOIN dim_market m ON m.market_id = f.market_id
            JOIN dim_chart c ON c.chart_id = f.chart_id
            JOIN bridge_track_genre btg ON btg.track_id = f.track_id
            JOIN genre g ON g.genre_id = btg.genre_id
            WHERE m.region_code = %s
              AND c.chart_name = %s
              {year_sql}
            GROUP BY g.genre_id, g.genre_name
        )
        SELECT genre_name,
               q1, q2, q3, q4, total,
               CASE
                   WHEN GREATEST(q1, q2, q3, q4) = q1 THEN 'Q1'
                   WHEN GREATEST(q1, q2, q3, q4) = q2 THEN 'Q2'
                   WHEN GREATEST(q1, q2, q3, q4) = q3 THEN 'Q3'
                   ELSE 'Q4'
               END AS peak_quarter,
               CASE
                   WHEN q1 > 0 THEN ROUND(((q4 - q1)::numeric / q1) * 100, 1)::float8
                   ELSE NULL
               END AS q4_vs_q1_pct
        FROM pivoted
        ORDER BY total DESC
        LIMIT %s;
        """,
        tuple(params),
    )
    return jsonify(rows)


# Q6: PIVOT porównawczy: Explicit vs Clean w podziale na kraje (1 wiersz = 1 kraj)
@app.get("/api/analytics/explicit-comparison")
def q6_explicit_comparison():
    year = parse_int("year", default=None)
    chart = request.args.get("chart", "top200").strip() or "top200"
    include_global = parse_bool_arg("include_global", default=False)
    sort_by = request.args.get("sort_by", "explicit_share_pct").strip()
    limit = parse_int("limit", default=20, min_val=1, max_val=70)

    market_sql = "" if include_global else "AND m.market_type = 'country'"
    year_sql = "AND d.year = %s" if year is not None else ""
    params = [chart]
    if year is not None:
        params.append(year)
    params.append(limit)
    order_map = {
        "explicit_share_pct": "explicit_share_pct DESC NULLS LAST, total_streams DESC NULLS LAST",
        "explicit_share_asc": "explicit_share_pct ASC NULLS LAST, total_streams DESC NULLS LAST",
        "total_streams": "total_streams DESC NULLS LAST, total_entries DESC",
    }
    order_sql = order_map.get(sort_by, order_map["explicit_share_pct"])

    rows = query_all(
        f"""
        SELECT m.region_name,
               COALESCE(SUM(f.streams) FILTER (WHERE t.explicit IS TRUE), 0)::bigint AS explicit_streams,
               COALESCE(SUM(f.streams) FILTER (WHERE COALESCE(t.explicit, FALSE) IS FALSE), 0)::bigint AS clean_streams,
               COALESCE(SUM(f.streams), 0)::bigint AS total_streams,
               COUNT(*) AS total_entries,
               ROUND(
                   CASE
                       WHEN COALESCE(SUM(f.streams), 0) > 0 THEN
                           (COALESCE(SUM(f.streams) FILTER (WHERE t.explicit IS TRUE), 0)::numeric
                            / NULLIF(SUM(f.streams), 0)) * 100
                       ELSE
                           (COUNT(*) FILTER (WHERE t.explicit IS TRUE)::numeric
                            / NULLIF(COUNT(*), 0)) * 100
                   END,
                   1
               )::float8 AS explicit_share_pct,
               ROUND(AVG(f.chart_position) FILTER (WHERE t.explicit IS TRUE), 2)::float8 AS explicit_avg_pos,
               ROUND(AVG(f.chart_position) FILTER (WHERE COALESCE(t.explicit, FALSE) IS FALSE), 2)::float8 AS clean_avg_pos,
               COUNT(DISTINCT f.track_id) FILTER (WHERE t.explicit IS TRUE) AS explicit_tracks,
               COUNT(DISTINCT f.track_id) FILTER (WHERE COALESCE(t.explicit, FALSE) IS FALSE) AS clean_tracks
        FROM fact_chart_ranking f
        JOIN dim_date d ON d.date_id = f.date_id
        JOIN dim_market m ON m.market_id = f.market_id
        JOIN dim_chart c ON c.chart_id = f.chart_id
        JOIN dim_track t ON t.track_id = f.track_id
        WHERE c.chart_name = %s
          {year_sql}
          {market_sql}
        GROUP BY m.market_id, m.region_name
        ORDER BY {order_sql}
        LIMIT %s;
        """,
        tuple(params),
    )
    return jsonify(rows)


# Q7: PIVOT trendów artystów — awanse, spadki, debiuty, stabilność i momentum
@app.get("/api/analytics/artist-trends")
def q7_artist_trends():
    region = request.args.get("region", "Global").strip() or "Global"
    chart = request.args.get("chart", "top200").strip() or "top200"
    year = parse_int("year", default=None)
    trend = request.args.get("trend", "").strip()
    sort_by = request.args.get("sort_by", "total_streams").strip()
    limit = parse_int("limit", default=20, min_val=1, max_val=50)

    year_sql = "AND d.year = %s" if year is not None else ""
    params = [region, chart]
    if year is not None:
        params.append(year)
    having_sql = ""
    if trend:
        having_sql = "HAVING COUNT(*) FILTER (WHERE tr.trend_name = %s) > 0"
        params.append(trend)

    order_map = {
        "total_streams": "total_streams DESC NULLS LAST, unique_tracks DESC",
        "momentum": "momentum_score DESC, total_streams DESC NULLS LAST",
        "move_up": "move_up DESC, total_streams DESC NULLS LAST",
        "new_entry": "new_entry DESC, total_streams DESC NULLS LAST",
        "move_down": "move_down DESC, total_streams DESC NULLS LAST",
    }
    if chart == "viral50" and sort_by == "total_streams":
        order_sql = "momentum_score DESC, new_entry DESC, best_position ASC"
    else:
        order_sql = order_map.get(sort_by, order_map["total_streams"])
    params.append(limit)

    rows = query_all(
        f"""
        SELECT ar.artist_name,
               SUM(f.streams)::bigint AS total_streams,
               COUNT(DISTINCT f.track_id) AS unique_tracks,
               MIN(f.chart_position) AS best_position,
               ROUND(AVG(f.chart_position), 2)::float8 AS avg_position,
               COUNT(*) FILTER (WHERE tr.trend_name = 'MOVE_UP') AS move_up,
               COUNT(*) FILTER (WHERE tr.trend_name = 'MOVE_DOWN') AS move_down,
               COUNT(*) FILTER (WHERE tr.trend_name = 'NEW_ENTRY') AS new_entry,
               COUNT(*) FILTER (WHERE tr.trend_name = 'SAME_POSITION') AS same_position,
               (
                   COUNT(*) FILTER (WHERE tr.trend_name = 'MOVE_UP')
                   + COUNT(*) FILTER (WHERE tr.trend_name = 'NEW_ENTRY')
                   - COUNT(*) FILTER (WHERE tr.trend_name = 'MOVE_DOWN')
               ) AS momentum_score
        FROM fact_chart_ranking f
        JOIN dim_date d ON d.date_id = f.date_id
        JOIN dim_market m ON m.market_id = f.market_id
        JOIN dim_chart c ON c.chart_id = f.chart_id
        LEFT JOIN dim_trend tr ON tr.trend_id = f.trend_id
        JOIN bridge_track_artist bta ON bta.track_id = f.track_id
        JOIN artist ar ON ar.artist_id = bta.artist_id
        WHERE m.region_code = %s
          AND c.chart_name = %s
          {year_sql}
        GROUP BY ar.artist_id, ar.artist_name
        {having_sql}
        ORDER BY {order_sql}
        LIMIT %s;
        """,
        tuple(params),
    )
    return jsonify(rows)


# Q8: Porównanie lokalnych hitów z Global (Slice & Dice)
@app.get("/api/analytics/local-vs-global")
def q8_local_vs_global():
    region = request.args.get("region", "Poland").strip() or "Poland"
    chart = request.args.get("chart", "top200").strip() or "top200"
    year = parse_int("year", default=None)
    mode = request.args.get("mode", "exclusive").strip()
    limit = parse_int("limit", default=20, min_val=1, max_val=50)

    if region.lower() == "global":
        return jsonify(
            {"error": "Wybierz kraj inny niż Global, aby porównać go z rynkiem światowym."}
        ), 400

    year_sql = "AND d.year = %s" if year is not None else ""
    params = [region, chart]
    if year is not None:
        params.append(year)
    params.append(chart)
    if year is not None:
        params.append(year)
    params.append(limit)

    if mode == "outperform":
        join_sql = "JOIN global_stats gs ON gs.track_id = ls.track_id"
        order_sql = "pos_advantage DESC NULLS LAST, local_streams DESC NULLS LAST"
    elif mode == "shared":
        join_sql = "JOIN global_stats gs ON gs.track_id = ls.track_id"
        order_sql = "local_streams DESC NULLS LAST, local_avg_pos ASC"
    else:
        join_sql = "LEFT JOIN global_stats gs ON gs.track_id = ls.track_id WHERE gs.track_id IS NULL"
        order_sql = "local_streams DESC NULLS LAST, local_days DESC, local_avg_pos ASC"

    rows = query_all(
        f"""
        WITH local_stats AS (
            SELECT f.track_id,
                   SUM(f.streams)::bigint AS local_streams,
                   ROUND(AVG(f.chart_position), 2)::float8 AS local_avg_pos,
                   MIN(f.chart_position) AS local_best_pos,
                   COUNT(DISTINCT f.date_id) AS local_days
            FROM fact_chart_ranking f
            JOIN dim_date d ON d.date_id = f.date_id
            JOIN dim_market m ON m.market_id = f.market_id
            JOIN dim_chart c ON c.chart_id = f.chart_id
            WHERE m.region_code = %s
              AND c.chart_name = %s
              {year_sql}
            GROUP BY f.track_id
        ),
        global_stats AS (
            SELECT f.track_id,
                   ROUND(AVG(f.chart_position), 2)::float8 AS global_avg_pos,
                   MIN(f.chart_position) AS global_best_pos,
                   COUNT(DISTINCT f.date_id) AS global_days
            FROM fact_chart_ranking f
            JOIN dim_date d ON d.date_id = f.date_id
            JOIN dim_market m ON m.market_id = f.market_id
            JOIN dim_chart c ON c.chart_id = f.chart_id
            WHERE m.market_type = 'global'
              AND c.chart_name = %s
              {year_sql}
            GROUP BY f.track_id
        ),
        matched AS (
            SELECT ls.track_id,
                   ls.local_streams,
                   ls.local_avg_pos,
                   ls.local_best_pos,
                   ls.local_days,
                   gs.global_avg_pos,
                   gs.global_days,
                   CASE
                       WHEN gs.global_avg_pos IS NOT NULL
                           THEN ROUND((gs.global_avg_pos - ls.local_avg_pos)::numeric, 2)::float8
                       ELSE NULL
                   END AS pos_advantage
            FROM local_stats ls
            {join_sql}
        )
        SELECT t.track_name,
               COALESCE((
                   SELECT STRING_AGG(DISTINCT ar.artist_name, ', ' ORDER BY ar.artist_name)
                   FROM bridge_track_artist bta
                   JOIN artist ar ON ar.artist_id = bta.artist_id
                   WHERE bta.track_id = m.track_id
               ), 'Nieznany') AS artists,
               m.local_streams,
               m.local_best_pos,
               m.local_avg_pos,
               m.local_days,
               m.global_avg_pos,
               m.pos_advantage
        FROM matched m
        JOIN dim_track t ON t.track_id = m.track_id
        ORDER BY {order_sql}
        LIMIT %s;
        """,
        tuple(params),
    )
    return jsonify(rows)


if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")
    app.run(host="0.0.0.0", port=5000, debug=debug_mode)
