import { useNavigate } from 'react-router-dom'
import { Chart, Legend } from '../components/Chart'
import { F, Loading, PageHead } from '../components/ui'
import { entColor, fm, ok, pct, per } from '../fmt'
import { useApp } from '../state'
import { statusOf, unmappedOf, useReport, type One } from './common'

/* CFO and FP&A dashboard: one entity in depth, or every entity side by side (never added together). */

type K = Record<string, number | null>
const TONE: Record<string, [string, string]> = { good: ['✓', 'Good'], watch: ['!', 'Watch'], bad: ['✕', 'Concern'] }
const Tone = ({ t }: { t: string }) => <span className={`tone ${t}`}><span aria-hidden="true">{TONE[t][0]}</span>{TONE[t][1]}</span>

const x2 = (v: number | null | undefined, u = '×') => (ok(v) ? v.toFixed(2) + u : '–')
const days = (v: number | null | undefined) => (ok(v) ? v.toFixed(0) + ' days' : '–')
const pts = (a: number | null | undefined, b: number | null | undefined) => (ok(a) && ok(b) ? `${((a - b) * 100) >= 0 ? '+' : ''}${((a - b) * 100).toFixed(1)} pts` : '')
const growth = (a: number | null | undefined, b: number | null | undefined) => (ok(a) && ok(b) && b ? `${(a - b) / Math.abs(b) >= 0 ? '+' : ''}${(((a - b) / Math.abs(b)) * 100).toFixed(1)}%` : '')
const dir = (a: number | null | undefined, b: number | null | undefined, goodUp = true) =>
  !ok(a) || !ok(b) || a === b ? '' : (a > b) === goodUp ? 'up' : 'down'

