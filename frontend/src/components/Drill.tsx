import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { api } from '../api'
import { MON, amt2 } from '../fmt'
import { useApp, useData } from '../state'
import { F, Loading, Overlay } from './ui'

type Target = { code: string; entity?: string } | null
const C = createContext<(code: string, entity?: string) => void>(() => {})
export const useDrill = () => useContext(C)

export function DrillProvider({ children }: { children: ReactNode }) {
  const [t, setT] = useState<Target>(null)
  const { isAll, entity } = useApp()
  const open = (code: string, ent?: string) => setT({ code, entity: ent ?? (isAll ? undefined : entity) })
  return <C.Provider value={open}>{children}
    <Overlay open={!!t} onClose={() => setT(null)}>
      {t && (t.entity ? <Account key={t.entity + t.code} code={t.code} entity={t.entity} onBack={isAll ? () => setT({ code: t.code }) : undefined} onClose={() => setT(null)} />
        : <Chooser code={t.code} onPick={e => setT({ code: t.code, entity: e })} onClose={() => setT(null)} />)}
    </Overlay>
  </C.Provider>
}

function Chooser({ code, onPick, onClose }: { code: string; onPick: (e: string) => void; onClose: () => void }) {
  const { year } = useApp()
  const st = useData(() => api.get(`/accounts/${code}/by-entity`, { year }), [code, year])
  return <Loading state={st}>{() => { const d = st.data!; return <>
    <div className="row" style={{ justifyContent: 'space-between' }}><div className="crumb" style={{ margin: 0 }}>All entities · {d.path.join(' › ') || 'Not in the Level Master'}</div><button className="btn" onClick={onClose}>Close</button></div>
    <h2><span className="code" style={{ fontSize: 16 }}>{code}</span>{d.name}</h2>
    <p className="note">The same Level Master account in each entity, {year}, debit positive. Open one entity to see its monthly movement and JV lines.</p>
    <div className="scroll"><table><thead><tr><th className="l">Entity</th><th>Opening</th><th>Activity</th><th>Closing</th><th></th></tr></thead><tbody>
      {d.entities.map((e: any) => <tr key={e.entity}><td className="l"><b>{e.entity}</b> {e.name}</td><td><F v={e.opening} /></td><td><F v={e.activity} /></td><td><F v={e.closing} /></td>
        <td><button className={`btn sm ${e.has_data ? 'pri' : ''}`} onClick={() => onPick(e.entity)}>Open {e.entity} JV lines</button></td></tr>)}
    </tbody></table></div></> }}</Loading>
}

function Account({ code, entity, onBack, onClose }: { code: string; entity: string; onBack?: () => void; onClose: () => void }) {
  const { year } = useApp()
  const [mon, setMon] = useState(0), [q, setQ] = useState(''), [qd, setQd] = useState(''), [page, setPage] = useState(0)
  useEffect(() => { const t = setTimeout(() => { setQd(q); setPage(0) }, 250); return () => clearTimeout(t) }, [q])
  const det = useData(() => api.get(`/entities/${entity}/accounts/${code}`, { year }), [entity, code, year])
  const jv = useData(() => api.get(`/entities/${entity}/accounts/${code}/jv-lines`, { year, month: mon, q: qd, page }), [entity, code, year, mon, qd, page])
  return <Loading state={det}>{() => { const d = det.data!; const agrees = Math.abs(d.jv_movement - d.tb_activity) < 1; return <>
    <div className="row" style={{ justifyContent: 'space-between' }}>
      <div className="crumb" style={{ margin: 0 }}>{entity} · {d.in_master ? d.path.join(' › ') : <span className="neg">Not in the Level Master</span>}</div>
      <div className="row">{onBack && <button className="btn sm" onClick={onBack}>All entities</button>}<button className="btn" onClick={onClose}>Close</button></div></div>
    <h2><span className="code" style={{ fontSize: 16 }}>{code}</span>{d.name}</h2>
    <div className="tiles" style={{ marginTop: 14 }}>
      <div className="tile"><span>Opening {year}</span><strong><F v={d.opening} /></strong></div>
      <div className="tile"><span>JV movement {year}</span><strong><F v={d.jv_movement} /></strong></div>
      <div className="tile"><span>TB activity {year}</span><strong><F v={d.tb_activity} /></strong><small>{agrees ? 'Agrees to JV' : <span className="neg">Differs by {amt2(d.jv_movement - d.tb_activity)}</span>}</small></div>
      <div className="tile"><span>TB closing {year}</span><strong><F v={d.tb_closing} /></strong></div></div>
    <div className="dgrid">
      <div><h3>Monthly movement (debit positive)</h3><div className="scroll"><table><thead><tr><th>Month</th><th>JV movement</th><th>Running balance</th></tr></thead><tbody>
        {d.months.map((m: any) => <tr key={m.month} style={{ cursor: 'pointer' }} onClick={() => { setMon(m.month); setPage(0) }}><td>{MON[m.month - 1]} {year}</td><td><F v={m.movement} /></td><td><F v={m.balance} /></td></tr>)}
      </tbody></table></div><p className="note">Click a month to filter the JV lines.</p></div>
      <div><h3>JV lines {mon ? MON[mon - 1] + ' ' : ''}{year} {jv.data && <span className="note">({jv.data.total.toLocaleString('en-US')})</span>}</h3>
        {!d.jv_loaded ? <p className="note">No JV dump is loaded for {entity} {year}. Upload one to drill into its lines.</p> : <>
          <div className="row"><input type="search" placeholder="Search document, partner, creator" value={q} onChange={e => setQ(e.target.value)} aria-label="Search JV lines" />{mon > 0 && <button className="btn sm" onClick={() => setMon(0)}>All months</button>}</div>
          <Loading state={jv}>{() => { const j = jv.data!; return <>
            <div className="scroll"><table><thead><tr><th>Date</th><th className="l">Series / No.</th><th className="l">Type</th><th className="l">Trans. #</th><th className="l">G/L or BP</th><th>Debit</th><th>Credit</th><th className="l">Creator</th></tr></thead><tbody>
              {j.lines.map((l: any, i: number) => <tr key={i} title={l.dup ? 'Possible duplicate' : undefined}><td>{l.date}{l.dup && <> <span className="chip wait">dup?</span></>}</td><td className="l">{l.series} {l.number}</td><td className="l">{l.type}</td><td className="l">{l.trans_no}</td><td className="l">{l.gl_code} {l.gl_name}</td><td><F v={l.debit} /></td><td><F v={l.credit} /></td><td className="l">{l.creator}</td></tr>)}
              <tr className="tot"><td>Total</td><td /><td /><td /><td /><td><F v={j.debit} /></td><td><F v={j.credit} /></td><td /></tr>
            </tbody></table></div>
            {j.pages > 1 && <div className="row" style={{ marginTop: 8 }}><button className="btn sm" disabled={!page} onClick={() => setPage(page - 1)}>Previous</button><span className="note" style={{ margin: 0 }}>Page {page + 1} of {j.pages}</span><button className="btn sm" disabled={page >= j.pages - 1} onClick={() => setPage(page + 1)}>Next</button></div>}
          </> }}</Loading></>}
      </div></div></> }}</Loading>
}
