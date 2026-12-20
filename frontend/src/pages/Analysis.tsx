import { Fragment, useState } from 'react'
import { api } from '../api'
import { Chart, Legend } from '../components/Chart'
import { useDrill } from '../components/Drill'
import { Chip, F, Loading, PageHead, Tools, Zero } from '../components/ui'
import { entColor, fmtRatio, MON, pct, per, ratio } from '../fmt'
import { useApp, useData } from '../state'
import { statusOf, unmappedOf, useReport } from './common'

export function PickEntity({ title }: { title: string }) {
  const { meta, set } = useApp()
  return <>
    <PageHead id={title} title={title} />
    <p>{title} is shown one entity at a time. Choose the entity:</p>
    <div className="ecards">{meta!.entities.map(e => <div className="card" key={e.code}><h3>{e.code}{e.sample && <span className="chip wait">Sample data</span>}</h3><p className="note">{e.name}</p>
      <button className="btn sm pri" onClick={() => set({ entity: e.code })}>Open {title.toLowerCase()} for {e.code}</button></div>)}</div>
  </>
}

export function TrialBalance() {
  const { isAll, entity, year, month } = useApp()
  const drill = useDrill()
  const [q, setQ] = useState(''), [zero] = useState(false)
  const st = useData(() => isAll ? Promise.resolve(null) : api.get(`/entities/${entity}/reports/trial-balance`, { year, month }), [isAll, entity, year, month])
  if (isAll) return <PickEntity title="Trial balance" />
  return <Loading state={{ ...st, data: st.data ?? (st.loading ? null : {}) }}>{() => {
    const d = st.data!, r = d.report, ql = q.toLowerCase()
    const rows = r.rows.filter((x: any) => (zero || x.opening || x.activity || x.closing) && (!ql || `${x.code} ${x.name} ${x.group}`.toLowerCase().includes(ql)))
    const t = rows.reduce((s: any, x: any) => ({ o: s.o + x.opening, a: s.a + x.activity, c: s.c + x.closing }), { o: 0, a: 0, c: 0 })
    return <>
      <PageHead id="Trial balance" title="Trial balance" status={d.status} unmapped={{ [entity]: d.unmapped_tb }} extra={<span>Debit positive</span>} />
      <Tools><input type="search" placeholder="Search account or group" value={q} onChange={e => setQ(e.target.value)} aria-label="Search trial balance" /></Tools>
      <div className="scroll"><table id="tbl"><thead><tr><th>Level 5 account</th><th className="l">Level 3 group</th><th>Opening</th><th>Activity</th><th>Closing</th></tr></thead><tbody>
        {rows.map((x: any) => <tr key={x.code} className={x.in_master ? '' : 'miss'} onClick={() => drill(x.code)} style={{ cursor: 'pointer' }}><td><span className="code">{x.code}</span>{x.name}</td><td className="l">{x.group}</td><td><F v={x.opening} /></td><td><F v={x.activity} /></td><td><F v={x.closing} /></td></tr>)}
        <tr className="tot"><td>Total ({rows.length} accounts)</td><td /><td><Zero v={t.o} /></td><td><Zero v={t.a} /></td><td><Zero v={t.c} /></td></tr>
      </tbody></table></div>
      <p className="note">Rows shaded red are in the TB but not in the Level Master.</p></>
  }}</Loading>
}

const assessCls = (a: string) => /Healthy|Strong|Conservative/.test(a) ? '' : /Weak|Highly|Loss|Negative/.test(a) ? 'bad' : 'wait'

