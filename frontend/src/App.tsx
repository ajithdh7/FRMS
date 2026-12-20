import { useEffect } from 'react'
import { NavLink, Route, Routes, useNavigate } from 'react-router-dom'
import { DrillProvider } from './components/Drill'
import { MON } from './fmt'
import { BalanceSheet, CashFlow, IncomeStatement } from './pages/Statements'
import { Dashboard, Home } from './pages/Dashboard'
import { Monthly, Ratios, Trend, TrialBalance } from './pages/Analysis'
import { LevelMaster, LevelMasterReco } from './pages/LevelMaster'
import { Reconciliation, Upload } from './pages/Data'
import { useApp } from './state'

const NAV: [string, [string, string][]][] = [
  ['Start', [['/', 'Home'], ['/dashboard', 'Main dashboard']]],
  ['Financial statements', [['/income-statement', 'Income statement'], ['/balance-sheet', 'Balance sheet'], ['/cash-flow', 'Cash flow'], ['/trial-balance', 'Trial balance']]],
  ['Analysis', [['/ratios', 'Ratios and break-even'], ['/trend', 'Five-year trend'], ['/monthly', 'Monthly analysis']]],
  ['Data and control', [['/upload', 'Upload TB and JV'], ['/reconciliation', 'JV and TB reconciliation'], ['/level-master/reconciliation', 'Level Master reconciliation'], ['/level-master', 'Level master']]],
]

export function monthsOk(meta: ReturnType<typeof useApp>['meta'], entity: string, y: number) {
  if (!meta) return false
  const ents = entity === 'ALL' ? meta.entities : meta.entities.filter(e => e.code === entity)
  return ents.length > 0 && ents.every(e => e.months_available?.includes(y) && e.months_available?.includes(y - 1))
}

export default function App() {
  const { meta, entity, year, month, set } = useApp()
  const nav = useNavigate()
  const mOk = monthsOk(meta, entity, year)
  useEffect(() => { if (meta && !mOk && month !== 12) set({ month: 12 }) }, [meta, mOk, month, set])
  if (!meta) return <main><h2>Loading FRMS…</h2></main>
  return <DrillProvider>
    <header className="top">
      <b id="brand" onClick={() => nav('/')} style={{ cursor: 'pointer' }}>FRMS · Financial &amp; Management Reporting</b>
      <label>Entity <select value={entity} onChange={e => set({ entity: e.target.value })}>
        <option value="ALL">All entities (side by side)</option>
        {meta.entities.map(e => <option key={e.code} value={e.code}>{e.code} · {e.name}{e.sample ? ' (sample)' : ''}</option>)}
      </select></label>
      <label>Year <select value={year} onChange={e => set({ year: +e.target.value })}>
        {meta.years.slice(1).reverse().map(y => <option key={y} value={y}>{y}</option>)}</select></label>
      <label>Period <select value={month} onChange={e => set({ month: +e.target.value })}>
        {(mOk ? [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12] : [12]).map(m => <option key={m} value={m}>{m === 12 ? 'Full year' : `Jan – ${MON[m - 1]} (YTD)`}</option>)}</select></label>
    </header>
    <div className="shell">
      <nav aria-label="Modules">{NAV.map(([g, items]) => <div key={g}><h4>{g}</h4>{items.map(([to, t]) => <NavLink key={to} to={to} end className={({ isActive }) => isActive ? 'on' : ''}>{t}</NavLink>)}</div>)}</nav>
      <main>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/income-statement" element={<IncomeStatement />} />
          <Route path="/balance-sheet" element={<BalanceSheet />} />
          <Route path="/cash-flow" element={<CashFlow />} />
          <Route path="/trial-balance" element={<TrialBalance />} />
          <Route path="/ratios" element={<Ratios />} />
          <Route path="/trend" element={<Trend />} />
          <Route path="/monthly" element={<Monthly />} />
          <Route path="/upload" element={<Upload />} />
          <Route path="/reconciliation" element={<Reconciliation />} />
          <Route path="/level-master/reconciliation" element={<LevelMasterReco />} />
          <Route path="/level-master" element={<LevelMaster />} />
          <Route path="*" element={<Home />} />
        </Routes>
      </main>
    </div>
  </DrillProvider>
}
