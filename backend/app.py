from flask import Flask, jsonify, request
from flask_cors import CORS
from db import query_all, query_one, execute, get_conn
from psycopg2.extras import RealDictCursor

app = Flask(__name__)
CORS(app)

@app.get("/api/health")
def health():
    row = query_one("SELECT COUNT(*) AS fact_rows FROM fact_chart_ranking;")
    return jsonify({"status": "ok", "fact_rows": row["fact_rows"]})

#CRUD dim_track

@app.get("/api/tracks")
def list_tracks():
    search = request.args.get("search", "").strip()
    min_pop = request.args.get("min_popularity", type=int)
    limit = min(request.args.get("limit", default=25, type=int), 100)
    offset = min(request.args.get("offset", default=0, type=int), 0)

    conditions, params = [], []

    if search:
        conditions.append("t.track_name ILIKE %s")
        params.append(f"%{search}")

    if min_pop is not None:
        conditions.append("t.popularity >= %s")
        params.append(min_pop)

    where_sql = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    sql = f"""
        SELECT t.track_id, t.spotify_track_id, t.track_name, a.album_name,
               t.popularity, t.explicit, t.duration_ms, t.danceability,
               t.energy, t.valence, t.tempo
        FROM dim_track t
        LEFT JOIN album a ON a.album_id = t.album_id
        {where_sql}
        ORDER BY t.popularity DESC NULLS LAST, t.track_id ASC
        LIMIT %s OFFSET %s;
    """
    params.extend([limit, offset])
    return jsonify(query_all(sql, tuple(params)))

@app.get("/api/tracks/<int:track_id>")
def get_track(track_id: int):
    row = query_one(
        """
        SELECT t.*, a.album_name
        FROM dim_track t
        LEFT JOIN album a ON a.album_id = t.album_id
        WHERE t.track_id = %s;
        """,
        (track_id,),
    )
    if not row:
        return jsonify({"error": "Nie znaleziono utworu"}), 404
    return jsonify(row)