/** A five-year sparkline for a KPI tile. */
function Spark({ values, label }: { values: (number | null)[]; label: string }) {
  const v = values.map(x => (ok(x) ? x : null)), nums = v.filter(ok)
  if (nums.length < 2) return null
  const W = 120, H = 34, mx = Math.max(...nums, 0), mn = Math.min(...nums, 0), sp = mx - mn || 1
  const pts = v.map((y, i) => (y === null ? null : [4 + (i * (W - 8)) / (v.length - 1), 3 + (H - 6) * (1 - (y - mn) / sp)] as const)).filter(Boolean) as (readonly [number, number])[]
  const last = pts[pts.length - 1]
  return <svg className="spark" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${label}, five-year trend`}>
    {mn < 0 && <line x1={0} x2={W} y1={3 + (H - 6) * (1 - (0 - mn) / sp)} y2={3 + (H - 6) * (1 - (0 - mn) / sp)} stroke="var(--line)" />}
    <polyline points={pts.map(p => p.join(',')).join(' ')} fill="none" stroke="var(--blue)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
    <circle cx={last[0]} cy={last[1]} r="3" fill="var(--blue)" stroke="var(--bg)" strokeWidth="1.5" />
  </svg>
}

const Big = ({ v }: { v: number | null }) => <abbr title={ok(v) ? 'AED ' + v.toLocaleString('en-US', { maximumFractionDigits: 0 }) : ''}>{ok(v) ? fm(v) : '–'}</abbr>

type Kpi = { key: string; name: string; value: string | JSX.Element; sub: string; delta: string; trend: string; spark?: string }
function kpis(c: K, p: K): Kpi[] {
  return [
    { key: 'rev', name: 'Revenue', value: <Big v={c.rev} />, delta: growth(c.rev, p.rev), trend: dir(c.rev, p.rev), sub: 'vs prior period', spark: 'rev' },
    { key: 'ebitda', name: 'EBITDA', value: <Big v={c.ebitda} />, delta: pts(c.ebitdam, p.ebitdam), trend: dir(c.ebitdam, p.ebitdam), sub: `margin ${pct(c.ebitdam)}`, spark: 'ebitda' },
    { key: 'np', name: 'Net profit', value: <Big v={c.np} />, delta: pts(c.npm, p.npm), trend: dir(c.npm, p.npm), sub: `margin ${pct(c.npm)}`, spark: 'np' },
    { key: 'cfo', name: 'Operating cash flow', value: <Big v={c.cfo} />, delta: growth(c.cfo, p.cfo), trend: dir(c.cfo, p.cfo), sub: ok(c.cash_conv) ? `${pct(c.cash_conv)} of net profit` : 'cash conversion n/a', spark: 'cfo' },
    { key: 'nd', name: (c.net_debt ?? 0) <= 0 ? 'Net cash' : 'Net debt', value: <Big v={-(c.net_debt ?? 0)} />, delta: '', trend: '', sub: ok(c.nd_ebitda) && (c.net_debt ?? 0) > 0 ? `${x2(c.nd_ebitda)} EBITDA` : `borrowings ${fm(c.bor ?? 0)}` },
    { key: 'roe', name: 'Return on equity', value: pct(c.roe), delta: pts(c.roe, p.roe), trend: dir(c.roe, p.roe), sub: `ROCE ${pct(c.roce)}`, spark: 'roe' },
  ]
}

/** Waterfall from a starting total through changes to an ending total. Increases and decreases are also marked + and −. */
function Waterfall({ steps }: { steps: { label: string; kind: string; value: number }[] }) {
  const W = 640, H = 270, pl = 8, pr = 8, pt = 22, pb = 54
  let run = 0
  const bars = steps.map(s => {
    if (s.kind === 'total') { run = s.value; return { ...s, a: 0, b: s.value } }
    const a = run; run += s.value; return { ...s, a, b: run }
  })
  const all = bars.flatMap(b => [b.a, b.b]).concat(0)
  const mx = Math.max(...all), mn = Math.min(...all), sp = mx - mn || 1
  const Y = (v: number) => pt + (H - pt - pb) * (1 - (v - mn) / sp)
  const bw = (W - pl - pr) / bars.length
  return <svg className="ch" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={steps.map(s => `${s.label} ${fm(s.value)}`).join(', ')}>
    <line x1={pl} x2={W - pr} y1={Y(0)} y2={Y(0)} stroke="var(--mute)" />
    {bars.map((b, i) => {
      const x = pl + i * bw + bw * 0.16, w = bw * 0.68, top = Y(Math.max(b.a, b.b)), h = Math.max(2, Math.abs(Y(b.a) - Y(b.b)))
      const cls = b.kind === 'total' ? 'tot' : b.value >= 0 ? 'inc' : 'dec'
      const lab = b.kind === 'total' ? fm(b.value) : (b.value >= 0 ? '+' : '−') + fm(Math.abs(b.value))
      return <g key={i}>
        <rect className={`wf ${cls}`} x={x} y={top} width={w} height={h} rx="3"><title>{b.label}: {b.kind === 'total' ? fm(b.value) : lab}</title></rect>
        {i < bars.length - 1 && <line x1={x + w} x2={x + bw} y1={Y(b.b)} y2={Y(b.b)} stroke="var(--mute)" strokeDasharray="2 3" />}
        <text x={x + w / 2} y={top - 6} textAnchor="middle" fontSize="12" fontWeight="600" fill="var(--ink)">{lab}</text>
        {b.label.split(' ').reduce<string[]>((ls, wd) => { const l = ls[ls.length - 1]; if (l && (l + ' ' + wd).length <= 12) ls[ls.length - 1] = l + ' ' + wd; else ls.push(wd); return ls }, []).slice(0, 3)
          .map((ln, j) => <text key={j} x={x + w / 2} y={H - pb + 16 + j * 13} textAnchor="middle" fontSize="11" fill="var(--mute)">{ln}</text>)}
      </g>
    })}
  </svg>
}

const WfKey = () => <div className="legend"><span style={{ ['--c' as string]: 'var(--blue)' }}>Total</span><span style={{ ['--c' as string]: 'var(--teal)' }}>Increase (+)</span><span style={{ ['--c' as string]: 'var(--amber)' }}>Decrease (−)</span></div>

/** Horizontal bars for one measure, this period against the prior one. */
function DayBars({ rows }: { rows: { name: string; cy: number | null; py: number | null; note: string }[] }) {
  const mx = Math.max(1, ...rows.flatMap(r => [Math.abs(r.cy ?? 0), Math.abs(r.py ?? 0)]))
  return <div className="hbars">{rows.map(r => <div key={r.name} className="hb">
    <div className="hbl"><b>{r.name}</b><span className="note">{r.note}</span></div>
    <div className="hbt"><span className="cy" style={{ width: `${(Math.abs(r.cy ?? 0) / mx) * 100}%` }} /><em>{days(r.cy)}</em></div>
    <div className="hbt"><span className="py" style={{ width: `${(Math.abs(r.py ?? 0) / mx) * 100}%` }} /><em className="note">{days(r.py)}</em></div>
  </div>)}</div>
}

function OneEntity({ d }: { d: One }) {
  const r = d.report, c: K = r.cy, p: K = r.py, nav = useNavigate()
  const yrs = r.trend.map((t: any) => String(t.year))
  const series = (k: string) => r.trend.map((t: any) => t[k])
  const be = r.break_even
  const strength = [
    ['Current ratio', x2(c.cr, ' : 1'), x2(p.cr, ' : 1'), '1.50 – 2.00 : 1', (c.cr ?? 0) >= 1.5 ? 'good' : (c.cr ?? 0) >= 1 ? 'watch' : 'bad'],
    ['Quick ratio', x2(c.qr, ' : 1'), x2(p.qr, ' : 1'), '≥ 1.00 : 1', (c.qr ?? 0) >= 1 ? 'good' : 'watch'],
    ['Debt to equity', x2(c.de, ' : 1'), x2(p.de, ' : 1'), '≤ 2.00 : 1', !ok(c.de) ? 'bad' : c.de <= 2 ? 'good' : 'watch'],
    ['Equity ratio', pct(c.eqr), pct(p.eqr), '≥ 30%', (c.eqr ?? 0) >= .3 ? 'good' : 'watch'],
    ['Interest cover', x2(c.icov), x2(p.icov), '≥ 3.00×', !ok(c.icov) ? 'good' : c.icov >= 3 ? 'good' : 'bad'],
    ['Net debt ÷ EBITDA', (c.net_debt ?? 0) <= 0 ? 'Net cash' : x2(c.nd_ebitda), (p.net_debt ?? 0) <= 0 ? 'Net cash' : x2(p.nd_ebitda), '≤ 2.50×', (c.net_debt ?? 0) <= 0 || (c.nd_ebitda ?? 9) <= 2.5 ? 'good' : 'watch'],
  ] as const
  return <>
    <div className="kpis">{kpis(c, p).map(k => <div key={k.key} className="kpi">
      <span>{k.name}{k.key !== 'roe' && <small> AED</small>}</span><strong>{k.value}</strong>
      <div className="kpis-sub">{k.delta && <b className={`dl ${k.trend}`}>{k.trend === 'up' ? '▲' : k.trend === 'down' ? '▼' : ''} {k.delta}</b>}<small>{k.sub}</small></div>
      {k.spark && <Spark values={series(k.spark)} label={k.name} />}
    </div>)}</div>

    <h2 className="sec">What a shareholder would ask</h2>
    <p className="note">Answers are worked out from {d.entity.code}'s own figures for {r.period}, compared with {r.prior}{r.annualised ? '. Returns are annualised for the part year' : ''}.</p>
    <div className="qa">{r.qa.map((q: any) => <div key={q.topic} className={`qcard ${q.tone}`}>
      <div className="qtop"><span className="qt">{q.topic}</span><Tone t={q.tone} /></div>
      <h3>{q.question}</h3><p className="qh">{q.headline}</p><p className="qa-a">{q.answer}</p></div>)}</div>

    <div className="grid2">
      <div className="card"><h3>What moved net profit, {r.prior} to {r.period}</h3><p className="note">Each bar is the change in that line. Lower costs show as an increase in profit.</p><Waterfall steps={r.np_bridge} /><WfKey /></div>
      <div className="card"><h3>From profit to cash, {r.period}</h3><p className="note">Operating cash flow, then investing and financing, to the change in cash and bank.</p><Waterfall steps={r.cash_bridge} /><WfKey /></div>
    </div>

    <div className="grid2">
      <div className="card"><h3>Five-year performance (AED)</h3>
        <Chart labels={yrs} bars={[{ name: 'Revenue', color: 'var(--blue)', values: series('rev') }, { name: 'EBITDA', color: 'var(--teal)', values: series('ebitda') }, { name: 'Operating cash flow', color: 'var(--amber)', values: series('cfo') }]} />
        <Legend items={[{ name: 'Revenue', color: 'var(--blue)' }, { name: 'EBITDA', color: 'var(--teal)' }, { name: 'Operating cash flow', color: 'var(--amber)' }]} />
        {ok(r.rev_cagr) && <p className="note">Revenue grew {pct(r.rev_cagr)} a year on average over {yrs[0]}–{yrs[yrs.length - 1]}.</p>}</div>
      <div className="card"><h3>Margins, five years</h3>
        <Chart labels={yrs} format={v => (v * 100).toFixed(0) + '%'} lines={[{ name: 'Gross margin', color: 'var(--blue)', values: series('gpm') }, { name: 'EBITDA margin', color: 'var(--teal)', values: series('ebitdam') }, { name: 'Net margin', color: 'var(--amber)', values: series('npm') }]} />
        <Legend items={[{ name: 'Gross margin', color: 'var(--blue)' }, { name: 'EBITDA margin', color: 'var(--teal)' }, { name: 'Net margin', color: 'var(--amber)' }]} /></div>
    </div>

    <div className="grid2">
      <div className="card"><h3>Return on equity, broken down</h3>
        <p className="note">ROE = net margin × asset turnover × equity multiplier. It shows whether returns come from pricing, asset use or borrowing.</p>
        <table className="stack"><thead><tr><th className="l">Driver</th><th>{r.period}</th><th>{r.prior}</th><th>Change</th></tr></thead><tbody>
          <tr><td className="l">Net margin</td><td>{pct(c.npm)}</td><td>{pct(p.npm)}</td><td>{pts(c.npm, p.npm)}</td></tr>
          <tr><td className="l">× Asset turnover</td><td>{x2(c.at)}</td><td>{x2(p.at)}</td><td>{ok(c.at) && ok(p.at) ? `${(c.at - p.at >= 0 ? '+' : '')}${(c.at - p.at).toFixed(2)}×` : ''}</td></tr>
          <tr><td className="l">× Equity multiplier</td><td>{x2(c.em)}</td><td>{x2(p.em)}</td><td>{ok(c.em) && ok(p.em) ? `${(c.em - p.em >= 0 ? '+' : '')}${(c.em - p.em).toFixed(2)}×` : ''}</td></tr>
          <tr className="tot"><td className="l">= Return on equity</td><td>{pct(c.roe)}</td><td>{pct(p.roe)}</td><td>{pts(c.roe, p.roe)}</td></tr>
          <tr><td className="l">Return on capital employed</td><td>{pct(c.roce)}</td><td>{pct(p.roce)}</td><td>{pts(c.roce, p.roce)}</td></tr>
          <tr><td className="l">Return on assets</td><td>{pct(c.roa)}</td><td>{pct(p.roa)}</td><td>{pts(c.roa, p.roa)}</td></tr>
        </tbody></table></div>
      <div className="card"><h3>Balance sheet strength</h3>
        <div className="scroll"><table className="stack"><thead><tr><th className="l">Measure</th><th>{r.period}</th><th>{r.prior}</th><th className="l">Healthy</th><th className="l">Read</th></tr></thead><tbody>
          {strength.map(([n, a, b, h, t]) => <tr key={n}><td className="l">{n}</td><td>{a}</td><td>{b}</td><td className="l note">{h}</td><td className="l"><Tone t={t} /></td></tr>)}
        </tbody></table></div></div>
    </div>

    <div className="grid2">
      <div className="card"><h3>Working capital cycle</h3><p className="note">Darker bars are {r.period}, lighter bars {r.prior}. A shorter cash cycle frees cash.</p>
        <DayBars rows={[{ name: 'Receivable days', cy: c.dso, py: p.dso, note: 'time to collect from customers' }, { name: 'Inventory days', cy: c.dio, py: p.dio, note: 'time stock is held' },
          { name: 'Payable days', cy: c.dpo, py: p.dpo, note: 'time taken to pay suppliers' }, { name: 'Cash conversion cycle', cy: c.ccc, py: p.ccc, note: 'receivable + inventory − payable days' }]} /></div>
      <div className="card"><h3>Break-even and margin of safety</h3>
        {ok(be.break_even) && ok(c.rev) && c.rev > 0 ? <>
          <div className="bev"><div className="bev-bar"><span style={{ width: `${Math.min(100, (be.break_even / Math.max(c.rev, be.break_even)) * 100)}%` }} /></div>
            <div className="bev-l"><span>Break-even <b><F v={be.break_even} /></b></span><span>Revenue <b><F v={c.rev} /></b></span></div></div>
          <p style={{ margin: '12px 0 4px' }}>Revenue could fall by <b>{pct(be.mos_pct)}</b> (<F v={be.mos} />) before {d.entity.code} makes a loss. Contribution margin is <b>{pct(be.cm)}</b>; fixed costs are <F v={-be.fixed} />.</p>
          <p className="note">Uses the Fixed and Variable tags on cost lines in the Level Master.</p></>
          : <p className="note">Tag cost lines as Fixed or Variable on the Ratios and break-even page to measure break-even.</p>}
        <button className="btn sm" onClick={() => nav('/ratios')}>Open ratios and break-even</button></div>
    </div>

    <div className="card" style={{ marginTop: 22 }}><h3>Largest costs and what changed</h3>
      <div className="scroll"><table className="stack"><thead><tr><th className="l">Cost line (Level 3)</th><th>{r.period}</th><th className="l">Share of revenue</th><th>{r.prior}</th><th>Change</th><th className="l">Behaviour</th></tr></thead><tbody>
        {r.costs.map((x: any) => <tr key={x.code}><td className="l">{x.name} <span className="note">{x.code}</span></td><td><F v={x.cy} /></td>
          <td className="l"><span className="share"><span style={{ width: `${Math.min(100, (x.pct_rev ?? 0) * 100)}%` }} /></span> {pct(x.pct_rev)}</td>
          <td><F v={x.py} /></td><td className={x.change > 0 ? 'neg' : ''}>{x.change > 0 ? '+' : ''}{fm(x.change)} {growth(x.cy, x.py) && <span className="note">({growth(x.cy, x.py)})</span>}</td><td className="l">{x.tag ?? '–'}</td></tr>)}
      </tbody></table></div></div>
  </>
}

const MATRIX: [string, string, (c: K) => string | JSX.Element][] = [
  ['Revenue', 'AED', c => <F v={c.rev} />], ['EBITDA', 'AED', c => <F v={c.ebitda} />], ['Net profit', 'AED', c => <F v={c.np} />],
  ['Gross margin', '', c => pct(c.gpm)], ['EBITDA margin', '', c => pct(c.ebitdam)], ['Net margin', '', c => pct(c.npm)],
  ['Operating cash flow', 'AED', c => <F v={c.cfo} />], ['Cash conversion', '', c => pct(c.cash_conv)], ['Free cash flow', 'AED', c => <F v={c.fcf} />],
  ['Net cash (+) / net debt (−)', 'AED', c => <F v={-(c.net_debt ?? 0)} />], ['Return on equity', '', c => pct(c.roe)], ['Return on capital employed', '', c => pct(c.roce)],
  ['Current ratio', '', c => x2(c.cr, ' : 1')], ['Debt to equity', '', c => x2(c.de, ' : 1')], ['Cash conversion cycle', '', c => days(c.ccc)],
]

function AllEntities({ E }: { E: One[] }) {
  const { set } = useApp()
  const leg = E.map((e, i) => ({ name: e.entity.code, color: entColor(e.entity.code, i) }))
  const yrs = [...new Set(E.flatMap(e => e.report.trend.map((t: any) => t.year)))].sort()
  const at = (e: One, k: string) => yrs.map(y => e.report.trend.find((t: any) => t.year === y)?.[k] ?? null)
  const topics: string[] = [...new Set(E.flatMap(e => e.report.qa.map((q: any) => q.topic)))] as string[]
  return <>
    <div className="row" style={{ margin: '-4px 0 14px' }}><span className="note" style={{ margin: 0 }}>Open one entity in depth:</span>{E.map(e => <button key={e.entity.code} className="btn sm" onClick={() => set({ entity: e.entity.code })}>{e.entity.code}</button>)}</div>
    <div className="card"><h3>Shareholder questions, entity by entity</h3>
      <div className="scroll"><table className="stack qmx"><thead><tr><th className="l">Question</th>{E.map(e => <th key={e.entity.code} className="l">{e.entity.code}</th>)}</tr></thead><tbody>
        {topics.map(t => { const q0 = E.map(e => e.report.qa.find((q: any) => q.topic === t)).find(Boolean)
          return <tr key={t}><td className="l"><b>{t}</b><br /><span className="note">{q0.question}</span></td>{E.map(e => { const q = e.report.qa.find((x: any) => x.topic === t)
            return <td key={e.entity.code} className="l">{q ? <><Tone t={q.tone} /><div>{q.headline}</div></> : <span className="note">–</span>}</td> })}</tr> })}
      </tbody></table></div></div>
    <div className="grid2">
      <div className="card"><h3>Revenue by entity, five years (AED)</h3><Chart labels={yrs.map(String)} lines={E.map((e, i) => ({ name: e.entity.code, color: entColor(e.entity.code, i), values: at(e, 'rev') }))} /><Legend items={leg} /></div>
      <div className="card"><h3>Net margin by entity, five years</h3><Chart labels={yrs.map(String)} format={v => (v * 100).toFixed(0) + '%'} lines={E.map((e, i) => ({ name: e.entity.code, color: entColor(e.entity.code, i), values: at(e, 'npm') }))} /><Legend items={leg} /></div>
    </div>
    <div className="card" style={{ marginTop: 22 }}><h3>CFO scorecard side by side</h3><p className="note">Each column is one entity on its own figures. There is no total column.</p>
      <div className="scroll"><table className="stack"><thead><tr><th className="l">Measure</th>{E.map(e => <th key={e.entity.code}>{e.entity.code}</th>)}</tr></thead><tbody>
        {MATRIX.map(([n, u, f]) => <tr key={n}><td className="l">{n}{u && <span className="note"> {u}</span>}</td>{E.map(e => <td key={e.entity.code}>{f(e.report.cy)}</td>)}</tr>)}
      </tbody></table></div></div>
  </>
}

export function CfoDashboard() {
  const st = useReport('cfo')
  const { year, month } = useApp()
  return <Loading state={st}>{() => {
    const d = st.data!
    return <>
      <PageHead id="CFO dashboard" title={d.all ? 'CFO dashboard: all entities' : 'CFO dashboard'} status={statusOf(d)} unmapped={unmappedOf(d)} />
      {d.all ? <AllEntities E={d.many!.entities} /> : <OneEntity d={d.one!} />}
      {(d.all ? d.many!.month : d.one!.month) !== month && <p className="note">Part-year figures need a reconciled JV, so {per(year, 12)} is shown.</p>}
    </>
  }}</Loading>
}
