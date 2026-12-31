import { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import './App.css';

const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:5000';
const METABASE_DASHBOARD_URL =
  'http://127.0.0.1:3000/public/dashboard/a0cea02c-89c3-4af2-ba1f-035ef804741d#theme=night&bordered=false&titled=false';

const MONTH_NAMES = [
  { value: '1', label: '01 — Styczeń' },
  { value: '2', label: '02 — Luty' },
  { value: '3', label: '03 — Marzec' },
  { value: '4', label: '04 — Kwiecień' },
  { value: '5', label: '05 — Maj' },
  { value: '6', label: '06 — Czerwiec' },
  { value: '7', label: '07 — Lipiec' },
  { value: '8', label: '08 — Sierpień' },
  { value: '9', label: '09 — Wrzesień' },
  { value: '10', label: '10 — Październik' },
  { value: '11', label: '11 — Listopad' },
  { value: '12', label: '12 — Grudzień' },
];

const TREND_LABELS = {
  MOVE_UP: 'Awans (MOVE_UP)',
  MOVE_DOWN: 'Spadek (MOVE_DOWN)',
  NEW_ENTRY: 'Debiut (NEW_ENTRY)',
  SAME_POSITION: 'Bez zmian (SAME_POSITION)',
};

const CHART_LABELS = {
  top200: 'Top 200 (ze streamami)',
  viral50: 'Viral 50 (bez streamów)',
};

const LIMIT_OPTIONS = [10, 15, 20, 30, 50].map((v) => ({
  value: String(v),
  label: `Top ${v}`,
}));

const COLUMN_LABELS = {
  track_name: 'Utwór',
  artists: 'Artysta / Artyści',
  genres: 'Gatunki',
  genre_name: 'Gatunek',
  artist_name: 'Artysta',
  region_name: 'Kraj / Rynek',
  dimension_value: 'Wymiar',
  level: 'Poziom',
  period: 'Okres',
  total_streams: 'Streamy',
  avg_daily_streams: 'Śr. streamy / dzień',
  genre_streams: 'Streamy gatunku',
  market_total_streams: 'Streamy rynku',
  genre_share_pct: 'Udział w rynku',
  explicit_streams: 'Streamy Explicit',
  clean_streams: 'Streamy Clean',
  explicit_share_pct: 'Udział Explicit',
  explicit_avg_pos: 'Śr. poz. Explicit',
  clean_avg_pos: 'Śr. poz. Clean',
  explicit_tracks: 'Utwory Explicit',
  clean_tracks: 'Utwory Clean',
  total_entries: 'Wpisy na liście',
  entries: 'Wpisy',
  active_days: 'Dni z danymi',
  unique_tracks: 'Unik. utwory',
  days_on_chart: 'Dni na liście',
  best_position: 'Najw. poz.',
  avg_position: 'Śr. pozycja',
  avg_danceability: 'Danceability',
  avg_energy: 'Energy',
  avg_valence: 'Valence (nastrój)',
  avg_tempo_bpm: 'Tempo (BPM)',
  avg_duration_sec: 'Śr. długość',
  top_track: 'Hit #1 gatunku',
  q1: 'Q1',
  q2: 'Q2',
  q3: 'Q3',
  q4: 'Q4',
  total: 'Razem',
  peak_quarter: 'Szczyt',
  q4_vs_q1_pct: 'Q4 vs Q1',
  move_up: 'Awanse',
  move_down: 'Spadki',
  new_entry: 'Debiuty',
  same_position: 'Bez zmian',
  momentum_score: 'Momentum',
  local_streams: 'Streamy lokalne',
  local_best_pos: 'Najw. poz. lok.',
  local_avg_pos: 'Śr. poz. lokalna',
  local_days: 'Dni lokalnie',
  global_avg_pos: 'Śr. poz. Global',
  pos_advantage: 'Przewaga nad Global',
};

const NUMERIC_COLS = new Set([
  'total_streams',
  'avg_daily_streams',
  'genre_streams',
  'market_total_streams',
  'genre_share_pct',
  'explicit_streams',
  'clean_streams',
  'explicit_share_pct',
  'explicit_avg_pos',
  'clean_avg_pos',
  'explicit_tracks',
  'clean_tracks',
  'total_entries',
  'entries',
  'active_days',
  'unique_tracks',
  'days_on_chart',
  'best_position',
  'avg_position',
  'avg_danceability',
  'avg_energy',
  'avg_valence',
  'avg_tempo_bpm',
  'avg_duration_sec',
  'q1',
  'q2',
  'q3',
  'q4',
  'total',
  'q4_vs_q1_pct',
  'move_up',
  'move_down',
  'new_entry',
  'same_position',
  'momentum_score',
  'local_streams',
  'local_best_pos',
  'local_avg_pos',
  'local_days',
  'global_avg_pos',
  'pos_advantage',
]);

const BAR_COLS = {
  total_streams: 'green',
  genre_streams: 'green',
  local_streams: 'green',
  total: 'green',
  genre_share_pct: 'blue',
  explicit_share_pct: 'amber',
  avg_danceability: 'blue',
  avg_energy: 'amber',
  avg_valence: 'green',
};

const PCT_COLS = new Set(['genre_share_pct', 'explicit_share_pct']);
const SIGNED_PCT_COLS = new Set(['q4_vs_q1_pct']);
const DECIMAL_01_COLS = new Set(['avg_danceability', 'avg_energy', 'avg_valence']);
const INT_FORMAT_COLS = new Set([
  'total_streams',
  'avg_daily_streams',
  'genre_streams',
  'market_total_streams',
  'explicit_streams',
  'clean_streams',
  'explicit_tracks',
  'clean_tracks',
  'total_entries',
  'entries',
  'active_days',
  'unique_tracks',
  'days_on_chart',
  'q1',
  'q2',
  'q3',
  'q4',
  'total',
  'move_up',
  'move_down',
  'new_entry',
  'same_position',
  'local_streams',
  'local_days',
]);

const HIDDEN_COLS = new Set(['year', 'quarter', 'month']);

const nfInt = new Intl.NumberFormat('pl-PL', { maximumFractionDigits: 0 });
const nfDec = new Intl.NumberFormat('pl-PL', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 2,
});

