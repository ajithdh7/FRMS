export const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
export const per = (y: number, m: number) => (m === 12 ? `FY ${y}` : `Jan–${MON[m - 1]} ${y}`)
export const ok = (v: number | null | undefined): v is number => v !== null && v !== undefined && Number.isFinite(v)
export const pct = (v: number | null | undefined) => (ok(v) ? (v * 100).toFixed(1) + '%' : '–')
export const ratio = (v: number | null | undefined) => (ok(v) ? v.toFixed(2) + ' : 1' : '–')
export const fm = (v: number) => { const a = Math.abs(v); const s = a >= 1e6 ? (a / 1e6).toFixed(1) + 'm' : a >= 1e3 ? (a / 1e3).toFixed(0) + 'k' : a.toFixed(0); return v < 0 ? `(${s})` : s }
export const amt2 = (v: number) => (v < 0 ? '(' : '') + Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + (v < 0 ? ')' : '')
export function fmtRatio(v: number | null | undefined, kind: string) {
  if (kind === 'pct') return pct(v)
  if (kind === 'x') return ratio(v)
  if (kind === 'days') return ok(v) ? v.toFixed(0) : '–'
  return ok(v) ? v.toFixed(2) + '×' : '–'
}
export const ENT_COLOR: Record<string, string> = { FMB: 'var(--blue)', FEN: 'var(--amber)', FCO: 'var(--teal)' }
export const entColor = (code: string, i = 0) => ENT_COLOR[code] ?? ['var(--blue)', 'var(--amber)', 'var(--teal)', 'var(--red)'][i % 4]
