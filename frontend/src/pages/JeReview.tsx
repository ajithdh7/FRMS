import { Fragment, useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { F, Loading, Overlay } from '../components/ui'
import { MON, amt2, pct } from '../fmt'
import { useApp, useData } from '../state'

/* Journal entry review: one entity and month, reviewed the way an independent IFRS reviewer would. */

const NC = 'NON-COMPLIANT', PO = 'POTENTIAL NON-COMPLIANCE', CO = 'CONTROL / QUALITY ISSUE'
const CLS: Record<string, string> = { [NC]: 'nc', [PO]: 'po', [CO]: 'co' }
const SHORT: Record<string, string> = { [NC]: 'Non-compliant', [PO]: 'Potential', [CO]: 'Control' }
const Status = ({ s }: { s: string }) => CLS[s] ? <span className={`jst ${CLS[s]}`}>{SHORT[s]}</span> : <span className="note" style={{ margin: 0 }}>No exception</span>
const TABS = ['Summary', 'Nature', 'IFRS exceptions', 'Corrections', 'Health checks', 'Missing entries', 'Queries', 'Entries', 'Scope and UAE points'] as const
type Tab = typeof TABS[number]
type Form = { overall: string; trivial: string; mom_pct: string; mom_amount: string }
type Query = Record<string, string | number | undefined>
const EMPTY: Form = { overall: '', trivial: '', mom_pct: '10', mom_amount: '' }
const cash = (v: number | null | undefined) => (v ? amt2(v) : '–')
const n0 = (v: number) => v.toLocaleString('en-US')

export function JeReview() {
  const { isAll, meta, set } = useApp()
  if (isAll) return <>
    <div className="crumb">All entities · M08</div><h1>Journal entry review</h1>
    <div className="banner" style={{ marginTop: 14 }}><b>Choose one legal entity.</b> Each ledger is reviewed on its own.</div>
    <div className="row">{meta!.entities.map(e => <button key={e.code} className="btn" onClick={() => set({ entity: e.code })}>{e.code} · {e.name}{e.sample ? ' (sample)' : ''}</button>)}</div></>
  return <Review />
}

function Review() {
  const { entity, meta } = useApp()
  const one = meta!.entities.find(e => e.code === entity)
  const per = useData(() => api.get<{ year: number; month: number }[]>(`/entities/${entity}/je-review/periods`), [entity])
  const [ym, setYm] = useState(''), [form, setForm] = useState<Form>(EMPTY), [q, setQ] = useState<Query | null>(null), [tab, setTab] = useState<Tab>('Summary')
  useEffect(() => { setQ(null); setYm('') }, [entity])
  const list = per.data ?? []
  const pick = ym || (list[0] ? `${list[0].year}-${list[0].month}` : '')
  const run = (proceed = false) => {
    const [year, month] = pick.split('-')
    const num = (v: string) => (Number(v.replace(/,/g, '')) > 0 ? Number(v.replace(/,/g, '')) : undefined)
    setTab('Summary')
    setQ({ year, month, overall: num(form.overall), trivial: num(form.trivial), mom_pct: num(form.mom_pct) ?? 0, mom_amount: num(form.mom_amount), proceed: proceed ? 'true' : undefined })
  }
  const field = (k: keyof Form, label: string, hint: string) => <label>{label}
    <input type="text" inputMode="decimal" value={form[k]} placeholder={hint} onChange={e => setForm({ ...form, [k]: e.target.value })} /></label>
  return <>
    <div className="crumb">{entity} · {one?.name} · M08</div><h1>Journal entry review</h1>
    <div className="meta"><span>Month-end entries tested for data integrity, health and IFRS compliance</span></div>
    {one?.sample && <div className="banner amb">{entity} holds sample data, so findings here are not real.</div>}
    <Loading state={per}>{() => !list.length ? <div className="banner amb">No JV dump is loaded for {entity}. Upload one first.</div> : <form className="card jform" onSubmit={e => { e.preventDefault(); run() }}>
      <label>Month<select value={pick} onChange={e => setYm(e.target.value)}>{list.map(p => <option key={`${p.year}-${p.month}`} value={`${p.year}-${p.month}`}>{MON[p.month - 1]} {p.year}</option>)}</select></label>
      {field('overall', 'Overall materiality (AED)', '1% of revenue')}
      {field('trivial', 'Clearly trivial below (AED)', '5% of materiality')}
      {field('mom_pct', 'Monthly movement above (%)', '0')}
      {field('mom_amount', 'and above (AED)', '10% of materiality')}
      <button className="btn pri" type="submit">Run review</button></form>}</Loading>
    {q && <Result key={JSON.stringify(q)} entity={entity} q={q} tab={tab} setTab={setTab} onProceed={() => run(true)} />}
  </>
}

function Result({ entity, q, tab, setTab, onProceed }: { entity: string; q: Query; tab: Tab; setTab: (t: Tab) => void; onProceed: () => void }) {
  const { toast } = useApp()
  const st = useData(() => api.get(`/entities/${entity}/je-review`, q), [entity])
  const [open, setOpen] = useState(''), [entry, setEntry] = useState(''), [ref, setRef] = useState(''), [busy, setBusy] = useState(false)
  const show = (r: string) => { setOpen(r); setTab('IFRS exceptions') }
  const download = async () => {
    setBusy(true)
    try {
      const p = new URLSearchParams(Object.entries(q).filter(([, v]) => v !== undefined).map(([k, v]) => [k, String(v)]))
      const r = await fetch(`/api/entities/${entity}/je-review/workbook?${p}`)
      if (!r.ok) throw new Error(`The workbook could not be made (${r.status}).`)
      const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob())
      a.download = `${entity}_JE_Review_${q.year}-${String(q.month).padStart(2, '0')}.xlsx`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000)
    } catch (e) { toast((e as Error).message) }
    setBusy(false)
  }
  if (st.loading) return <p className="spin">Reviewing the entries…</p>
  return <Loading state={st}>{() => { const d = st.data as any, p = d.params
    const excel = <button className="btn" onClick={download} disabled={busy}>{busy ? 'Preparing…' : 'Download Excel workbook'}</button>
    if (d.stopped) return <>
      <div className="banner bad" style={{ marginTop: 18 }}><b>Review stopped at step 1.</b> The data does not pass the integrity checks below, so findings would not be reliable. Correct the data and upload it again, or continue with provisional figures.</div>
      <div className="row"><button className="btn" onClick={onProceed}>Continue anyway</button>{excel}</div><Integrity d={d} /></>
    return <>
      {p.placeholders.length > 0 && <div className="banner amb" style={{ marginTop: 18 }}><b>Placeholders in use:</b> materiality AED {n0(p.overall)}, clearly trivial AED {n0(p.trivial)}, movement AED {n0(p.mom_amount)}. Enter your own figures above and run again.</div>}
      <div className="jtabs" role="tablist">{TABS.map(t => <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? 'on' : ''} onClick={() => { setTab(t); setRef('') }}>{t}{t === 'IFRS exceptions' ? ` (${d.exceptions.length})` : t === 'Missing entries' ? ` (${d.missing.length})` : ''}</button>)}</div>
      {tab === 'Summary' && <Summary d={d} show={show} excel={excel} />}
      {tab === 'Nature' && <Nature d={d} onEntry={setEntry} />}
      {tab === 'IFRS exceptions' && <Exceptions d={d} open={open} setOpen={setOpen} onEntries={r => { setRef(r); setTab('Entries') }} />}
      {tab === 'Corrections' && <Corrections d={d} show={show} />}
      {tab === 'Health checks' && <Health d={d} />}
      {tab === 'Missing entries' && <Table head={['Expected entry', 'Account', 'Period', 'Indicative amount', 'Why it is expected', 'Standard']} num={[3]}
        rows={d.missing.map((m: any) => [<b>{m.entry}</b>, m.account, m.expected, m.amount === null ? 'Not quantifiable' : amt2(m.amount), m.why, m.standard])} />}
      {tab === 'Queries' && <Table head={['No.', 'Exception', 'Priority', 'Query', 'Please provide']}
        rows={d.queries.map((x: any) => [x.no, <button className="tlnk" onClick={() => show(x.ref)}>{x.ref}</button>, x.priority, x.query, x.needed])} />}
      {tab === 'Entries' && <Entries d={d} only={ref} clear={() => setRef('')} onEntry={setEntry} />}
      {tab === 'Scope and UAE points' && <Scope d={d} />}
      <Overlay open={!!entry} onClose={() => setEntry('')}>{entry && <Entry entity={entity} tn={entry} q={q} onClose={() => setEntry('')} />}</Overlay>
    </> }}</Loading>
}

