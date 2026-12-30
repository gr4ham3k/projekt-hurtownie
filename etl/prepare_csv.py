import os
import pandas as pd

RAW_DIR = "data/raw"
OUT_DIR = "data/processed"
TRACKS_PATH = os.path.join(RAW_DIR, "spotify-tracks-dataset-detailed.csv")
CHARTS_PATH = os.path.join(RAW_DIR, "charts.csv")

# none = wszystkie lata
TARGET_YEAR = 2021 
CHUNK_SIZE = 250_000

os.makedirs(OUT_DIR, exist_ok=True)

def extract_spotify_id(url_series: pd.Series) -> pd.Series:
    return (
        url_series.astype(str)
        .str.split("/track/")
        .str[-1]
        .str.split("?")
        .str[0]
        .str.strip()
    )

def main():
    print("1/4 Wczytywanie spotify-tracks-dataset-detailed.csv")
    
    tracks_raw = pd.read_csv(TRACKS_PATH)
    tracks_raw["track_id"] = tracks_raw["track_id"].astype(str).str.strip()

    unique_genres = (
        tracks_raw["track_genre"].dropna().astype(str).str.strip().unique()
    )

    genre_df = pd.DataFrame({
        "genre_id": range(1, len(unique_genres) + 1),
        "genre_name": sorted(unique_genres),
    })

    genre_map = dict(zip(genre_df["genre_name"], genre_df["genre_id"]))

    unique_albums = (
        tracks_raw["album_name"]
        .fillna("Unknown Album")
        .astype(str)
        .str.strip()
        .unique()
    )

    album_df = pd.DataFrame({
        "album_id": range(1, len(unique_albums) + 1),
        "album_name": sorted(unique_albums),
    })

    album_map = dict(zip(album_df["album_name"], album_df["album_id"]))

    tracks_dedup = (
        tracks_raw.sort_values("popularity", ascending=False)
        .drop_duplicates(subset=["track_id"])
        .copy()
    )

    tracks_dedup["album_name_clean"] = (
        tracks_dedup["album_name"].fillna("Unknown Album").astype(str).str.strip()
    )

    tracks_dedup["album_id"] = tracks_dedup["album_name_clean"].map(album_map)

    track_id_map = {
        sp_id: idx for idx, sp_id in enumerate(tracks_dedup["track_id"], start=1)
    }

    tracks_dedup["internal_track_id"] = tracks_dedup["track_id"].map(track_id_map)

    dim_track = pd.DataFrame({
        "track_id": tracks_dedup["internal_track_id"],
        "spotify_track_id": tracks_dedup["track_id"].str.slice(0, 22),
        "track_name": tracks_dedup["track_name"].fillna("Unknown").astype(str).str.slice(0, 255),
        "album_id": tracks_dedup["album_id"].astype("Int64"),
        "explicit": tracks_dedup["explicit"].astype(bool),
        "popularity": pd.to_numeric(tracks_dedup["popularity"], errors="coerce").astype("Int64"),
        "duration_ms": pd.to_numeric(tracks_dedup["duration_ms"], errors="coerce").astype("Int64"),
        "danceability": pd.to_numeric(tracks_dedup["danceability"], errors="coerce").round(4),
        "energy": pd.to_numeric(tracks_dedup["energy"], errors="coerce").round(4),
        "musical_key": pd.to_numeric(tracks_dedup["key"], errors="coerce").astype("Int64"),
        "loudness": pd.to_numeric(tracks_dedup["loudness"], errors="coerce").round(4),
        "mode": pd.to_numeric(tracks_dedup["mode"], errors="coerce").astype("Int64"),
        "speechiness": pd.to_numeric(tracks_dedup["speechiness"], errors="coerce").round(4),
        "acousticness": pd.to_numeric(tracks_dedup["acousticness"], errors="coerce").round(4),
        "instrumentalness": pd.to_numeric(tracks_dedup["instrumentalness"], errors="coerce").round(4),
        "liveness": pd.to_numeric(tracks_dedup["liveness"], errors="coerce").round(4),
        "valence": pd.to_numeric(tracks_dedup["valence"], errors="coerce").round(4),
        "tempo": pd.to_numeric(tracks_dedup["tempo"], errors="coerce").round(3),
        "time_signature": pd.to_numeric(tracks_dedup["time_signature"], errors="coerce").astype("Int64"),
    })

    print("2/4 Budowanie bridge_track_genre i bridge_track_artist...")
    
    btg = tracks_raw[["track_id", "track_genre"]].dropna().copy()

    btg["internal_track_id"] = btg["track_id"].map(track_id_map)

    btg["genre_id"] = btg["track_genre"].astype(str).str.strip().map(genre_map)

    bridge_track_genre = (
        btg[["internal_track_id", "genre_id"]]
        .dropna()
        .drop_duplicates()
        .rename(columns={"internal_track_id": "track_id"})
    )

    bridge_track_genre["track_id"] = bridge_track_genre["track_id"].astype(int)

    bridge_track_genre["genre_id"] = bridge_track_genre["genre_id"].astype(int)

    artist_rows = []

    for sp_id, artists_str in zip(tracks_dedup["track_id"], tracks_dedup["artists"].fillna("Unknown")):
        t_id = track_id_map[sp_id]
        for a in str(artists_str).split(";"):
            a_clean = a.strip()[:255]
            if a_clean:
                artist_rows.append((t_id, a_clean))

    artist_pairs_df = pd.DataFrame(artist_rows, columns=["track_id", "artist_name"]).drop_duplicates()

    unique_artists = sorted(artist_pairs_df["artist_name"].unique())

    artist_df = pd.DataFrame({
        "artist_id": range(1, len(unique_artists) + 1),
        "artist_name": unique_artists,
    })

    artist_map = dict(zip(artist_df["artist_name"], artist_df["artist_id"]))

    bridge_track_artist = pd.DataFrame({
        "track_id": artist_pairs_df["track_id"].astype(int),
        "artist_id": artist_pairs_df["artist_name"].map(artist_map).astype(int),
    }).drop_duplicates()

    print(f"3/4 Przetwarzanie charts.csv chunkami (TARGET_YEAR={TARGET_YEAR})...")

    dates_set, markets_set, charts_set, trends_set = set(), set(), set(), set()
    fact_chunks = []

    for i, chunk in enumerate(pd.read_csv(CHARTS_PATH, chunksize=CHUNK_SIZE), start=1):
        chunk["date_dt"] = pd.to_datetime(chunk["date"], errors="coerce")
        chunk = chunk.dropna(subset=["date_dt", "url", "rank", "region", "chart"])

        if TARGET_YEAR is not None:
            chunk = chunk[chunk["date_dt"].dt.year == TARGET_YEAR]
        if chunk.empty:
            continue

        chunk["spotify_track_id"] = extract_spotify_id(chunk["url"])
        chunk = chunk[chunk["spotify_track_id"].isin(track_id_map)]
        if chunk.empty:
            continue

        dates_set.update(chunk["date_dt"].dt.date.unique())
        markets_set.update(chunk["region"].astype(str).str.strip().unique())
        charts_set.update(chunk["chart"].astype(str).str.strip().unique())
        trends_set.update(chunk["trend"].dropna().astype(str).str.strip().unique())

        fact_chunks.append(pd.DataFrame({
            "full_date": chunk["date_dt"].dt.date,
            "region_code": chunk["region"].astype(str).str.strip(),
            "chart_name": chunk["chart"].astype(str).str.strip(),
            "trend_name": chunk["trend"].fillna("").astype(str).str.strip(),
            "track_id": chunk["spotify_track_id"].map(track_id_map).astype(int),
            "chart_position": pd.to_numeric(chunk["rank"], errors="coerce").astype("Int64"),
            "streams": pd.to_numeric(chunk["streams"], errors="coerce").astype("Int64"),
        }))

        if i % 10 == 0:
            print(f"    Przerobiono {i * CHUNK_SIZE:,} wierszy z charts.csv...")

    if not fact_chunks:
        raise RuntimeError("Nie znaleziono dopasowanych rekordów. Sprawdź TARGET_YEAR lub format URL.")

    fact_raw = pd.concat(fact_chunks, ignore_index=True)

    sorted_dates = sorted(dates_set)

    dim_date = pd.DataFrame({
        "date_id": [int(d.strftime("%Y%m%d")) for d in sorted_dates],
        "full_date": sorted_dates,
        "day": [d.day for d in sorted_dates],
        "month": [d.month for d in sorted_dates],
        "quarter": [(d.month - 1) // 3 + 1 for d in sorted_dates],
        "year": [d.year for d in sorted_dates],
    })

    date_map = dict(zip(dim_date["full_date"], dim_date["date_id"]))

    sorted_markets = sorted(markets_set)

    dim_market = pd.DataFrame({
        "market_id": range(1, len(sorted_markets) + 1),
        "region_code": [m[:20] for m in sorted_markets],
        "region_name": [m[:100] for m in sorted_markets],
        "market_type": ["global" if m.lower() == "global" else "country" for m in sorted_markets],
    })

    market_map = dict(zip(sorted_markets, dim_market["market_id"]))

    sorted_charts = sorted(charts_set)

    dim_chart = pd.DataFrame({
        "chart_id": range(1, len(sorted_charts) + 1),
        "chart_name": [c[:50] for c in sorted_charts],
    })

    chart_map = dict(zip(sorted_charts, dim_chart["chart_id"]))

    sorted_trends = sorted(t for t in trends_set if t)

    dim_trend = pd.DataFrame({
        "trend_id": range(1, len(sorted_trends) + 1),
        "trend_name": [t[:50] for t in sorted_trends],
    })

    trend_map = dict(zip(sorted_trends, dim_trend["trend_id"]))

    fact_chart_ranking = pd.DataFrame({
        "date_id": fact_raw["full_date"].map(date_map).astype(int),
        "market_id": fact_raw["region_code"].map(market_map).astype(int),
        "chart_id": fact_raw["chart_name"].map(chart_map).astype(int),
        "trend_id": fact_raw["trend_name"].map(trend_map).astype("Int64"),
        "track_id": fact_raw["track_id"].astype(int),
        "chart_position": fact_raw["chart_position"],
        "streams": fact_raw["streams"],
    }).dropna(subset=["chart_position"]).drop_duplicates(
        subset=["date_id", "market_id", "chart_id", "track_id"]
    )

    print("4/4 Zapisywanie 11 plików CSV do data/processed/...")

    outputs = {
        "dim_date.csv": dim_date,
        "dim_market.csv": dim_market,
        "dim_chart.csv": dim_chart,
        "dim_trend.csv": dim_trend,
        "genre.csv": genre_df,
        "artist.csv": artist_df,
        "album.csv": album_df,
        "dim_track.csv": dim_track,
        "bridge_track_artist.csv": bridge_track_artist,
        "bridge_track_genre.csv": bridge_track_genre,
        "fact_chart_ranking.csv": fact_chart_ranking,
    }

    for filename, df in outputs.items():
        path = os.path.join(OUT_DIR, filename)
        df.to_csv(path, index=False)
        print(f"    {filename}: {len(df):,} wierszy")

    print("Gotowe!")


if __name__ == "__main__":
    main()