import { useState, useEffect, useCallback } from 'react';
import './App.css';

const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:5000';
const METABASE_DASHBOARD_URL = "http://127.0.0.1:3000/public/dashboard/a0cea02c-89c3-4af2-ba1f-035ef804741d#theme=night&bordered=false&titled=false";


const QUERIES = [
  {
    id: 'top-tracks',
    label: '1. Top utwory wg streamów (grupowanie + ranking)',
    endpoint: '/api/analytics/top-tracks',
    params: [
      { name: 'region', label: 'Rynek (region)', type: 'text', defaultValue: 'Global' },
      { name: 'year', label: 'Rok', type: 'number', defaultValue: 2021 },
      { name: 'limit', label: 'Limit', type: 'number', defaultValue: 10 },
    ],
  },
  {
    id: 'streams-rollup',
    label: '2. Streamy wg roku / kwartału / miesiąca (ROLLUP)',
    endpoint: '/api/analytics/streams-rollup',
    params: [
      { name: 'region', label: 'Rynek (region)', type: 'text', defaultValue: 'Global' },
    ],
  },
  {
    id: 'genres-audio',
    label: '3. Gatunki i cechy audio (drill-down)',
    endpoint: '/api/analytics/genres-audio',
    params: [
      { name: 'year', label: 'Rok', type: 'number', defaultValue: 2021 },
      { name: 'quarter', label: 'Kwartał (opcjonalnie 1-4)', type: 'number', defaultValue: '' },
      { name: 'limit', label: 'Limit', type: 'number', defaultValue: 15 },
    ],
  },
  {
    id: 'markets-by-genre',
    label: '4. Porównanie rynków dla gatunku (Slice & Dice)',
    endpoint: '/api/analytics/markets-by-genre',
    params: [
      { name: 'genre', label: 'Gatunek', type: 'text', defaultValue: 'pop' },
      { name: 'month_from', label: 'Miesiąc od', type: 'number', defaultValue: 1 },
      { name: 'month_to', label: 'Miesiąc do', type: 'number', defaultValue: 12 },
      { name: 'limit', label: 'Limit', type: 'number', defaultValue: 15 },
    ],
  },
  {
    id: 'genre-quarter-pivot',
    label: '5. Streamy per kwartał Q1–Q4 dla gatunków (PIVOT)',
    endpoint: '/api/analytics/genre-quarter-pivot',
    params: [
      { name: 'year', label: 'Rok', type: 'number', defaultValue: 2021 },
      { name: 'region', label: 'Rynek (region)', type: 'text', defaultValue: 'Global' },
      { name: 'limit', label: 'Limit', type: 'number', defaultValue: 10 },
    ],
  },
  {
    id: 'explicit-comparison',
    label: '6. Explicit vs non-explicit na rynkach (selekcja)',
    endpoint: '/api/analytics/explicit-comparison',
    params: [
      { name: 'year', label: 'Rok', type: 'number', defaultValue: 2021 },
      { name: 'limit', label: 'Limit', type: 'number', defaultValue: 15 },
    ],
  },
  {
    id: 'artist-trends',
    label: '7. Dynamika artystów wg trendu',
    endpoint: '/api/analytics/artist-trends',
    params: [
      { name: 'region', label: 'Rynek (region)', type: 'text', defaultValue: 'Global' },
      { name: 'trend', label: 'Trend (np. MOVE_UP, MOVE_DOWN, NEW_ENTRY)', type: 'text', defaultValue: 'MOVE_UP' },
      { name: 'limit', label: 'Limit', type: 'number', defaultValue: 15 },
    ],
  },
];