function Table({ head, rows, num = [], cls }: { head: string[]; rows: (React.ReactNode)[][]; num?: number[]; cls?: (i: number) => string }) {
  return <div className="scroll"><table className="jt"><thead><tr>{head.map((h, i) => <th key={i} className={num.includes(i) ? '' : 'l'}>{h}</th>)}</tr></thead>
    <tbody>{rows.length ? rows.map((r, i) => <tr key={i} className={cls?.(i)}>{r.map((c, k) => <td key={k} className={num.includes(k) ? '' : 'l'}>{c}</td>)}</tr>) : <tr><td className="l" colSpan={head.length}>Nothing to report.</td></tr>}</tbody></table></div>
}

function Integrity({ d }: { d: any }) {
  return <><h2 className="sec">Data integrity</h2>
    <Table head={['Test', 'Result', 'Detail']} rows={d.integrity.checks.map((c: any) => [c.test, <span className={`chip ${c.result === 'Fail' ? 'bad' : c.result === 'Pass' ? '' : 'wait'}`}>{c.result}</span>, c.detail])} />
    <h2 className="sec">Missing information that would change the conclusions</h2>
    <Table head={['Not available', 'What it affects']} rows={d.missing_info.map((m: any) => [m.item, m.effect])} /></>
}

function Summary({ d, show, excel }: { d: any; show: (r: string) => void; excel: React.ReactNode }) {
  const s = d.summary, by = new Map(d.exceptions.map((e: any) => [e.ref, e]))
  const eff = (label: string, note: string, v: any) => <tr><td>{label}<div className="note" style={{ margin: 0 }}>{note}</div></td>{['profit', 'assets', 'liabilities', 'equity'].map(k => <td key={k}><F v={v[k]} /></td>)}</tr>
  return <>
    <div className={`jrate ${s.rating === 'Critical' ? 'nc' : s.rating === 'Healthy' ? 'ok' : 'po'}`}><div><span>Overall rating</span><strong>{s.rating}</strong></div><ul>{s.reasons.map((r: string) => <li key={r}>{r}</li>)}</ul></div>
    <div className="tiles">
      {[NC, PO, CO].map(k => <div className={`tile jtile ${CLS[k]}`} key={k}><span>{SHORT[k]}</span><strong>{s.counts[k]}</strong><small>{k === NC ? 'Shown by the data itself' : k === PO ? 'Documents needed' : 'Poor practice, not a breach'}</small></div>)}
      <div className="tile"><span>Entries reviewed</span><strong>{n0(d.integrity.entries)}</strong><small>{n0(d.integrity.lines)} lines, AED {n0(Math.round(d.integrity.debit))}</small></div></div>
    <div className="row" style={{ justifyContent: 'space-between' }}><h2>Top 10 issues</h2>{excel}</div>
    <div className="scroll"><table className="jt"><thead><tr><th className="l">Ref</th><th className="l">Issue</th><th className="l">Status</th><th className="l">Risk</th><th>Amount (AED)</th><th>Profit impact (AED)</th></tr></thead><tbody>
      {s.top.map((r: string) => { const e = by.get(r) as any; return <tr key={r} className={`click ${CLS[e.status]}`} onClick={() => show(r)}><td className="l"><button className="tlnk">{r}</button></td><td className="l">{e.title}</td><td className="l"><Status s={e.status} /></td><td className="l">{e.risk}</td>
        <td>{e.dr || e.cr ? <F v={Math.max(e.dr, e.cr)} /> : 'Missing entry'}</td><td>{e.profit === null ? 'Not quantifiable' : e.profit ? <F v={e.profit} /> : 'Nil'}</td></tr> })}</tbody></table></div>
    <h2 className="sec">Net effect of the proposed corrections</h2><p className="note">AED, increase or (decrease). Nothing has been posted.</p>
    <div className="scroll"><table><thead><tr><th>Basis</th><th>Profit</th><th>Assets</th><th>Liabilities</th><th>Equity, including profit</th></tr></thead><tbody>
      {eff('Supported by the data', 'The tax charge is an estimate on accounting profit', s.effect)}{eff('Only if the evidence confirms it', 'Full reversal of the entries in question', s.effect_conditional)}</tbody></table></div>
    <p className="note">Ledger profit before corrections: month <F v={s.profit_month} />, year to date <F v={s.profit_ytd} />.</p>
    <Integrity d={d} /></>
}

