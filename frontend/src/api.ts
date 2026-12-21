export type Entity = { code: string; name: string; currency?: string; sample: boolean;
  status?: Record<string, string>; months_available?: number[] }
export type Meta = { years: number[]; level_master_accounts: number; entities: Entity[] }

const PART = 4 * 1024 * 1024

async function handle<T>(r: Response): Promise<T> {
  if (r.status === 401 && !r.url.endsWith('/auth/login')) window.dispatchEvent(new Event('frms-signed-out'))
  if (!r.ok) {
    let msg = r.status === 413 ? 'The file is too large for the server to accept in one request.' : `${r.status} ${r.statusText}`.trim()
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
  /** Files over PART bytes go up in parts, because proxies such as Codespaces port forwarding refuse big bodies (HTTP 413). */
  upload: async <T = any>(path: string, file: File, fields: Record<string, string> = {}) => {
    const fd = new FormData()
    for (const [k, v] of Object.entries(fields)) fd.append(k, v)
    if (file.size <= PART) fd.append('file', file)
    else {
      const id = Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('')
      for (let i = 0, off = 0; off < file.size; i++, off += PART) {
        const r = await fetch(`/api/uploads/parts/${id}/${i}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file.slice(off, off + PART) })
        await handle(r)
      }
      fd.append('upload_id', id)
      fd.append('filename', file.name)
    }
    return fetch(`/api${path}`, { method: 'POST', body: fd }).then(r => handle<T>(r))
  },
}
