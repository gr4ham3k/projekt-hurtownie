import os
import psycopg2

DATA_DIR = "data/processed"


def load_env_file(path: str = ".env"):
    if not os.path.exists(path):
        return

    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


load_env_file()

DB_CONFIG = {
    "host": os.environ.get("PGHOST", "localhost"),
    "port": int(os.environ.get("PGPORT", "5433")),
    "dbname": os.environ.get("POSTGRES_DB", "spotify_dw"),
    "user": os.environ.get("POSTGRES_USER", "postgres"),
    "password": os.environ.get("POSTGRES_PASSWORD", "postgres"),
}

LOAD_ORDER = [
    ("dim_date", "dim_date.csv"),
    ("dim_market", "dim_market.csv"),
    ("dim_chart", "dim_chart.csv"),
    ("dim_trend", "dim_trend.csv"),
    ("genre", "genre.csv"),
    ("artist", "artist.csv"),
    ("album", "album.csv"),
    ("dim_track", "dim_track.csv"),
    ("bridge_track_artist", "bridge_track_artist.csv"),
    ("bridge_track_genre", "bridge_track_genre.csv"),
    ("fact_chart_ranking", "fact_chart_ranking.csv"),
]


def main():
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "TRUNCATE TABLE fact_chart_ranking, bridge_track_genre, bridge_track_artist, "
                "dim_track, album, artist, genre, dim_trend, dim_chart, dim_market, dim_date CASCADE;"
            )

            for table, filename in LOAD_ORDER:
                path = os.path.join(DATA_DIR, filename)
                print(f"Ładowanie {filename} -> {table}...")
                with open(path, "r", encoding="utf-8") as f:
                    cur.copy_expert(
                        f"COPY {table} FROM STDIN WITH (FORMAT CSV, HEADER TRUE, NULL '')",
                        f,
                    )

                cur.execute(f"SELECT COUNT(*) FROM {table};")
                print(f"    OK: {cur.fetchone()[0]:,} wierszy")

            print("Aktualizowanie statystyk PostgreSQL (ANALYZE)...")
            cur.execute("ANALYZE;")

            cur.execute(
                """
                SELECT d.year, COUNT(*)
                FROM fact_chart_ranking f
                JOIN dim_date d ON d.date_id = f.date_id
                GROUP BY d.year
                ORDER BY d.year;
                """
            )
            print("\nWiersze w fact_chart_ranking wg roku:")
            for yr, cnt in cur.fetchall():
                print(f"    {yr}: {cnt:,}")

        conn.commit()
        print("Wszystkie tabele załadowane poprawnie!")

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    main()
