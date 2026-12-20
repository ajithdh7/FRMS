import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { per } from '../fmt'
import { useApp } from '../state'

export function F({ v }: { v: number | null | undefined }) {
  if (v === null || v === undefined || !Number.isFinite(v)) return <>–</>
  const a = Math.round(Math.abs(v))
  if (a === 0) return <>–</>
  const s = a.toLocaleString('en-US')
  return v < 0 ? <span className="neg">({s})</span> : <>{s}</>
}
export const Zero = ({ v }: { v: number }) => (Math.abs(v) < 1 ? <>0</> : <F v={v} />)

export function Chip({ s }: { s: string }) {
  const cls = /Exceptions|Fail|missing/i.test(s) ? 'bad' : /Validated|Pass|Healthy|Strong|Conservative|All mapped/i.test(s) ? '' : 'wait'
  return <span className={`chip ${cls}`}>{s}</span>
}

export function Loading({ state, children }: { state: { loading: boolean; error: string | null; data: unknown }; children: () => ReactNode }) {
  if (state.error) return <div className="banner bad">Could not load: {state.error}</div>
  if (!state.data) return <p className="spin">Loading…</p>
  return <>{children()}</>
}

type Head = { id: string; title: string; status?: string | Record<string, string>; unmapped?: Record<string, string[]>; extra?: ReactNode; noPeriod?: boolean }
export function PageHead({ id, title, status, unmapped, extra, noPeriod }: Head) {
  const { isAll, entity, year, month, meta } = useApp()
  const ents = meta?.entities ?? []
  const one = ents.find(e => e.code === entity)
  const samples = (isAll ? ents : one ? [one] : []).filter(e => e.sample).map(e => e.code)
  const um = Object.entries(unmapped ?? {}).filter(([, v]) => v.length)
  return <>
    <div className="crumb">{isAll ? 'All entities' : `${entity} · ${one?.name ?? ''}`} · {id}</div>
    <h1>{title}</h1>
    <div className="meta">
      {isAll ? <span>Entities <b>{ents.map(e => e.code).join(', ')}</b></span> : <span>Entity <b>{entity} · {one?.name}</b></span>}
      {!noPeriod && <><span>Period <b>{per(year, month)}</b></span><span>Comparison <b>{per(year - 1, month)}</b></span></>}
      <span>Currency <b>AED</b></span>
      {typeof status === 'string' && <span>Data status <Chip s={status} /></span>}
      {status && typeof status === 'object' && <span>Status {Object.entries(status).map(([k, v]) => <span key={k}> {k} <Chip s={v} /></span>)}</span>}
      {extra}
    </div>
    {isAll && <div className="banner"><b>Entity comparison, not consolidated.</b> Each entity is shown side by side with no total column and no intercompany eliminations. The entities owe each other money, so adding the columns would double count those balances.</div>}
    {samples.length > 0 && <div className="banner amb">{samples.join(' and ')} {samples.length > 1 ? 'show' : 'shows'} sample data. Upload {samples.length > 1 ? 'their' : 'its'} TB and JV in <Link to="/upload" style={{ color: 'inherit' }}>Upload TB and JV</Link> to replace it.</div>}
    {um.length > 0 && <div className="banner bad"><b>TB codes not in the Level Master:</b> {um.map(([e, v]) => `${e} ${v.length}`).join(', ')}. They are left out of the statements until added, so the balance sheet check shows the gap. <Link to="/level-master/reconciliation" style={{ color: 'inherit' }}>Review and add to the Level Master</Link>.</div>}
  </>
}

/** Copy the main table to the clipboard, or download it as CSV (opens in Excel). */
export function Tools({ children }: { children?: ReactNode }) {
  const { toast } = useApp()
  const table = () => document.querySelector('main table#tbl') as HTMLTableElement | null
  const rows = () => { const t = table(); return t ? [...t.rows].map(r => [...r.cells].map(c => c.textContent!.replace(/^[▸▾›]\s*/, '').trim())) : [] }
  const copy = () => navigator.clipboard.writeText(rows().map(r => r.join('\t')).join('\n')).then(() => toast('Table copied. Paste it into Excel.'), () => toast('The browser blocked copying.'))
  const csv = () => {
    const body = rows().map(r => r.map(c => /[",\n]/.test(c) ? `"${c.replace(/"/g, '""')}"` : c).join(',')).join('\n')
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob(['\ufeff' + body], { type: 'text/csv' }))
    a.download = (document.querySelector('main h1')?.textContent || 'report').replace(/[^\w]+/g, '_') + '.csv'; a.click()
  }
  return <div className="row">{children}<button className="btn sm" onClick={copy}>Copy table</button><button className="btn sm" onClick={csv}>Export to Excel (CSV)</button></div>
}

export function Overlay({ open, onClose, children }: { open: boolean; onClose: () => void; children: ReactNode }) {
  if (!open) return null
  return <div id="ov" className="on" onClick={e => { if ((e.target as HTMLElement).id === 'ov') onClose() }} onKeyDown={e => e.key === 'Escape' && onClose()}>
    <div id="pane" role="dialog" aria-modal="true">{children}</div>
  </div>
}

export function useToggle(init = false) { const [v, s] = useState(init); return [v, () => s(x => !x), s] as const }
