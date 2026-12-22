import { Fragment, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useDrill } from '../components/Drill'
import { Chip, F, Loading, PageHead, Tools } from '../components/ui'
import { amt2 } from '../fmt'
import { useApp, useData } from '../state'

function FileDrop({ title, help, label, disabled, onFile, busy, result }: { title: string; help: string; label: string; disabled?: boolean; onFile: (f: File) => void; busy: boolean; result: JSX.Element | null }) {
  const id = 'f' + title.replace(/\W/g, '')
  return <div className="drop" aria-disabled={disabled}>
    <h3>{title}</h3><p className="note" style={{ margin: '4px 0 10px' }}>{help}</p>
    <label className={`btn pri ${disabled || busy ? 'off' : ''}`} htmlFor={id}>{busy ? 'Reading…' : label}</label>
    <input type="file" id={id} accept=".csv,.xlsx,.xlsm" disabled={disabled || busy} style={{ position: 'absolute', opacity: 0, width: 1, height: 1 }}
      onChange={e => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = '' }} />
    {busy && <div className="prog"><i style={{ width: '60%' }} /></div>}{result}</div>
}

/** 2015, 2016, 2017, 2019 → 2015–2017, 2019 */
const yearSpan = (ys: number[]) => ys.reduce<number[][]>((g, y) => { const l = g[g.length - 1]; if (l && y === l[1] + 1) l[1] = y; else g.push([y, y]); return g }, []).map(([a, b]) => a === b ? `${a}` : `${a}–${b}`).join(', ')