function App() {
  const [tab, setTab] = useState('tracks');

  // --- Stan CRUD ---
  const [tracks, setTracks] = useState([]);
  const [search, setSearch] = useState('');
  const [minPop, setMinPop] = useState('');
  const [tracksLoading, setTracksLoading] = useState(false);
  const [tracksError, setTracksError] = useState('');
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState({
    track_name: '',
    popularity: 50,
    explicit: false,
    danceability: '',
    energy: '',
  });

  // --- Stan Analityki ---
  const [selectedQueryId, setSelectedQueryId] = useState(QUERIES[0].id);
  const [queryParams, setQueryParams] = useState({ region: 'Global', year: 2021, limit: 10 });
  const [results, setResults] = useState([]);
  const [analyticsLoading, setAnalyticsLoading] = useState(false);
  const [analyticsError, setAnalyticsError] = useState('');

  const selectedQuery = QUERIES.find((q) => q.id === selectedQueryId);

  const loadTracks = useCallback(async () => {
    setTracksLoading(true);
    setTracksError('');
    try {
      const sp = new URLSearchParams({ limit: '25' });
      if (search.trim()) sp.set('search', search.trim());
      if (minPop !== '') sp.set('min_popularity', minPop);
      const res = await fetch(`${API_URL}/api/tracks?${sp}`);
      if (!res.ok) throw new Error(`Błąd HTTP ${res.status}`);
      setTracks(await res.json());
    } catch (e) {
      setTracksError(`Nie udało się pobrać utworów: ${e.message}`);
    } finally {
      setTracksLoading(false);
    }
  }, [search, minPop]);

  useEffect(() => {
    if (tab === 'tracks') loadTracks();
  }, [tab, loadTracks]);

  const handleSaveTrack = async (e) => {
    e.preventDefault();
    setTracksError('');
    const payload = {
      track_name: form.track_name,
      popularity: Number(form.popularity),
      explicit: Boolean(form.explicit),
      danceability: form.danceability === '' ? null : Number(form.danceability),
      energy: form.energy === '' ? null : Number(form.energy),
    };

    try {
      const url = editingId ? `${API_URL}/api/tracks/${editingId}` : `${API_URL}/api/tracks`;
      const method = editingId ? 'PUT' : 'POST';
      const res = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error(`Błąd HTTP ${res.status}`);
      setEditingId(null);
      setForm({ track_name: '', popularity: 50, explicit: false, danceability: '', energy: '' });
      loadTracks();
    } catch (e) {
      setTracksError(`Błąd zapisu: ${e.message}`);
    }
  };

  const handleEdit = (t) => {
    setEditingId(t.track_id);
    setForm({
      track_name: t.track_name || '',
      popularity: t.popularity ?? 50,
      explicit: Boolean(t.explicit),
      danceability: t.danceability ?? '',
      energy: t.energy ?? '',
    });
  };

  const handleDelete = async (id) => {
    if (!window.confirm(`Usunąć utwór #${id}?`)) return;
    setTracksError('');
    try {
      const res = await fetch(`${API_URL}/api/tracks/${id}`, { method: 'DELETE' });
      if (!res.ok) throw new Error(`Błąd HTTP ${res.status}`);
      loadTracks();
    } catch (e) {
      setTracksError(`Błąd usuwania: ${e.message}`);
    }
  };

  const handleSelectQuery = (id) => {
    setSelectedQueryId(id);
    const q = QUERIES.find((item) => item.id === id);
    const defaults = {};
    q.params.forEach((p) => {
      defaults[p.name] = p.defaultValue;
    });
    setQueryParams(defaults);
    setResults([]);
    setAnalyticsError('');
  };

  const runQuery = async (e) => {
    e.preventDefault();
    setAnalyticsLoading(true);
    setAnalyticsError('');
    try {
      const sp = new URLSearchParams();
      selectedQuery.params.forEach((p) => {
        const val = queryParams[p.name];
        if (val !== '' && val !== null && val !== undefined) {
          sp.set(p.name, val);
        }
      });
      const res = await fetch(`${API_URL}${selectedQuery.endpoint}?${sp}`);
      if (!res.ok) throw new Error(`Błąd HTTP ${res.status}`);
      setResults(await res.json());
    } catch (e) {
      setAnalyticsError(`Błąd zapytania: ${e.message}`);
    } finally {
      setAnalyticsLoading(false);
    }
  };

  const columns = results.length > 0 ? Object.keys(results[0]) : [];

  return (
    <div className="container">
      <header className="header">
        <h1>Spotify Data Warehouse</h1>
        <nav className="nav">
          <button
            className={tab === 'tracks' ? 'active' : ''}
            onClick={() => setTab('tracks')}
          >
            Utwory (CRUD)
          </button>
          <button
            className={tab === 'analytics' ? 'active' : ''}
            onClick={() => setTab('analytics')}
          >
            Analityka (7 zapytań)
          </button>
          <button
            className={tab === 'bi' ? 'active' : ''}
            onClick={() => setTab('bi')}
          >
            Dashboard BI
          </button>
          <a
            className="btn-link"
            href={METABASE_DASHBOARD_URL}
            target="_blank"
            rel="noreferrer"
          >
            Otwórz Metabase ↗
          </a>
        </nav>
      </header>

      {tab === 'tracks' && (
        <section>
          <h2>Zarządzanie utworami (dim_track)</h2>

          <form className="card form-grid" onSubmit={handleSaveTrack}>
            <input
              type="text"
              placeholder="Nazwa utworu"
              value={form.track_name}
              onChange={(e) => setForm({ ...form, track_name: e.target.value })}
              required
            />
            <input
              type="number"
              placeholder="Popularność (0-100)"
              value={form.popularity}
              onChange={(e) => setForm({ ...form, popularity: e.target.value })}
              min="0"
              max="100"
            />
            <input
              type="number"
              step="0.01"
              placeholder="Danceability (0-1)"
              value={form.danceability}
              onChange={(e) => setForm({ ...form, danceability: e.target.value })}
            />
            <input
              type="number"
              step="0.01"
              placeholder="Energy (0-1)"
              value={form.energy}
              onChange={(e) => setForm({ ...form, energy: e.target.value })}
            />
            <label className="checkbox">
              <input
                type="checkbox"
                checked={form.explicit}
                onChange={(e) => setForm({ ...form, explicit: e.target.checked })}
              />
              Explicit
            </label>
            <div className="form-actions">
              <button type="submit">{editingId ? 'Zapisz zmiany' : 'Dodaj utwór'}</button>
              {editingId && (
                <button
                  type="button"
                  className="secondary"
                  onClick={() => {
                    setEditingId(null);
                    setForm({ track_name: '', popularity: 50, explicit: false, danceability: '', energy: '' });
                  }}
                >
                  Anuluj
                </button>
              )}
            </div>
          </form>

          <div className="filters">
            <input
              type="text"
              placeholder="Szukaj po nazwie..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <input
              type="number"
              placeholder="Min. popularność"
              value={minPop}
              onChange={(e) => setMinPop(e.target.value)}
              min="0"
              max="100"
            />
            <button onClick={loadTracks}>Filtruj</button>
          </div>

          {tracksError && <p className="error">{tracksError}</p>}
          {tracksLoading ? (
            <p>Ładowanie...</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Tytuł</th>
                    <th>Album</th>
                    <th>Pop.</th>
                    <th>Explicit</th>
                    <th>Danceability</th>
                    <th>Energy</th>
                    <th>Akcje</th>
                  </tr>
                </thead>
                <tbody>
                  {tracks.map((t) => (
                    <tr key={t.track_id}>
                      <td>{t.track_id}</td>
                      <td>{t.track_name}</td>
                      <td>{t.album_name || '-'}</td>
                      <td>{t.popularity}</td>
                      <td>{t.explicit ? 'Tak' : 'Nie'}</td>
                      <td>{t.danceability ?? '-'}</td>
                      <td>{t.energy ?? '-'}</td>
                      <td className="actions">
                        <button className="secondary" onClick={() => handleEdit(t)}>
                          Edytuj
                        </button>
                        <button className="danger" onClick={() => handleDelete(t.track_id)}>
                          Usuń
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {tab === 'analytics' && (
        <section>
          <h2>Zapytania analityczne OLAP</h2>

          <div className="card">
            <label>
              Wybierz zapytanie:
              <select
                value={selectedQueryId}
                onChange={(e) => handleSelectQuery(e.target.value)}
              >
                {QUERIES.map((q) => (
                  <option key={q.id} value={q.id}>
                    {q.label}
                  </option>
                ))}
              </select>
            </label>

            <form className="form-grid" onSubmit={runQuery}>
              {selectedQuery.params.map((p) => (
                <label key={p.name}>
                  {p.label}
                  <input
                    type={p.type}
                    value={queryParams[p.name] ?? ''}
                    onChange={(e) =>
                      setQueryParams({ ...queryParams, [p.name]: e.target.value })
                    }
                  />
                </label>
              ))}
              <div className="form-actions">
                <button type="submit">Wykonaj zapytanie</button>
              </div>
            </form>
          </div>

          {analyticsError && <p className="error">{analyticsError}</p>}
          {analyticsLoading ? (
            <p>Wykonywanie zapytania...</p>
          ) : results.length > 0 ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    {columns.map((col) => (
                      <th key={col}>{col}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {results.map((row, idx) => (
                    <tr key={idx}>
                      {columns.map((col) => (
                        <td key={col}>
                          {row[col] === null || row[col] === undefined
                            ? '-'
                            : String(row[col])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="muted">Wybierz parametry i kliknij „Wykonaj zapytanie”.</p>
          )}
        </section>
      )}
      {tab === 'bi' && (
        <section>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
            <h2 style={{ margin: 0 }}>Dashboard BI (Metabase)</h2>
            <a
              className="btn-link"
              href={METABASE_DASHBOARD_URL}
              target="_blank"
              rel="noreferrer"
            >
              Otwórz w pełnym oknie ↗
            </a>
          </div>
          <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
            <iframe
              src={METABASE_DASHBOARD_URL}
              title="Spotify Data Warehouse — Metabase Dashboard"
              width="100%"
              height="900"
              style={{ border: 'none', display: 'block', backgroundColor: '#222a33' }}
              allowTransparency
            />
          </div>
        </section>
      )}
    </div>
  );
}

export default App;