export function Ratios() {
  const st = useReport('ratios'), be = useReport('break-even')
  const { year, bump, toast } = useApp()
  const setTag = async (code: string, tag: string) => { await api.send('PUT', '/cost-tags', { tags: { [code]: tag } }); toast(`Level 3 group ${code} is now ${tag === 'Other' ? 'excluded' : tag.toLowerCase()} for every entity.`); bump() }
  return <Loading state={st}>{() => <Loading state={be}>{() => {
    const d = st.data!, b = be.data!
    if (d.all) {
      const E = d.many!.entities, B = b.many!.entities, m = d.many!.month
      const head = <thead><tr><th rowSpan={2}>Ratio</th>{E.map(e => <th key={e.entity.code} colSpan={2} className="ent">{e.entity.code}</th>)}</tr><tr>{E.flatMap(e => [<th key={e.entity.code + 'c'}>CY {per(year, m)}</th>, <th key={e.entity.code + 'p'}>PY</th>])}</tr></thead>
      const rr = (list: string) => E[0].report[list].map((x: any, i: number) => <tr key={x.key}><td>{x.name}</td>{E.flatMap(e => { const r = e.report[list][i]; return [<td key={e.entity.code + 'c'}>{fmtRatio(r.cy, r.kind)}</td>, <td key={e.entity.code + 'p'}>{fmtRatio(r.py, r.kind)}</td>] })}</tr>)
      const br = (n: string, k: string, isPct = false) => <tr><td>{n}</td>{B.flatMap(e => [<td key={e.entity.code} colSpan={2}>{isPct ? pct(e.report[k]) : <F v={e.report[k]} />}</td>])}</tr>
      const g = (t: string) => <tr className="grp"><td colSpan={1 + E.length * 2}>{t}</td></tr>
      return <>
        <PageHead id="Ratio & BEP" title="Key ratios and break-even by entity" status={statusOf(d)} unmapped={unmappedOf(d)} /><Tools />
        <div className="scroll"><table id="tbl" className="ecmp">{head}<tbody>{g('Major five financial ratios')}{rr('major')}{g('Other financial ratios')}{rr('other')}
          {g(`Break-even analysis, ${per(year, m)} (AED)`)}{br('Revenue', 'revenue')}{br('Total variable costs', 'variable')}{br('Contribution', 'contribution')}{br('Contribution margin (P/V ratio)', 'cm', true)}{br('Total fixed costs', 'fixed')}{br('Break-even revenue', 'break_even')}{br('Break-even as % of revenue', 'be_pct', true)}{br('Margin of safety', 'mos')}{br('Margin of safety %', 'mos_pct', true)}
        </tbody></table></div><p className="note">Choose one entity to see its cost-volume-profit chart and change any line between fixed and variable.</p></>
    }
    const r = d.one!.report, A = b.one!.report, m = d.one!.month
    const mx = Math.max(A.revenue, A.break_even ?? 0) * 1.3, vr = A.revenue ? -A.variable / A.revenue : 0
    const xs = Array.from({ length: 11 }, (_, i) => mx * i / 10)
    return <>
      <PageHead id="Ratio & BEP" title="Key ratio analysis and break-even" status={d.one!.status} unmapped={unmappedOf(d)} /><Tools />
      <div className="card" style={{ marginBottom: 22 }}><h3>Major five financial ratios</h3><div className="scroll"><table className="stack"><thead><tr><th>Ratio</th><th>CY {per(year, m)}</th><th>PY {per(year - 1, m)}</th><th className="l">Basis</th><th className="l">Healthy range</th><th className="l">Assessment</th></tr></thead><tbody>
        {r.major.map((x: any) => <tr key={x.key}><td>{x.name}</td><td>{fmtRatio(x.cy, x.kind)}</td><td>{fmtRatio(x.py, x.kind)}</td><td className="l">{x.basis}</td><td className="l">{x.range}</td><td className="l"><span className={`chip ${assessCls(x.assessment)}`}>{x.assessment}</span></td></tr>)}
      </tbody></table></div>{r.annualised && <p className="note">ROE, ROA and turnover are annualised for part-year periods.</p>}</div>
      <div className="card" style={{ marginBottom: 22 }}><h3>Other financial ratios</h3><div className="scroll"><table className="stack"><thead><tr><th>Ratio</th><th>CY</th><th>PY</th><th className="l">Basis</th></tr></thead><tbody>
        {r.other.map((x: any) => <tr key={x.key}><td>{x.name}</td><td>{fmtRatio(x.cy, x.kind)}</td><td>{fmtRatio(x.py, x.kind)}</td><td className="l">{x.basis}</td></tr>)}</tbody></table></div></div>
      <h2 style={{ margin: '6px 0 10px' }}>Break-even analysis</h2>
      <div className="tiles"><div className="tile"><span>Break-even revenue</span><strong><F v={A.break_even} /></strong><small>{pct(A.be_pct)} of actual revenue</small></div>
        <div className="tile"><span>Contribution margin (P/V ratio)</span><strong>{pct(A.cm)}</strong></div>
        <div className="tile"><span>Margin of safety</span><strong><F v={A.mos} /></strong><small>{pct(A.mos_pct)} of revenue</small></div>
        <div className="tile"><span>Total fixed costs</span><strong><F v={-A.fixed} /></strong></div></div>
      <div className="grid2"><div className="card"><h3>Cost-volume-profit chart, {per(year, m)}</h3>
        {A.revenue > 0 ? <><Chart labels={xs.map(x => (x / 1e6).toFixed(0) + 'm')} lines={[{ name: 'Revenue', color: 'var(--blue)', values: xs }, { name: 'Total cost', color: 'var(--red)', values: xs.map(x => -A.fixed + vr * x) }, { name: 'Fixed cost', color: 'var(--mute)', values: xs.map(() => -A.fixed) }]} />
          <Legend items={[{ name: 'Revenue', color: 'var(--blue)' }, { name: 'Total cost', color: 'var(--red)' }, { name: 'Fixed cost', color: 'var(--mute)' }]} /><p className="note">The lines cross at break-even revenue of <F v={A.break_even} />.</p></> : <p className="note">No revenue in this period.</p>}</div>
        <div className="card"><h3>How to read it</h3><p style={{ margin: '0 0 8px' }}>Revenue has to reach <b><F v={A.break_even} /></b> before fixed costs of <F v={-A.fixed} /> are covered, at a contribution margin of {pct(A.cm)}.</p><p className="note">Change a Level 3 line between Variable, Fixed and Exclude below. The classification is part of the shared master, so it applies to every entity.</p></div></div>
      <div className="scroll"><table><thead><tr><th>Particulars (AED)</th><th>CY {per(year, m)}</th><th className="l">Classification</th></tr></thead><tbody>
        <tr className="sub"><td>Revenue</td><td><F v={A.revenue} /></td><td /></tr>
        {(['Variable', 'Fixed', 'Other'] as const).map(tag => <Fragment key={tag}><tr className="grp"><td colSpan={3}>{tag === 'Other' ? 'Other / excluded' : tag + ' costs'}</td></tr>
          {A.lines.filter((x: any) => x.tag === tag).map((x: any) => <tr key={x.code} className="ind"><td><span className="code">{x.code}</span>{x.name}</td><td><F v={x.value} /></td><td className="l">
            <select className="in" value={x.tag} onChange={e => setTag(x.code, e.target.value)} aria-label={`Classification for ${x.name}`}><option>Variable</option><option>Fixed</option><option value="Other">Exclude</option></select></td></tr>)}</Fragment>)}
        <tr className="tot"><td>Contribution</td><td><F v={A.contribution} /></td><td /></tr>
        <tr className="tot"><td>BREAK-EVEN REVENUE</td><td><F v={A.break_even} /></td><td /></tr>
        <tr><td>Profit per break-even model + other items − PBT (should be nil)</td><td><Zero v={A.check} /></td><td /></tr>
      </tbody></table></div></>
  }}</Loading>}</Loading>
}

