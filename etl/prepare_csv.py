import argparse
import os
import pandas as pd

RAW_DIR = "data/raw"
OUT_DIR = "data/processed"
TRACKS_PATH = os.path.join(RAW_DIR, "spotify-tracks-dataset-detailed.csv")
CHARTS_PATH = os.path.join(RAW_DIR, "charts.csv")

# None = wszystkie dostępne lata (2017–2021). Można nadpisać przez --year lub env TARGET_YEAR.
TARGET_YEAR = None
CHUNK_SIZE = 250_000

os.makedirs(OUT_DIR, exist_ok=True)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Przygotowanie plików CSV hurtowni Spotify (domyślnie wszystkie lata)."
    )
    parser.add_argument(
        "--year",
        type=int,
        default=None,
        help="Opcjonalny pojedynczy rok do przetworzenia (np. 2021). Domyślnie wszystkie lata.",
    )
    return parser.parse_args()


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
    args = parse_args()
    env_year = os.environ.get("TARGET_YEAR", "").strip()
    target_year = args.year
    if target_year is None and env_year:
        target_year = int(env_year)
    if target_year is None:
        target_year = TARGET_YEAR

    print("1/4 Wczytywanie spotify-tracks-dataset-detailed.csv...")

    tracks_raw = pd.read_csv(TRACKS_PATH, encoding="utf-8")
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
        "track_name": tracks_dedup["track_name"].fillna("Unknown").astype(str).str.strip().str.slice(0, 255),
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
    for sp_id, artists_str in zip(
        tracks_dedup["track_id"], tracks_dedup["artists"].fillna("Unknown")
    ):
        t_id = track_id_map[sp_id]
        for a in str(artists_str).split(";"):
            a_clean = a.strip()[:255]
            if a_clean:
                artist_rows.append((t_id, a_clean))

    artist_pairs_df = pd.DataFrame(
        artist_rows, columns=["track_id", "artist_name"]
    ).drop_duplicates()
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

    print(
        f"3/4 Przetwarzanie charts.csv chunkami "
        f"(TARGET_YEAR={'WSZYSTKIE' if target_year is None else target_year})..."
    )

    # Mapowanie słowników na bieżąco na małe liczby całkowite (niskie zużycie RAM dla 2017–2021)
    raw_market_to_tmp = {}
    raw_chart_to_tmp = {}
    raw_trend_to_tmp = {}
    dates_int_set = set()
    fact_chunks = []

    usecols = ["date", "url", "rank", "region", "chart", "trend", "streams"]
    dtype_map = {
        "url": "string",
        "region": "string",
        "chart": "string",
        "trend": "string",
    }

    total_read = 0
    total_matched = 0

    reader = pd.read_csv(
        CHARTS_PATH,
        chunksize=CHUNK_SIZE,
        usecols=usecols,
        dtype=dtype_map,
        encoding="utf-8",
    )

    for i, chunk in enumerate(reader, start=1):
        total_read += len(chunk)
        chunk["date_dt"] = pd.to_datetime(chunk["date"], errors="coerce")
        chunk = chunk.dropna(subset=["date_dt", "url", "rank", "region", "chart"])

        if target_year is not None:
            chunk = chunk[chunk["date_dt"].dt.year == target_year]
        if chunk.empty:
            continue

        chunk["spotify_track_id"] = extract_spotify_id(chunk["url"])
        chunk = chunk[chunk["spotify_track_id"].isin(track_id_map)]
        if chunk.empty:
            continue

        region_clean = chunk["region"].astype(str).str.strip()
        chart_clean = chunk["chart"].astype(str).str.strip()
        trend_clean = chunk["trend"].fillna("").astype(str).str.strip()

        for m in region_clean.unique():
            if m not in raw_market_to_tmp:
                raw_market_to_tmp[m] = len(raw_market_to_tmp) + 1
        for c in chart_clean.unique():
            if c not in raw_chart_to_tmp:
                raw_chart_to_tmp[c] = len(raw_chart_to_tmp) + 1
        for tr in trend_clean.unique():
            if tr and tr not in raw_trend_to_tmp:
                raw_trend_to_tmp[tr] = len(raw_trend_to_tmp) + 1

        date_ids = (
            chunk["date_dt"].dt.year * 10000
            + chunk["date_dt"].dt.month * 100
            + chunk["date_dt"].dt.day
        ).astype("int32")
        dates_int_set.update(date_ids.unique().tolist())

        rank_num = pd.to_numeric(chunk["rank"], errors="coerce")
        streams_num = pd.to_numeric(chunk["streams"], errors="coerce")

        part = pd.DataFrame({
            "date_id": date_ids,
            "market_tmp": region_clean.map(raw_market_to_tmp).astype("int16"),
            "chart_tmp": chart_clean.map(raw_chart_to_tmp).astype("int8"),
            "trend_tmp": trend_clean.map(raw_trend_to_tmp).astype("Int8"),
            "track_id": chunk["spotify_track_id"].map(track_id_map).astype("int32"),
            "chart_position": rank_num.astype("Int16"),
            "streams": streams_num.astype("Int64"),
        }).dropna(subset=["chart_position"])

        total_matched += len(part)
        fact_chunks.append(part)

        if i % 10 == 0:
            print(
                f"    Przerobiono {total_read:,} wierszy z charts.csv "
                f"(dopasowanych: {total_matched:,})..."
            )

    if not fact_chunks:
        raise RuntimeError(
            "Nie znaleziono dopasowanych rekordów. Sprawdź TARGET_YEAR lub format URL."
        )

    print(
        f"    Łączenie {len(fact_chunks)} chunków "
        f"(łącznie {total_matched:,} dopasowanych wierszy przed deduplikacją)..."
    )
    fact_df = pd.concat(fact_chunks, ignore_index=True)
    del fact_chunks

    # Finalne posortowane tabele wymiarów + remapowanie ID na porządek alfabetyczny
    sorted_date_ids = sorted(dates_int_set)
    date_dt_index = pd.to_datetime([str(d) for d in sorted_date_ids], format="%Y%m%d")
    dim_date = pd.DataFrame({
        "date_id": sorted_date_ids,
        "full_date": date_dt_index.date,
        "day": date_dt_index.day,
        "month": date_dt_index.month,
        "quarter": ((date_dt_index.month - 1) // 3) + 1,
        "year": date_dt_index.year,
    })

    sorted_markets = sorted(raw_market_to_tmp.keys())
    dim_market = pd.DataFrame({
        "market_id": range(1, len(sorted_markets) + 1),
        "region_code": [m[:20] for m in sorted_markets],
        "region_name": [m[:100] for m in sorted_markets],
        "market_type": ["global" if m.lower() == "global" else "country" for m in sorted_markets],
    })
    market_remap = {
        raw_market_to_tmp[name]: final_id
        for final_id, name in enumerate(sorted_markets, start=1)
    }

    sorted_charts = sorted(raw_chart_to_tmp.keys())
    dim_chart = pd.DataFrame({
        "chart_id": range(1, len(sorted_charts) + 1),
        "chart_name": [c[:50] for c in sorted_charts],
    })
    chart_remap = {
        raw_chart_to_tmp[name]: final_id
        for final_id, name in enumerate(sorted_charts, start=1)
    }

    sorted_trends = sorted(raw_trend_to_tmp.keys())
    dim_trend = pd.DataFrame({
        "trend_id": range(1, len(sorted_trends) + 1),
        "trend_name": [t[:50] for t in sorted_trends],
    })
    trend_remap = {
        raw_trend_to_tmp[name]: final_id
        for final_id, name in enumerate(sorted_trends, start=1)
    }

    fact_df["market_id"] = fact_df["market_tmp"].map(market_remap).astype("int16")
    fact_df["chart_id"] = fact_df["chart_tmp"].map(chart_remap).astype("int8")
    fact_df["trend_id"] = fact_df["trend_tmp"].map(trend_remap).astype("Int8")

    fact_chart_ranking = (
        fact_df[
            [
                "date_id",
                "market_id",
                "chart_id",
                "trend_id",
                "track_id",
                "chart_position",
                "streams",
            ]
        ]
        .drop_duplicates(subset=["date_id", "market_id", "chart_id", "track_id"])
    )
    del fact_df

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
        df.to_csv(path, index=False, encoding="utf-8")
        print(f"    {filename}: {len(df):,} wierszy")

    # Podsumowanie pokrycia lat
    year_counts = (fact_chart_ranking["date_id"] // 10000).value_counts().sort_index()
    print("\nPodsumowanie wierszy faktów wg roku:")
    for yr, cnt in year_counts.items():
        print(f"    {yr}: {cnt:,} wierszy")
    print(
        f"Zakres dat w dim_date: {dim_date['full_date'].min()} -> {dim_date['full_date'].max()}"
    )
    print("Gotowe!")


if __name__ == "__main__":
    main()
