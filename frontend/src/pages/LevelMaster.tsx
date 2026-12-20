import { useState } from 'react'
import { api } from '../api'
import { useDrill } from '../components/Drill'
import { Chip, F, Loading, Overlay, PageHead, Tools } from '../components/ui'
import { useApp, useData } from '../state'

type Missing = { entity: string; code: string; name: string; found_in: string; first_year: number; closing: number; activity: number;
  suggestion: { l4?: string; l4_name?: string; l3_name?: string; new_l4_under_l3?: string } }
type Group = { id: string; code: string; name: string; lvl: number; parent: string; l1: string }

export function LevelMasterReco() {
  const { isAll, entity, year, bump, toast } = useApp()
  const drill = useDrill()
  const st = useData(() => api.get('/level-master/reconciliation', { entity, year }), [entity, year])
  const groups = useData<Group[]>(() => api.get('/level-master/groups'), [])
  const [form, setForm] = useState<Missing[] | null>(null)
  const addAll = async () => { const r = await api.send('POST', `/level-master/accounts/add-suggested?entity=${entity}&year=${year}`)
    toast(`${r.added.length} account${r.added.length === 1 ? '' : 's'} added to the Level Master for every entity.${r.needs_manual_placement.length ? ` ${r.needs_manual_placement.length} need a manual place.` : ''}`); bump() }
  return <Loading state={st}>{() => {
    const d = st.data!, rows: Missing[] = d.missing
    const codes = [...new Set(rows.map(r => r.code))], nSug = new Set(rows.filter(r => r.suggestion.l4).map(r => r.code)).size
    return <>
      <PageHead id="Central reporting framework" title="Level Master reconciliation" noPeriod extra={<><span>One Level Master for <b>every entity</b></span><span><b>{d.level_master_accounts}</b> Level 5 accounts</span><span>Checked: every TB code (all years) and every JV MapCode</span></>} />
      {rows.length ? <div className="banner bad"><b>{codes.length} code{codes.length > 1 ? 's are' : ' is'} used in {isAll ? "the entities'" : `${entity}'s`} TB or JV but not in the Level Master</b> (highlighted below). Until added they are left out of the statements, the balance sheet check shows the gap and the year shows Exceptions in reconciliation.</div>
        : <div className="banner"><b>Every TB and JV code {isAll ? 'in every entity' : `in ${entity}`} is in the Level Master.</b></div>}
      <h2>Summary by entity</h2>
      <div className="scroll" style={{ margin: '8px 0 22px' }}><table className="stack"><thead><tr><th className="l">Entity</th><th>TB codes with balances</th><th>Found in Level Master</th><th>Missing from Level Master</th><th>Master codes not used by entity</th><th>Status</th></tr></thead><tbody>
        {d.summary.map((s: any) => <tr key={s.entity}><td className="l"><b>{s.entity}</b> {s.name}</td><td>{s.tb_codes}</td><td>{s.in_master}</td><td>{s.missing ? <span className="neg">{s.missing}</span> : 0}</td><td>{s.master_not_used}</td><td><Chip s={s.missing ? 'Codes missing' : 'All mapped'} /></td></tr>)}
      </tbody></table></div>
      {rows.length > 0 && <><h2>Codes missing from the Level Master</h2>
        <Tools>{nSug > 0 && <button className="btn sm pri" onClick={addAll}>Add all {nSug} with a suggested place</button>}</Tools>
        <div className="scroll"><table id="tbl"><thead><tr><th className="l">Entity</th><th className="l">Account code and name in the file</th><th className="l">Found in</th><th>First year</th><th>Closing {year}</th><th>Activity {year}</th><th className="l">Suggested place</th><th /></tr></thead><tbody>
          {rows.map(r => <tr key={r.entity + r.code} className="miss"><td className="l"><b>{r.entity}</b></td>
            <td className="l" style={{ cursor: 'pointer' }} onClick={() => drill(r.code, r.entity)}><span className="code">{r.code}</span>{r.name || 'No name in file'}</td>
            <td className="l">{r.found_in}</td><td>{r.first_year}</td><td><F v={r.closing} /></td><td><F v={r.activity} /></td>
            <td className="l">{r.suggestion.l4 ? <>{r.suggestion.l4_name} <span className="note" style={{ margin: 0 }}>({r.suggestion.l3_name})</span></> : r.suggestion.new_l4_under_l3 ? `New Level 4 under ${r.suggestion.l3_name}` : 'Choose a place'}</td>
            <td><button className="btn sm pri" onClick={() => setForm(rows.filter(x => x.code === r.code))}>Add to Level Master</button></td></tr>)}
        </tbody></table></div></>}
      <p className="note">Adding a code changes the one shared master, so it takes effect at once for every entity and every report is remapped. The ERP code, JV and TB are not changed. The Fixed / Variable tag follows the Level 3 group. Each addition records who added it and when, and appears in the Level master list where it can be removed.</p>
      <Overlay open={!!form} onClose={() => setForm(null)}>{form && groups.data && <AddForm found={form} groups={groups.data} year={year} onDone={msg => { setForm(null); toast(msg); bump() }} onClose={() => setForm(null)} />}</Overlay>
    </>
  }}</Loading>
}