export function Trend() {
  const st = useReport('trend')
  const { year } = useApp()
  return <Loading state={st}>{() => {
    const d = st.data!
    const E = d.all ? d.many!.entities : [d.one!]
    const labels = E[0].report.years.map((t: any) => String(t.year))
    const s = (k: string) => E.map((e, i) => ({ name: e.entity.code, color: d.all ? entColor(e.entity.code, i) : 'var(--blue)', values: e.report.years.map((t: any) => t[k]) }))
    const leg = d.all ? <Legend items={E.map((e, i) => ({ name: e.entity.code, color: entColor(e.entity.code, i) }))} /> : null
    const rows: [string, (t: any) => any][] = [['Revenue', t => <F v={t.rev} />], ['Gross profit', t => <F v={t.gp} />], ['Operating profit (EBIT)', t => <F v={t.ebit} />], ['Net profit', t => <F v={t.np} />],
      ['Total assets', t => <F v={t.ta} />], ['Total liabilities', t => <F v={t.tl} />], ['Total equity', t => <F v={t.te} />], ['Gross margin', t => pct(t.gpm)], ['Net margin', t => pct(t.npm)],
      ['Current ratio', t => ratio(t.cr)], ['Debt to equity', t => ratio(t.de)], ['ROE', t => pct(t.roe)], ['Data status', t => <Chip s={t.status} />]]
    return <>
      <PageHead id="Trend analysis" title={`Five-year trend${d.all ? ' by entity' : ''}`} noPeriod extra={<span>Five financial years ended 31 December {year}</span>} />
      <div className="grid2">
        <div className="card"><h3>Revenue</h3><Chart labels={labels} {...(d.all ? { lines: s('rev') } : { bars: s('rev'), lines: [{ name: 'Net profit', color: 'var(--red)', values: E[0].report.years.map((t: any) => t.np) }] })} />{leg}</div>
        <div className="card"><h3>Net profit</h3><Chart labels={labels} lines={s('np')} />{leg}</div>
        <div className="card"><h3>Net margin</h3><Chart labels={labels} lines={s('npm')} format={v => (v * 100).toFixed(0) + '%'} />{leg}</div>
        <div className="card"><h3>Current ratio</h3><Chart labels={labels} lines={s('cr')} format={v => v.toFixed(2)} refs={[1.5]} /><p className="note">Dashed line: 1.5 benchmark.</p>{leg}</div></div>
      <Tools /><div className="scroll"><table id="tbl"><thead><tr><th>AED</th>{labels.map((y: string) => <th key={y}>{y}</th>)}</tr></thead><tbody>
        {rows.flatMap(([n, fn]) => d.all ? [<tr key={n} className="grp"><td colSpan={labels.length + 1}>{n}</td></tr>, ...E.map(e => <tr key={n + e.entity.code} className="ind"><td>{e.entity.code}</td>{e.report.years.map((t: any) => <td key={t.year}>{fn(t)}</td>)}</tr>)]
          : [<tr key={n}><td>{n}</td>{E[0].report.years.map((t: any) => <td key={t.year}>{fn(t)}</td>)}</tr>])}
      </tbody></table></div></>
  }}</Loading>
}

