import { Link, useNavigate } from 'react-router-dom'
import { Chart, Legend } from '../components/Chart'
import { Chip, F, Loading, PageHead, Tools } from '../components/ui'
import { entColor, fmtRatio, MON, pct, per, ratio } from '../fmt'
import { useApp, useData } from '../state'
import { api } from '../api'
import { statusOf, unmappedOf, useReport, type One } from './common'

const KEYS: [string, string][] = [['rev', 'Revenue'], ['gp', 'Gross profit'], ['ebit', 'Operating profit (EBIT)'], ['np', 'Net profit'], ['ta', 'Total assets'],
  ['tl', 'Total liabilities'], ['te', 'Total equity'], ['wc', 'Working capital'], ['cash', 'Cash and bank'], ['rpd', 'Due from related parties'], ['rpc', 'Due to related parties']]
const chg = (a: number, b: number) => b ? pct((a - b) / Math.abs(b)) : '–'
const last = (r: any) => r.trend[r.trend.length - 1] ?? {}

function EntityCard({ e, r, status }: { e: One['entity']; r: any; status: string }) {
  const { set } = useApp(), nav = useNavigate()
  const go = (to: string) => { set({ entity: e.code }); nav(to) }
  const f = r.figures, t = last(r)
  return <div className="card"><h3>{e.code} <Chip s={status} />{e.sample && <span className="chip wait">Sample data</span>}</h3>
    <p className="note" style={{ margin: '-6px 0 10px' }}>{e.name}</p>
    <dl><dt>Revenue</dt><dd><F v={f.rev.cy} /></dd><dt>Net profit</dt><dd><F v={f.np.cy} /></dd><dt>Net margin</dt><dd>{f.rev.cy ? pct(f.np.cy / f.rev.cy) : '–'}</dd>
      <dt>Total assets</dt><dd><F v={f.ta.cy} /></dd><dt>Total equity</dt><dd><F v={f.te.cy} /></dd><dt>Current ratio</dt><dd>{ratio(t.cr)}</dd></dl>
    <div className="row"><button className="btn sm pri" onClick={() => go('/dashboard')}>Open {e.code}</button><button className="btn sm" onClick={() => go('/income-statement')}>Income statement</button></div></div>
}

const assessCls = (a: string) => /Healthy|Strong|Conservative/.test(a) ? '' : /Weak|Highly|Loss|Negative/.test(a) ? 'bad' : 'wait'

