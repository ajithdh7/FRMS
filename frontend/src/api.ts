export type Entity = { code: string; name: string; currency?: string; sample: boolean;
  status?: Record<string, string>; months_available?: number[] }
export type Meta = { years: number[]; level_master_accounts: number; entities: Entity[] }

async function handle<T>(r: Response): Promise<T> {
  if (r.status === 401 && !r.url.endsWith('/auth/login')) window.dispatchEvent(new Event('frms-signed-out'))
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`
    try { const j = await r.json(); msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail ?? j) } catch { /* not json */ }
    throw new Error(msg)
  }
  return r.json() as Promise<T>
}

export const api = {
  get: <T = any>(path: string, params: Record<string, string | number | undefined> = {}) => {
    const q = new URLSearchParams()
    for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') q.set(k, String(v))
    return fetch(`/api${path}${q.size ? '?' + q : ''}`).then(r => handle<T>(r))
  },
  send: <T = any>(method: string, path: string, body?: unknown) =>
    fetch(`/api${path}`, { method, headers: { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) })
      .then(r => handle<T>(r)),
  upload: <T = any>(path: string, file: File, fields: Record<string, string> = {}) => {
    const fd = new FormData()
    for (const [k, v] of Object.entries(fields)) fd.append(k, v)
    fd.append('file', file)
    return fetch(`/api${path}`, { method: 'POST', body: fd }).then(r => handle<T>(r))
  },
}