function Nature({ d, onEntry }: { d: any; onEntry: (t: string) => void }) {
  const rows = d.natures.rows as any[], mx = Math.max(...rows.map(r => r.pct))
  const [all, setAll] = useState(false), mat = d.natures.material as any[]
  return <><h2 className="sec">Entries by nature</h2>
    <div className="scroll"><table><thead><tr><th>Nature</th><th>Entries</th><th>Value (AED)</th><th>% of total</th><th>Manual entries</th><th>Manual value</th><th>System entries</th><th>System value</th></tr></thead><tbody>
      {rows.map(r => <tr key={r.nature}><td>{r.nature}</td><td>{r.count || '–'}</td><td><F v={r.value} /></td><td><span className="share" style={{ marginRight: 8 }}><span style={{ width: `${(r.pct / mx) * 100}%` }} /></span>{pct(r.pct)}</td><td>{r.manual_count || '–'}</td><td><F v={r.manual_value} /></td><td>{r.system_count || '–'}</td><td><F v={r.system_value} /></td></tr>)}
      <tr className="tot"><td>Total</td><td>{n0(d.integrity.entries)}</td><td><F v={d.integrity.debit} /></td><td>100.0%</td><td>{n0(rows.reduce((s, r) => s + r.manual_count, 0))}</td><td><F v={rows.reduce((s, r) => s + r.manual_value, 0)} /></td><td>{n0(rows.reduce((s, r) => s + r.system_count, 0))}</td><td><F v={rows.reduce((s, r) => s + r.system_value, 0)} /></td></tr></tbody></table></div>
    <h2 className="sec">Business purpose of entries above AED {n0(d.params.trivial)}</h2><p className="note">Purpose is stated only where the narration supports it. The last column is what the document type and accounts suggest, not evidence.</p>
    <Table head={['Entry', 'Date', 'Nature', 'Value (AED)', 'Purpose from narration', 'What the accounts suggest']} num={[3]}
      rows={(all ? mat : mat.slice(0, 25)).map(m => [<button className="tlnk" onClick={() => onEntry(m.tn)}>{m.je}</button>, m.date, m.nature, amt2(m.amount), m.purpose, m.suggests])} />
    {mat.length > 25 && <button className="btn sm" style={{ marginTop: 10 }} onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${mat.length}`}</button>}</>
}

function Exceptions({ d, open, setOpen, onEntries }: { d: any; open: string; setOpen: (r: string) => void; onEntries: (r: string) => void }) {
  const [f, setF] = useState('')
  useEffect(() => { if (open) document.getElementById(`x-${open}`)?.scrollIntoView({ block: 'center' }) }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const linked = useMemo(() => new Set(d.entries.flatMap((e: any) => e.refs)), [d])
  const list = d.exceptions.filter((e: any) => !f || e.status === f)
  return <><div className="row" style={{ marginTop: 16 }}>{['', NC, PO, CO].map(k => <button key={k} className={`btn sm ${f === k ? 'on' : ''}`} onClick={() => setF(k)}>{k ? `${SHORT[k]} (${d.summary.counts[k]})` : 'All'}</button>)}</div>
    <div className="scroll"><table className="jt"><thead><tr><th className="l">Ref</th><th className="l">Issue</th><th className="l">Standard</th><th className="l">Status</th><th className="l">Risk</th><th>Dr</th><th>Cr</th></tr></thead><tbody>
      {list.map((e: any) => <Fragment key={e.ref}><tr id={`x-${e.ref}`} className={`click ${CLS[e.status]}`} onClick={() => setOpen(open === e.ref ? '' : e.ref)}>
        <td className="l"><button className="tlnk" aria-expanded={open === e.ref}>{e.ref}</button></td><td className="l"><b>{e.title}</b></td><td className="l">{e.standard}</td><td className="l"><Status s={e.status} /></td><td className="l">{e.risk}</td><td>{cash(e.dr)}</td><td>{cash(e.cr)}</td></tr>
        {open === e.ref && <tr><td colSpan={7} className="l"><dl className="jdl">
          <dt>Entries</dt><dd>{e.je} {linked.has(e.ref) && <button className="btn sm" onClick={() => onEntries(e.ref)}>Show entries</button>}</dd>
          <dt>Accounts</dt><dd>{e.accounts}</dd><dt>Issue</dt><dd>{e.issue}</dd>
          <dt>Profit impact</dt><dd>{e.profit ? `AED ${amt2(e.profit)}. ` : ''}{e.profit_note}</dd>
          <dt>Recommended treatment</dt><dd>{e.treatment}</dd>{e.alternatives && <><dt>Alternatives</dt><dd>{e.alternatives}</dd></>}
          <dt>Evidence required</dt><dd>{e.evidence}</dd>
          {e.corrections.length > 0 && <><dt>Proposed entry</dt><dd>{e.corrections.map((c: any, i: number) => <div key={i}>{c.dr ? 'Dr' : <span style={{ paddingLeft: 18 }}>Cr</span>} {c.code} {c.name} <b>{amt2(c.dr || c.cr)}</b></div>)}<span className="note">{e.corrections[0].basis}</span></dd></>}
        </dl></td></tr>}</Fragment>)}</tbody></table></div></>
}

function Corrections({ d, show }: { d: any; show: (r: string) => void }) {
  const st = Object.fromEntries(d.exceptions.map((e: any) => [e.ref, e.status])), c = d.corrections as any[]
  return <><p className="note" style={{ margin: '16px 0' }}>Proposals only. Nothing has been posted.</p>
    <Table head={['Ref', 'Account', 'Dr', 'Cr', 'Narration', 'Reverse next month', 'Basis']} num={[2, 3]} cls={i => CLS[st[c[i].ref]]}
      rows={c.map(x => [<button className="tlnk" onClick={() => show(x.ref)}>{x.ref}</button>, `${x.code} ${x.name}`, cash(x.dr), cash(x.cr), x.narration, x.reversing, x.basis])} /></>
}

function Health({ d }: { d: any }) {
  return <><h2 className="sec">Health checks</h2>
    <Table head={['Test', 'Tested', 'Exceptions', 'Value (AED)', 'Conclusion']} num={[1, 2, 3]} rows={d.health.map((h: any) => [h.test, n0(h.tested), h.exceptions === null ? 'Not testable' : n0(h.exceptions), h.value === null ? '' : <F v={h.value} />, h.conclusion])} />
    <h2 className="sec">Largest month-on-month movements</h2><p className="note">Debit positive, in AED.</p>
    <Table head={['Account', 'This month', 'Last month', 'Change', 'Change %']} num={[1, 2, 3, 4]} rows={d.movements.map((m: any) => [`${m.code} ${m.name}`, <F v={m.this} />, <F v={m.last} />, <F v={m.diff} />, m.pct === null ? 'New' : `${Math.round(m.pct)}%`])} /></>
}

function Entries({ d, only, clear, onEntry }: { d: any; only: string; clear: () => void; onEntry: (t: string) => void }) {
  const [q, setQ] = useState(''), [nature, setNature] = useState(''), [who, setWho] = useState(''), [page, setPage] = useState(0)
  const rows = useMemo(() => { const s = q.toLowerCase(); return d.entries.filter((e: any) => (!only || e.refs.includes(only)) && (!nature || e.nature === nature) && (!who || e.manual === (who === 'm')) && (!s || `${e.je} ${e.user} ${e.dr} ${e.cr} ${e.origin}`.toLowerCase().includes(s))) }, [d, q, nature, who, only])
  useEffect(() => setPage(0), [q, nature, who, only])
  const pages = Math.max(1, Math.ceil(rows.length / 100)), list = rows.slice(page * 100, page * 100 + 100)
  return <><div className="row" style={{ marginTop: 16 }}><input type="search" value={q} onChange={e => setQ(e.target.value)} placeholder="Search number, account, partner, user" aria-label="Search entries" />
    <select className="in" value={nature} onChange={e => setNature(e.target.value)} aria-label="Nature"><option value="">All natures</option>{d.natures.rows.filter((r: any) => r.count).map((r: any) => <option key={r.nature}>{r.nature}</option>)}</select>
    <select className="in" value={who} onChange={e => setWho(e.target.value)} aria-label="Manual or system"><option value="">Manual and system</option><option value="m">Manual</option><option value="s">System</option></select>
    {only && <button className="btn sm on" onClick={clear}>Exception {only} only. Show all</button>}<span className="note" style={{ margin: 0 }}>{n0(rows.length)} entries</span></div>
    <Table head={['Entry', 'Date', 'Origin', 'Nature', 'Value (AED)', 'Debit', 'Credit', 'User', 'Exceptions', 'Status']} num={[4]} cls={i => CLS[list[i].status] ?? ''}
      rows={list.map((e: any) => [<button className="tlnk" onClick={() => onEntry(e.tn)}>{e.je}</button>, e.date, e.origin, e.nature, amt2(e.amount), e.dr, e.cr, e.user, e.refs.join(', '), <Status s={e.status} />])} />
    {pages > 1 && <div className="row" style={{ marginTop: 8 }}><button className="btn sm" disabled={!page} onClick={() => setPage(page - 1)}>Previous</button><span className="note" style={{ margin: 0 }}>Page {page + 1} of {pages}</span><button className="btn sm" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Next</button></div>}</>
}

function Entry({ entity, tn, q, onClose }: { entity: string; tn: string; q: Query; onClose: () => void }) {
  const st = useData(() => api.get(`/entities/${entity}/je-review/entries/${encodeURIComponent(tn)}`, q), [entity, tn])
  return <Loading state={st}>{() => { const e = st.data as any; return <>
    <div className="row" style={{ justifyContent: 'space-between' }}><div className="crumb" style={{ margin: 0 }}>{entity} · {e.date} · {e.user}</div><button className="btn" onClick={onClose}>Close</button></div>
    <h2>{e.je}</h2><p className="note">{e.nature}{e.reverses ? `. Pairs with #${e.reverses}, which is its exact reversal` : ''}{e.refs.length ? `. Exceptions: ${e.refs.join(', ')}` : ''}</p>
    <Table head={['Account', 'Name', 'Partner', 'Debit', 'Credit', 'Narration']} num={[3, 4]} rows={e.lines.map((l: any) => [l.code, l.name, l.gl === l.code ? '' : l.gl, cash(l.dr), cash(l.cr), l.remarks || '–'])} /></> }}</Loading>
}

function Scope({ d }: { d: any }) {
  return <><h2 className="sec">UAE regulatory points</h2><p className="note">Reported separately. These are not IFRS breaches.</p>
    <Table head={['Area', 'Point', 'Entry', 'Action']} rows={d.regulatory.map((r: any) => [r.area, r.point, r.je, r.action])} />
    <h2 className="sec">Standards coverage</h2><Table head={['Standard', 'Area', 'What was and was not tested', 'Findings']} num={[3]} rows={d.standards.map((r: any) => [<b>{r.standard}</b>, r.scope, r.coverage, r.findings || '–'])} />
    <h2 className="sec">Assumptions</h2><ul className="jass">{d.assumptions.map((a: string) => <li key={a}>{a}</li>)}</ul></>
}