export function Dashboard() {
  const st = useReport('dashboard')
  const { year, month, set } = useApp()
  return <Loading state={st}>{() => {
    const d = st.data!
    if (!d.all) {
      const r = d.one!.report, f = r.figures, m = d.one!.month
      return <>
        <PageHead id="Dashboard" title="Dashboard" status={statusOf(d)} unmapped={unmappedOf(d)} />
        <div className="tiles">{KEYS.slice(0, 9).filter(k => k[0] !== 'tl').map(([k, n]) => <div className="tile" key={k}><span>{n} (AED)</span><strong><F v={f[k].cy} /></strong><small>{chg(f[k].cy, f[k].py)} vs {per(year - 1, m)}</small></div>)}</div>
        <div className="grid2">
          <div className="card"><h3>Revenue and net profit, five years</h3><Chart labels={r.trend.map((t: any) => String(t.year))} bars={[{ name: 'Revenue', color: 'var(--blue)', values: r.trend.map((t: any) => t.rev) }]} lines={[{ name: 'Net profit', color: 'var(--red)', values: r.trend.map((t: any) => t.np) }]} />
            <Legend items={[{ name: 'Revenue', color: 'var(--blue)' }, { name: 'Net profit', color: 'var(--red)' }]} /></div>
          <div className="card"><h3>{r.monthly ? `Monthly revenue and net profit, ${year}` : 'Monthly view'}</h3>
            {r.monthly ? <><Chart labels={MON} bars={[{ name: 'Revenue', color: 'var(--blue)', values: r.monthly.rev }]} lines={[{ name: 'Net profit', color: 'var(--red)', values: r.monthly.np }]} /><Legend items={[{ name: 'Revenue', color: 'var(--blue)' }, { name: 'Net profit', color: 'var(--red)' }]} /></>
              : <p className="note">Monthly figures need a JV dump that reconciles to the final TB for {year}.</p>}</div></div>
        <div className="card" style={{ margin: '22px 0' }}><h3>Major five financial ratios</h3><div className="scroll"><table className="stack"><thead><tr><th>Ratio</th><th>CY</th><th>PY</th><th className="l">Healthy range</th><th className="l">Assessment</th></tr></thead><tbody>
          {r.ratios.map((x: any) => <tr key={x.key}><td>{x.name}</td><td>{fmtRatio(x.cy, x.kind)}</td><td>{fmtRatio(x.py, x.kind)}</td><td className="l">{x.range}</td><td className="l"><span className={`chip ${assessCls(x.assessment)}`}>{x.assessment}</span></td></tr>)}
        </tbody></table></div></div>
        <div className="tiles"><div className="tile"><span>Break-even revenue</span><strong><F v={r.break_even.break_even} /></strong><small>{pct(r.break_even.be_pct)} of actual revenue</small></div>
          <div className="tile"><span>Margin of safety</span><strong><F v={r.break_even.mos} /></strong><small>{pct(r.break_even.mos_pct)} of revenue</small></div>
          <div className="tile"><span>Contribution margin</span><strong>{pct(r.break_even.cm)}</strong></div></div>
      </>
    }
    const E = d.many!.entities, m = d.many!.month
    const leg = E.map((e, i) => ({ name: e.entity.code, color: entColor(e.entity.code, i) }))
    const yrs = E[0].report.trend.map((t: any) => String(t.year))
    return <>
      <PageHead id="Main dashboard" title="Main dashboard: all entities" status={statusOf(d)} unmapped={unmappedOf(d)} />
      <div className="row" style={{ margin: '-4px 0 14px' }}><span className="note" style={{ margin: 0 }}>See one entity alone:</span>{E.map(e => <button key={e.entity.code} className="btn sm" onClick={() => set({ entity: e.entity.code })}>{e.entity.code} dashboard</button>)}</div>
      <div className="ecards">{E.map(e => <EntityCard key={e.entity.code} e={e.entity} r={e.report} status={e.status} />)}</div>
      <div className="grid2">
        <div className="card"><h3>Profit by entity, {per(year, m)}</h3><Chart labels={['Revenue', 'Gross profit', 'EBIT', 'Net profit']} bars={E.map((e, i) => ({ name: e.entity.code, color: entColor(e.entity.code, i), values: ['rev', 'gp', 'ebit', 'np'].map(k => e.report.figures[k].cy) }))} /><Legend items={leg} /></div>
        <div className="card"><h3>Revenue by entity, five years</h3><Chart labels={yrs} lines={E.map((e, i) => ({ name: e.entity.code, color: entColor(e.entity.code, i), values: e.report.trend.map((t: any) => t.rev) }))} /><Legend items={leg} /></div></div>
      <h2 style={{ margin: '22px 0 10px' }}>Key figures side by side</h2><Tools />
      <div className="scroll"><table id="tbl" className="ecmp"><thead><tr><th rowSpan={2}>AED</th>{E.map(e => <th key={e.entity.code} colSpan={2} className="ent">{e.entity.code}</th>)}</tr>
        <tr>{E.flatMap(e => [<th key={e.entity.code + 'c'}>{per(year, m)}</th>, <th key={e.entity.code + 'p'}>vs PY</th>])}</tr></thead><tbody>
        {KEYS.map(([k, n]) => <tr key={k}><td>{n}</td>{E.flatMap(e => [<td key={e.entity.code + 'c'}><F v={e.report.figures[k].cy} /></td>, <td key={e.entity.code + 'p'}>{chg(e.report.figures[k].cy, e.report.figures[k].py)}</td>])}</tr>)}
        <tr className="grp"><td colSpan={1 + E.length * 2}>Break-even</td></tr>
        <tr><td>Break-even revenue</td>{E.flatMap(e => [<td key={e.entity.code + 'c'}><F v={e.report.break_even.break_even} /></td>, <td key={e.entity.code + 'p'}>{pct(e.report.break_even.be_pct)}</td>])}</tr>
        <tr><td>Margin of safety</td>{E.flatMap(e => [<td key={e.entity.code + 'c'}><F v={e.report.break_even.mos} /></td>, <td key={e.entity.code + 'p'}>{pct(e.report.break_even.mos_pct)}</td>])}</tr>
      </tbody></table></div>
      <div className="card" style={{ margin: '22px 0' }}><h3>Major five financial ratios by entity, {per(year, m)}</h3><div className="scroll"><table className="stack"><thead><tr><th>Ratio</th>{E.map(e => <th key={e.entity.code}>{e.entity.code}</th>)}<th className="l">Healthy range</th></tr></thead><tbody>
        {E[0].report.ratios.map((x: any, i: number) => <tr key={x.key}><td>{x.name}</td>{E.map(e => { const r = e.report.ratios[i]; return <td key={e.entity.code}>{fmtRatio(r.cy, r.kind)} <span className={`chip ${assessCls(r.assessment)}`}>{r.assessment}</span></td> })}<td className="l">{x.range}</td></tr>)}
      </tbody></table></div></div>
      {month !== m && <p className="note">Part-year figures need a reconciled JV for every entity, so the full year is shown.</p>}
    </>
  }}</Loading>
}