function AddForm({ found, groups, year, onDone, onClose }: { found: Missing[]; groups: Group[]; year: number; onDone: (m: string) => void; onClose: () => void }) {
  const c = found[0].code, s = found[0].suggestion
  const [name, setName] = useState(found.find(f => f.name)?.name ?? '')
  const [l4, setL4] = useState(s.l4 ?? ''), [isNew, setNew] = useState(!s.l4 && !!s.new_l4_under_l3)
  const [c4, setC4] = useState(c.slice(0, 8)), [n4, setN4] = useState(''), [l3, setL3] = useState(s.new_l4_under_l3 ?? ''), [err, setErr] = useState('')
  const opts = (lvl: number) => [...new Set(groups.map(g => g.l1))].map(l1 => <optgroup key={l1} label={l1}>{groups.filter(g => g.lvl === lvl && g.l1 === l1).map(g =>
    <option key={g.id} value={g.code}>{g.code} · {g.name}{lvl === 4 ? ` (${groups.find(p => p.id === g.parent)?.name ?? ''})` : ''}</option>)}</optgroup>)
  const save = async () => {
    try {
      const body = isNew ? { code: c, name, new_l4_code: c4, new_l4_name: n4, l3_code: l3 } : { code: c, name, l4_code: l4 }
      const r = await api.send('POST', '/level-master/accounts', body); onDone(r.message)
    } catch (e) { setErr(String((e as Error).message)) }
  }
  return <>
    <div className="row" style={{ justifyContent: 'space-between' }}><div className="crumb" style={{ margin: 0 }}>Level Master · add account</div><button className="btn" onClick={onClose}>Close</button></div>
    <h2>Add {c} to the Level Master</h2>
    <p className="note">Found in {found.map(f => `${f.entity} (${f.found_in}, closing ${year} ${f.closing.toLocaleString('en-US')})`).join(', ')}. Once added it applies to every entity.</p>
    <div className="frm">
      <label>Level 5 code<input value={c} readOnly /></label>
      <label>Level 5 name<input value={name} onChange={e => setName(e.target.value)} placeholder="Account name" /></label>
      <label>Place under Level 4 group<select value={l4} disabled={isNew} onChange={e => setL4(e.target.value)}><option value="">Choose a Level 4 group…</option>{opts(4)}</select></label>
      <label style={{ display: 'flex', gap: 8, alignItems: 'center', color: 'var(--ink)' }}><input type="checkbox" checked={isNew} onChange={e => setNew(e.target.checked)} style={{ minHeight: 'auto' }} />Create a new Level 4 group instead</label>
      {isNew && <div className="frm"><label>New Level 4 code<input value={c4} onChange={e => setC4(e.target.value)} /></label><label>New Level 4 name<input value={n4} onChange={e => setN4(e.target.value)} placeholder="Group name" /></label>
        <label>Under Level 3 group<select value={l3} onChange={e => setL3(e.target.value)}><option value="">Choose a Level 3 group…</option>{opts(3)}</select></label></div>}
      {err && <div className="banner bad">{err}</div>}
      <div className="row"><button className="btn pri" onClick={save}>Add to Level Master</button><button className="btn" onClick={onClose}>Cancel</button></div>
    </div></>
}

export function LevelMaster() {
  const { bump, toast } = useApp()
  const drill = useDrill()
  const [q, setQ] = useState('')
  const st = useData(() => api.get('/level-master'), [])
  const remove = async (code: string) => { await api.send('DELETE', `/level-master/accounts/${code}`); toast(`${code} removed from the Level Master.`); bump() }
  return <Loading state={st}>{() => {
    const d = st.data!, ql = q.toLowerCase()
    const rows = d.rows.filter((a: any) => !ql || Object.values(a).join(' ').toLowerCase().includes(ql))
    return <>
      <div className="crumb">Group · Central reporting framework</div><h1>Level master</h1>
      <div className="meta">{[1, 2, 3, 4, 5].map(l => <span key={l}><b>{d.counts['l' + l]}</b> level {l}</span>)}</div>
      <div className="banner">One Level Master for every entity. It decides where an account is presented and never changes the ERP account code or the uploaded JV and TB. Upload a new master in Upload TB and JV; add single accounts from Level Master reconciliation.</div>
      <Tools><input type="search" placeholder="Search code or name" value={q} onChange={e => setQ(e.target.value)} aria-label="Search Level Master" /></Tools>
      <div className="scroll"><table id="tbl"><thead><tr><th>Level 5</th><th className="l">Level 4</th><th className="l">Level 3</th><th className="l">Level 2</th><th className="l">Level 1</th><th className="l">Fixed / Var</th><th className="l">Added</th></tr></thead><tbody>
        {rows.slice(0, 600).map((a: any) => <tr key={a.c5}><td style={{ cursor: 'pointer' }} onClick={() => drill(a.c5)}><span className="code">{a.c5}</span>{a.n5}</td><td className="l">{a.n4}</td><td className="l">{a.n3}</td><td className="l">{a.n2}</td><td className="l">{a.n1}</td><td className="l">{a.tag ?? ''}</td>
          <td className="l">{a.manual ? <>{a.added_by}, {a.added_at?.slice(0, 10)} <button className="btn sm" onClick={() => remove(a.c5)}>Remove</button></> : ''}</td></tr>)}
      </tbody></table></div>{rows.length > 600 && <p className="note">Showing 600 of {rows.length}; search to narrow.</p>}</>
  }}</Loading>
}
