-- Czyszczenie (przydatne przy ponownym uruchamianiu)
DROP TABLE IF EXISTS fact_chart_ranking CASCADE;
DROP TABLE IF EXISTS bridge_track_genre CASCADE;
DROP TABLE IF EXISTS bridge_track_artist CASCADE;
DROP TABLE IF EXISTS dim_track CASCADE;
DROP TABLE IF EXISTS album CASCADE;
DROP TABLE IF EXISTS artist CASCADE;
DROP TABLE IF EXISTS genre CASCADE;
DROP TABLE IF EXISTS dim_trend CASCADE;
DROP TABLE IF EXISTS dim_chart CASCADE;
DROP TABLE IF EXISTS dim_market CASCADE;
DROP TABLE IF EXISTS dim_date CASCADE;

-- =========================
-- Tabele wymiarów (główne)
-- =========================

CREATE TABLE dim_date (
    date_id     INT PRIMARY KEY,
    full_date   DATE NOT NULL UNIQUE,
    day         INT NOT NULL,
    month       INT NOT NULL,
    quarter     INT NOT NULL,
    year        INT NOT NULL
);

CREATE TABLE dim_market (
    market_id   INT PRIMARY KEY,
    region_code VARCHAR(20) NOT NULL UNIQUE,
    region_name VARCHAR(100),
    market_type VARCHAR(20)
);

CREATE TABLE dim_chart (
    chart_id    INT PRIMARY KEY,
    chart_name  VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE dim_trend (
    trend_id    INT PRIMARY KEY,
    trend_name  VARCHAR(50) NOT NULL UNIQUE
);

-- =========================
-- Wymiary znormalizowane (płatek śniegu)
-- =========================

CREATE TABLE genre (
    genre_id    INT PRIMARY KEY,
    genre_name  VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE artist (
    artist_id   INT PRIMARY KEY,
    artist_name VARCHAR(255) NOT NULL
);

CREATE TABLE album (
    album_id    INT PRIMARY KEY,
    album_name  VARCHAR(255) NOT NULL
);

CREATE TABLE dim_track (
    track_id         INT PRIMARY KEY,
    spotify_track_id VARCHAR(22) UNIQUE,
    track_name       VARCHAR(255) NOT NULL,
    album_id         INT REFERENCES album(album_id) ON DELETE SET NULL,
    explicit         BOOLEAN,
    popularity       INT,
    duration_ms      INT,
    danceability     DECIMAL(6,4),
    energy           DECIMAL(6,4),
    musical_key      INT,
    loudness         DECIMAL(8,4),
    mode             INT,
    speechiness      DECIMAL(6,4),
    acousticness     DECIMAL(6,4),
    instrumentalness DECIMAL(6,4),
    liveness         DECIMAL(6,4),
    valence          DECIMAL(6,4),
    tempo            DECIMAL(8,3),
    time_signature   INT
);

-- =========================
-- Tabele pomostowe (M:N)
-- =========================

CREATE TABLE bridge_track_artist (
    track_id  INT NOT NULL REFERENCES dim_track(track_id) ON DELETE CASCADE,
    artist_id INT NOT NULL REFERENCES artist(artist_id) ON DELETE CASCADE,
    PRIMARY KEY (track_id, artist_id)
);

CREATE TABLE bridge_track_genre (
    track_id INT NOT NULL REFERENCES dim_track(track_id) ON DELETE CASCADE,
    genre_id INT NOT NULL REFERENCES genre(genre_id) ON DELETE CASCADE,
    PRIMARY KEY (track_id, genre_id)
);

-- =========================
-- Tabela faktów
-- =========================

CREATE TABLE fact_chart_ranking (
    date_id        INT NOT NULL REFERENCES dim_date(date_id),
    market_id      INT NOT NULL REFERENCES dim_market(market_id),
    chart_id       INT NOT NULL REFERENCES dim_chart(chart_id),
    trend_id       INT REFERENCES dim_trend(trend_id),
    track_id       INT NOT NULL REFERENCES dim_track(track_id),
    chart_position INT NOT NULL,
    streams        BIGINT,
    PRIMARY KEY (date_id, market_id, chart_id, track_id)
);

-- =========================
-- Indeksy pod zapytania analityczne
-- =========================
CREATE INDEX idx_fact_track ON fact_chart_ranking(track_id);
CREATE INDEX idx_fact_market ON fact_chart_ranking(market_id);
CREATE INDEX idx_fact_chart ON fact_chart_ranking(chart_id);
CREATE INDEX idx_fact_trend ON fact_chart_ranking(trend_id);
CREATE INDEX idx_dim_date_ymd ON dim_date(year, quarter, month);