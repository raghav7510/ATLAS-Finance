import { useEffect, useState } from 'react';

type Section = 'Overview' | 'Market Monitor' | 'Stock Intelligence' | 'Portfolio Review' | 'Research Workspace' | 'About ATLAS';
type ApiHealth = { status?: string; service?: string; timestamp?: string };

const sections: Section[] = ['Overview', 'Market Monitor', 'Stock Intelligence', 'Portfolio Review', 'Research Workspace', 'About ATLAS'];
const apiBase = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') ?? '';

function App() {
  const [active, setActive] = useState<Section>('Overview');
  const [health, setHealth] = useState<'checking' | 'online' | 'unavailable'>('checking');
  const [healthDetail, setHealthDetail] = useState<ApiHealth | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 5000);
    fetch(`${apiBase}/api/v1/health`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error(`API returned ${response.status}`);
        return (await response.json()) as ApiHealth;
      })
      .then((data) => { setHealthDetail(data); setHealth('online'); })
      .catch(() => setHealth('unavailable'))
      .finally(() => window.clearTimeout(timeout));
    return () => { controller.abort(); window.clearTimeout(timeout); };
  }, []);

  const descriptions: Record<Section, string> = {
    Overview: 'A consolidated view of Indian equity markets, research workflows and portfolio analytics.',
    'Market Monitor': 'NIFTY 500 breadth, sector performance, constituent movers and market-wide signals.',
    'Stock Intelligence': 'Historical price behaviour, technical indicators and company-level research.',
    'Portfolio Review': 'Holdings, allocation, FIFO ledger, realised performance and portfolio risk.',
    'Research Workspace': 'Watchlists, saved screens, research notes and price-alert configurations.',
    'About ATLAS': 'A transparent financial research and analytics platform focused on Indian equities.',
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-lockup"><span className="brand-mark">◈</span><span><strong>ATLAS</strong><small>FINANCE</small></span></div>
        <div className="workspace-label">WORKSPACE</div>
        <nav aria-label="Main navigation">
          {sections.map((section, index) => (
            <button key={section} className={`nav-item ${active === section ? 'active' : ''}`} onClick={() => setActive(section)}>
              <span className="nav-index">{String(index + 1).padStart(2, '0')}</span>{section}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom"><span className={`status-indicator ${health}`} />API {health === 'checking' ? 'CHECKING' : health.toUpperCase()}<small>FREE-TIER BUILD</small></div>
      </aside>

      <main className="main-content">
        <header className="topbar"><div className="breadcrumb">ATLAS <span>/</span> {active.toUpperCase()}</div><div className="topbar-right"><span className="market-chip">INDIAN EQUITIES</span><span className="environment-chip">DEVELOPMENT</span></div></header>
        <section className="hero-panel">
          <div className="eyebrow">FINANCIAL INTELLIGENCE PLATFORM <span>·</span> INDIA</div>
          <h1>{active === 'Overview' ? <>Clarity across<br /><em>the markets.</em></> : active}</h1>
          <p>{descriptions[active]}</p>
          <div className="hero-meta"><span>◈&nbsp; NIFTY 500 COVERAGE TARGET</span><span>DELAYED MARKET DATA</span><span>DATA PROVENANCE FIRST</span></div>
        </section>

        <section className="section-heading"><div><div className="eyebrow">PLATFORM STATUS</div><h2>System overview</h2></div><span className="read-only-tag">NO MOCK MARKET DATA</span></section>
        <div className="status-grid">
          <article className="status-card"><div className="card-label">API CONNECTIVITY</div><div className={`card-value ${health}`}>{health === 'checking' ? 'Checking' : health === 'online' ? 'Online' : 'Not connected'}</div><p>{healthDetail?.service ?? 'API health endpoint'}</p></article>
          <article className="status-card"><div className="card-label">MARKET DATA</div><div className="card-value pending">Awaiting integration</div><p>Validated delayed snapshots only</p></article>
          <article className="status-card"><div className="card-label">DATABASE</div><div className="card-value pending">Not exposed</div><p>Neon PostgreSQL · server-side only</p></article>
          <article className="status-card"><div className="card-label">AUTHENTICATION</div><div className="card-value pending">Not configured</div><p>Private workspaces remain disabled</p></article>
        </div>

        <section className="section-heading feature-heading"><div><div className="eyebrow">ATLAS MODULES</div><h2>{active === 'Overview' ? 'Research tools' : `${active} workspace`}</h2></div><span className="module-count">06 MODULES</span></section>
        <div className="module-grid">
          {sections.slice(1).map((section, index) => (
            <button className="module-card" key={section} onClick={() => setActive(section)}>
              <div className="module-top"><span>0{index + 1}</span><span className="module-arrow">↗</span></div>
              <h3>{section}</h3><p>{descriptions[section]}</p><span className="module-state">MIGRATION IN PROGRESS</span>
            </button>
          ))}
        </div>
        <footer className="footer"><span>ATLAS FINANCE</span><span>Research and analytics · Not investment advice</span><span>BUILD 0.1.0</span></footer>
      </main>
    </div>
  );
}

export default App;