export function Monthly() {
  const { isAll, entity, year, set } = useApp()
  const drill = useDrill()
  const [open, setOpen] = useState<Record<string, boolean>>({})
  const st = useData(() => isAll ? Promise.resolve(null) : api.get(`/entities/${entity}/reports/monthly`, { year }), [isAll, entity, year])
  if (isAll) return <PickEntity title="Monthly analysis" />
  return <Loading state={{ ...st, data: st.data ?? (st.loading ? null : {}) }}>{() => {
    const d = st.data!, r = d.report
    if (!r.available) return <><PageHead id="Monthly analysis" title="Monthly analysis" status={d.status} unmapped={{ [entity]: d.unmapped_tb }} />
      <div className="banner amb">Monthly analysis needs a JV dump that reconciles to the final TB for {year}. Choose a validated year or upload a reconciled JV.</div><button className="btn pri" onClick={() => set({ year: 2025 })}>Show 2025</button></>
    const hidden = new Set<string>(), body: JSX.Element[] = []
    for (const x of r.rows) {
      if (x.parent && hidden.has(x.parent)) { hidden.add(x.id); continue }
      if (x.lvl > 1 && Math.abs(x.total) < .5 && x.months.every((v: number) => Math.abs(v) < .5)) { hidden.add(x.id); continue }
      const isOpen = open[x.id] ?? x.lvl < 2
      body.push(<tr key={x.id} className={`l${x.lvl}`} style={{ cursor: 'pointer' }} onClick={() => x.leaf ? drill(x.code) : setOpen(o => ({ ...o, [x.id]: !isOpen }))}>
        <td><span className="car">{x.leaf ? '›' : isOpen ? '▾' : '▸'}</span>{x.name}</td>{x.months.map((v: number, i: number) => <td key={i}><F v={v} /></td>)}<td><F v={x.total} /></td></tr>)
      if (!x.leaf && !isOpen) hidden.add(x.id)
    }
    const sum = (a: number[]) => a.reduce((s, v) => s + v, 0)
    return <>
      <PageHead id="Monthly analysis" title={`Monthly income statement, ${year}`} status={d.status} unmapped={{ [entity]: d.unmapped_tb }} noPeriod />
      <div className="card" style={{ marginBottom: 22 }}><h3>Revenue and net profit by month</h3><Chart labels={MON} bars={[{ name: 'Revenue', color: 'var(--blue)', values: r.rev }]} lines={[{ name: 'Net profit', color: 'var(--red)', values: r.np }]} /><Legend items={[{ name: 'Revenue', color: 'var(--blue)' }, { name: 'Net profit', color: 'var(--red)' }]} /></div>
      <Tools /><div className="scroll"><table id="tbl"><thead><tr><th>AED</th>{MON.map(m => <th key={m}>{m}</th>)}<th>Total</th></tr></thead><tbody>{body}
        <tr className="tot"><td>Gross profit</td>{r.gp.map((v: number, i: number) => <td key={i}><F v={v} /></td>)}<td><F v={sum(r.gp)} /></td></tr>
        <tr className="tot"><td>Net profit</td>{r.np.map((v: number, i: number) => <td key={i}><F v={v} /></td>)}<td><F v={sum(r.np)} /></td></tr></tbody></table></div>
      <p className="note">Monthly movements come from the JV dump, which agrees to the final TB for {year}. Click a group to open it, then an account to see its JV lines.</p></>
  }}</Loading>
}