function formatDuration(sec) {
  if (sec === null || sec === undefined || Number.isNaN(Number(sec))) return '-';
  const s = Math.round(Number(sec));
  const m = Math.floor(s / 60);
  const rem = String(s % 60).padStart(2, '0');
  return `${m}:${rem}`;
}

function formatMs(ms) {
  if (ms === null || ms === undefined || Number.isNaN(Number(ms))) return '-';
  return formatDuration(Number(ms) / 1000);
}

function formatValue(col, val) {
  if (val === null || val === undefined || val === '') return '-';
  const num = Number(val);

  if (col === 'avg_duration_sec') return formatDuration(num);
  if (PCT_COLS.has(col)) return `${nfDec.format(num)}%`;
  if (SIGNED_PCT_COLS.has(col)) {
    const sign = num > 0 ? '+' : '';
    return `${sign}${nfDec.format(num)}%`;
  }
  if (col === 'pos_advantage') {
    const sign = num > 0 ? '+' : '';
    return `${sign}${nfDec.format(num)} m.`;
  }
  if (col === 'momentum_score') {
    const sign = num > 0 ? '+' : '';
    return `${sign}${nfInt.format(num)}`;
  }
  if (INT_FORMAT_COLS.has(col)) return nfInt.format(num);
  if (DECIMAL_01_COLS.has(col)) return num.toFixed(2);
  if (col === 'avg_tempo_bpm') return `${num.toFixed(1)} BPM`;
  if (
    col === 'avg_position' ||
    col === 'explicit_avg_pos' ||
    col === 'clean_avg_pos' ||
    col === 'local_avg_pos' ||
    col === 'global_avg_pos'
  ) {
    return nfDec.format(num);
  }
  return String(val);
}