export function Upload() {
  const { meta, bump, set } = useApp()
  const [ent, setEnt] = useState('')
  const [busy, setBusy] = useState(''), [res, setRes] = useState<Record<string, JSX.Element | null>>({})
  const ups = useData(() => ent ? api.get('/uploads', { entity: ent }) : Promise.resolve([]), [ent])
  const name = meta?.entities.find(e => e.code === ent)?.name
  const [ask, setAsk] = useState(0), [del, setDel] = useState<JSX.Element | null>(null)
  const remove = async (u: any) => {
    setBusy('delete'); setDel(null)
    try {
      const r = await api.send('DELETE', `/uploads/${u.id}`)
      setDel(<div className="banner"><b>Upload {r.id} ({r.filename}) deleted.</b>{r.years_cleared.length ? ` ${r.kind} for ${yearSpan(r.years_cleared)} is now empty for ${r.entity}: upload the correct file to fill it again.` : ' It no longer provided any figures, so no data changed.'}</div>)
      bump()
    } catch (e) { setDel(<div className="banner bad">{String((e as Error).message)}</div>) }
    setAsk(0); setBusy('')
  }
  const runPack = async (f: File) => {
    setBusy('pack'); setRes(r => ({ ...r, pack: <p className="note">Uploading {f.name} ({(f.size / 1048576).toFixed(1)} MB)…</p> }))
    try {
      const { job } = await api.upload('/uploads/workbook', f, { entity: ent })
      const x = await api.job(job, log => setRes(r => ({ ...r, pack: <div className="note">{log.map((l, i) => <div key={i}>{l}</div>)}</div> })))
      setRes(r => ({ ...r, pack: <div className="banner"><b>{f.name} loaded into {name}.</b>{x.level_master ? ` Level Master: ${x.level_master.accounts} accounts.` : ''}{x.tb ? ` TB: ${x.tb.accounts} accounts.` : ''}{x.jv ? ` JV: ${x.jv.lines.toLocaleString('en-US')} lines.` : ''}{x.samples_loaded?.length ? ` Sample data loaded for ${x.samples_loaded.join(' and ')}.` : ''}</div> }))
      bump()
    } catch (e) { setRes(r => ({ ...r, pack: <div className="banner bad">{String((e as Error).message)}</div> })) }
    setBusy('')
  }
  const run = async (kind: 'tb' | 'jv' | 'level-master', f: File) => {
    setBusy(kind); setRes(r => ({ ...r, [kind]: <p className="note">Uploading {f.name} ({(f.size / 1048576).toFixed(1)} MB)…</p> }))
    try {
      const { job } = await api.upload(`/uploads/${kind}`, f, kind === 'level-master' ? {} : { entity: ent })
      const r = await api.job(job, log => setRes(x => ({ ...x, [kind]: <div className="note">{log.map((l, i) => <div key={i}>{l}</div>)}</div> })))
      let el: JSX.Element
      if (kind === 'jv') el = <div className="banner"><b>{r.lines.toLocaleString('en-US')} JV lines read into {name}</b> for {r.years.join(', ')}.{r.unreadable_dates ? ` ${r.unreadable_dates} rows had no readable date.` : ''} Reconciliation: {Object.entries(r.status).map(([y, s]) => `${y} ${String(s).toLowerCase()}`).join(', ')}.{r.codes_not_in_level_master.length ? <> <span className="neg">{r.codes_not_in_level_master.length} codes are not in the Level Master.</span></> : ''}</div>
      else if (kind === 'tb') el = <div className="banner"><b>{r.accounts} TB accounts read into {name}</b> for {r.years.join(', ')}. {r.not_in_level_master.length ? <span className="neg">{r.not_in_level_master.length} account{r.not_in_level_master.length > 1 ? 's are' : ' is'} not in the Level Master: {r.not_in_level_master.slice(0, 5).join(', ')}</span> : 'Every account is in the Level Master.'}</div>
      else el = <div className="banner"><b>{r.accounts} accounts loaded.</b> Every report for every entity now uses this mapping.{r.manual_kept ? ` ${r.manual_kept} accounts added in the application were kept.` : ''}</div>
      setRes(x => ({ ...x, [kind]: <>{el}{kind !== 'level-master' && <div className="row"><Link className="btn pri" style={{ textDecoration: 'none' }} to="/reconciliation" onClick={() => set({ entity: ent })}>Open {ent} reconciliation</Link><Link className="btn" style={{ textDecoration: 'none' }} to="/level-master/reconciliation">Level Master reconciliation</Link></div>}</> }))
      bump()
    } catch (e) { setRes(x => ({ ...x, [kind]: <div className="banner bad">{String((e as Error).message)}</div> })) }
    setBusy('')
  }
  return <>
    <div className="crumb">{ent || 'Group'} · M02</div><h1>Upload TB and JV</h1>
    <div className="meta"><span>Each upload is stored as a new version against one legal entity and the reconciliation runs again at once.</span></div>
    <div className="card" style={{ marginBottom: 18 }}><h3><span className="step">1</span>Select the legal entity</h3>
      <div className="frm"><label htmlFor="upEnt">Legal entity name (required before any JV or TB upload)
        <select id="upEnt" value={ent} onChange={e => setEnt(e.target.value)}><option value="">Select legal entity…</option>{meta?.entities.map(e => <option key={e.code} value={e.code}>{e.code} · {e.name}</option>)}</select></label></div>
      {ent ? <p className="note" style={{ margin: '10px 0 0' }}>Files below load into <b>{name}</b> only. The other entities are not touched.</p>
        : <div className="banner amb" style={{ margin: '12px 0 0' }}>Choose the legal entity first. The JV dump and TB uploads stay locked until you do.</div>}</div>
    <h3 style={{ margin: '0 0 10px' }}><span className="step">2</span>Upload files{ent ? ` for ${name}` : ''}</h3>
    <div className="grid2">
      <FileDrop title="JV dump" disabled={!ent} busy={busy === 'jv'} result={res.jv ?? null} onFile={f => run('jv', f)} label={ent ? `Choose JV file for ${ent}` : 'Select an entity first'}
        help='Your "Data JV" layout: Date, Series, Number, Type, Trans. #, Creator, Control Acct, G/L Acct/BP Code, G/L Acct/BP Name, Debit, Credit, MapCode. Add Remarks, Document Date, Creation Date, Currency and Project if you can: the journal entry review uses them. CSV or Excel (the sheet named Data JV, or the first sheet). Years in the file replace the same years already loaded for this entity.' />
      <FileDrop title="Final trial balance" disabled={!ent} busy={busy === 'tb'} result={res.tb ?? null} onFile={f => run('tb', f)} label={ent ? `Choose TB file for ${ent}` : 'Select an entity first'}
        help='Your "TB Engine" layout: Level 5 Code plus "YYYY Activity" and "YYYY Balance" columns, or a simple TB with Account Code, Year, Activity and Closing Balance. Codes missing from the Level Master are flagged for you to add.' /></div>
    <FileDrop title="Whole Financial Pack workbook" disabled={!ent} busy={busy === 'pack'} result={res.pack ?? null} onFile={runPack} label={ent ? `Choose workbook for ${ent}` : 'Select an entity first'}
      help="One .xlsx with the sheets LEVEL MASTER, TB Engine and Data JV (like the FMB Financial Pack). Loads the shared Level Master and Fixed/Variable tags, then this entity's TB and JV. A large workbook takes one to two minutes; you can keep working while it loads." />
    <FileDrop title="Level Master (shared by all entities)" busy={busy === 'level-master'} result={res['level-master'] ?? null} onFile={f => run('level-master', f)} label="Choose Level Master file"
      help="Level 5 Code, Level 5 Name … Level 1 Code, Level 1 Name. There is one master for every entity; loading a new one remaps every entity's reports without touching the JV or TB. Accounts added in the application are kept unless the file has the same code." />
    <h2>Upload history{ent ? ` for ${ent}` : ''}</h2>
    {del}
    {!ent ? <p className="note">Select a legal entity to see its uploads.</p> : <Loading state={ups}>{() => <div className="scroll" style={{ marginTop: 10 }}><table className="stack"><thead><tr><th>Version</th><th className="l">Type</th><th className="l">File</th><th>Rows</th><th className="l">Years in use</th><th className="l">Uploaded</th><th className="l"><span className="sr">Actions</span></th></tr></thead><tbody>
      {(ups.data as any[]).map(u => <Fragment key={u.id}><tr className={ask === u.id ? 'askrow' : ''}><td>{u.id}</td><td className="l">{u.kind}</td><td className="l">{u.filename}</td><td>{u.rows.toLocaleString('en-US')}</td>
        <td className="l">{u.kind === 'LM' ? <span className="note">Shared master</span> : u.live_years?.length ? yearSpan(u.live_years) : <span className="note">Replaced by a later upload</span>}</td>
        <td className="l">{u.created_at?.replace('T', ' ').slice(0, 16)}</td>
        <td className="l">{u.kind !== 'LM' && <button className="btn sm" disabled={!!busy || ask === u.id} onClick={() => setAsk(u.id)} aria-label={`Delete upload ${u.id}, ${u.filename}`}>Delete</button>}</td></tr>
        {ask === u.id && <tr className="askrow"><td colSpan={7} className="l"><div className="confirm">
          <span>{u.live_years?.length ? <>Delete upload {u.id} and clear <b>{ent} {u.kind} for {yearSpan(u.live_years)}</b>? Those years stay empty until you upload the correct file.</> : <>Upload {u.id} no longer provides any figures. Remove it from the history?</>}</span>
          <button className="btn sm bad" disabled={!!busy} onClick={() => remove(u)}>{busy === 'delete' ? 'Deleting…' : 'Delete'}</button>
          <button className="btn sm" disabled={!!busy} onClick={() => setAsk(0)}>Keep</button></div></td></tr>}</Fragment>)}
    </tbody></table></div>}</Loading>}
  </>
}

