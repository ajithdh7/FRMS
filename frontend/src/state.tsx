import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, type Meta } from './api'

type Sel = { entity: string; year: number; month: number }
type Ctx = Sel & {
  meta: Meta | null
  set: (p: Partial<Sel>) => void
  reloadMeta: () => Promise<void>
  version: number          // bumps after any data change so pages refetch
  bump: () => void
  isAll: boolean
  toast: (t: string) => void
}
const C = createContext<Ctx>(null as unknown as Ctx)
const KEY = 'frms-selection'

export function StateProvider({ children }: { children: ReactNode }) {
  const saved = (() => { try { return JSON.parse(localStorage.getItem(KEY) || '{}') } catch { return {} } })()
  const [sel, setSel] = useState<Sel>({ entity: saved.entity ?? 'ALL', year: saved.year ?? 2025, month: saved.month ?? 12 })
  const [meta, setMeta] = useState<Meta | null>(null)
  const [version, setVersion] = useState(0)
  const [msg, setMsg] = useState('')
  const reloadMeta = useCallback(async () => { setMeta(await api.get<Meta>('/meta')) }, [])
  useEffect(() => { reloadMeta() }, [reloadMeta, version])
  useEffect(() => { localStorage.setItem(KEY, JSON.stringify(sel)) }, [sel])
  useEffect(() => { if (!msg) return; const t = setTimeout(() => setMsg(''), 5200); return () => clearTimeout(t) }, [msg])
  const set = (p: Partial<Sel>) => setSel(s => ({ ...s, ...p }))
  return (
    <C.Provider value={{ ...sel, meta, set, reloadMeta, version, bump: () => setVersion(v => v + 1), isAll: sel.entity === 'ALL', toast: setMsg }}>
      {children}
      <div id="toast" style={{ display: msg ? 'block' : 'none' }} role="status">{msg}</div>
    </C.Provider>
  )
}
export const useApp = () => useContext(C)

/** Fetch with loading and error state; refetches when deps or the data version change. */
export function useData<T>(fn: () => Promise<T>, deps: unknown[]) {
  const { version } = useApp()
  const [state, setState] = useState<{ data: T | null; error: string | null; loading: boolean }>({ data: null, error: null, loading: true })
  useEffect(() => {
    let live = true
    setState(s => ({ ...s, loading: true, error: null }))
    fn().then(d => live && setState({ data: d, error: null, loading: false }), e => live && setState({ data: null, error: String(e.message || e), loading: false }))
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, version])
  return state
}