const QUERIES = [
  {
    id: 'top-tracks',
    title: '1. Top utwory wg regionu i okresu',
    badges: ['Grupowanie', 'Slice & Dice'],
    description:
      'Najchętniej słuchane utwory w wybranym kraju, liście (Top 200 / Viral 50), zakresie miesięcy oraz opcjonalnie jednym gatunku — wraz z cechami audio.',
    endpoint: '/api/analytics/top-tracks',
    params: [
      { name: 'region', label: 'Rynek (kraj)', type: 'market', defaultValue: 'Global' },
      { name: 'chart', label: 'Lista', type: 'chart', defaultValue: 'top200' },
      { name: 'year', label: 'Rok', type: 'year_optional', defaultValue: '' },
      { name: 'month_from', label: 'Miesiąc od', type: 'month', defaultValue: '1' },
      { name: 'month_to', label: 'Miesiąc do', type: 'month', defaultValue: '12' },
      { name: 'genre', label: 'Gatunek (opcjonalnie)', type: 'genre_optional', defaultValue: '' },
      { name: 'limit', label: 'Limit', type: 'select', options: LIMIT_OPTIONS, defaultValue: '15' },
    ],
  },
  {
    id: 'streams-rollup',
    title: '2. Dynamika w czasie (ROLLUP)',
    badges: ['ROLLUP', 'Drill-down'],
    description:
      'Zwijanie i rozwijanie statystyk w hierarchii Rok → Kwartał → Miesiąc dla wybranego kraju i listy. Możesz też zawęzić widok do jednego poziomu.',
    endpoint: '/api/analytics/streams-rollup',
    params: [
      { name: 'region', label: 'Rynek (kraj)', type: 'market', defaultValue: 'Global' },
      { name: 'chart', label: 'Lista', type: 'chart', defaultValue: 'top200' },
      { name: 'year', label: 'Rok', type: 'year_optional', defaultValue: '' },
      {
        name: 'granularity',
        label: 'Poziom szczegółowości',
        type: 'select',
        defaultValue: 'rollup',
        options: [
          { value: 'rollup', label: 'Wszystkie poziomy (ROLLUP)' },
          { value: 'year', label: 'Tylko lata' },
          { value: 'quarter', label: 'Tylko kwartały' },
          { value: 'month', label: 'Tylko miesiące' },
        ],
      },
    ],
  },
  {
    id: 'audio-profile',
    title: '3. Profil muzyczny wg wymiaru',
    badges: ['Selekcja', 'Drill-down'],
    description:
      'Wybierz wymiar analizy (gatunek, kraj, artysta albo Explicit vs Clean) i porównaj ich „DNA muzyczne”: taneczność, energię, nastrój, tempo i długość.',
    endpoint: '/api/analytics/audio-profile',
    params: [
      {
        name: 'group_by',
        label: 'Grupuj wg wymiaru (selekcja)',
        type: 'select',
        defaultValue: 'genre',
        options: [
          { value: 'genre', label: 'Gatunek muzyczny' },
          { value: 'market', label: 'Kraj / Rynek' },
          { value: 'artist', label: 'Artysta' },
          { value: 'explicit', label: 'Explicit vs Clean' },
        ],
      },
      { name: 'region', label: 'Filtr kraju (opcjonalnie)', type: 'market_optional', defaultValue: '' },
      { name: 'chart', label: 'Lista', type: 'chart', defaultValue: 'top200' },
      { name: 'year', label: 'Rok', type: 'year_optional', defaultValue: '' },
      {
        name: 'quarter',
        label: 'Kwartał',
        type: 'select',
        defaultValue: '',
        options: [
          { value: '', label: 'Cały rok' },
          { value: '1', label: 'Q1 (sty–mar)' },
          { value: '2', label: 'Q2 (kwi–cze)' },
          { value: '3', label: 'Q3 (lip–wrz)' },
          { value: '4', label: 'Q4 (paź–gru)' },
        ],
      },
      { name: 'limit', label: 'Limit', type: 'select', options: LIMIT_OPTIONS, defaultValue: '15' },
    ],
  },
  {
    id: 'markets-by-genre',
    title: '4. Gdzie gatunek dominuje? (udział %)',
    badges: ['Slice & Dice', 'Filtrowanie'],
    description:
      'Porównuje kraje pod kątem realnego udziału wybranego gatunku w całym rynku (bez przewagi wielkości USA/Brazylii) i wskazuje tamtejszy hit #1.',
    endpoint: '/api/analytics/markets-by-genre',
    params: [
      { name: 'genre', label: 'Gatunek', type: 'genre', defaultValue: 'pop' },
      { name: 'chart', label: 'Lista', type: 'chart', defaultValue: 'top200' },
      { name: 'year', label: 'Rok', type: 'year_optional', defaultValue: '' },
      { name: 'month_from', label: 'Miesiąc od', type: 'month', defaultValue: '1' },
      { name: 'month_to', label: 'Miesiąc do', type: 'month', defaultValue: '12' },
      {
        name: 'sort_by',
        label: 'Sortowanie',
        type: 'select',
        defaultValue: 'share_pct',
        options: [
          { value: 'share_pct', label: 'Najwyższy udział % w rynku' },
          { value: 'genre_streams', label: 'Najwięcej streamów' },
          { value: 'avg_position', label: 'Najlepsza śr. pozycja' },
        ],
      },
      {
        name: 'include_global',
        label: 'Uwzględnij Global',
        type: 'select',
        defaultValue: 'false',
        options: [
          { value: 'false', label: 'Nie (tylko kraje)' },
          { value: 'true', label: 'Tak (z Global)' },
        ],
      },
      { name: 'limit', label: 'Limit', type: 'select', options: LIMIT_OPTIONS, defaultValue: '20' },
    ],
  },
  {
    id: 'genre-quarter-pivot',
    title: '5. Sezonowość gatunków Q1–Q4',
    badges: ['PIVOT', 'Grupowanie'],
    description:
      'Tabela przestawna pokazująca popularność gatunków w kolejnych kwartałach, kwartał szczytowy oraz zmianę procentową między Q4 a Q1.',
    endpoint: '/api/analytics/genre-quarter-pivot',
    params: [
      { name: 'region', label: 'Rynek (kraj)', type: 'market', defaultValue: 'Global' },
      { name: 'chart', label: 'Lista', type: 'chart', defaultValue: 'top200' },
      { name: 'year', label: 'Rok', type: 'year_optional', defaultValue: '' },
      {
        name: 'metric',
        label: 'Miara (metryka)',
        type: 'select',
        defaultValue: 'streams',
        options: [
          { value: 'streams', label: 'Suma streamów (Top 200)' },
          { value: 'entries', label: 'Liczba wpisów na liście' },
          { value: 'tracks', label: 'Unikalne utwory' },
        ],
      },
      { name: 'limit', label: 'Limit', type: 'select', options: LIMIT_OPTIONS, defaultValue: '15' },
    ],
  },
  {
    id: 'explicit-comparison',
    title: '6. Explicit vs Clean po krajach',
    badges: ['PIVOT', 'Selekcja'],
    description:
      'Jeden wiersz = jeden kraj: porównanie udziału muzyki z wulgaryzmami (Explicit) względem Clean oraz średnich pozycji obu kategorii.',
    endpoint: '/api/analytics/explicit-comparison',
    params: [
      { name: 'year', label: 'Rok', type: 'year_optional', defaultValue: '' },
      { name: 'chart', label: 'Lista', type: 'chart', defaultValue: 'top200' },
      {
        name: 'sort_by',
        label: 'Sortowanie',
        type: 'select',
        defaultValue: 'explicit_share_pct',
        options: [
          { value: 'explicit_share_pct', label: 'Najwyższy udział Explicit' },
          { value: 'explicit_share_asc', label: 'Najniższy udział Explicit' },
          { value: 'total_streams', label: 'Największy rynek (streamy)' },
        ],
      },
      {
        name: 'include_global',
        label: 'Uwzględnij Global',
        type: 'select',
        defaultValue: 'false',
        options: [
          { value: 'false', label: 'Nie (tylko kraje)' },
          { value: 'true', label: 'Tak (z Global)' },
        ],
      },
      { name: 'limit', label: 'Limit', type: 'select', options: LIMIT_OPTIONS, defaultValue: '20' },
    ],
  },
  {
    id: 'artist-trends',
    title: '7. Dynamika i momentum artystów',
    badges: ['PIVOT', 'Grupowanie'],
    description:
      'Pełne zestawienie trendów dla artystów: awanse, spadki, debiuty, dni bez zmian oraz wynik momentum (awanse + debiuty − spadki).',
    endpoint: '/api/analytics/artist-trends',
    params: [
      { name: 'region', label: 'Rynek (kraj)', type: 'market', defaultValue: 'Global' },
      { name: 'chart', label: 'Lista', type: 'chart', defaultValue: 'top200' },
      { name: 'year', label: 'Rok', type: 'year_optional', defaultValue: '' },
      { name: 'trend', label: 'Filtruj wg trendu', type: 'trend_optional', defaultValue: '' },
      {
        name: 'sort_by',
        label: 'Sortowanie',
        type: 'select',
        defaultValue: 'total_streams',
        options: [
          { value: 'total_streams', label: 'Najwięcej streamów' },
          { value: 'momentum', label: 'Najwyższe momentum' },
          { value: 'move_up', label: 'Najwięcej awansów' },
          { value: 'new_entry', label: 'Najwięcej debiutów' },
          { value: 'move_down', label: 'Najwięcej spadków' },
        ],
      },
      { name: 'limit', label: 'Limit', type: 'select', options: LIMIT_OPTIONS, defaultValue: '20' },
    ],
  },
  {
    id: 'local-vs-global',
    title: '8. Lokalne hity vs Global',
    badges: ['Slice & Dice', 'Grupowanie'],
    description:
      'Porównanie wybranego kraju z rynkiem światowym: utwory obecne tylko lokalnie albo takie, które radzą sobie znacznie wyżej niż na świecie.',
    endpoint: '/api/analytics/local-vs-global',
    params: [
      { name: 'region', label: 'Kraj do porównania', type: 'market_no_global', defaultValue: 'Poland' },
      { name: 'chart', label: 'Lista', type: 'chart', defaultValue: 'top200' },
      { name: 'year', label: 'Rok', type: 'year_optional', defaultValue: '' },
      {
        name: 'mode',
        label: 'Tryb porównania',
        type: 'select',
        defaultValue: 'exclusive',
        options: [
          { value: 'exclusive', label: 'Tylko lokalne (brak w Global)' },
          { value: 'outperform', label: 'Znacznie wyżej niż w Global' },
          { value: 'shared', label: 'Wspólne hity (wg streamów lok.)' },
        ],
      },
      { name: 'limit', label: 'Limit', type: 'select', options: LIMIT_OPTIONS, defaultValue: '20' },
    ],
  },
];