export function Reconciliation() {
  const { isAll, entity, year, set, meta } = useApp()
  const drill = useDrill()
  const st = useData(() => isAll ? Promise.resolve(null) : api.get(`/entities/${entity}/reports/reconciliation`, { year }), [isAll, entity, year])
  if (isAll) {
    const yrs = meta!.years.slice().reverse()
    return <>
      <div className="crumb">All entities · M03</div><h1>JV and TB reconciliation, all entities</h1><div className="meta"><span>JV dump against final TB, per entity and year</span></div>
      <p className="note">Click a status to open that entity and year.</p>
      <div className="scroll"><table><thead><tr><th className="l">Entity</th>{yrs.map(y => <th key={y}>{y}</th>)}</tr></thead><tbody>
        {meta!.entities.map(e => <tr key={e.code}><td className="l"><b>{e.code}</b> {e.name}</td>{yrs.map(y => <td key={y}><button className="btn sm" style={{ minHeight: 30, padding: '2px 6px', border: 0, background: 'none' }} onClick={() => set({ entity: e.code, year: y })} aria-label={`${e.code} ${y}`}><Chip s={e.status?.[y] ?? 'No data'} /></button></td>)}</tr>)}
      </tbody></table></div></>
  }
  return <Loading state={{ ...st, data: st.data ?? (st.loading ? null : {}) }}>{() => {
    const d = st.data!, r = d.report
    const grid = <div className="years">{r.years.map((z: any) => <button key={z.year} className={z.year === year ? 'on' : ''} onClick={() => set({ year: z.year })}><b>{z.year}</b><Chip s={z.status} /></button>)}</div>
    const head = <><PageHead id="M03" title="JV and TB reconciliation" noPeriod status={d.status} unmapped={{ [entity]: d.unmapped_tb }} extra={<span>Year <b>{year}</b></span>} />{grid}</>
    if (!r.loaded) return <>{head}<div className="banner amb">No JV dump loaded for {entity} {year}. <Link to="/upload" style={{ color: 'inherit' }}>Upload one</Link>.</div></>
    return <>{head}
      <div className="tiles"><div className="tile"><span>JV lines {year}</span><strong>{r.stat.lines.toLocaleString('en-US')}</strong></div>
        <div className="tile"><span>Debit − credit</span><strong className={Math.abs(r.drcr) >= 1 ? 'neg' : ''}>{amt2(r.drcr)}</strong></div>
        <div className="tile"><span>Accounts reconciled</span><strong className={r.exception_count ? 'neg' : ''}>{r.accounts_reconciled} / {r.accounts}</strong></div>
        <div className="tile"><span>Status</span><strong><Chip s={r.status} /></strong></div></div>
      <div className="scroll"><table className="stack"><thead><tr><th>Control</th><th className="l">Validation</th><th>Result</th><th>Detail</th></tr></thead><tbody>
        {r.checks.map((c: any) => <tr key={c.control}><td>{c.control}</td><td className="l">{c.rule}</td><td><Chip s={c.result} /></td><td>{c.detail}</td></tr>)}</tbody></table></div>
      {(r.unmapped_tb.length > 0 || r.unmapped_jv.length > 0) && <div className="banner bad" style={{ marginTop: 18 }}><b>Codes not in the Level Master:</b> {[...new Set([...r.unmapped_tb, ...r.unmapped_jv])].join(', ')}. <Link to="/level-master/reconciliation" style={{ color: 'inherit' }}>Add them to the Level Master</Link>.</div>}
      {r.exceptions.length ? <><h2 style={{ marginTop: 24 }}>Exception report: accounts that differ</h2><p className="note">Largest differences first. Click an account to open its JV detail.</p><Tools />
        <div className="scroll" style={{ marginTop: 8 }}><table id="tbl"><thead><tr><th>Level 5 account</th><th>JV movement</th><th>TB activity</th><th>Difference</th></tr></thead><tbody>
          {r.exceptions.map((x: any) => <tr key={x.code} style={{ cursor: 'pointer' }} onClick={() => drill(x.code)}><td><span className="code">{x.code}</span>{x.name}</td><td><F v={x.jv} /></td><td><F v={x.tb} /></td><td><F v={x.diff} /></td></tr>)}
        </tbody></table></div>{r.exception_count > r.exceptions.length && <p className="note">Showing {r.exceptions.length} of {r.exception_count}.</p>}</>
        : <div className="banner" style={{ marginTop: 18 }}><b>{year} reconciles.</b> Every account's JV movement agrees to the TB activity{r.status === 'Validated' ? '' : ', but see the controls above'}.</div>}
    </>
  }}</Loading>
}