export function Home() {
  const { meta, year, month, set } = useApp(), nav = useNavigate()
  const lm = useData(() => api.get('/level-master/reconciliation', { entity: 'ALL', year }), [year])
  const dash = useData(() => api.get('/compare/dashboard', { year, month }), [year, month])
  if (!meta) return null
  const worst = (y: number) => { const s = meta.entities.map(e => e.status?.[y] ?? 'No data'); return s.includes('Exceptions') ? 'Exceptions' : s.every(x => x === 'Validated') ? 'Validated' : s.every(x => x === 'No data') ? 'No data' : 'TB only' }
  const miss = lm.data?.missing ?? []
  return <>
    <div className="hero"><h1>Group financial reporting</h1><p>{meta.entities.length} legal entities on one Level Master of {meta.level_master_accounts} accounts in five levels. Every statement opens from Level 1 down to the account and its JV lines. Choose an entity to work on it alone, or open the main dashboard to see them side by side.</p>
      <div className="row" style={{ marginTop: 12 }}><button className="btn pri" onClick={() => { set({ entity: 'ALL' }); nav('/dashboard') }}>Main dashboard, all entities</button>
        {meta.entities.map(e => <button key={e.code} className="btn" onClick={() => { set({ entity: e.code }); nav('/dashboard') }}>{e.code} only</button>)}</div></div>
    <h2>Choose a year</h2><div className="years">{meta.years.slice(1).reverse().map(y => <button key={y} className={y === year ? 'on' : ''} onClick={() => set({ year: y })}><b>{y}</b><Chip s={worst(y)} /></button>)}</div>
    <h2>Legal entities, {per(year, month)}</h2>
    <Loading state={dash}>{() => <div className="ecards">{dash.data!.entities.map((e: any) => <EntityCard key={e.entity.code} e={e.entity} r={e.report} status={e.status} />)}</div>}</Loading>
    <div className="grid2"><div className="card"><h3>One Level Master for all entities</h3><p style={{ margin: '0 0 8px' }}>Every entity reports through the same master. {miss.length ? <><b className="neg">{new Set(miss.map((r: any) => r.code)).size} codes</b> used in {[...new Set(miss.map((r: any) => r.entity))].join(' and ')} are not in it yet.</> : 'Every TB and JV code maps to it.'}</p>
      <Link className={`btn sm ${miss.length ? 'pri' : ''}`} to="/level-master/reconciliation" style={{ display: 'inline-block', textDecoration: 'none' }}>Level Master reconciliation</Link></div>
      <div className="card"><h3>Controls</h3><p style={{ margin: 0 }}>A year is Validated only when its JV dump agrees to the final TB on every account and every code is in the Level Master. Monthly reports and part-year periods are available only for validated years. See <Link to="/reconciliation">reconciliation</Link>.</p></div></div>
  </>
}
