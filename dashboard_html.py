"""
FootyAnalytics Indonesia: Liga 1 & Liga 2 Tactical Hub (4-Tab Integrated SPA)
Served directly by FastAPI on GET / with client-side fetch() to:
  - /api/health
  - /api/indonesia/matches
  - /api/indonesia/matches/{match_id}/analysis
  - /api/indonesia/matches/ingest
  - /api/indonesia/scouting/u23
  - /api/indonesia/tactics/opposition/{team_id}
  - /api/indonesia/teams
  - /api/indonesia/simulate
  - /api/predictions/{match_id}
  - WS /ws/live-match
"""

DASHBOARD_HTML = r"""<!doctype html>
<html lang="id">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <title>FootyAnalytics Indonesia — BRI Super League 2026/27 Tactical Hub</title>
  <meta name="description" content="Platform analitik sepak bola Indonesia (BRI Super League 2026/27): Proyeksi Dixon-Coles + Kompensasi Jarak Tempuh, Rekomendasi Taktis Otomatis, Scouting U-23, Matriks Kerentanan Menit Akhir TSG PT LIB, & Auto-Tracker." />
  <meta name="theme-color" content="#c2362b" />
  <meta name="mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
  <meta name="apple-mobile-web-app-title" content="FootyIDN" />
  <link rel="manifest" href="/manifest.webmanifest" />
  <link rel="icon" type="image/png" sizes="192x192" href="/static/icons/icon-192.png" />
  <link rel="apple-touch-icon" href="/static/icons/icon-192.png" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&family=Space+Grotesk:wght@600;700&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg-canvas: #f5f4ef;
      --bg-surface: #ffffff;
      --bg-subtle: #efede6;
      --bg-elevated: #faf9f6;
      --bg-ink: #141a21;
      --border: #e3e0d6;
      --border-strong: #c9c4b5;
      --text: #141a21;
      --text-2: #4e5b68;
      --text-3: #76828e;
      --on-ink: #f7f6f2;
      --emerald: #0e7a52;
      --emerald-soft: #e6f4ee;
      --emerald-deep: #09593b;
      --cobalt: #1a5a9e;
      --cobalt-soft: #e7f0fa;
      --ochre: #b77207;
      --ochre-soft: #fcf2df;
      --crimson: #c2362b;
      --crimson-soft: #fbeae8;
      --font-display: 'Space Grotesk', system-ui, -apple-system, sans-serif;
      --font-sans: 'Inter', system-ui, -apple-system, sans-serif;
      --font-mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
      --shadow: 0 1px 2px rgba(20,26,33,0.04), 0 4px 14px rgba(20,26,33,0.035);
    }
    *, *::before, *::after { box-sizing: border-box; }
    html, body { margin:0; padding:0; background:var(--bg-canvas); color:var(--text); font-family:var(--font-sans); font-size:14px; line-height:1.5; -webkit-font-smoothing:antialiased; }
    .mono { font-family:var(--font-mono); font-variant-numeric:tabular-nums; }

    .topbar { position:sticky; top:0; z-index:40; background:rgba(255,255,255,0.96); backdrop-filter:blur(10px); border-bottom:1px solid var(--border); }
    .topbar-inner { max-width:1400px; margin:0 auto; padding:8px 22px; display:flex; align-items:center; justify-content:space-between; gap:14px; flex-wrap:wrap; }
    .brand { display:flex; align-items:center; gap:10px; }
    .brand-mark { width:34px; height:34px; border-radius:8px; background:var(--crimson); color:#fff; display:grid; place-items:center; font-family:var(--font-display); font-weight:700; font-size:13px; }
    .brand-title { font-family:var(--font-display); font-weight:700; font-size:15.5px; letter-spacing:-0.03em; line-height:1.15; }
    .brand-sub { font-size:11px; color:var(--text-3); font-weight:500; }

    .nav-tabs { display:flex; gap:4px; background:var(--bg-subtle); padding:4px; border-radius:10px; overflow-x:auto; }
    .nav-tab { border:none; background:transparent; color:var(--text-2); padding:7px 12px; border-radius:7px; font-family:var(--font-sans); font-size:12.5px; font-weight:600; cursor:pointer; white-space:nowrap; transition:all 130ms ease; }
    .nav-tab:hover { color:var(--text); }
    .nav-tab.active { background:var(--bg-surface); color:var(--text); box-shadow:0 1px 3px rgba(20,26,33,0.09); }

    .status-cluster { display:flex; align-items:center; gap:10px; font-size:12px; }
    .model-meta { padding:4px 9px; border-radius:6px; background:var(--bg-elevated); border:1px solid var(--border); font-family:var(--font-mono); font-size:11px; color:var(--text-2); }
    .ws-dot { width:8px; height:8px; border-radius:999px; display:inline-block; background:var(--text-3); margin-right:5px; }
    .ws-dot.on { background:var(--emerald); }
    .ws-dot.off { background:var(--crimson); }

    .container { max-width:1400px; margin:0 auto; padding:22px 22px 56px; }
    .view-panel { display:none; }
    .view-panel.active { display:block; }
    .page-head { display:flex; align-items:flex-end; justify-content:space-between; flex-wrap:wrap; gap:14px; margin-bottom:18px; }
    .page-head h1 { margin:0; font-family:var(--font-display); font-size:24px; font-weight:700; letter-spacing:-0.03em; line-height:1.15; }
    .page-head p { margin:4px 0 0; color:var(--text-2); font-size:13.5px; }

    .sheet { background:var(--bg-surface); border:1px solid var(--border); border-radius:14px; box-shadow:var(--shadow); overflow:hidden; }
    .sheet-head { padding:14px 20px; border-bottom:1px solid var(--border); display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; }
    .sheet-title { margin:0; font-family:var(--font-display); font-size:15.5px; font-weight:700; letter-spacing:-0.02em; }
    .sheet-sub { font-size:12px; color:var(--text-3); margin-top:2px; }
    .sheet-body { padding:18px 20px; }

    .live-box { background:var(--bg-ink); color:var(--on-ink); border-radius:14px; padding:18px 22px; margin-bottom:20px; box-shadow:0 6px 22px rgba(20,26,33,0.1); }
    .live-top { display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px; padding-bottom:12px; border-bottom:1px solid rgba(255,255,255,0.1); }
    .live-label { font-family:var(--font-mono); font-size:11.5px; font-weight:600; letter-spacing:0.04em; text-transform:uppercase; color:#6ee7b7; }
    .ctrl-btn, .ctrl-sel { height:30px; padding:0 10px; border-radius:6px; border:1px solid rgba(255,255,255,0.18); background:rgba(255,255,255,0.08); color:var(--on-ink); font-size:12px; font-weight:600; cursor:pointer; }
    .ctrl-sel option { color:var(--text); background:var(--bg-surface); }
    .ctrl-btn.active { background:var(--emerald); border-color:var(--emerald); color:#fff; }
    .live-grid { display:grid; grid-template-columns:1.35fr 1fr; gap:20px; margin-top:14px; align-items:start; }
    .scoreboard { display:grid; grid-template-columns:1fr auto 1fr; align-items:center; gap:12px; padding:13px 16px; border-radius:10px; background:rgba(255,255,255,0.05); }
    .sb-digits { font-family:var(--font-mono); font-size:32px; font-weight:700; line-height:1; }
    .sb-clock { display:inline-block; margin-top:5px; padding:2px 9px; border-radius:999px; background:rgba(110,231,183,0.18); color:#6ee7b7; font-family:var(--font-mono); font-size:12px; font-weight:600; }

    .prob-track { height:11px; border-radius:6px; overflow:hidden; display:flex; gap:2px; background:var(--bg-subtle); }
    .prob-track.dark { height:12px; background:rgba(255,255,255,0.12); }
    .prob-seg { height:100%; transition:width 420ms cubic-bezier(0.22,1,0.36,1); }
    .prob-seg.h { background:var(--emerald); }
    .prob-seg.d { background:var(--ochre); }
    .prob-seg.a { background:var(--cobalt); }
    .prob-meta { display:flex; justify-content:space-between; font-family:var(--font-mono); font-size:11.5px; margin-top:5px; }

    .split { display:grid; grid-template-columns:1.4fr 1fr; gap:20px; align-items:start; }
    .split-eq { display:grid; grid-template-columns:1fr 1fr; gap:20px; align-items:start; }
    .kpi-grid { display:grid; grid-template-columns:repeat(4, 1fr); gap:14px; margin-bottom:18px; }
    .kpi { background:var(--bg-surface); border:1px solid var(--border); border-radius:10px; padding:14px 16px; box-shadow:var(--shadow); }
    .kpi-k { font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:0.04em; color:var(--text-3); }
    .kpi-v { font-family:var(--font-mono); font-size:22px; font-weight:700; margin-top:4px; line-height:1.15; }
    .kpi-s { font-size:12px; color:var(--text-2); margin-top:4px; }

    .pills { display:flex; gap:6px; flex-wrap:wrap; }
    .pill { padding:5px 11px; border-radius:999px; border:1px solid var(--border); background:var(--bg-surface); color:var(--text-2); font-size:12px; font-weight:600; cursor:pointer; }
    .pill.active { background:var(--bg-ink); border-color:var(--bg-ink); color:var(--on-ink); }

    .club-badge { display:inline-flex; align-items:center; justify-content:center; min-width:36px; padding:2px 6px; border-radius:5px; background:var(--bg-ink); color:var(--on-ink); font-family:var(--font-mono); font-size:10.5px; font-weight:700; }
    .fixture-row { padding:14px 20px; border-bottom:1px solid var(--border); transition:background 110ms ease; }
    .fixture-row:last-child { border-bottom:none; }
    .fixture-row:hover { background:var(--bg-elevated); }
    .fixture-row.selected { background:#eef6f2; }
    .fixture-top { display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; font-size:11.5px; color:var(--text-3); margin-bottom:7px; }
    .fixture-teams { display:grid; grid-template-columns:1fr auto 1fr; align-items:center; gap:10px; margin-bottom:8px; font-weight:600; cursor:pointer; }
    .fixture-score { font-family:var(--font-mono); font-weight:700; padding:2px 10px; border-radius:6px; background:var(--bg-subtle); }

    .tag { display:inline-block; font-size:11px; font-weight:600; padding:2px 8px; border-radius:999px; }
    .tag.emerald { background:var(--emerald-soft); color:var(--emerald-deep); }
    .tag.cobalt { background:var(--cobalt-soft); color:var(--cobalt); }
    .tag.ochre { background:var(--ochre-soft); color:var(--ochre); }
    .tag.crimson { background:var(--crimson-soft); color:var(--crimson); }
    .tag.muted { background:var(--bg-subtle); color:var(--text-2); }

    .btn-sm { border:1px solid var(--border-strong); background:var(--bg-surface); color:var(--text); border-radius:6px; padding:4px 10px; font-size:11.5px; font-weight:600; cursor:pointer; }
    .btn-sm:hover { background:var(--bg-subtle); }
    .btn-primary { height:35px; padding:0 15px; border:none; border-radius:6px; background:var(--bg-ink); color:var(--on-ink); font-weight:600; font-size:13px; cursor:pointer; }
    .btn-primary:hover { background:var(--emerald-deep); }
    .vid-btn { display:inline-flex; align-items:center; gap:6px; padding:7px 13px; border-radius:7px; background:var(--crimson); color:#fff; text-decoration:none; font-size:12.5px; font-weight:600; }
    .vid-btn:hover { opacity:0.9; }

    /* Recommendation Action Cards */
    .rec-card { border-radius:10px; padding:14px 16px; border:1px solid var(--border); background:var(--bg-elevated); margin-bottom:12px; }
    .rec-card.CRITICAL { background:var(--crimson-soft); border-color:#ebb8b3; }
    .rec-card.WARNING { background:var(--ochre-soft); border-color:#edd39d; }
    .rec-card.INFO { background:var(--emerald-soft); border-color:#bfe3d2; }
    .rec-head { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:6px; }
    .rec-advice { margin-top:8px; padding:9px 11px; border-radius:7px; background:rgba(255,255,255,0.75); border:1px solid rgba(20,26,33,0.08); font-size:12.5px; }

    /* Interval Vulnerability Bars */
    .iv-bar-row { display:grid; grid-template-columns:64px 1fr 90px; gap:12px; align-items:center; margin-bottom:10px; }
    .iv-track { height:22px; border-radius:6px; background:var(--bg-subtle); overflow:hidden; }
    .iv-fill { height:100%; border-radius:6px; transition:width 350ms ease; display:flex; align-items:center; padding-left:8px; font-family:var(--font-mono); font-size:11px; font-weight:700; color:#fff; }

    /* Forms & Tables */
    .f-label { display:block; font-size:11.5px; font-weight:600; color:var(--text-2); margin-bottom:4px; }
    .input, .select { width:100%; height:35px; padding:0 10px; border:1px solid var(--border-strong); border-radius:6px; background:var(--bg-surface); color:var(--text); font-family:var(--font-sans); font-size:13px; }
    .filter-bar { display:grid; grid-template-columns:1.3fr 1.2fr 0.9fr 0.9fr 1fr; gap:12px; align-items:end; padding:14px 20px; background:var(--bg-elevated); border-bottom:1px solid var(--border); }

    .table-wrap { overflow-x:auto; }
    table.tbl { width:100%; border-collapse:collapse; text-align:left; }
    table.tbl th { padding:10px 13px; font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:0.04em; color:var(--text-3); border-bottom:1px solid var(--border); background:var(--bg-surface); white-space:nowrap; }
    table.tbl td { padding:10px 13px; border-bottom:1px solid var(--border); font-size:13px; vertical-align:middle; }
    table.tbl tbody tr { cursor:pointer; }
    table.tbl tbody tr:hover { background:var(--bg-elevated); }
    table.tbl tbody tr.selected { background:#eef6f2; }

    .heat-tbl { width:100%; border-collapse:separate; border-spacing:4px; margin-top:10px; }
    .heat-tbl th { font-family:var(--font-mono); font-size:11px; color:var(--text-3); padding:4px; }
    .heat-cell { font-family:var(--font-mono); font-size:11.5px; font-weight:600; text-align:center; padding:8px 4px; border-radius:6px; }
    .param-grid { display:grid; grid-template-columns:repeat(3, 1fr); gap:10px; margin-top:12px; }
    .param-card { background:var(--bg-elevated); border:1px solid var(--border); border-radius:7px; padding:9px 11px; }
    .param-k { font-size:11px; color:var(--text-3); }
    .param-v { font-family:var(--font-mono); font-size:14.5px; font-weight:700; margin-top:2px; }
    .meter { display:flex; align-items:center; gap:7px; }
    .meter-bar { width:54px; height:7px; border-radius:999px; background:var(--bg-subtle); overflow:hidden; }
    .meter-fill { height:100%; background:var(--emerald); border-radius:999px; }

    .auto-tracker-grid { display:grid; grid-template-columns:1.35fr 1fr; gap:18px; align-items:start; }
    .sim-form-grid { display:grid; grid-template-columns:1fr 1fr auto; gap:10px; align-items:end; }
    .nav-tabs { -webkit-overflow-scrolling:touch; scrollbar-width:none; max-width:100%; }
    .nav-tabs::-webkit-scrollbar { display:none; }

    @media (max-width: 1080px) {
      .live-grid, .split, .split-eq, .auto-tracker-grid { grid-template-columns:1fr; }
      .kpi-grid { grid-template-columns:repeat(2, 1fr); }
      .filter-bar { grid-template-columns:1fr 1fr; }
    }
    @media (max-width: 640px) {
      html, body { overflow-x:hidden; }
      .topbar-inner { padding:8px 12px; gap:8px; }
      .brand-title { font-size:14px; }
      .brand-sub { display:none; }
      .model-meta { display:none; }
      .container { padding:12px 12px 48px; }
      .page-head h1 { font-size:19px; }
      .sheet-head, .sheet-body { padding:13px 14px; }
      .kpi-grid, .filter-bar, .sim-form-grid { grid-template-columns:1fr; }
      .nav-tab { padding:7px 10px; font-size:12px; }
      .status-cluster { width:100%; justify-content:flex-end; gap:6px; }
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand">
        <div class="brand-mark">IDN</div>
        <div>
          <div class="brand-title">FootyAnalytics Indonesia: BRI Super League</div>
          <div class="brand-sub">Dixon-Coles · Kompensasi Jarak Tempuh · Rekomendasi Pelatih · U-23 · TSG PT LIB</div>
        </div>
      </div>

      <nav class="nav-tabs" aria-label="Navigasi utama">
        <button class="nav-tab active" data-tab="matches" id="tab-matches">Pusat Laga &amp; Proyeksi</button>
        <button class="nav-tab" data-tab="analyst" id="tab-analyst">Diagnostik Pasca-Laga &amp; Rekomendasi Taktis</button>
        <button class="nav-tab" data-tab="scouting" id="tab-scouting">Scouting Talenta Muda U-23</button>
        <button class="nav-tab" data-tab="opposition" id="tab-opposition">Matriks Lawan &amp; Tren Menit Akhir</button>
        <button class="nav-tab" data-tab="tracker" id="tab-tracker">Auto-Tracker &amp; Manual</button>
      </nav>

      <div class="status-cluster">
        <div class="model-meta" id="model-meta">Memuat model...</div>
        <button class="btn-primary" id="pwa-install-btn" type="button" style="display:none; height:30px; font-size:12px; background:var(--emerald);" title="Install FootyAnalytics ke Layar Utama HP Android">📲 Install App</button>
        <button class="btn-sm" id="sync-ileague-btn" type="button" title="Ambil jadwal &amp; hasil terbaru dari ileague.id">↻ Sync ILeague</button>
      </div>
    </div>
  </header>

  <main class="container">
    <!-- ==================== TAB 1: PUSAT LAGA & PROYEKSI ==================== -->
    <section id="view-matches" class="view-panel active">
      <div class="page-head">
        <div>
          <h1>Pusat Laga &amp; Proyeksi — BRI Super League 2026/27</h1>
          <p id="ileague-source-sub">Jadwal resmi &amp; hasil pertandingan dari ILeague (ileague.id) · Proyeksi Dixon-Coles + Kompensasi Jarak Tempuh Antar-Pulau.</p>
        </div>
        <span class="tag emerald mono" id="sync-status-badge">Sumber: ileague.id</span>
      </div>

      <div class="kpi-grid" id="schedule-kpis">
        <div class="kpi"><div class="kpi-k">Total Laga ILeague</div><div class="kpi-v">—</div><div class="kpi-s">BRI Super League 2026/27</div></div>
        <div class="kpi"><div class="kpi-k">Hasil Selesai</div><div class="kpi-v">—</div><div class="kpi-s">Basis latih Dixon-Coles</div></div>
        <div class="kpi"><div class="kpi-k">Jadwal Mendatang</div><div class="kpi-v">—</div><div class="kpi-s">Siap diproyeksikan</div></div>
        <div class="kpi"><div class="kpi-k">Home Adv Indonesia (γ)</div><div class="kpi-v">—</div><div class="kpi-s">TSG PT LIB + Travel</div></div>
      </div>

      <div class="split">
        <div class="sheet">
          <div class="sheet-head">
            <div>
              <h2 class="sheet-title">Jadwal &amp; Hasil Resmi BRI Super League 2026/27</h2>
              <div class="sheet-sub">Data jadwal &amp; hasil resmi dari ileague.id · Klik laga untuk matriks skor Dixon-Coles</div>
            </div>
            <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
              <select class="select" id="matchday-filter" style="width:auto; height:31px; font-size:12px;">
                <option value="ALL">Semua Pekan</option>
              </select>
              <div class="pills" id="fixture-filters">
                <button class="pill active" data-filter="ALL" type="button">Semua</button>
                <button class="pill" data-filter="SCHEDULED" type="button">Jadwal Mendatang</button>
                <button class="pill" data-filter="FINISHED" type="button">Hasil Selesai</button>
                <button class="pill" data-filter="ANOMALY" type="button">Anomali Video</button>
              </div>
            </div>
          </div>
          <div id="fixtures-list"></div>
        </div>

        <div style="display:flex; flex-direction:column; gap:20px;">
          <div class="sheet">
            <div class="sheet-head">
              <div>
                <h2 class="sheet-title" id="matrix-title">Matriks Probabilitas Skor</h2>
                <div class="sheet-sub" id="matrix-sub">Distribusi Dixon-Coles terkalibrasi TSG PT LIB</div>
              </div>
            </div>
            <div class="sheet-body" id="matrix-body">Memuat proyeksi...</div>
          </div>

          <div class="sheet">
            <div class="sheet-head">
              <div>
                <h2 class="sheet-title">Simulator Pra-Laga Custom (18 Klub)</h2>
                <div class="sheet-sub">Uji proyeksi dua klub BRI Super League 2026/27 secara instan</div>
              </div>
            </div>
            <div class="sheet-body">
              <form id="sim-form" class="sim-form-grid">
                <div><label class="f-label" for="sim-home">Tuan Rumah</label><select class="select" id="sim-home"></select></div>
                <div><label class="f-label" for="sim-away">Tamu</label><select class="select" id="sim-away"></select></div>
                <button class="btn-primary" type="submit">Simulasi</button>
              </form>
            </div>
          </div>

          <div class="sheet">
            <div class="sheet-head">
              <div>
                <h2 class="sheet-title">Klasemen Resmi BRI Super League 2026/27</h2>
                <div class="sheet-sub">Dihitung dari 90 hasil resmi ILeague + parameter kekuatan Dixon-Coles</div>
              </div>
            </div>
            <div class="table-wrap" style="max-height:360px; overflow-y:auto;">
              <table class="tbl">
                <thead>
                  <tr><th>#</th><th>Klub</th><th>M</th><th>M-S-K</th><th>SG</th><th>Poin</th><th>α / β</th></tr>
                </thead>
                <tbody id="standings-tbody"></tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- ==================== TAB 2: DIAGNOSTIK PASCA-LAGA & REKOMENDASI TAKTIS ==================== -->
    <section id="view-analyst" class="view-panel">
      <div class="page-head">
        <div>
          <h1>Diagnostik Pasca-Laga &amp; Rekomendasi Taktis</h1>
          <p>Analisis akar masalah (GF vs xG, GA vs xGA, PPDA, Field Tilt) &amp; kartu rekomendasi pelatih otomatis.</p>
        </div>
        <div style="min-width:290px;">
          <label class="f-label" for="analyst-match-select">Pilih Pertandingan Selesai</label>
          <select class="select" id="analyst-match-select"></select>
        </div>
      </div>

      <div class="kpi-grid" id="analyst-kpis"></div>

      <div class="split">
        <div class="sheet">
          <div class="sheet-head">
            <div>
              <h2 class="sheet-title">Kartu Rekomendasi Taktis Pelatih (Otomatis)</h2>
              <div class="sheet-sub" id="analyst-cards-sub">Dihasilkan otomatis oleh tactical_engine.py</div>
            </div>
            <div id="analyst-vid-wrap"></div>
          </div>
          <div class="sheet-body" id="analyst-cards-list">Memuat kartu rekomendasi...</div>
        </div>

        <div style="display:flex; flex-direction:column; gap:20px;">
          <div class="sheet">
            <div class="sheet-head">
              <div>
                <h2 class="sheet-title">Divergensi Statistik Laga (GF vs xG · GA vs xGA)</h2>
                <div class="sheet-sub">Perbandingan efisiensi penyelesaian &amp; pertahanan kedua tim</div>
              </div>
            </div>
            <div class="sheet-body" id="analyst-divergence"></div>
          </div>

          <div class="sheet">
            <div class="sheet-head">
              <div>
                <h2 class="sheet-title">Ingest Hasil Laga Baru (Live Recalibration)</h2>
                <div class="sheet-sub">Input skor &amp; metrik untuk memicu rekalkulasi Dixon-Coles (ξ=0.0019) &amp; kartu taktis instan</div>
              </div>
            </div>
            <div class="sheet-body">
              <form id="ingest-form" style="display:grid; grid-template-columns:1fr 1fr; gap:10px;">
                <div><label class="f-label">Home Club</label><select class="select" id="ing-h"></select></div>
                <div><label class="f-label">Away Club</label><select class="select" id="ing-a"></select></div>
                <div><label class="f-label">Skor Home / Away</label><div style="display:grid; grid-template-columns:1fr 1fr; gap:6px;"><input class="input mono" id="ing-hs" type="number" value="0" min="0" /><input class="input mono" id="ing-as" type="number" value="2" min="0" /></div></div>
                <div><label class="f-label">xG Home / Away</label><div style="display:grid; grid-template-columns:1fr 1fr; gap:6px;"><input class="input mono" id="ing-hxg" type="number" step="0.05" value="2.15" /><input class="input mono" id="ing-axg" type="number" step="0.05" value="0.65" /></div></div>
                <div><label class="f-label">Tembakan Home / Away</label><div style="display:grid; grid-template-columns:1fr 1fr; gap:6px;"><input class="input mono" id="ing-hsh" type="number" value="16" /><input class="input mono" id="ing-ash" type="number" value="4" /></div></div>
                <div><label class="f-label">PPDA Home / Field Tilt %</label><div style="display:grid; grid-template-columns:1fr 1fr; gap:6px;"><input class="input mono" id="ing-ppda" type="number" step="0.1" value="17.2" /><input class="input mono" id="ing-tilt" type="number" step="0.5" value="36.0" /></div></div>
                <div style="grid-column:span 2; display:flex; justify-content:space-between; align-items:center; gap:10px; margin-top:4px;">
                  <span id="ing-status" style="font-size:12px; color:var(--emerald-deep); font-weight:600;"></span>
                  <button class="btn-primary" type="submit">Ingest &amp; Evaluasi Taktis</button>
                </div>
              </form>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- ==================== TAB 3: SCOUTING TALENTA MUDA U-23 ==================== -->
    <section id="view-scouting" class="view-panel">
      <div class="page-head">
        <div>
          <h1>Scouting Talenta Muda U-23 Indonesia</h1>
          <p>Indeks talenta muda lokal berdasarkan rasio menit bermain, kontribusi gol (G+A), SPADL xT/VAEP, dan efisiensi nilai pasar Transfermarkt.</p>
        </div>
      </div>

      <div class="kpi-grid" id="scout-kpis"></div>

      <div class="split" style="grid-template-columns:1.65fr 1fr;">
        <div class="sheet">
          <div class="filter-bar">
            <div><label class="f-label" for="sc-search">Cari Pemain / Klub</label><input class="input" id="sc-search" placeholder="Arkhan, Toni, Persija..." /></div>
            <div>
              <span class="f-label">Posisi</span>
              <div class="pills" id="sc-pos-pills">
                <button class="pill active" data-pos="ALL" type="button">ALL</button>
                <button class="pill" data-pos="FW" type="button">FW</button>
                <button class="pill" data-pos="AM" type="button">AM</button>
                <button class="pill" data-pos="MF" type="button">MF</button>
                <button class="pill" data-pos="DF" type="button">DF</button>
              </div>
            </div>
            <div>
              <div class="f-label" style="display:flex; justify-content:space-between;"><span>Maks Usia</span><span class="mono" id="sc-age-lbl">23 th</span></div>
              <input type="range" id="sc-age" min="19" max="24" step="0.5" value="23" style="width:100%; accent-color:var(--emerald);" />
            </div>
            <div><label class="f-label" for="sc-club">Klub</label><select class="select" id="sc-club"><option value="ALL">Semua Klub</option></select></div>
            <div>
              <label class="f-label" for="sc-sort">Urutkan</label>
              <select class="select" id="sc-sort">
                <option value="scouting_score">Scouting Score</option>
                <option value="goal_contributions">Kontribusi Gol (G+A)</option>
                <option value="minutes_played">Menit Bermain</option>
                <option value="market_value_eur">Nilai Pasar (Termurah)</option>
                <option value="age">Termuda</option>
              </select>
            </div>
          </div>

          <div class="table-wrap">
            <table class="tbl">
              <thead>
                <tr>
                  <th>Pemain &amp; Klub</th>
                  <th>Pos</th>
                  <th>Usia</th>
                  <th>Menit</th>
                  <th>G + A</th>
                  <th>Nilai Pasar (EUR / IDR)</th>
                  <th>Score</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody id="scout-tbody"></tbody>
            </table>
          </div>
        </div>

        <div class="sheet">
          <div class="sheet-head">
            <div><h2 class="sheet-title" id="dossier-name">Profil Talenta U-23</h2><div class="sheet-sub" id="dossier-sub">Klik baris pemain</div></div>
          </div>
          <div class="sheet-body" id="dossier-body"></div>
        </div>
      </div>
    </section>

    <!-- ==================== TAB 4: MATRIKS LAWAN & TREN MENIT AKHIR ==================== -->
    <section id="view-opposition" class="view-panel">
      <div class="page-head">
        <div>
          <h1>Matriks Lawan &amp; Tren Menit Akhir (TSG PT LIB)</h1>
          <p>Distribusi kebobolan per interval 15 menit (0–15' s/d 75–90'), zona bahaya lawan, formasi utama, dan jarak tempuh.</p>
        </div>
        <div style="min-width:240px;">
          <label class="f-label" for="opp-team-select">Analisis Klub Lawan</label>
          <select class="select" id="opp-team-select"></select>
        </div>
      </div>

      <div class="kpi-grid" id="opp-kpis"></div>

      <div class="split-eq" style="margin-bottom:20px;">
        <div class="sheet">
          <div class="sheet-head">
            <div>
              <h2 class="sheet-title">Distribusi Gol Kebobolan per Interval Menit (0–90')</h2>
              <div class="sheet-sub" id="opp-iv-sub">Fokus kerentanan TSG PT LIB pada kuartal akhir (75–90')</div>
            </div>
          </div>
          <div class="sheet-body" id="opp-intervals"></div>
        </div>

        <div class="sheet">
          <div class="sheet-head">
            <div>
              <h2 class="sheet-title">Zona Bahaya &amp; Catatan TSG Lawan</h2>
              <div class="sheet-sub" id="opp-zone-sub">Pola ancaman utama dan titik lemah transisi</div>
            </div>
          </div>
          <div class="sheet-body" id="opp-zones"></div>
        </div>
      </div>

      <div class="sheet">
        <div class="sheet-head">
          <div>
            <h2 class="sheet-title">Rekam Jejak Terkini Lawan (Bobot Time-Decay ξ = 0.0019)</h2>
            <div class="sheet-sub">Laga terbaru diberi bobot lebih tinggi dalam estimasi kekuatan Dixon-Coles</div>
          </div>
        </div>
        <div class="table-wrap">
          <table class="tbl">
            <thead>
              <tr><th>Pekan</th><th>Venue</th><th>Lawan</th><th>Skor</th><th>Hasil</th><th>xG / xGA</th><th>Bobot Decay</th></tr>
            </thead>
            <tbody id="opp-recent-tbody"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- ==================== TAB 5: ANALYST MATCH TRACKER (AUTO 1 LAGA/PEKAN & MANUAL) ==================== -->
    <section id="view-tracker" class="view-panel">
      <div class="page-head">
        <div>
          <h1>Analyst Match Tracker — Auto 1 Laga/Pekan &amp; Mode Manual</h1>
          <p>Pilih 1 Big Match per pekan untuk dilacak otomatis lewat API-Football Free Tier (guard 90 detik, max 95 req/hari), atau gunakan Mode Manual 100% tanpa API key.</p>
        </div>
        <div style="display:flex; gap:8px; align-items:end; flex-wrap:wrap;">
          <div style="min-width:250px;">
            <label class="f-label" for="trk-fixture-sel">Pilih Jadwal Resmi ILeague</label>
            <select class="select" id="trk-fixture-sel"></select>
          </div>
          <button class="btn-sm" id="trk-reset-btn" type="button" style="height:35px;">Reset Manual</button>
        </div>
      </div>

      <!-- AUTO-TRACKER 1 LAGA PILIHAN PEKAN INI (API-FOOTBALL FREE TIER) -->
      <div class="sheet" style="margin-bottom:20px;">
        <div class="sheet-head">
          <div>
            <h2 class="sheet-title">Auto-Tracker 1 Laga Pilihan Pekan Ini (API-Football Free Tier · 100 req/hari)</h2>
            <div class="sheet-sub" id="fm-sub">Tidur otomatis (0 req) di luar jam main · Polling aman tiap 90 detik saat laga · Auto-Stop &amp; Auto-Ingest saat FT</div>
          </div>
          <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
            <span class="tag cobalt mono" id="fm-budget-tag">Kuota Hari Ini: 0 / 95 req</span>
            <span class="tag muted mono" id="fm-state-tag">STANDBY</span>
            <button class="btn-sm" id="fm-check-btn" type="button">↻ Cek Status</button>
          </div>
        </div>
        <div class="sheet-body auto-tracker-grid">
          <div id="fm-match-card" style="padding:14px; border-radius:10px; background:var(--bg-elevated); border:1px solid var(--border);">
            Memuat Laga Pilihan Pekan Ini...
          </div>
          <div style="padding:14px; border-radius:10px; background:var(--bg-elevated); border:1px solid var(--border);">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
              <strong style="font-size:13px;">Konfigurasi API-Football &amp; Laga Pilihan</strong>
              <span class="tag muted mono" id="fm-key-badge">Belum Ada Key</span>
            </div>
            <div style="display:flex; gap:6px; margin-bottom:8px;">
              <select class="select" id="fm-match-select" style="height:32px; font-size:12px;"></select>
              <button class="btn-primary" id="fm-set-match-btn" type="button" style="height:32px; font-size:12px; white-space:nowrap;">Jadikan Laga Pekan Ini</button>
            </div>
            <div style="display:flex; gap:6px;">
              <input class="input mono" id="fm-apikey-input" type="password" placeholder="Tempel API Key dari Account → My Access" style="height:32px; font-size:12px;" />
              <button class="btn-sm" id="fm-save-key-btn" type="button" style="height:32px; white-space:nowrap;">Simpan Key</button>
            </div>
            <div id="fm-config-msg" style="font-size:11.5px; color:var(--text-2); margin-top:7px;">
              Daftar gratis di <strong>dashboard.api-football.com</strong> → sidebar kiri <strong>Account → My Access</strong> → salin API Key.
            </div>
          </div>
        </div>
      </div>

      <div class="split">
        <div class="sheet">
          <div class="sheet-head">
            <div>
              <h2 class="sheet-title" id="trk-match-title">Pilih Jadwal Pertandingan</h2>
              <div class="sheet-sub" id="trk-match-sub">Mode pencatatan manual analis · Tanpa feed live-score pihak ketiga</div>
            </div>
            <div style="display:flex; gap:6px; flex-wrap:wrap;">
              <button class="btn-primary" id="trk-timer-btn" type="button" style="height:30px; font-size:12px;">▶ Mulai Timer</button>
              <button class="btn-sm" id="trk-p1-btn" type="button">+1'</button>
              <button class="btn-sm" id="trk-p5-btn" type="button">+5'</button>
              <button class="btn-sm" id="trk-ht-btn" type="button">HT 45'</button>
              <button class="btn-sm" id="trk-ft-btn" type="button">FT 90'</button>
            </div>
          </div>
          <div class="sheet-body">
            <!-- Scoreboard -->
            <div style="display:grid; grid-template-columns:1fr auto 1fr; align-items:center; gap:14px; padding:16px; border-radius:12px; background:var(--bg-ink); color:var(--on-ink);">
              <div>
                <div class="mono" style="font-size:11px; color:rgba(247,246,242,0.6);" id="trk-h-code">HOME</div>
                <div style="font-family:var(--font-display); font-size:18px; font-weight:700;" id="trk-h-name">—</div>
                <div class="mono" style="font-size:11.5px; color:rgba(247,246,242,0.75); margin-top:4px;" id="trk-h-stats">Tembakan 0 · xG 0.00 · RC 0</div>
              </div>
              <div style="text-align:center;">
                <div class="mono" style="font-size:34px; font-weight:700; line-height:1;" id="trk-score">0 – 0</div>
                <div class="mono" style="display:inline-block; margin-top:6px; padding:2px 10px; border-radius:999px; background:rgba(110,231,183,0.18); color:#6ee7b7; font-size:12px; font-weight:700;" id="trk-clock">0' · Pra-Laga</div>
              </div>
              <div style="text-align:right;">
                <div class="mono" style="font-size:11px; color:rgba(247,246,242,0.6);" id="trk-a-code">AWAY</div>
                <div style="font-family:var(--font-display); font-size:18px; font-weight:700;" id="trk-a-name">—</div>
                <div class="mono" style="font-size:11.5px; color:rgba(247,246,242,0.75); margin-top:4px;" id="trk-a-stats">Tembakan 0 · xG 0.00 · RC 0</div>
              </div>
            </div>

            <!-- Minute Slider -->
            <div style="margin-top:14px;">
              <div style="display:flex; justify-content:space-between; font-size:11.5px; color:var(--text-2); margin-bottom:4px;">
                <span>Geser Menit Manual (0' – 90')</span>
                <span class="mono" id="trk-min-lbl">Menit 0'</span>
              </div>
              <input type="range" id="trk-min-slider" min="0" max="90" step="1" value="0" style="width:100%; accent-color:var(--emerald);" />
            </div>

            <!-- Live In-Play Probability Bar -->
            <div style="margin-top:14px; padding:14px; border-radius:10px; background:var(--bg-elevated); border:1px solid var(--border);">
              <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px; font-size:12px;">
                <strong>Probabilitas In-Play Dixon-Coles</strong>
                <span class="mono" style="font-size:11.5px; color:var(--text-2);" id="trk-rem-xg">Sisa xG: —</span>
              </div>
              <div class="prob-track" style="height:14px;">
                <div class="prob-seg h" id="trk-bar-h" style="width:34%"></div>
                <div class="prob-seg d" id="trk-bar-d" style="width:33%"></div>
                <div class="prob-seg a" id="trk-bar-a" style="width:33%"></div>
              </div>
              <div class="prob-meta" style="font-size:12.5px; font-weight:700;">
                <span style="color:var(--emerald-deep);" id="trk-p-h">Home —</span>
                <span style="color:var(--ochre);" id="trk-p-d">Seri —</span>
                <span style="color:var(--cobalt);" id="trk-p-a">Away —</span>
              </div>
              <div class="mono" style="font-size:11px; color:var(--text-3); margin-top:6px;" id="trk-pre-ref">Pra-Laga (0'): —</div>
              <div id="trk-late-alert" style="margin-top:8px;"></div>
            </div>

            <!-- Quick Event Logger Buttons -->
            <div style="display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-top:16px;">
              <div style="padding:12px; border-radius:10px; border:1px solid var(--border); background:var(--bg-surface);">
                <div class="f-label" id="trk-h-btn-lbl">Catat Event Tuan Rumah</div>
                <div style="display:grid; grid-template-columns:1fr 1fr; gap:7px; margin-top:6px;">
                  <button type="button" class="btn-primary trk-ev" data-side="home" data-ev="GOAL" style="background:var(--emerald); height:34px; font-size:12px;">+1 Gol</button>
                  <button type="button" class="btn-sm trk-ev" data-side="home" data-ev="BIG_CHANCE" style="height:34px;">+Peluang Emas</button>
                  <button type="button" class="btn-sm trk-ev" data-side="home" data-ev="SHOT" style="height:34px;">+Tembakan</button>
                  <button type="button" class="btn-sm trk-ev" data-side="home" data-ev="RED_CARD" style="height:34px; color:var(--crimson); border-color:var(--crimson);">+Kartu Merah</button>
                </div>
              </div>
              <div style="padding:12px; border-radius:10px; border:1px solid var(--border); background:var(--bg-surface);">
                <div class="f-label" id="trk-a-btn-lbl">Catat Event Tim Tamu</div>
                <div style="display:grid; grid-template-columns:1fr 1fr; gap:7px; margin-top:6px;">
                  <button type="button" class="btn-primary trk-ev" data-side="away" data-ev="GOAL" style="background:var(--cobalt); height:34px; font-size:12px;">+1 Gol</button>
                  <button type="button" class="btn-sm trk-ev" data-side="away" data-ev="BIG_CHANCE" style="height:34px;">+Peluang Emas</button>
                  <button type="button" class="btn-sm trk-ev" data-side="away" data-ev="SHOT" style="height:34px;">+Tembakan</button>
                  <button type="button" class="btn-sm trk-ev" data-side="away" data-ev="RED_CARD" style="height:34px; color:var(--crimson); border-color:var(--crimson);">+Kartu Merah</button>
                </div>
              </div>
            </div>

            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-top:14px; padding-top:12px; border-top:1px solid var(--border);">
              <button type="button" class="btn-sm" id="trk-undo-btn">↶ Undo Event Terakhir</button>
              <div style="display:flex; align-items:center; gap:10px;">
                <span id="trk-save-msg" style="font-size:12px; font-weight:600; color:var(--emerald-deep);"></span>
                <button type="button" class="btn-primary" id="trk-save-btn">Simpan ke Diagnostik Pasca-Laga →</button>
              </div>
            </div>
          </div>
        </div>

        <div class="sheet">
          <div class="sheet-head">
            <div>
              <h2 class="sheet-title">Timeline Event Tercatat</h2>
              <div class="sheet-sub">Setiap gol, peluang emas (+0.30 xG), tembakan (+0.08 xG), &amp; kartu merah</div>
            </div>
          </div>
          <div class="sheet-body" id="trk-timeline" style="max-height:520px; overflow-y:auto;">
            <div style="color:var(--text-3); font-size:12.5px;">Belum ada event dicatat. Klik tombol event saat pertandingan berlangsung.</div>
          </div>
        </div>
      </div>
    </section>
  </main>

  <script>
    const pct = (v) => `${(Math.round((v || 0) * 1000) / 10).toFixed(1)}%`;
    const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const apiBase = () => window.location.pathname.endsWith('/') ? window.location.pathname : window.location.pathname + '/';
    const apiFetch = async (rel, opts = {}) => {
      const res = await fetch(rel.replace(/^\//, ''), { headers: { 'Content-Type': 'application/json' }, ...opts });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.json();
    };

    const state = {
      teams: [],
      matches: [],
      matchFilter: 'ALL',
      matchdayFilter: 'ALL',
      selectedMatchId: null,
      analystMatchId: null,
      oppTeamId: 'PERSIJAP',
      scoutPos: 'ALL',
      scoutPlayers: [],
      selectedPlayerId: null,
      gammaHomeAdv: 0.375,
    };

    function switchTab(tabId) {
      document.querySelectorAll('.nav-tab').forEach((b) => b.classList.toggle('active', b.dataset.tab === tabId));
      document.querySelectorAll('.view-panel').forEach((p) => p.classList.toggle('active', p.id === `view-${tabId}`));
    }
    document.querySelectorAll('.nav-tab').forEach((btn) => btn.addEventListener('click', () => switchTab(btn.dataset.tab)));

    async function loadHealth() {
      const h = await apiFetch('api/health');
      const m = h.indonesia_model || h.model;
      state.gammaHomeAdv = m.gamma_home_adv;
      document.getElementById('model-meta').textContent = `Super League 26/27 · 18 Klub · γ=${m.gamma_home_adv} · ξ=${m.xi_decay}`;
    }

    async function loadTeams() {
      const res = await apiFetch('api/indonesia/teams');
      state.teams = res.teams || [];
      const opts = state.teams.map((t) => `<option value="${esc(t.team_id)}">${esc(t.name)}</option>`).join('');
      ['sim-home', 'sim-away', 'ing-h', 'ing-a', 'opp-team-select'].forEach((id) => {
        document.getElementById(id).innerHTML = opts;
      });
      document.getElementById('sim-home').value = 'PERSITA';
      document.getElementById('sim-away').value = 'PERSIB';
      document.getElementById('ing-h').value = 'PERSIJA';
      document.getElementById('ing-a').value = 'GARUDAYAKSA';
      document.getElementById('opp-team-select').value = state.oppTeamId;
      document.getElementById('sc-club').innerHTML = `<option value="ALL">Semua Klub</option>` + opts;

      // Render official 18-club BRI Super League 2026/27 Standings
      document.getElementById('standings-tbody').innerHTML = state.teams.map((t) => `
        <tr>
          <td class="mono" style="font-weight:700;">${t.rank}</td>
          <td><span class="club-badge">${esc(t.short_name)}</span> ${esc(t.name)}${t.point_deduction ? ` <span class="tag crimson" title="Pengurangan poin resmi ILeague">${t.point_deduction}</span>` : ''}</td>
          <td class="mono">${t.matches_played}</td>
          <td class="mono">${t.wins}-${t.draws}-${t.losses}</td>
          <td class="mono">${t.goal_diff >= 0 ? '+' : ''}${t.goal_diff}</td>
          <td class="mono" style="font-weight:700; color:var(--emerald-deep);">${t.points}</td>
          <td class="mono" style="font-size:11.5px; color:var(--text-2);">${t.attack_alpha.toFixed(2)} / ${t.defense_beta.toFixed(2)}</td>
        </tr>
      `).join('');

      loadOpposition(state.oppTeamId);
    }

    // ---- TAB 1: PUSAT LAGA & PROYEKSI ----
    async function loadMatches() {
      const qs = new URLSearchParams({ limit: '125' });
      if (state.matchFilter !== 'ALL') qs.set('status', state.matchFilter);
      if (state.matchdayFilter !== 'ALL') qs.set('matchday', state.matchdayFilter);
      const res = await apiFetch(`api/indonesia/matches?${qs.toString()}`);
      state.matches = res.matches || [];

      const sum = res.schedule_summary || {};
      if (sum.total_count) {
        document.getElementById('sync-status-badge').textContent = `ILeague Sync: ${sum.synced_at_wib || 'Terbaru'}`;
        document.getElementById('schedule-kpis').innerHTML = `
          <div class="kpi"><div class="kpi-k">Total Laga ILeague</div><div class="kpi-v">${sum.total_count}</div><div class="kpi-s">Sumber resmi ileague.id (Pekan 1–14)</div></div>
          <div class="kpi"><div class="kpi-k">Hasil Selesai (FT)</div><div class="kpi-v" style="color:var(--emerald-deep);">${sum.finished_count}</div><div class="kpi-s">Basis pelatihan Hybrid Dixon-Coles</div></div>
          <div class="kpi"><div class="kpi-k">Jadwal Mendatang</div><div class="kpi-v" style="color:var(--cobalt);">${sum.scheduled_count}</div><div class="kpi-s">Pekan 11–14 siap diproyeksikan</div></div>
          <div class="kpi"><div class="kpi-k">Home Adv Indonesia (γ)</div><div class="kpi-v">+${Number(state.gammaHomeAdv || 0.375).toFixed(3)}</div><div class="kpi-s">TSG PT LIB + Kompensasi Travel</div></div>
        `;
      }

      // Populate Matchday dropdown once
      const mdSel = document.getElementById('matchday-filter');
      if (mdSel.options.length <= 1 && (sum.available_matchdays || []).length) {
        mdSel.innerHTML = `<option value="ALL">Semua Pekan</option>` +
          sum.available_matchdays.map((md) => `<option value="${md}">Pekan ${md}</option>`).join('');
      }

      // Populate Analyst Hub finished matches dropdown (always fetch recent finished if filter hid them)
      let fin = state.matches.filter((m) => m.status === 'FINISHED');
      if (!fin.length) {
        const finRes = await apiFetch('api/indonesia/matches?status=FINISHED&limit=30');
        fin = finRes.matches || [];
      }
      const aSel = document.getElementById('analyst-match-select');
      if (fin.length) {
        const prev = state.analystMatchId;
        aSel.innerHTML = fin.slice(0, 35).map((m) => `<option value="${esc(m.match_id)}">Pekan ${m.matchday}: ${esc(m.home_team_name)} ${m.home_score}-${m.away_score} ${esc(m.away_team_name)} (${m.card_count} kartu)</option>`).join('');
        state.analystMatchId = (prev && fin.some((x) => x.match_id === prev)) ? prev : fin[0].match_id;
        aSel.value = state.analystMatchId;
        loadAnalysis(state.analystMatchId);
      }

      if ((!state.selectedMatchId || !state.matches.some((x) => x.match_id === state.selectedMatchId)) && state.matches.length) {
        state.selectedMatchId = state.matches[0].match_id;
        loadPrediction(state.selectedMatchId);
      }

      const listEl = document.getElementById('fixtures-list');
      listEl.innerHTML = state.matches.length ? state.matches.slice(0, 36).map((m) => `
        <div class="fixture-row ${m.match_id === state.selectedMatchId ? 'selected' : ''}" data-mid="${esc(m.match_id)}">
          <div class="fixture-top">
            <span class="mono">Pekan ${m.matchday} · ${esc(m.match_date.slice(0,16))} WIB · ${esc(m.venue || '')}</span>
            <div style="display:flex; gap:6px; align-items:center;">
              ${m.travel_tag ? `<span class="tag ${esc(m.travel_tag.tone)}">✈ ${esc(m.travel_tag.label)}</span>` : ''}
              <span class="tag ${m.status === 'SCHEDULED' ? 'cobalt' : 'muted'}">${m.status === 'SCHEDULED' ? 'JADWAL' : 'SELESAI (FT)'}</span>
            </div>
          </div>
          <div class="fixture-teams" data-inspect="${esc(m.match_id)}">
            <div><span class="club-badge">${esc(m.home_team_short)}</span> ${esc(m.home_team_name)}</div>
            <div class="fixture-score">${m.home_score !== null ? `${m.home_score} – ${m.away_score}` : m.match_date.slice(11,16)}</div>
            <div style="text-align:right;">${esc(m.away_team_name)} <span class="club-badge">${esc(m.away_team_short)}</span></div>
          </div>
          <div class="prob-track">
            <div class="prob-seg h" style="width:${pct(m.prob_home_win)}"></div>
            <div class="prob-seg d" style="width:${pct(m.prob_draw)}"></div>
            <div class="prob-seg a" style="width:${pct(m.prob_away_win)}"></div>
          </div>
          <div class="prob-meta">
            <span style="color:var(--emerald-deep); font-weight:600;">${esc(m.home_team_short)} ${pct(m.prob_home_win)} (λ ${(m.expected_home_goals||0).toFixed(2)})</span>
            <span style="color:var(--ochre); font-weight:600;">Seri ${pct(m.prob_draw)}</span>
            <span style="color:var(--cobalt); font-weight:600;">${esc(m.away_team_short)} ${pct(m.prob_away_win)} (μ ${(m.expected_away_goals||0).toFixed(2)})</span>
          </div>
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; margin-top:8px;">
            <div style="display:flex; gap:5px; flex-wrap:wrap;">
              ${m.has_video_diagnostic ? `<span class="tag crimson">Anomali: ${esc(m.anomaly_type)}</span>` : ''}
              ${(m.tsg_tags || []).map((t) => `<span class="tag ${esc(t.tone)}">${esc(t.label)}</span>`).join('')}
            </div>
            ${m.status === 'FINISHED' ? `<button type="button" class="btn-sm" data-open-analysis="${esc(m.match_id)}">Diagnostik &amp; ${m.card_count || 0} Kartu Taktis →</button>` : ''}
          </div>
        </div>
      `).join('') : `<div style="padding:28px; text-align:center; color:var(--text-3);">Tidak ada laga untuk kombinasi filter ini.</div>`;

      listEl.querySelectorAll('[data-inspect]').forEach((el) => {
        el.addEventListener('click', () => {
          state.selectedMatchId = el.dataset.inspect;
          listEl.querySelectorAll('.fixture-row').forEach((r) => r.classList.toggle('selected', r.dataset.mid === state.selectedMatchId));
          loadPrediction(state.selectedMatchId);
        });
      });
      listEl.querySelectorAll('[data-open-analysis]').forEach((btn) => {
        btn.addEventListener('click', () => {
          state.analystMatchId = btn.dataset.openAnalysis;
          document.getElementById('analyst-match-select').value = state.analystMatchId;
          loadAnalysis(state.analystMatchId);
          switchTab('analyst');
        });
      });
    }

    function renderMatrixPanel(title, subtitle, homeShort, awayShort, pred) {
      document.getElementById('matrix-title').textContent = title;
      document.getElementById('matrix-sub').textContent = subtitle;
      const mat = pred.scoreline_matrix || [];
      const maxP = Math.max(0.01, ...mat.flat());
      const rows = mat.map((r, h) => `<tr><th>${h}</th>${r.map((p) => {
        const ratio = Math.min(1, p / maxP);
        return `<td class="heat-cell" style="background:rgba(14,122,82,${(0.08 + ratio * 0.78).toFixed(3)}); color:${ratio > 0.52 ? '#fff' : '#141a21'};">${(p*100).toFixed(1)}%</td>`;
      }).join('')}</tr>`).join('');
      document.getElementById('matrix-body').innerHTML = `
        <div class="prob-track">
          <div class="prob-seg h" style="width:${pct(pred.prob_home_win)}"></div>
          <div class="prob-seg d" style="width:${pct(pred.prob_draw)}"></div>
          <div class="prob-seg a" style="width:${pct(pred.prob_away_win)}"></div>
        </div>
        <div class="prob-meta" style="margin-bottom:10px;">
          <span>${esc(homeShort)}: ${pct(pred.prob_home_win)}</span>
          <span>Seri: ${pct(pred.prob_draw)}</span>
          <span>${esc(awayShort)}: ${pct(pred.prob_away_win)}</span>
        </div>
        <table class="heat-tbl"><thead><tr><th>H \\ A</th><th>0</th><th>1</th><th>2</th><th>3</th><th>4</th></tr></thead><tbody>${rows}</tbody></table>
        <div class="param-grid">
          <div class="param-card"><div class="param-k">Expected Goals</div><div class="param-v">${pred.expected_home_goals.toFixed(2)} – ${pred.expected_away_goals.toFixed(2)}</div></div>
          <div class="param-card"><div class="param-k">Home Adv (γ)</div><div class="param-v">+${pred.home_advantage_gamma.toFixed(3)}</div></div>
          <div class="param-card"><div class="param-k">Low-Score (ρ)</div><div class="param-v">${pred.score_dependence_rho.toFixed(3)}</div></div>
        </div>
      `;
    }

    async function loadPrediction(mid) {
      const d = await apiFetch(`api/predictions/${encodeURIComponent(mid)}`);
      renderMatrixPanel(`${d.home_team.name} vs ${d.away_team.name}`, `Pekan ${d.matchday} · ${d.venue || 'BRI Super League'}`, d.home_team.short_name, d.away_team.short_name, d.prediction);
    }

    document.getElementById('fixture-filters').addEventListener('click', (e) => {
      if (!e.target.dataset.filter) return;
      state.matchFilter = e.target.dataset.filter;
      document.querySelectorAll('#fixture-filters .pill').forEach((p) => p.classList.toggle('active', p === e.target));
      loadMatches();
    });

    document.getElementById('matchday-filter').addEventListener('change', (e) => {
      state.matchdayFilter = e.target.value;
      loadMatches();
    });

    document.getElementById('sync-ileague-btn').addEventListener('click', async () => {
      const btn = document.getElementById('sync-ileague-btn');
      btn.disabled = true;
      btn.textContent = '↻ Menyinkronkan...';
      try {
        const res = await apiFetch('api/indonesia/sync', { method: 'POST' });
        document.getElementById('sync-status-badge').textContent = `Tersinkron: ${res.synced_at_wib} (${res.finished_count} FT · ${res.scheduled_count} Jadwal)`;
        await loadHealth();
        await loadTeams();
        await loadMatches();
      } catch (err) {
        document.getElementById('sync-status-badge').textContent = `Gagal sync: ${err.message}`;
      } finally {
        btn.disabled = false;
        btn.textContent = '↻ Sync ILeague';
      }
    });

    document.getElementById('sim-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const h = document.getElementById('sim-home').value, a = document.getElementById('sim-away').value;
      if (h === a) return;
      const res = await apiFetch('api/indonesia/simulate', { method: 'POST', body: JSON.stringify({ home_team_id: h, away_team_id: a }) });
      renderMatrixPanel(`${res.home_team.name} vs ${res.away_team.name}`, 'Simulasi Custom BRI Super League 2026/27', res.home_team.short_name || h, res.away_team.short_name || a, res.prediction);
    });

    // ---- TAB 2: DIAGNOSTIK PASCA-LAGA & REKOMENDASI TAKTIS ----
    async function loadAnalysis(matchId) {
      if (!matchId) return;
      const d = await apiFetch(`api/indonesia/matches/${encodeURIComponent(matchId)}/analysis`);
      const div = d.divergence;
      const h = d.home_team, a = d.away_team;

      if (div) {
        const hDiff = div.home.gf_minus_xg, aDiff = div.away.gf_minus_xg;
        document.getElementById('analyst-kpis').innerHTML = `
          <div class="kpi"><div class="kpi-k">${esc(h.short_name)} GF vs xG</div><div class="kpi-v">${div.home.gf} <span style="font-size:15px; color:var(--text-3);">/ ${div.home.xg}</span></div><div class="kpi-s">Selisih: <strong class="mono" style="color:${hDiff < -0.99 ? 'var(--crimson)' : 'var(--emerald-deep)'};">${hDiff >= 0 ? '+' : ''}${hDiff}</strong></div></div>
          <div class="kpi"><div class="kpi-k">${esc(h.short_name)} GA vs xGA</div><div class="kpi-v">${div.home.ga} <span style="font-size:15px; color:var(--text-3);">/ ${div.home.xga}</span></div><div class="kpi-s">Tembakan diterima: <strong class="mono">${div.away.shots_total}</strong></div></div>
          <div class="kpi"><div class="kpi-k">PPDA (${esc(h.short_name)} / ${esc(a.short_name)})</div><div class="kpi-v">${div.home.ppda} / ${div.away.ppda}</div><div class="kpi-s">Ambang batas kelelahan pressing &gt; 16.0</div></div>
          <div class="kpi"><div class="kpi-k">Field Tilt (${esc(h.short_name)} / ${esc(a.short_name)})</div><div class="kpi-v">${div.home.field_tilt}% / ${div.away.field_tilt}%</div><div class="kpi-s">Dominasi umpan sepertiga akhir</div></div>
        `;
        document.getElementById('analyst-divergence').innerHTML = `
          <table class="tbl">
            <thead><tr><th>Metrik</th><th>${esc(h.name)}</th><th>${esc(a.name)}</th></tr></thead>
            <tbody>
              <tr><td>Gol / Expected Goals (xG)</td><td class="mono"><strong>${div.home.gf}</strong> vs ${div.home.xg} (${hDiff >= 0 ? '+' : ''}${hDiff})</td><td class="mono"><strong>${div.away.gf}</strong> vs ${div.away.xg} (${aDiff >= 0 ? '+' : ''}${aDiff})</td></tr>
              <tr><td>Kebobolan / xGA</td><td class="mono">${div.home.ga} vs ${div.home.xga} (${div.home.ga_minus_xga >= 0 ? '+' : ''}${div.home.ga_minus_xga})</td><td class="mono">${div.away.ga} vs ${div.away.xga} (${div.away.ga_minus_xga >= 0 ? '+' : ''}${div.away.ga_minus_xga})</td></tr>
              <tr><td>Tembakan (On Target)</td><td class="mono">${div.home.shots_total} (${div.home.shots_on_target})</td><td class="mono">${div.away.shots_total} (${div.away.shots_on_target})</td></tr>
              <tr><td>PPDA / Field Tilt</td><td class="mono">${div.home.ppda} / ${div.home.field_tilt}%</td><td class="mono">${div.away.ppda} / ${div.away.field_tilt}%</td></tr>
              <tr><td>Pelanggaran (Fouls)</td><td class="mono">${div.home.fouls}</td><td class="mono">${div.away.fouls}</td></tr>
            </tbody>
          </table>
        `;
      }

      document.getElementById('analyst-cards-sub').textContent = `${h.name} ${h.score}–${a.score} ${a.name} · ${d.tactical_cards.length} kartu rekomendasi otomatis`;
      document.getElementById('analyst-vid-wrap').innerHTML = `<button type="button" class="vid-btn" id="open-vid-modal-btn" style="border:none; cursor:pointer;">▶ Video Highlight</button>`;
      document.getElementById('open-vid-modal-btn').addEventListener('click', () => openHighlightModal(d));

      document.getElementById('analyst-cards-list').innerHTML = d.tactical_cards.map((c) => `
        <div class="rec-card ${esc(c.severity)}">
          <div class="rec-head">
            <div style="display:flex; align-items:center; gap:8px;">
              <span class="club-badge">${esc(c.team_short)}</span>
              <strong>${esc(c.title || c.category)}</strong>
            </div>
            <div style="display:flex; gap:6px;">
              <span class="tag ${c.severity === 'CRITICAL' ? 'crimson' : c.severity === 'WARNING' ? 'ochre' : 'emerald'}">${esc(c.severity)}</span>
              <span class="tag muted mono">${esc(c.category)}</span>
            </div>
          </div>
          <div style="font-size:13px; color:var(--text);">${esc(c.insight_text)}</div>
          <div class="rec-advice"><strong>Rekomendasi Pelatih:</strong> ${esc(c.actionable_recommendation)}</div>
        </div>
      `).join('');
    }

    document.getElementById('analyst-match-select').addEventListener('change', (e) => {
      state.analystMatchId = e.target.value;
      loadAnalysis(state.analystMatchId);
    });

    document.getElementById('ingest-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const statusEl = document.getElementById('ing-status');
      const h = document.getElementById('ing-h').value, a = document.getElementById('ing-a').value;
      if (h === a) { statusEl.textContent = 'Pilih dua klub berbeda.'; return; }
      statusEl.textContent = 'Mengkalkulasi ulang Dixon-Coles...';
      try {
        const res = await apiFetch('api/indonesia/matches/ingest', {
          method: 'POST',
          body: JSON.stringify({
            matchday: 14,
            home_team_id: h,
            away_team_id: a,
            home_score: Number(document.getElementById('ing-hs').value),
            away_score: Number(document.getElementById('ing-as').value),
            home_xg: Number(document.getElementById('ing-hxg').value),
            away_xg: Number(document.getElementById('ing-axg').value),
            home_shots: Number(document.getElementById('ing-hsh').value),
            away_shots: Number(document.getElementById('ing-ash').value),
            home_ppda: Number(document.getElementById('ing-ppda').value),
            home_field_tilt: Number(document.getElementById('ing-tilt').value),
          }),
        });
        statusEl.textContent = `✓ Tersimpan (${res.cards_generated} kartu taktis dibuat, γ=${res.dixon_coles_update.gamma_home_adv})`;
        state.analystMatchId = res.match_id;
        await loadHealth();
        await loadMatches();
        await loadAnalysis(res.match_id);
      } catch (err) {
        statusEl.textContent = `Error: ${err.message}`;
      }
    });

    // ---- TAB 3: SCOUTING TALENTA MUDA U-23 ----
    function renderDossier(p) {
      if (!p) return;
      document.getElementById('dossier-name').textContent = p.name;
      document.getElementById('dossier-sub').textContent = `${p.team_name} · ${p.position} · Lahir ${p.birth_date}`;
      const ids = p.external_ids || {};
      document.getElementById('dossier-body').innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
          <span class="tag emerald">${esc(p.recruitment_tag)}</span>
          <span class="tag muted mono">${esc(p.market_value_label)}</span>
        </div>
        <div class="param-grid" style="grid-template-columns:1fr 1fr;">
          <div class="param-card"><div class="param-k">Menit Bermain</div><div class="param-v">${p.minutes_played}' (${p.minutes_pct}%)</div></div>
          <div class="param-card"><div class="param-k">Kontribusi Gol</div><div class="param-v">${p.goals}G + ${p.assists}A (${p.goal_contributions})</div></div>
          <div class="param-card"><div class="param-k">Kaki Dominan</div><div class="param-v">${esc(p.dominant_foot || 'Right')}</div></div>
          <div class="param-card"><div class="param-k">Akhir Kontrak</div><div class="param-v">${esc(p.contract_expiry || '—')}</div></div>
          <div class="param-card"><div class="param-k">xT / 90</div><div class="param-v" style="color:var(--emerald-deep);">+${p.xt_per_90.toFixed(3)}</div></div>
          <div class="param-card"><div class="param-k">Caps Timnas Muda</div><div class="param-v">${p.youth_caps} caps</div></div>
        </div>
        <div style="margin-top:14px; font-size:12px; color:var(--text-2);">
          Transfermarkt ID: <strong class="mono">${esc(ids.transfermarkt_id || '—')}</strong> · API-Football: <strong class="mono">${esc(ids.api_football_id || '—')}</strong>
        </div>
      `;
    }

    async function loadScouting() {
      const search = document.getElementById('sc-search').value.trim();
      const maxAge = document.getElementById('sc-age').value;
      const club = document.getElementById('sc-club').value;
      const sortBy = document.getElementById('sc-sort').value;
      document.getElementById('sc-age-lbl').textContent = `${maxAge} th`;

      const qs = new URLSearchParams({ position: state.scoutPos, max_age: maxAge, team_id: club, sort_by: sortBy });
      if (search) qs.set('search', search);
      const res = await apiFetch(`api/indonesia/scouting/u23?${qs.toString()}`);
      const list = res.players || [];
      state.scoutPlayers = list;

      const gems = list.filter((p) => p.recruitment_tag === 'Breakout Gem').length;
      const avgMins = list.length ? Math.round(list.reduce((a,b)=>a+b.minutes_played, 0) / list.length) : 0;
      const totGA = list.reduce((a,b)=>a+b.goal_contributions, 0);
      document.getElementById('scout-kpis').innerHTML = `
        <div class="kpi"><div class="kpi-k">Prospek U-23 Lolos Filter</div><div class="kpi-v">${list.length}</div><div class="kpi-s">Usia ≤ ${maxAge} tahun (Liga 1)</div></div>
        <div class="kpi"><div class="kpi-k">Breakout Gems</div><div class="kpi-v" style="color:var(--emerald-deep);">${gems}</div><div class="kpi-s">Efisiensi (Menit × Performa) / Nilai Pasar</div></div>
        <div class="kpi"><div class="kpi-k">Rata-rata Menit</div><div class="kpi-v">${avgMins}'</div><div class="kpi-s">Reguler di 13 pekan Liga 1</div></div>
        <div class="kpi"><div class="kpi-k">Total Kontribusi Gol</div><div class="kpi-v">${totGA} G+A</div><div class="kpi-s">Akumulasi gol &amp; asis talenta U-23</div></div>
      `;

      const sel = list.find((p) => p.player_id === state.selectedPlayerId) || list[0] || null;
      state.selectedPlayerId = sel ? sel.player_id : null;
      renderDossier(sel);

      const tbody = document.getElementById('scout-tbody');
      tbody.innerHTML = list.length ? list.map((p) => `
        <tr class="${p.player_id === state.selectedPlayerId ? 'selected' : ''}" data-pid="${esc(p.player_id)}">
          <td><div style="display:flex; align-items:center; gap:8px;"><span class="club-badge">${esc(p.team_short)}</span><div><strong>${esc(p.name)}</strong><div style="font-size:11.5px; color:var(--text-3);">${esc(p.team_name)}</div></div></div></td>
          <td class="mono" style="font-weight:700;">${esc(p.position)}</td>
          <td class="mono">${p.age}</td>
          <td><div class="meter"><div class="meter-bar"><div class="meter-fill" style="width:${p.minutes_pct}%"></div></div><span class="mono" style="font-size:12px;">${p.minutes_played}'</span></div></td>
          <td class="mono" style="font-weight:600;">${p.goals}G + ${p.assists}A</td>
          <td><span class="tag muted mono">${esc(p.market_value_label)}</span></td>
          <td class="mono" style="font-weight:700; color:var(--emerald-deep);">${p.scouting_score}</td>
          <td><span class="tag ${p.recruitment_tag === 'Breakout Gem' ? 'emerald' : p.recruitment_tag === 'Key U-23 Starter' ? 'cobalt' : 'ochre'}">${esc(p.recruitment_tag)}</span></td>
        </tr>
      `).join('') : `<tr><td colspan="8" style="text-align:center; padding:26px; color:var(--text-3);">Tidak ada pemain sesuai filter.</td></tr>`;

      tbody.querySelectorAll('tr[data-pid]').forEach((tr) => {
        tr.addEventListener('click', () => {
          state.selectedPlayerId = tr.dataset.pid;
          tbody.querySelectorAll('tr').forEach((r) => r.classList.toggle('selected', r.dataset.pid === state.selectedPlayerId));
          renderDossier(state.scoutPlayers.find((p) => p.player_id === state.selectedPlayerId));
        });
      });
    }

    document.getElementById('sc-pos-pills').addEventListener('click', (e) => {
      if (!e.target.dataset.pos) return;
      state.scoutPos = e.target.dataset.pos;
      document.querySelectorAll('#sc-pos-pills .pill').forEach((p) => p.classList.toggle('active', p === e.target));
      loadScouting();
    });
    ['sc-search', 'sc-age', 'sc-club', 'sc-sort'].forEach((id) => {
      document.getElementById(id).addEventListener('input', loadScouting);
      document.getElementById(id).addEventListener('change', loadScouting);
    });

    // ---- TAB 4: MATRIKS LAWAN & TREN MENIT AKHIR ----
    async function loadOpposition(teamId) {
      const d = await apiFetch(`api/indonesia/tactics/opposition/${encodeURIComponent(teamId)}`);
      const b = d.benchmarks;
      document.getElementById('opp-kpis').innerHTML = `
        <div class="kpi"><div class="kpi-k">Formasi Utama</div><div class="kpi-v">${esc(d.preferred_formation)}</div><div class="kpi-s">Home Adv γ +${b.baseline_home_advantage.toFixed(2)}</div></div>
        <div class="kpi"><div class="kpi-k">Kebobolan Menit 75–90'</div><div class="kpi-v" style="color:${b.late_vulnerability_alert ? 'var(--crimson)' : 'var(--emerald-deep)'};">${b.late_goal_conceded_pct}%</div><div class="kpi-s">${b.late_vulnerability_alert ? '⚠ Rentan Menit Akhir (>30%)' : 'Stabil di kuartal akhir'}</div></div>
        <div class="kpi"><div class="kpi-k">Ketergantungan Bola Mati</div><div class="kpi-v">${b.set_piece_goal_pct}%</div><div class="kpi-s">Persentase gol dari set-piece</div></div>
        <div class="kpi"><div class="kpi-k">Rata-Rata Jarak Tandang</div><div class="kpi-v">${Math.round(b.avg_travel_distance_km).toLocaleString()} km</div><div class="kpi-s">Indeks Form Decay: <strong class="mono">${d.time_decayed_form_index}%</strong></div></div>
      `;

      document.getElementById('opp-iv-sub').textContent = `Profil kebobolan ${d.team.name} per 15 menit (TSG PT LIB)`;
      const maxIv = Math.max(35, ...d.minute_intervals.map((x) => x.pct));
      document.getElementById('opp-intervals').innerHTML = d.minute_intervals.map((iv) => {
        const col = iv.interval === "75-90'" && iv.pct > 30 ? 'var(--crimson)' : (iv.pct >= 20 ? 'var(--ochre)' : 'var(--cobalt)');
        return `
          <div class="iv-bar-row">
            <span class="mono" style="font-weight:700; font-size:12.5px;">${esc(iv.interval)}</span>
            <div class="iv-track">
              <div class="iv-fill" style="width:${Math.max(12, Math.round((iv.pct / maxIv) * 100))}%; background:${col};">${iv.pct}%</div>
            </div>
            <span class="mono" style="font-size:11.5px; color:var(--text-2); text-align:right;">~${iv.est_goals} gol</span>
          </div>
        `;
      }).join('');

      document.getElementById('opp-zone-sub').textContent = `Ringkasan TSG & zona bahaya ${d.team.name}`;
      document.getElementById('opp-zones').innerHTML = `
        <div class="rec-card INFO" style="margin-bottom:12px;">
          <strong>Ringkasan TSG PT LIB</strong>
          <div style="font-size:12.5px; margin-top:4px;">${esc(d.tsg_notes)}</div>
        </div>
        ${(d.danger_zones || []).map((z) => `
          <div class="rec-card ${z.threat === 'CRITICAL' ? 'CRITICAL' : 'WARNING'}" style="margin-bottom:10px;">
            <div class="rec-head"><strong>${esc(z.zone)}</strong><span class="tag ${z.threat === 'CRITICAL' ? 'crimson' : 'ochre'}">${esc(z.threat)}</span></div>
            <div style="font-size:12.5px;">${esc(z.note)}</div>
          </div>
        `).join('')}
      `;

      document.getElementById('opp-recent-tbody').innerHTML = (d.recent_matches || []).map((m) => `
        <tr>
          <td class="mono">MD ${m.matchday}</td>
          <td class="mono">${esc(m.venue)}</td>
          <td><strong>${esc(m.opponent_name)}</strong> (${esc(m.opponent_short)})</td>
          <td class="mono" style="font-weight:700;">${esc(m.score)}</td>
          <td><span class="tag ${m.result === 'W' ? 'emerald' : m.result === 'D' ? 'ochre' : 'crimson'}">${esc(m.result)}</span></td>
          <td class="mono">${m.xg.toFixed(2)} / ${m.xga.toFixed(2)}</td>
          <td class="mono">${m.decay_weight.toFixed(3)}</td>
        </tr>
      `).join('');
    }

    document.getElementById('opp-team-select').addEventListener('change', (e) => {
      state.oppTeamId = e.target.value;
      loadOpposition(state.oppTeamId);
    });

    // ---- TAB 5: ANALYST MATCH TRACKER (MANUAL — 100% LEGAL) ----
    const trk = {
      matchId: null,
      matchday: 11,
      homeId: 'PERSITA',
      awayId: 'PERSIB',
      homeName: 'Persita Tangerang',
      awayName: 'Persib Bandung',
      homeShort: 'PTR',
      awayShort: 'PSB',
      venue: 'Banten International Stadium',
      minute: 0,
      running: false,
      timerHandle: null,
      homeGoals: 0,
      awayGoals: 0,
      homeShots: 0,
      awayShots: 0,
      homeXg: 0,
      awayXg: 0,
      homeRed: 0,
      awayRed: 0,
      events: [],
    };

    function populateTrackerFixtures() {
      const sel = document.getElementById('trk-fixture-sel');
      if (!sel || !state.matches.length) return;
      const upcoming = state.matches.filter((m) => m.status === 'SCHEDULED');
      const pool = upcoming.length ? upcoming : state.matches.slice(0, 12);
      if (sel.options.length === 0) {
        sel.innerHTML = pool.map((m) => `<option value="${esc(m.match_id)}">Pekan ${m.matchday}: ${esc(m.home_team_name)} vs ${esc(m.away_team_name)} (${esc(m.match_date.slice(0,16))})</option>`).join('');
        selectTrackerFixture(pool[0].match_id);
      }
    }

    function selectTrackerFixture(mid) {
      const m = state.matches.find((x) => x.match_id === mid);
      if (!m) return;
      stopTrackerTimer();
      trk.matchId = m.match_id;
      trk.matchday = m.matchday;
      trk.homeId = m.home_team_id;
      trk.awayId = m.away_team_id;
      trk.homeName = m.home_team_name;
      trk.awayName = m.away_team_name;
      trk.homeShort = m.home_team_short;
      trk.awayShort = m.away_team_short;
      trk.venue = m.venue || 'BRI Super League';
      resetTrackerState();
    }

    function resetTrackerState() {
      stopTrackerTimer();
      trk.minute = 0; trk.homeGoals = 0; trk.awayGoals = 0;
      trk.homeShots = 0; trk.awayShots = 0; trk.homeXg = 0; trk.awayXg = 0;
      trk.homeRed = 0; trk.awayRed = 0; trk.events = [];
      document.getElementById('trk-save-msg').textContent = '';
      renderTrackerUI();
      refreshTrackerInPlay();
    }

    function stopTrackerTimer() {
      if (trk.timerHandle) { clearInterval(trk.timerHandle); trk.timerHandle = null; }
      trk.running = false;
      const btn = document.getElementById('trk-timer-btn');
      if (btn) btn.textContent = '▶ Mulai Timer';
    }

    function toggleTrackerTimer() {
      if (trk.running) { stopTrackerTimer(); return; }
      if (trk.minute >= 90) trk.minute = 0;
      trk.running = true;
      document.getElementById('trk-timer-btn').textContent = '⏸ Jeda Timer';
      // 1 football minute every 60s real time (analysts can also use +1', +5', or slider anytime)
      trk.timerHandle = setInterval(() => {
        if (trk.minute >= 90) { stopTrackerTimer(); return; }
        trk.minute += 1;
        renderTrackerUI();
        refreshTrackerInPlay();
        if (trk.minute === 45) stopTrackerTimer();
      }, 60000);
    }

    function renderTrackerUI() {
      document.getElementById('trk-match-title').textContent = `${trk.homeName} vs ${trk.awayName}`;
      document.getElementById('trk-match-sub').textContent = `Pekan ${trk.matchday} · ${trk.venue} · Pencatatan Manual Analis`;
      document.getElementById('trk-h-code').textContent = `HOME · ${trk.homeShort}`;
      document.getElementById('trk-a-code').textContent = `AWAY · ${trk.awayShort}`;
      document.getElementById('trk-h-name').textContent = trk.homeName;
      document.getElementById('trk-a-name').textContent = trk.awayName;
      document.getElementById('trk-h-btn-lbl').textContent = `Event ${trk.homeName}`;
      document.getElementById('trk-a-btn-lbl').textContent = `Event ${trk.awayName}`;
      document.getElementById('trk-score').textContent = `${trk.homeGoals} – ${trk.awayGoals}`;
      const phase = trk.minute === 0 ? 'Pra-Laga' : trk.minute === 45 ? 'HT' : trk.minute >= 90 ? 'FT' : (trk.minute < 45 ? 'Babak 1' : 'Babak 2');
      document.getElementById('trk-clock').textContent = `${trk.minute}' · ${phase}`;
      document.getElementById('trk-min-lbl').textContent = `Menit ${trk.minute}'`;
      document.getElementById('trk-min-slider').value = String(trk.minute);
      document.getElementById('trk-h-stats').textContent = `Tembakan ${trk.homeShots} · xG ${trk.homeXg.toFixed(2)} · RC ${trk.homeRed}`;
      document.getElementById('trk-a-stats').textContent = `Tembakan ${trk.awayShots} · xG ${trk.awayXg.toFixed(2)} · RC ${trk.awayRed}`;

      const tl = document.getElementById('trk-timeline');
      tl.innerHTML = trk.events.length ? trk.events.slice().reverse().map((ev) => `
        <div style="padding:8px 0; border-bottom:1px solid var(--border); display:flex; justify-content:space-between; gap:8px; font-size:12.5px;">
          <div><span class="mono" style="font-weight:700; color:var(--emerald-deep); margin-right:6px;">${ev.minute}'</span><span class="club-badge" style="margin-right:6px;">${esc(ev.teamShort)}</span><strong>${esc(ev.label)}</strong></div>
          <span class="mono" style="color:var(--text-3);">${ev.xgDelta ? `+${ev.xgDelta.toFixed(2)} xG` : (ev.type === 'RED_CARD' ? 'Kartu Merah' : '')}</span>
        </div>
      `).join('') : `<div style="color:var(--text-3); font-size:12.5px;">Belum ada event dicatat. Klik tombol event saat menonton siaran resmi.</div>`;

      // TSG 75-90' late-goal warning when entering final quarter
      const alertBox = document.getElementById('trk-late-alert');
      const htObj = state.teams.find((t) => t.team_id === trk.homeId);
      const atObj = state.teams.find((t) => t.team_id === trk.awayId);
      const warns = [];
      if (trk.minute >= 65 && htObj && htObj.late_goal_conceded_pct > 30) warns.push(`${htObj.name} rentan menit 75–90' (${htObj.late_goal_conceded_pct}% kebobolan TSG)`);
      if (trk.minute >= 65 && atObj && atObj.late_goal_conceded_pct > 30) warns.push(`${atObj.name} rentan menit 75–90' (${atObj.late_goal_conceded_pct}% kebobolan TSG)`);
      alertBox.innerHTML = warns.length ? `<div class="tag crimson" style="display:block; padding:6px 10px; border-radius:7px;">⚠ Peringatan Menit Akhir TSG: ${esc(warns.join(' · '))}</div>` : '';
    }

    async function refreshTrackerInPlay() {
      try {
        const res = await apiFetch('api/indonesia/inplay-calc', {
          method: 'POST',
          body: JSON.stringify({
            home_team_id: trk.homeId,
            away_team_id: trk.awayId,
            home_goals: trk.homeGoals,
            away_goals: trk.awayGoals,
            minute: trk.minute,
            home_red_cards: trk.homeRed,
            away_red_cards: trk.awayRed,
          }),
        });
        const ip = res.in_play, pm = res.pre_match;
        document.getElementById('trk-bar-h').style.width = pct(ip.prob_home_win);
        document.getElementById('trk-bar-d').style.width = pct(ip.prob_draw);
        document.getElementById('trk-bar-a').style.width = pct(ip.prob_away_win);
        document.getElementById('trk-p-h').textContent = `${trk.homeShort} ${pct(ip.prob_home_win)}`;
        document.getElementById('trk-p-d').textContent = `Seri ${pct(ip.prob_draw)}`;
        document.getElementById('trk-p-a').textContent = `${trk.awayShort} ${pct(ip.prob_away_win)}`;
        document.getElementById('trk-rem-xg').textContent = `Sisa xG: ${ip.remaining_expected_home_goals.toFixed(2)} – ${ip.remaining_expected_away_goals.toFixed(2)}`;
        document.getElementById('trk-pre-ref').textContent = `Pra-Laga (0'): ${trk.homeShort} ${pct(pm.prob_home_win)} · Seri ${pct(pm.prob_draw)} · ${trk.awayShort} ${pct(pm.prob_away_win)} (xG ${pm.expected_home_goals.toFixed(2)} – ${pm.expected_away_goals.toFixed(2)})`;
      } catch (_err) { /* ignore before teams load */ }
    }

    function logTrackerEvent(side, type) {
      const isHome = side === 'home';
      const ev = { minute: trk.minute, side, type, teamShort: isHome ? trk.homeShort : trk.awayShort, xgDelta: 0, label: '' };
      if (type === 'GOAL') {
        if (isHome) { trk.homeGoals += 1; trk.homeShots += 1; trk.homeXg += 0.34; }
        else { trk.awayGoals += 1; trk.awayShots += 1; trk.awayXg += 0.34; }
        ev.xgDelta = 0.34; ev.label = `GOL! (${trk.homeGoals}–${trk.awayGoals})`;
      } else if (type === 'BIG_CHANCE') {
        if (isHome) { trk.homeShots += 1; trk.homeXg += 0.30; } else { trk.awayShots += 1; trk.awayXg += 0.30; }
        ev.xgDelta = 0.30; ev.label = 'Peluang Emas (Big Chance)';
      } else if (type === 'SHOT') {
        if (isHome) { trk.homeShots += 1; trk.homeXg += 0.08; } else { trk.awayShots += 1; trk.awayXg += 0.08; }
        ev.xgDelta = 0.08; ev.label = 'Tembakan ke Arah Gawang';
      } else if (type === 'RED_CARD') {
        if (isHome) trk.homeRed += 1; else trk.awayRed += 1;
        ev.label = 'Kartu Merah (Penyesuaian Dixon-Coles aktif)';
      }
      trk.events.push(ev);
      renderTrackerUI();
      refreshTrackerInPlay();
    }

    function undoTrackerEvent() {
      const ev = trk.events.pop();
      if (!ev) return;
      const isHome = ev.side === 'home';
      if (ev.type === 'GOAL') {
        if (isHome) { trk.homeGoals = Math.max(0, trk.homeGoals - 1); trk.homeShots = Math.max(0, trk.homeShots - 1); trk.homeXg = Math.max(0, trk.homeXg - 0.34); }
        else { trk.awayGoals = Math.max(0, trk.awayGoals - 1); trk.awayShots = Math.max(0, trk.awayShots - 1); trk.awayXg = Math.max(0, trk.awayXg - 0.34); }
      } else if (ev.type === 'BIG_CHANCE') {
        if (isHome) { trk.homeShots = Math.max(0, trk.homeShots - 1); trk.homeXg = Math.max(0, trk.homeXg - 0.30); }
        else { trk.awayShots = Math.max(0, trk.awayShots - 1); trk.awayXg = Math.max(0, trk.awayXg - 0.30); }
      } else if (ev.type === 'SHOT') {
        if (isHome) { trk.homeShots = Math.max(0, trk.homeShots - 1); trk.homeXg = Math.max(0, trk.homeXg - 0.08); }
        else { trk.awayShots = Math.max(0, trk.awayShots - 1); trk.awayXg = Math.max(0, trk.awayXg - 0.08); }
      } else if (ev.type === 'RED_CARD') {
        if (isHome) trk.homeRed = Math.max(0, trk.homeRed - 1); else trk.awayRed = Math.max(0, trk.awayRed - 1);
      }
      renderTrackerUI();
      refreshTrackerInPlay();
    }

    document.getElementById('trk-fixture-sel').addEventListener('change', (e) => selectTrackerFixture(e.target.value));
    document.getElementById('trk-timer-btn').addEventListener('click', toggleTrackerTimer);
    document.getElementById('trk-reset-btn').addEventListener('click', resetTrackerState);
    document.getElementById('trk-undo-btn').addEventListener('click', undoTrackerEvent);
    document.getElementById('trk-p1-btn').addEventListener('click', () => { trk.minute = Math.min(90, trk.minute + 1); renderTrackerUI(); refreshTrackerInPlay(); });
    document.getElementById('trk-p5-btn').addEventListener('click', () => { trk.minute = Math.min(90, trk.minute + 5); renderTrackerUI(); refreshTrackerInPlay(); });
    document.getElementById('trk-ht-btn').addEventListener('click', () => { stopTrackerTimer(); trk.minute = 45; renderTrackerUI(); refreshTrackerInPlay(); });
    document.getElementById('trk-ft-btn').addEventListener('click', () => { stopTrackerTimer(); trk.minute = 90; renderTrackerUI(); refreshTrackerInPlay(); });
    document.getElementById('trk-min-slider').addEventListener('input', (e) => { trk.minute = Number(e.target.value); renderTrackerUI(); refreshTrackerInPlay(); });
    document.querySelectorAll('.trk-ev').forEach((b) => b.addEventListener('click', () => logTrackerEvent(b.dataset.side, b.dataset.ev)));

    document.getElementById('trk-save-btn').addEventListener('click', async () => {
      const msg = document.getElementById('trk-save-msg');
      msg.textContent = 'Menyimpan & mengevaluasi taktik...';
      try {
        const body = {
          match_id: trk.matchId || undefined,
          matchday: trk.matchday,
          home_team_id: trk.homeId,
          away_team_id: trk.awayId,
          home_score: trk.homeGoals,
          away_score: trk.awayGoals,
          home_xg: Number(Math.max(0.25, trk.homeXg).toFixed(2)),
          away_xg: Number(Math.max(0.20, trk.awayXg).toFixed(2)),
          home_shots: Math.max(trk.homeShots, trk.homeGoals + 1),
          away_shots: Math.max(trk.awayShots, trk.awayGoals + 1),
        };
        if (trk.homeRed > 0 || trk.awayRed > 0) {
          body.anomaly_type = 'RED_CARD_IMPACT';
          body.affected_team_id = trk.homeRed >= trk.awayRed ? trk.homeId : trk.awayId;
          body.tactical_explanation = `Catatan Analyst Tracker: terjadi kartu merah (${trk.homeShort} ${trk.homeRed} RC, ${trk.awayShort} ${trk.awayRed} RC) yang mengubah dinamika xG dan skor akhir.`;
        }
        const res = await apiFetch('api/indonesia/matches/ingest', { method: 'POST', body: JSON.stringify(body) });
        msg.textContent = `✓ Tersimpan (${res.cards_generated} kartu taktis dibuat)`;
        state.analystMatchId = res.match_id;
        await loadHealth();
        await loadTeams();
        await loadMatches();
        await loadAnalysis(res.match_id);
        switchTab('analyst');
      } catch (err) {
        msg.textContent = `Error: ${err.message}`;
      }
    });

    // ---- AUTO-TRACKER 1 LAGA PILIHAN PEKAN INI (API-FOOTBALL FREE TIER) ----
    let fmPollHandle = null;

    function populateFeaturedSelect() {
      const sel = document.getElementById('fm-match-select');
      if (!sel || !state.matches.length) return;
      const sched = state.matches.filter((m) => m.status === 'SCHEDULED');
      const pool = sched.length ? sched : state.matches.slice(0, 12);
      sel.innerHTML = pool.map((m) => `<option value="${esc(m.match_id)}">Pekan ${m.matchday}: ${esc(m.home_team_name)} vs ${esc(m.away_team_name)} (${esc(m.match_date.slice(0,16))})</option>`).join('');
    }

    function renderFeaturedMatch(d) {
      const b = d.daily_budget || { requests_used: 0, max_requests: 95 };
      document.getElementById('fm-budget-tag').textContent = `Kuota Hari Ini: ${b.requests_used} / ${b.max_requests} req`;
      document.getElementById('fm-state-tag').textContent = d.poll_reason || d.window_state || 'STANDBY';
      const kb = document.getElementById('fm-key-badge');
      kb.textContent = d.configured ? `Key Aktif (${d.api_key_masked})` : 'Belum Ada Key';
      kb.className = `tag mono ${d.configured ? 'emerald' : 'ochre'}`;

      const m = d.featured_match;
      const card = document.getElementById('fm-match-card');
      if (!m) {
        card.innerHTML = `<div style="font-size:12.5px; color:var(--text-3);">Belum ada jadwal pertandingan pilihan.</div>`;
        return;
      }
      const sel = document.getElementById('fm-match-select');
      if (sel && [...sel.options].some((o) => o.value === m.match_id)) sel.value = m.match_id;

      const snap = d.live_snapshot;
      const ip = d.in_play || d.pre_match;
      const scoreTxt = snap ? `${snap.home_goals} – ${snap.away_goals}` : (m.home_score !== null ? `${m.home_score} – ${m.away_score}` : m.match_date.slice(11, 16));
      const clockTxt = snap
        ? `${snap.status_short} · ${snap.minute}' (Update ${snap.fetched_at_wib})`
        : (d.window_state === 'BEFORE_WINDOW'
            ? `Tidur (0 req) · Kick-off ${d.minutes_to_kickoff > 60 ? `${Math.round(d.minutes_to_kickoff/60)} jam lagi` : `${d.minutes_to_kickoff} menit lagi`}`
            : (d.configured ? 'Jendela Laga Aktif · Polling 90d' : 'Menunggu API Key gratis (atau pakai Mode Manual di bawah)'));

      card.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; font-size:11.5px; color:var(--text-3); margin-bottom:8px;">
          <span class="mono">Pekan ${m.matchday} · ${esc(m.match_date.slice(0,16))} WIB · ${esc(m.venue || '')}</span>
          <span class="tag ${snap ? 'emerald' : 'cobalt'} mono">${esc(clockTxt)}</span>
        </div>
        <div style="display:grid; grid-template-columns:1fr auto 1fr; align-items:center; gap:10px; font-weight:700; font-size:15px; margin-bottom:10px;">
          <div><span class="club-badge">${esc(m.home_team_short)}</span> ${esc(m.home_team_name)}</div>
          <div class="mono" style="font-size:20px; padding:3px 12px; border-radius:8px; background:var(--bg-surface); border:1px solid var(--border);">${esc(scoreTxt)}</div>
          <div style="text-align:right;">${esc(m.away_team_name)} <span class="club-badge">${esc(m.away_team_short)}</span></div>
        </div>
        <div class="prob-track" style="height:12px;">
          <div class="prob-seg h" style="width:${pct(ip.prob_home_win)}"></div>
          <div class="prob-seg d" style="width:${pct(ip.prob_draw)}"></div>
          <div class="prob-seg a" style="width:${pct(ip.prob_away_win)}"></div>
        </div>
        <div class="prob-meta" style="font-weight:700;">
          <span style="color:var(--emerald-deep);">${esc(m.home_team_short)} ${pct(ip.prob_home_win)}</span>
          <span style="color:var(--ochre);">Seri ${pct(ip.prob_draw)}</span>
          <span style="color:var(--cobalt);">${esc(m.away_team_short)} ${pct(ip.prob_away_win)}</span>
        </div>
        ${(snap && snap.events && snap.events.length) ? `<div style="margin-top:10px; padding-top:8px; border-top:1px solid var(--border); font-size:11.5px; display:flex; flex-wrap:wrap; gap:6px;">${snap.events.slice(-6).map((e) => `<span class="tag ${e.type === 'GOAL' ? 'emerald' : 'ochre'} mono">${e.minute}' ${esc(e.team)} ${esc(e.detail)}</span>`).join('')}</div>` : ''}
        ${d.poll_error ? `<div class="tag crimson" style="margin-top:8px; display:block; padding:6px 9px; border-radius:6px;">${esc(d.poll_error)}</div>` : ''}
        ${d.auto_ingested ? `<div class="tag emerald" style="margin-top:8px; display:block; padding:6px 9px; border-radius:6px;">✓ Full-Time terdeteksi! Hasil otomatis disimpan ke Diagnostik &amp; Dixon-Coles diperbarui.</div>` : ''}
      `;

      // Schedule gentle 90-second auto-refresh ONLY when configured AND inside active match window
      if (fmPollHandle) { clearTimeout(fmPollHandle); fmPollHandle = null; }
      if (d.configured && d.auto_enabled && d.window_state === 'ACTIVE_WINDOW' && d.poll_reason !== 'COMPLETED_AUTO_STOPPED') {
        fmPollHandle = setTimeout(() => loadFeaturedMatch(false), 92000);
      }
    }

    async function loadFeaturedMatch(force = false) {
      try {
        const d = await apiFetch(`api/indonesia/featured-match/status?force=${force ? 'true' : 'false'}`);
        renderFeaturedMatch(d);
      } catch (_err) {}
    }

    document.getElementById('fm-check-btn').addEventListener('click', () => loadFeaturedMatch(true));
    document.getElementById('fm-set-match-btn').addEventListener('click', async () => {
      const mid = document.getElementById('fm-match-select').value;
      if (!mid) return;
      const d = await apiFetch('api/indonesia/featured-match/select', { method: 'POST', body: JSON.stringify({ match_id: mid, auto_enabled: true }) });
      renderFeaturedMatch(d);
      document.getElementById('fm-config-msg').textContent = '✓ Laga Pilihan Pekan Ini diperbarui.';
    });
    document.getElementById('fm-save-key-btn').addEventListener('click', async () => {
      const inp = document.getElementById('fm-apikey-input');
      const msg = document.getElementById('fm-config-msg');
      if (!inp.value.trim()) { msg.textContent = 'Tempel API Key Anda terlebih dahulu.'; return; }
      try {
        const res = await apiFetch('api/indonesia/featured-match/config', { method: 'POST', body: JSON.stringify({ api_key: inp.value.trim() }) });
        inp.value = '';
        msg.textContent = `✓ ${res.message}`;
        await loadFeaturedMatch(false);
      } catch (err) {
        msg.textContent = `Gagal simpan key: ${err.message}`;
      }
    });

    function safeCopyText(text, btn) {
      const done = () => { const o = btn.textContent; btn.textContent = '✓ Tersalin!'; setTimeout(() => { btn.textContent = o; }, 1800); };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done).catch(() => {
          const ta = document.createElement('textarea'); ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
          document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); } catch (_e) {}
          document.body.removeChild(ta); done();
        });
      } else {
        const ta = document.createElement('textarea'); ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
        document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); } catch (_e) {}
        document.body.removeChild(ta); done();
      }
    }

    function openHighlightModal(d) {
      let modal = document.getElementById('vid-highlight-modal');
      if (!modal) {
        modal = document.createElement('div');
        modal.id = 'vid-highlight-modal';
        modal.style.cssText = 'position:fixed; inset:0; z-index:80; background:rgba(20,26,33,0.58); display:flex; align-items:center; justify-content:center; padding:16px;';
        modal.addEventListener('click', (e) => { if (e.target === modal) modal.style.display = 'none'; });
        document.body.appendChild(modal);
      }
      const h = d.home_team, a = d.away_team, vd = d.video_diagnostic || {};
      const md = d.matchday || 11;
      const q = encodeURIComponent(`${h.name} vs ${a.name} BRI Super League 2026`);
      const links = [
        { label: 'Vidio Official (Host Broadcaster)', url: `https://www.vidio.com/search?q=${q}`, tag: 'RESMI' },
        { label: `ILeague Match Center (Pekan ${md})`, url: `https://www.ileague.id/fixtures/index/BRI_SUPER_LEAGUE_2026-27/${md}`, tag: 'STATISTIK' },
        { label: 'YouTube Highlight Search', url: d.video_highlight_url || `https://www.youtube.com/results?search_query=${q}+highlights`, tag: 'YOUTUBE' },
      ];
      modal.innerHTML = `
        <div class="sheet" style="width:100%; max-width:540px;">
          <div class="sheet-head">
            <div>
              <h2 class="sheet-title">Video Highlight &amp; Ringkasan Momen — Pekan ${md}</h2>
              <div class="sheet-sub">${esc(h.name)} ${h.score}–${a.score} ${esc(a.name)}</div>
            </div>
            <button type="button" class="btn-sm" id="close-vid-modal">✕ Tutup</button>
          </div>
          <div class="sheet-body" style="display:flex; flex-direction:column; gap:12px;">
            <div class="rec-card INFO" style="margin:0;">
              <strong>${vd.has_anomaly ? `Konteks Anomali: ${esc(vd.anomaly_type)}` : 'Ringkasan Diagnostik Laga'}</strong>
              <div style="font-size:12.5px; margin-top:4px;">${esc(vd.tactical_explanation || 'Gunakan tautan resmi di bawah untuk meninjau cuplikan momen kunci dan perbandingan xG laga ini.')}</div>
            </div>
            <div style="font-size:12px; color:var(--text-2);">
              Pilih <strong>Buka ↗</strong> di browser/HP Android Anda, atau klik <strong>Salin Link</strong> bila dibuka di panel preview:
            </div>
            ${links.map((lk, idx) => `
              <div style="padding:10px; border-radius:9px; background:var(--bg-elevated); border:1px solid var(--border);">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px; font-size:12px;">
                  <strong>${esc(lk.label)}</strong><span class="tag muted mono">${esc(lk.tag)}</span>
                </div>
                <div style="display:flex; gap:6px; flex-wrap:wrap;">
                  <input readonly class="input mono" style="height:31px; font-size:11.5px; flex:1; min-width:160px;" value="${esc(lk.url)}" onclick="this.select()" />
                  <a href="${esc(lk.url)}" target="_blank" rel="noopener noreferrer" class="btn-sm" style="height:31px; display:inline-flex; align-items:center; text-decoration:none; white-space:nowrap;">Buka ↗</a>
                  <button type="button" class="btn-primary copy-vid-btn" data-copy-idx="${idx}" style="height:31px; font-size:11.5px; white-space:nowrap;">Salin Link</button>
                </div>
              </div>
            `).join('')}
          </div>
        </div>
      `;
      modal.style.display = 'flex';
      document.getElementById('close-vid-modal').addEventListener('click', () => { modal.style.display = 'none'; });
      modal.querySelectorAll('.copy-vid-btn').forEach((btn) => {
        btn.addEventListener('click', () => safeCopyText(links[Number(btn.dataset.copyIdx)].url, btn));
      });
    }

    // ==================== ANDROID / DESKTOP PWA INSTALL & SERVICE WORKER ====================
    let deferredInstallPrompt = null;
    const pwaInstallBtn = document.getElementById('pwa-install-btn');

    window.addEventListener('beforeinstallprompt', (e) => {
      e.preventDefault();
      deferredInstallPrompt = e;
      if (pwaInstallBtn) pwaInstallBtn.style.display = 'inline-flex';
    });

    if (pwaInstallBtn) {
      pwaInstallBtn.addEventListener('click', async () => {
        if (!deferredInstallPrompt) return;
        deferredInstallPrompt.prompt();
        try {
          await deferredInstallPrompt.userChoice;
        } catch (_) {}
        deferredInstallPrompt = null;
        pwaInstallBtn.style.display = 'none';
      });
    }

    window.addEventListener('appinstalled', () => {
      deferredInstallPrompt = null;
      if (pwaInstallBtn) pwaInstallBtn.style.display = 'none';
    });

    if ('serviceWorker' in navigator) {
      window.addEventListener('load', () => {
        navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {});
      });
    }

    (async () => {
      await loadHealth();
      await loadTeams();
      await loadMatches();
      populateTrackerFixtures();
      populateFeaturedSelect();
      await loadFeaturedMatch(false);
      loadScouting();
    })();
  </script>
</body>
</html>
"""