@app.post("/api/tracks")
def create_track():
    data = request.get_json(force=True)
    next_id_row = query_one("SELECT COALESCE(MAX(track_id), 0) + 1 AS next_id FROM dim_track;")
    new_id = next_id_row["next_id"]

    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO dim_track (
                    track_id, spotify_track_id, track_name, album_id, explicit,
                    popularity, duration_ms, danceability, energy, valence, tempo
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING *;
                """,
                (
                    new_id,
                    data.get("spotify_track_id", f"custom_{new_id}")[:22],
                    data["track_name"][:255],
                    data.get("album_id"),
                    bool(data.get("explicit", False)),
                    data.get("popularity", 50),
                    data.get("duration_ms", 180000),
                    data.get("danceability"),
                    data.get("energy"),
                    data.get("valence"),
                    data.get("tempo"),
                ),
            )
            created = cur.fetchone()
            conn.commit()
    return jsonify(created), 201

@app.put("/api/tracks/<int:track_id>")
def update_track(track_id: int):
    data = request.get_json(force=True)
    allowed = ["track_name", "popularity", "explicit", "danceability", "energy", "valence", "tempo"]
    sets, params = [], []
    for col in allowed:
        if col in data:
            sets.append(f"{col} = %s")
            params.append(data[col])
    if not sets:
        return jsonify({"error": "Brak pól do aktualizacji"}), 400
    params.append(track_id)

    count = execute(f"UPDATE dim_track SET {', '.join(sets)} WHERE track_id = %s;", tuple(params))
    if count == 0:
        return jsonify({"error": "Nie znaleziono utworu"}), 404
    return jsonify({"updated": track_id})


@app.delete("/api/tracks/<int:track_id>")
def delete_track(track_id: int):
    count = execute("DELETE FROM dim_track WHERE track_id = %s;", (track_id,))
    if count == 0:
        return jsonify({"error": "Nie znaleziono utworu"}), 404
    return jsonify({"deleted": track_id})


#OLAP

# Grupowanie + ranking: Top utwory wg sumy streamów w wybranym kraju i roku
@app.get("/api/analytics/top-tracks")
def q1_top_tracks():
    region = request.args.get("region", "Global")
    year = request.args.get("year", default=2021, type=int)
    limit = min(request.args.get("limit", default=10, type=int), 50)
    return jsonify(query_all(
        """
        SELECT t.track_name,
               STRING_AGG(DISTINCT ar.artist_name, ', ') AS artists,
               SUM(f.streams) AS total_streams,
               ROUND(AVG(f.chart_position), 2) AS avg_position,
               COUNT(*) AS days_on_chart
        FROM fact_chart_ranking f
        JOIN dim_date d ON d.date_id = f.date_id
        JOIN dim_market m ON m.market_id = f.market_id
        JOIN dim_track t ON t.track_id = f.track_id
        LEFT JOIN bridge_track_artist bta ON bta.track_id = t.track_id
        LEFT JOIN artist ar ON ar.artist_id = bta.artist_id
        WHERE m.region_code = %s AND d.year = %s
        GROUP BY t.track_id, t.track_name
        ORDER BY total_streams DESC NULLS LAST
        LIMIT %s;
        """,
        (region, year, limit),
    ))


# Zwijanie (Roll-up): Streamy zagregowane po roku -> kwartale -> miesiącu
@app.get("/api/analytics/streams-rollup")
def q2_streams_rollup():
    region = request.args.get("region", "Global")
    return jsonify(query_all(
        """
        SELECT d.year, d.quarter, d.month,
               SUM(f.streams) AS total_streams,
               COUNT(*) AS entries
        FROM fact_chart_ranking f
        JOIN dim_date d ON d.date_id = f.date_id
        JOIN dim_market m ON m.market_id = f.market_id
        WHERE m.region_code = %s
        GROUP BY ROLLUP (d.year, d.quarter, d.month)
        ORDER BY d.year NULLS LAST, d.quarter NULLS LAST, d.month NULLS LAST;
        """,
        (region,),
    ))


# Rozwijanie (Drill-down) + filtrowanie: Gatunki i ich średnie cechy audio w danym kwartale
@app.get("/api/analytics/genres-audio")
def q3_genres_audio():
    year = request.args.get("year", default=2021, type=int)
    quarter = request.args.get("quarter", type=int)
    limit = min(request.args.get("limit", default=15, type=int), 50)

    params = [year]
    quarter_sql = ""
    if quarter is not None:
        quarter_sql = "AND d.quarter = %s"
        params.append(quarter)
    params.append(limit)

    return jsonify(query_all(
        f"""
        SELECT g.genre_name,
               COUNT(DISTINCT t.track_id) AS tracks_count,
               SUM(f.streams) AS total_streams,
               ROUND(AVG(t.danceability)::numeric, 3) AS avg_danceability,
               ROUND(AVG(t.energy)::numeric, 3) AS avg_energy,
               ROUND(AVG(t.valence)::numeric, 3) AS avg_valence
        FROM fact_chart_ranking f
        JOIN dim_date d ON d.date_id = f.date_id
        JOIN dim_track t ON t.track_id = f.track_id
        JOIN bridge_track_genre btg ON btg.track_id = t.track_id
        JOIN genre g ON g.genre_id = btg.genre_id
        WHERE d.year = %s {quarter_sql}
        GROUP BY g.genre_id, g.genre_name
        ORDER BY total_streams DESC NULLS LAST
        LIMIT %s;
        """,
        tuple(params),
    ))


# Zawężanie (Slice & Dice): Porównanie krajów dla wybranego gatunku i zakresu miesięcy
@app.get("/api/analytics/markets-by-genre")
def q4_markets_by_genre():
    genre = request.args.get("genre", "pop")
    month_from = request.args.get("month_from", default=1, type=int)
    month_to = request.args.get("month_to", default=12, type=int)
    limit = min(request.args.get("limit", default=15, type=int), 50)

    return jsonify(query_all(
        """
        SELECT m.region_name,
               SUM(f.streams) AS total_streams,
               COUNT(DISTINCT t.track_id) AS unique_tracks,
               ROUND(AVG(f.chart_position), 2) AS avg_position
        FROM fact_chart_ranking f
        JOIN dim_date d ON d.date_id = f.date_id
        JOIN dim_market m ON m.market_id = f.market_id
        JOIN dim_track t ON t.track_id = f.track_id
        JOIN bridge_track_genre btg ON btg.track_id = t.track_id
        JOIN genre g ON g.genre_id = btg.genre_id
        WHERE g.genre_name = %s
          AND d.month BETWEEN %s AND %s
        GROUP BY m.market_id, m.region_name
        ORDER BY total_streams DESC NULLS LAST
        LIMIT %s;
        """,
        (genre, month_from, month_to, limit),
    ))


# Obracanie (PIVOT): Streamy per kwartał (Q1-Q4) dla top gatunków
@app.get("/api/analytics/genre-quarter-pivot")
def q5_genre_quarter_pivot():
    year = request.args.get("year", default=2021, type=int)
    region = request.args.get("region", "Global")
    limit = min(request.args.get("limit", default=10, type=int), 30)

    return jsonify(query_all(
        """
        SELECT g.genre_name,
               COALESCE(SUM(f.streams) FILTER (WHERE d.quarter = 1), 0) AS q1_streams,
               COALESCE(SUM(f.streams) FILTER (WHERE d.quarter = 2), 0) AS q2_streams,
               COALESCE(SUM(f.streams) FILTER (WHERE d.quarter = 3), 0) AS q3_streams,
               COALESCE(SUM(f.streams) FILTER (WHERE d.quarter = 4), 0) AS q4_streams,
               COALESCE(SUM(f.streams), 0) AS total_streams
        FROM fact_chart_ranking f
        JOIN dim_date d ON d.date_id = f.date_id
        JOIN dim_market m ON m.market_id = f.market_id
        JOIN dim_track t ON t.track_id = f.track_id
        JOIN bridge_track_genre btg ON btg.track_id = t.track_id
        JOIN genre g ON g.genre_id = btg.genre_id
        WHERE d.year = %s AND m.region_code = %s
        GROUP BY g.genre_id, g.genre_name
        ORDER BY total_streams DESC
        LIMIT %s;
        """,
        (year, region, limit),
    ))


# Selekcja i grupowanie: Utwory explicit vs non-explicit w podziale na rynki
@app.get("/api/analytics/explicit-comparison")
def q6_explicit_comparison():
    year = request.args.get("year", default=2021, type=int)
    limit = min(request.args.get("limit", default=15, type=int), 50)
    return jsonify(query_all(
        """
        SELECT m.region_name,
               t.explicit,
               COUNT(*) AS chart_entries,
               SUM(f.streams) AS total_streams,
               ROUND(AVG(f.chart_position), 2) AS avg_position
        FROM fact_chart_ranking f
        JOIN dim_date d ON d.date_id = f.date_id
        JOIN dim_market m ON m.market_id = f.market_id
        JOIN dim_track t ON t.track_id = f.track_id
        WHERE d.year = %s
        GROUP BY m.region_name, t.explicit
        ORDER BY total_streams DESC NULLS LAST
        LIMIT %s;
        """,
        (year, limit),
    ))


# Grupowanie + trendy: Dynamika artystów wg trendu na listach
@app.get("/api/analytics/artist-trends")
def q7_artist_trends():
    region = request.args.get("region", "Global")
    trend = request.args.get("trend", "MOVE_UP")
    limit = min(request.args.get("limit", default=15, type=int), 50)

    return jsonify(query_all(
        """
        SELECT ar.artist_name,
               tr.trend_name,
               COUNT(*) AS occurrences,
               SUM(f.streams) AS total_streams,
               ROUND(AVG(f.chart_position), 2) AS avg_position
        FROM fact_chart_ranking f
        JOIN dim_market m ON m.market_id = f.market_id
        JOIN dim_trend tr ON tr.trend_id = f.trend_id
        JOIN bridge_track_artist bta ON bta.track_id = f.track_id
        JOIN artist ar ON ar.artist_id = bta.artist_id
        WHERE m.region_code = %s AND tr.trend_name = %s
        GROUP BY ar.artist_id, ar.artist_name, tr.trend_name
        ORDER BY occurrences DESC, total_streams DESC NULLS LAST
        LIMIT %s;
        """,
        (region, trend, limit),
    ))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)

