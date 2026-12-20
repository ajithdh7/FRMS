import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { api } from './api'

export type User = { username: string; is_admin: boolean }

export function AuthGate({ children }: { children: (u: User, signOut: () => void) => ReactNode }) {
  const [user, setUser] = useState<User | null | undefined>(undefined)
  useEffect(() => {
    api.get<User>('/auth/me').then(setUser, () => setUser(null))
    const off = () => setUser(null)
    window.addEventListener('frms-signed-out', off)
    return () => window.removeEventListener('frms-signed-out', off)
  }, [])
  if (user === undefined) return <main><p className="spin">Loading…</p></main>
  if (!user) return <Login onIn={setUser} />
  return <>{children(user, () => api.send('POST', '/auth/logout').finally(() => setUser(null)))}</>
}

function Login({ onIn }: { onIn: (u: User) => void }) {
  const [u, setU] = useState('admin'), [p, setP] = useState(''), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr('')
    try { onIn(await api.send<User>('POST', '/auth/login', { username: u, password: p })) } catch (x) { setErr(String((x as Error).message)) }
    setBusy(false)
  }
  return <div className="login">
    <form className="card" onSubmit={submit}>
      <h1>FRMS</h1><p className="note" style={{ margin: '4px 0 18px' }}>Financial &amp; Management Reporting · Fabtech group</p>
      <div className="frm">
        <label>User name<input value={u} onChange={e => setU(e.target.value)} autoComplete="username" required /></label>
        <label>Password<input type="password" value={p} onChange={e => setP(e.target.value)} autoComplete="current-password" required autoFocus /></label>
        {err && <div className="banner bad" role="alert">{err}</div>}
        <button className="btn pri" type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </div>
    </form>
  </div>
}

export function ChangePassword({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [cur, setCur] = useState(''), [n1, setN1] = useState(''), [n2, setN2] = useState(''), [err, setErr] = useState('')
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr('')
    if (n1 !== n2) return setErr('The new passwords do not match.')
    try { await api.send('POST', '/auth/change-password', { current_password: cur, new_password: n1 }); onDone() } catch (x) { setErr(String((x as Error).message)) }
  }
  return <form onSubmit={submit}>
    <div className="row" style={{ justifyContent: 'space-between' }}><h2>Change password</h2><button type="button" className="btn" onClick={onClose}>Close</button></div>
    <div className="frm" style={{ marginTop: 14 }}>
      <label>Current password<input type="password" value={cur} onChange={e => setCur(e.target.value)} autoComplete="current-password" required /></label>
      <label>New password (at least 8 characters)<input type="password" value={n1} onChange={e => setN1(e.target.value)} autoComplete="new-password" required minLength={8} /></label>
      <label>Repeat new password<input type="password" value={n2} onChange={e => setN2(e.target.value)} autoComplete="new-password" required /></label>
      {err && <div className="banner bad" role="alert">{err}</div>}
      <div className="row"><button className="btn pri" type="submit">Change password</button><button type="button" className="btn" onClick={onClose}>Cancel</button></div>
    </div></form>
}