function buildDefaults(query, filters) {
  const defaults = {};
  const defaultYear =
    filters?.years?.length > 0 ? String(filters.years[0]) : '2021';
  query.params.forEach((p) => {
    if (p.type === 'year') defaults[p.name] = defaultYear;
    else defaults[p.name] = p.defaultValue;
  });
  return defaults;
}

function exportToCsv(filename, rows, columns) {
  const escape = (v) => {
    if (v === null || v === undefined) return '';
    const s = String(v).replaceAll('"', '""');
    return /[",\n;]/.test(s) ? `"${s}"` : s;
  };
  const header = columns.map((c) => escape(COLUMN_LABELS[c] || c)).join(';');
  const body = rows.map((r) => columns.map((c) => escape(r[c])).join(';'));
  const csv = [header, ...body].join('\n');
  const blob = new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

const EMPTY_FORM = {
  track_name: '',
  popularity: '50',
  duration_ms: '180000',
  danceability: '',
  energy: '',
  valence: '',
  tempo: '',
  explicit: false,
};

function App() {
  const [tab, setTab] = useState('analytics');
  const [health, setHealth] = useState(null);
  const [filters, setFilters] = useState({
    markets: [],
    genres: [],
    charts: [],
    trends: [],
    years: [2021],
    months: Array.from({ length: 12 }, (_, i) => i + 1),
  });
  const [filtersError, setFiltersError] = useState('');

  // --- Stan CRUD ---
  const PAGE_SIZE = 25;
  const [tracks, setTracks] = useState([]);
  const [tracksTotal, setTracksTotal] = useState(0);
  const [tracksOffset, setTracksOffset] = useState(0);
  const [search, setSearch] = useState('');
  const [appliedSearch, setAppliedSearch] = useState('');
  const [minPop, setMinPop] = useState('');
  const [explicitFilter, setExplicitFilter] = useState('');
  const [sortTracks, setSortTracks] = useState('popularity_desc');
  const [tracksLoading, setTracksLoading] = useState(false);
  const [tracksError, setTracksError] = useState('');
  const [tracksSuccess, setTracksSuccess] = useState('');
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const formRef = useRef(null);

  // --- Stan Analityki ---
  const [selectedQueryId, setSelectedQueryId] = useState(QUERIES[0].id);
  const [queryParams, setQueryParams] = useState(() => buildDefaults(QUERIES[0], null));
  const [results, setResults] = useState([]);
  const [analyticsLoading, setAnalyticsLoading] = useState(false);
  const [analyticsError, setAnalyticsError] = useState('');
  const [hasRun, setHasRun] = useState(false);

  const selectedQuery = QUERIES.find((q) => q.id === selectedQueryId);

  // Pobierz słowniki i podstawowe statystyki hurtowni
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [fRes, hRes] = await Promise.all([
          fetch(`${API_URL}/api/filters`),
          fetch(`${API_URL}/api/health`),
        ]);
        if (!fRes.ok) throw new Error(`HTTP ${fRes.status}`);
        const fData = await fRes.json();
        if (!cancelled) setFilters(fData);
        if (hRes.ok) {
          const hData = await hRes.json();
          if (!cancelled) setHealth(hData);
        }
      } catch (e) {
        if (!cancelled) {
          setFiltersError(
            `Nie udało się pobrać słowników z backendu (${e.message}). Upewnij się, że API działa pod ${API_URL}.`
          );
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const executeQuery = useCallback(async (query, paramsObj) => {
    setAnalyticsLoading(true);
    setAnalyticsError('');
    try {
      const sp = new URLSearchParams();
      query.params.forEach((p) => {
        const val = paramsObj[p.name];
        if (val !== '' && val !== null && val !== undefined) {
          sp.set(p.name, val);
        }
      });
      const res = await fetch(`${API_URL}${query.endpoint}?${sp}`);
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        throw new Error(data?.error || `Błąd HTTP ${res.status}`);
      }
      setResults(Array.isArray(data) ? data : []);
      setHasRun(true);
    } catch (e) {
      setAnalyticsError(`Błąd zapytania: ${e.message}`);
      setResults([]);
    } finally {
      setAnalyticsLoading(false);
    }
  }, []);

  // Automatyczne pierwsze uruchomienie zakładki analitycznej (bez synchronicznego setState)
  useEffect(() => {
    if (tab !== 'analytics' || hasRun) return;
    let cancelled = false;
    const sp = new URLSearchParams();
    selectedQuery.params.forEach((p) => {
      const val = queryParams[p.name];
      if (val !== '' && val !== null && val !== undefined) {
        sp.set(p.name, val);
      }
    });
    fetch(`${API_URL}${selectedQuery.endpoint}?${sp}`)
      .then(async (res) => {
        const data = await res.json().catch(() => null);
        if (!res.ok) throw new Error(data?.error || `Błąd HTTP ${res.status}`);
        return data;
      })
      .then((data) => {
        if (!cancelled) {
          setResults(Array.isArray(data) ? data : []);
          setHasRun(true);
        }
      })
      .catch((e) => {
        if (!cancelled) {
          setAnalyticsError(`Błąd zapytania: ${e.message}`);
          setResults([]);
          setHasRun(true);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [tab, hasRun, selectedQuery, queryParams]);

  const handleSelectQuery = (id) => {
    const q = QUERIES.find((item) => item.id === id);
    const defaults = buildDefaults(q, filters);
    setSelectedQueryId(id);
    setQueryParams(defaults);
    setResults([]);
    setAnalyticsError('');
    executeQuery(q, defaults);
  };

  const handleRunQuery = (e) => {
    e.preventDefault();
    executeQuery(selectedQuery, queryParams);
  };

  // --- CRUD logic ---
  const fetchTracksData = useCallback(async () => {
    const sp = new URLSearchParams({
      limit: String(PAGE_SIZE),
      offset: String(tracksOffset),
      sort: sortTracks,
    });
    if (appliedSearch.trim()) sp.set('search', appliedSearch.trim());
    if (minPop !== '') sp.set('min_popularity', minPop);
    if (explicitFilter) sp.set('explicit', explicitFilter);
    const res = await fetch(`${API_URL}/api/tracks?${sp}`);
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new Error(data?.error || `Błąd HTTP ${res.status}`);
    if (Array.isArray(data)) {
      return { items: data, total: data.length };
    }
    return { items: data.items || [], total: data.total ?? 0 };
  }, [tracksOffset, appliedSearch, minPop, explicitFilter, sortTracks]);

  const loadTracks = useCallback(async () => {
    setTracksLoading(true);
    setTracksError('');
    try {
      const result = await fetchTracksData();
      setTracks(result.items);
      setTracksTotal(result.total);
    } catch (e) {
      setTracksError(`Nie udało się pobrać utworów: ${e.message}`);
    } finally {
      setTracksLoading(false);
    }
  }, [fetchTracksData]);

  useEffect(() => {
    if (tab !== 'tracks') return;
    let cancelled = false;
    fetchTracksData()
      .then((result) => {
        if (!cancelled) {
          setTracks(result.items);
          setTracksTotal(result.total);
          setTracksError('');
        }
      })
      .catch((e) => {
        if (!cancelled) {
          setTracksError(`Nie udało się pobrać utworów: ${e.message}`);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [tab, fetchTracksData]);

  const handleApplyTrackFilters = (e) => {
    e.preventDefault();
    setTracksOffset(0);
    setAppliedSearch(search);
  };

  const handleSaveTrack = async (e) => {
    e.preventDefault();
    setTracksError('');
    setTracksSuccess('');
    const payload = {
      track_name: form.track_name.trim(),
      popularity: form.popularity === '' ? 50 : Number(form.popularity),
      duration_ms: form.duration_ms === '' ? 180000 : Number(form.duration_ms),
      explicit: Boolean(form.explicit),
      danceability: form.danceability === '' ? null : Number(form.danceability),
      energy: form.energy === '' ? null : Number(form.energy),
      valence: form.valence === '' ? null : Number(form.valence),
      tempo: form.tempo === '' ? null : Number(form.tempo),
    };

    try {
      const url = editingId ? `${API_URL}/api/tracks/${editingId}` : `${API_URL}/api/tracks`;
      const method = editingId ? 'PUT' : 'POST';
      const res = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) throw new Error(data?.error || `Błąd HTTP ${res.status}`);
      setTracksSuccess(
        editingId
          ? `Zaktualizowano utwór #${editingId} („${payload.track_name}”).`
          : `Dodano nowy utwór #${data?.track_id ?? ''} („${payload.track_name}”).`
      );
      setEditingId(null);
      setForm(EMPTY_FORM);
      loadTracks();
    } catch (e) {
      setTracksError(`Błąd zapisu: ${e.message}`);
    }
  };

  const handleEdit = (t) => {
    setTracksError('');
    setTracksSuccess('');
    setEditingId(t.track_id);
    setForm({
      track_name: t.track_name || '',
      popularity: t.popularity ?? 50,
      duration_ms: t.duration_ms ?? 180000,
      explicit: Boolean(t.explicit),
      danceability: t.danceability ?? '',
      energy: t.energy ?? '',
      valence: t.valence ?? '',
      tempo: t.tempo ?? '',
    });
    formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const handleDelete = async (t) => {
    if (!window.confirm(`Usunąć utwór #${t.track_id} („${t.track_name}”)?`)) return;
    setTracksError('');
    setTracksSuccess('');
    try {
      const res = await fetch(`${API_URL}/api/tracks/${t.track_id}`, { method: 'DELETE' });
      const data = await res.json().catch(() => null);
      if (!res.ok) throw new Error(data?.error || `Błąd HTTP ${res.status}`);
      setTracksSuccess(`Usunięto utwór #${t.track_id}.`);
      loadTracks();
    } catch (e) {
      setTracksError(e.message);
    }
  };

  // Kolumny i statystyki KPI dla bieżącego wyniku
  const columns = useMemo(() => {
    if (results.length === 0) return [];
    return Object.keys(results[0]).filter((c) => !HIDDEN_COLS.has(c));
  }, [results]);

  const maxPerCol = useMemo(() => {
    const m = {};
    Object.keys(BAR_COLS).forEach((col) => {
      if (!columns.includes(col)) return;
      if (PCT_COLS.has(col)) {
        m[col] = 100;
      } else if (DECIMAL_01_COLS.has(col)) {
        m[col] = 1;
      } else {
        let mx = 0;
        results.forEach((r) => {
          if (selectedQueryId === 'streams-rollup' && r.level === 'Suma całkowita') return;
          const v = Number(r[col]);
          if (!Number.isNaN(v) && v > mx) mx = v;
        });
        m[col] = mx || 1;
      }
    });
    return m;
  }, [results, columns, selectedQueryId]);

  const kpis = useMemo(() => {
    if (results.length === 0) return [];
    const list = [{ label: 'Zwrócone wiersze', value: nfInt.format(results.length) }];

    if (selectedQueryId === 'streams-rollup') {
      const totalRow = results.find((r) => r.level === 'Suma całkowita');
      const months = results.filter((r) => r.level === 'Miesiąc');
      if (totalRow?.total_streams != null) {
        list.push({ label: 'Łączne streamy', value: nfInt.format(totalRow.total_streams) });
      } else if (totalRow?.entries != null) {
        list.push({ label: 'Łączne wpisy', value: nfInt.format(totalRow.entries) });
      }
      if (months.length > 0) {
        const bestMonth = months.reduce((a, b) =>
          Number(b.total_streams ?? b.entries) > Number(a.total_streams ?? a.entries) ? b : a
        );
        list.push({
          label: 'Najmocniejszy miesiąc',
          value: bestMonth.period,
          sub:
            bestMonth.total_streams != null
              ? nfInt.format(bestMonth.total_streams)
              : `${nfInt.format(bestMonth.entries)} wpisów`,
        });
      }
      return list;
    }

    const first = results[0];
    const nameKey =
      first.track_name !== undefined
        ? 'track_name'
        : first.artist_name !== undefined
          ? 'artist_name'
          : first.genre_name !== undefined
            ? 'genre_name'
            : first.region_name !== undefined
              ? 'region_name'
              : first.dimension_value !== undefined
                ? 'dimension_value'
                : null;
    if (nameKey) {
      list.push({ label: 'Lider zestawienia', value: String(first[nameKey]) });
    }

    const streamCol = ['total_streams', 'genre_streams', 'local_streams', 'total'].find((c) =>
      columns.includes(c)
    );
    if (streamCol) {
      const sum = results.reduce((acc, r) => acc + (Number(r[streamCol]) || 0), 0);
      if (sum > 0) {
        list.push({
          label: streamCol === 'total' && queryParams.metric !== 'streams' ? 'Suma miary' : 'Suma w wynikach',
          value: nfInt.format(sum),
        });
      }
    }

    if (columns.includes('genre_share_pct')) {
      list.push({
        label: 'Maks. udział w rynku',
        value: `${nfDec.format(Number(first.genre_share_pct || 0))}%`,
        sub: first.region_name,
      });
    } else if (columns.includes('explicit_share_pct')) {
      const avgShare =
        results.reduce((acc, r) => acc + (Number(r.explicit_share_pct) || 0), 0) /
        results.length;
      list.push({
        label: 'Śr. udział Explicit',
        value: `${nfDec.format(avgShare)}%`,
      });
    } else if (columns.includes('avg_position')) {
      const vals = results.map((r) => Number(r.avg_position)).filter((n) => !Number.isNaN(n));
      if (vals.length > 0) {
        const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
        list.push({ label: 'Średnia pozycja', value: nfDec.format(avg) });
      }
    } else if (columns.includes('pos_advantage') && first.pos_advantage != null) {
      list.push({
        label: 'Maks. przewaga nad Global',
        value: `+${nfDec.format(Number(first.pos_advantage))} m.`,
      });
    }

    return list;
  }, [results, columns, selectedQueryId, queryParams.metric]);

  const renderParamInput = (p) => {
    const val = queryParams[p.name] ?? '';
    const onChange = (e) => setQueryParams({ ...queryParams, [p.name]: e.target.value });

    if (p.type === 'market' || p.type === 'market_optional' || p.type === 'market_no_global') {
      const list =
        p.type === 'market_no_global'
          ? filters.markets.filter((m) => m.market_type !== 'global')
          : filters.markets;
      const fallback =
        list.length > 0
          ? list
          : [
              { region_code: 'Global', region_name: 'Global', market_type: 'global' },
              { region_code: 'Poland', region_name: 'Poland', market_type: 'country' },
            ];
      return (
        <select value={val} onChange={onChange}>
          {p.type === 'market_optional' && (
            <option value="">Wszystkie kraje (bez Global)</option>
          )}
          {fallback.map((m) => (
            <option key={m.region_code} value={m.region_code}>
              {m.market_type === 'global' ? '🌍 Global (świat)' : m.region_name}
            </option>
          ))}
        </select>
      );
    }

    if (p.type === 'chart') {
      const list =
        filters.charts.length > 0
          ? filters.charts
          : [
              { chart_name: 'top200' },
              { chart_name: 'viral50' },
            ];
      return (
        <select value={val} onChange={onChange}>
          {list.map((c) => (
            <option key={c.chart_name} value={c.chart_name}>
              {CHART_LABELS[c.chart_name] || c.chart_name}
            </option>
          ))}
        </select>
      );
    }

    if (p.type === 'year' || p.type === 'year_optional') {
      const list = filters.years.length > 0 ? filters.years : [2021];
      return (
        <select value={val} onChange={onChange}>
          {p.type === 'year_optional' && <option value="">Wszystkie lata</option>}
          {list.map((y) => (
            <option key={y} value={String(y)}>
              {y}
            </option>
          ))}
        </select>
      );
    }

    if (p.type === 'month') {
      return (
        <select value={val} onChange={onChange}>
          {MONTH_NAMES.map((m) => (
            <option key={m.value} value={m.value}>
              {m.label}
            </option>
          ))}
        </select>
      );
    }

    if (p.type === 'genre' || p.type === 'genre_optional') {
      const list =
        filters.genres.length > 0 ? filters.genres : [{ genre_name: 'pop' }];
      return (
        <select value={val} onChange={onChange}>
          {p.type === 'genre_optional' && <option value="">Wszystkie gatunki</option>}
          {list.map((g) => (
            <option key={g.genre_name} value={g.genre_name}>
              {g.genre_name}
            </option>
          ))}
        </select>
      );
    }

    if (p.type === 'trend_optional') {
      const list =
        filters.trends.length > 0
          ? filters.trends
          : Object.keys(TREND_LABELS).map((t) => ({ trend_name: t }));
      return (
        <select value={val} onChange={onChange}>
          <option value="">Wszystkie trendy</option>
          {list.map((t) => (
            <option key={t.trend_name} value={t.trend_name}>
              {TREND_LABELS[t.trend_name] || t.trend_name}
            </option>
          ))}
        </select>
      );
    }

    if (p.type === 'select') {
      return (
        <select value={val} onChange={onChange}>
          {p.options.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      );
    }

    return <input type={p.type} value={val} onChange={onChange} />;
  };

  const renderCell = (row, col) => {
    const val = row[col];

    if (col === 'level') {
      const cls =
        val === 'Suma całkowita'
          ? 'green'
          : val === 'Rok'
            ? 'blue'
            : val === 'Kwartał'
              ? 'amber'
              : '';
      return <span className={`badge ${cls}`}>{val}</span>;
    }

    if (col === 'peak_quarter') {
      return <span className="badge green">{val}</span>;
    }

    if (col === 'q4_vs_q1_pct' || col === 'momentum_score' || col === 'pos_advantage') {
      const num = Number(val);
      if (val === null || val === undefined || Number.isNaN(num)) return '-';
      const cls = num > 0 ? 'positive' : num < 0 ? 'negative' : '';
      return <span className={cls}>{formatValue(col, val)}</span>;
    }

    if (col in BAR_COLS && val !== null && val !== undefined && !Number.isNaN(Number(val))) {
      const hideBar =
        selectedQueryId === 'streams-rollup' && row.level === 'Suma całkowita';
      const num = Number(val);
      const pct = Math.max(0, Math.min(100, (num / (maxPerCol[col] || 1)) * 100));
      return (
        <div className="bar-cell-inner">
          <span>{formatValue(col, val)}</span>
          {!hideBar && num > 0 && (
            <div className="mini-bar-track">
              <div
                className={`mini-bar-fill ${BAR_COLS[col]}`}
                style={{ width: `${pct}%` }}
              />
            </div>
          )}
        </div>
      );
    }

    return formatValue(col, val);
  };

  const totalPages = Math.max(1, Math.ceil(tracksTotal / PAGE_SIZE));
  const currentPage = Math.floor(tracksOffset / PAGE_SIZE) + 1;

  return (
    <div className="container">
      <header className="header">
        <div className="brand">
          <h1>Spotify Data Warehouse</h1>
          {health && (
            <div className="stats-row">
              <span className="stat-pill">
                {nfInt.format(health.fact_rows)} faktów
              </span>
              <span className="stat-pill">
                {nfInt.format(health.tracks_count)} utworów
              </span>
              <span className="stat-pill">
                {nfInt.format(health.markets_count)} rynków
              </span>
              <span className="stat-pill">
                {nfInt.format(health.genres_count)} gatunków
              </span>
              {health.min_year && health.max_year && (
                <span className="stat-pill">
                  {health.min_year === health.max_year
                    ? `rok ${health.min_year}`
                    : `lata ${health.min_year}–${health.max_year}`}
                </span>
              )}
            </div>
          )}
        </div>

        <nav className="nav">
          <button
            className={tab === 'analytics' ? 'active' : ''}
            onClick={() => setTab('analytics')}
          >
            Analityka OLAP (8 zapytań)
          </button>
          <button
            className={tab === 'tracks' ? 'active' : ''}
            onClick={() => setTab('tracks')}
          >
            Utwory (CRUD)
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
            Metabase ↗
          </a>
        </nav>
      </header>

      {filtersError && <div className="alert error">{filtersError}</div>}

      {/* ================= ANALITYKA OLAP ================= */}
      {tab === 'analytics' && (
        <section>
          <div className="section-head">
            <h2>Zapytania analityczne OLAP</h2>
            <span className="muted" style={{ fontSize: 13 }}>
              Pełna parametryzacja SQL • listy rozwijane pobierane z bazy PostgreSQL
            </span>
          </div>

          <div className="query-grid">
            {QUERIES.map((q) => (
              <button
                key={q.id}
                type="button"
                className={`query-card ${selectedQueryId === q.id ? 'selected' : ''}`}
                onClick={() => handleSelectQuery(q.id)}
              >
                <div className="olap-badges">
                  {q.badges.map((b) => (
                    <span
                      key={b}
                      className={`badge ${selectedQueryId === q.id ? 'green' : ''}`}
                    >
                      {b}
                    </span>
                  ))}
                </div>
                <div className="query-card-title">{q.title}</div>
                <div className="query-card-desc">{q.description}</div>
              </button>
            ))}
          </div>

          <div className="card">
            <div className="card-title">{selectedQuery.title}</div>
            <form className="form-grid" onSubmit={handleRunQuery}>
              {selectedQuery.params.map((p) => (
                <label key={p.name}>
                  {p.label}
                  {renderParamInput(p)}
                </label>
              ))}
              <div className="form-actions">
                <button type="submit" disabled={analyticsLoading}>
                  {analyticsLoading ? 'Ładowanie...' : 'Wykonaj zapytanie'}
                </button>
              </div>
            </form>
          </div>

          {queryParams.chart === 'viral50' && (
            <div className="alert info">
              Lista <strong>Viral 50</strong> w danych źródłowych Spotify nie zawiera liczby odtworzeń (<code>streams</code> = NULL) — rankingi opierają się na liczbie wpisów i pozycjach.
            </div>
          )}

          {selectedQueryId === 'audio-profile' && queryParams.group_by === 'market' && queryParams.region && (
            <div className="alert info">
              Przy grupowaniu po wymiarze <strong>Kraj / Rynek</strong> filtr pojedynczego kraju jest ignorowany, aby umożliwić porównanie między rynkami (bez Global).
            </div>
          )}

          {analyticsError && <div className="alert error">{analyticsError}</div>}

          {!analyticsLoading && results.length > 0 && (
            <>
              <div className="kpi-grid">
                {kpis.map((k) => (
                  <div className="kpi-card" key={k.label}>
                    <div className="kpi-label">{k.label}</div>
                    <div className="kpi-value">{k.value}</div>
                    {k.sub && <div className="kpi-sub">{k.sub}</div>}
                  </div>
                ))}
              </div>

              <div className="query-note">
                <span>
                  Wyświetlono <strong>{results.length}</strong> wierszy.
                </span>
                <button
                  type="button"
                  className="secondary small"
                  onClick={() =>
                    exportToCsv(`spotify_${selectedQuery.id}.csv`, results, columns)
                  }
                >
                  Eksportuj CSV ↓
                </button>
              </div>

              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th className="num">#</th>
                      {columns.map((col) => (
                        <th key={col} className={NUMERIC_COLS.has(col) ? 'num' : ''}>
                          {COLUMN_LABELS[col] || col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {results.map((row, idx) => {
                      const rowCls =
                        selectedQueryId === 'streams-rollup'
                          ? row.level === 'Suma całkowita'
                            ? 'row-total'
                            : row.level === 'Rok'
                              ? 'row-year'
                              : row.level === 'Kwartał'
                                ? 'row-quarter'
                                : ''
                          : '';
                      return (
                        <tr key={idx} className={rowCls}>
                          <td className="num muted">{idx + 1}</td>
                          {columns.map((col) => (
                            <td
                              key={col}
                              className={`${NUMERIC_COLS.has(col) ? 'num' : ''} ${
                                col in BAR_COLS ? 'bar-cell' : ''
                              }`}
                            >
                              {renderCell(row, col)}
                            </td>
                          ))}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}

          {!analyticsLoading && hasRun && results.length === 0 && !analyticsError && (
            <div className="card">
              <p className="muted">
                Brak wyników dla wybranych parametrów. Spróbuj zmienić region, gatunek lub zakres miesięcy.
              </p>
            </div>
          )}
        </section>
      )}

      {/* ================= CRUD UTWORÓW ================= */}
      {tab === 'tracks' && (
        <section>
          <h2>Zarządzanie utworami (dim_track)</h2>

          <form className="card" ref={formRef} onSubmit={handleSaveTrack}>
            <div className="card-title">
              {editingId ? `Edycja utworu #${editingId}` : 'Dodaj nowy utwór'}
            </div>
            <div className="form-grid">
              <label>
                Nazwa utworu *
                <input
                  type="text"
                  placeholder="np. Blinding Lights"
                  value={form.track_name}
                  onChange={(e) => setForm({ ...form, track_name: e.target.value })}
                  required
                />
              </label>
              <label>
                Popularność (0–100)
                <input
                  type="number"
                  min="0"
                  max="100"
                  value={form.popularity}
                  onChange={(e) => setForm({ ...form, popularity: e.target.value })}
                />
              </label>
              <label>
                Czas trwania (ms)
                <input
                  type="number"
                  min="1000"
                  max="3600000"
                  value={form.duration_ms}
                  onChange={(e) => setForm({ ...form, duration_ms: e.target.value })}
                />
              </label>
              <label>
                Danceability (0–1)
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  max="1"
                  placeholder="opcjonalnie"
                  value={form.danceability}
                  onChange={(e) => setForm({ ...form, danceability: e.target.value })}
                />
              </label>
              <label>
                Energy (0–1)
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  max="1"
                  placeholder="opcjonalnie"
                  value={form.energy}
                  onChange={(e) => setForm({ ...form, energy: e.target.value })}
                />
              </label>
              <label>
                Valence (0–1)
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  max="1"
                  placeholder="opcjonalnie"
                  value={form.valence}
                  onChange={(e) => setForm({ ...form, valence: e.target.value })}
                />
              </label>
              <label>
                Tempo (BPM)
                <input
                  type="number"
                  step="0.1"
                  min="1"
                  max="300"
                  placeholder="opcjonalnie"
                  value={form.tempo}
                  onChange={(e) => setForm({ ...form, tempo: e.target.value })}
                />
              </label>
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={form.explicit}
                  onChange={(e) => setForm({ ...form, explicit: e.target.checked })}
                />
                Utwór Explicit
              </label>
              <div className="form-actions">
                <button type="submit">
                  {editingId ? 'Zapisz zmiany' : 'Dodaj utwór'}
                </button>
                {editingId && (
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => {
                      setEditingId(null);
                      setForm(EMPTY_FORM);
                    }}
                  >
                    Anuluj
                  </button>
                )}
              </div>
            </div>
          </form>

          <form className="filters-grid" onSubmit={handleApplyTrackFilters}>
            <label className="filter-label">
              Szukaj po tytule lub artyście
              <input
                type="text"
                placeholder="np. Dua Lipa, love, Sanah..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </label>
            <label className="filter-label">
              Min. popularność
              <input
                type="number"
                placeholder="0–100"
                min="0"
                max="100"
                value={minPop}
                onChange={(e) => {
                  setMinPop(e.target.value);
                  setTracksOffset(0);
                }}
              />
            </label>
            <label className="filter-label">
              Explicit
              <select
                value={explicitFilter}
                onChange={(e) => {
                  setExplicitFilter(e.target.value);
                  setTracksOffset(0);
                }}
              >
                <option value="">Wszystkie</option>
                <option value="true">Tylko Explicit</option>
                <option value="false">Tylko Clean</option>
              </select>
            </label>
            <label className="filter-label">
              Sortowanie
              <select
                value={sortTracks}
                onChange={(e) => {
                  setSortTracks(e.target.value);
                  setTracksOffset(0);
                }}
              >
                <option value="popularity_desc">Najpopularniejsze</option>
                <option value="popularity_asc">Najmniej popularne</option>
                <option value="name_asc">Tytuł A–Z</option>
                <option value="id_desc">Ostatnio dodane (ID ↓)</option>
              </select>
            </label>
            <button type="submit">Szukaj</button>
          </form>

          {tracksError && <div className="alert error">{tracksError}</div>}
          {tracksSuccess && <div className="alert success">{tracksSuccess}</div>}

          {tracksLoading ? (
            <p className="muted">Ładowanie utworów...</p>
          ) : tracks.length === 0 ? (
            <div className="card">
              <p className="muted">Brak utworów spełniających kryteria wyszukiwania.</p>
            </div>
          ) : (
            <>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th className="num">ID</th>
                      <th>Utwór / Artysta</th>
                      <th>Album</th>
                      <th>Gatunki</th>
                      <th className="num">Pop.</th>
                      <th className="num">Czas</th>
                      <th>Explicit</th>
                      <th className="num">Dance</th>
                      <th className="num">Energy</th>
                      <th className="num">Valence</th>
                      <th>Akcje</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tracks.map((t) => (
                      <tr key={t.track_id}>
                        <td className="num muted">{t.track_id}</td>
                        <td>
                          <strong>{t.track_name}</strong>
                          {t.artists && <div className="subtext">{t.artists}</div>}
                        </td>
                        <td>{t.album_name || '-'}</td>
                        <td>
                          <span className="subtext">{t.genres || '-'}</span>
                        </td>
                        <td className="num">{t.popularity ?? '-'}</td>
                        <td className="num">{formatMs(t.duration_ms)}</td>
                        <td>
                          <span className={`badge ${t.explicit ? 'red' : 'green'}`}>
                            {t.explicit ? 'Explicit' : 'Clean'}
                          </span>
                        </td>
                        <td className="num">
                          {t.danceability != null ? Number(t.danceability).toFixed(2) : '-'}
                        </td>
                        <td className="num">
                          {t.energy != null ? Number(t.energy).toFixed(2) : '-'}
                        </td>
                        <td className="num">
                          {t.valence != null ? Number(t.valence).toFixed(2) : '-'}
                        </td>
                        <td>
                          <div className="actions">
                            <button
                              type="button"
                              className="secondary small"
                              onClick={() => handleEdit(t)}
                            >
                              Edytuj
                            </button>
                            <button
                              type="button"
                              className="danger small"
                              onClick={() => handleDelete(t)}
                            >
                              Usuń
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="pagination">
                <span>
                  Strona <strong>{currentPage}</strong> z <strong>{totalPages}</strong> (łącznie{' '}
                  <strong>{nfInt.format(tracksTotal)}</strong> utworów)
                </span>
                <div className="actions">
                  <button
                    type="button"
                    className="secondary small"
                    disabled={tracksOffset === 0}
                    onClick={() => setTracksOffset(Math.max(0, tracksOffset - PAGE_SIZE))}
                  >
                    ← Poprzednia
                  </button>
                  <button
                    type="button"
                    className="secondary small"
                    disabled={tracksOffset + PAGE_SIZE >= tracksTotal}
                    onClick={() => setTracksOffset(tracksOffset + PAGE_SIZE)}
                  >
                    Następna →
                  </button>
                </div>
              </div>
            </>
          )}
        </section>
      )}

      {/* ================= DASHBOARD BI ================= */}
      {tab === 'bi' && (
        <section>
          <div className="section-head">
            <h2>Dashboard BI (Metabase)</h2>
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
            />
          </div>
        </section>
      )}
    </div>
  );
}

export default App;
