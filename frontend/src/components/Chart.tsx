import { useEffect, useRef, useState } from 'react'
import { fm } from '../fmt'

export type Series = { name: string; color: string; values: (number | null)[] }
type Props = { labels: string[]; bars?: Series[]; lines?: Series[]; format?: (v: number) => string; refs?: number[]; height?: number }

/** Small SVG chart: grouped bars and/or lines on one axis. */
export function Chart({ labels, bars = [], lines = [], format = fm, refs = [], height = 260 }: Props) {
  const ref = useRef<SVGSVGElement>(null)
  const [W, setW] = useState(600)
  useEffect(() => {
    const el = ref.current; if (!el) return
    const ro = new ResizeObserver(() => setW(el.clientWidth || 600)); ro.observe(el); return () => ro.disconnect()
  }, [])
  const H = height, pl = 60, pr = 12, pt = 14, pb = 28
  const vals = [...bars, ...lines].flatMap(s => s.values).filter((v): v is number => v !== null && Number.isFinite(v))
  const all = [...vals, ...refs, 0]
  const mx = Math.max(...all) * 1.08 || 1, mn = Math.min(...all) * 1.08
  const Y = (v: number) => pt + (H - pt - pb) * (1 - (v - mn) / (mx - mn || 1))
  const n = labels.length || 1, bw = (W - pl - pr) / n, gw = bars.length ? bw * 0.72 / bars.length : 0
  return <svg ref={ref} className="ch" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Chart">
    {[0, 1, 2, 3, 4].map(t => { const v = mn + (mx - mn) * t / 4; return <g key={t}><line x1={pl} x2={W - pr} y1={Y(v)} y2={Y(v)} stroke="var(--line)" /><text x={pl - 6} y={Y(v) + 4} textAnchor="end" fontSize="11" fill="var(--mute)">{format(v)}</text></g> })}
    {mn < 0 && <line x1={pl} x2={W - pr} y1={Y(0)} y2={Y(0)} stroke="var(--mute)" />}
    {labels.map((l, i) => <text key={i} x={pl + i * bw + bw / 2} y={H - 8} textAnchor="middle" fontSize="11" fill="var(--mute)">{l}</text>)}
    {bars.map((s, j) => s.values.map((v, i) => v === null || !Number.isFinite(v) ? null :
      <rect key={`${j}-${i}`} x={pl + i * bw + bw * 0.14 + j * gw} y={Y(Math.max(v, 0))} width={Math.max(1, gw - 3)} height={Math.abs(Y(v) - Y(0))} fill={s.color}><title>{s.name} {labels[i]}: {format(v)}</title></rect>))}
    {refs.map((v, i) => <line key={i} x1={pl} x2={W - pr} y1={Y(v)} y2={Y(v)} stroke="var(--red)" strokeDasharray="5 4" />)}
    {lines.map((s, j) => { const pts = s.values.map((v, i) => v === null || !Number.isFinite(v) ? null : [pl + i * bw + bw / 2, Y(v), v, i] as const).filter(Boolean) as (readonly [number, number, number, number])[]
      return <g key={j}><polyline fill="none" stroke={s.color} strokeWidth="2.2" points={pts.map(p => `${p[0]},${p[1]}`).join(' ')} />
        {pts.map(p => <circle key={p[3]} cx={p[0]} cy={p[1]} r="3.5" fill={s.color}><title>{s.name} {labels[p[3]]}: {format(p[2])}</title></circle>)}</g> })}
  </svg>
}

export const Legend = ({ items }: { items: { name: string; color: string }[] }) =>
  <div className="legend">{items.map(i => <span key={i.name} style={{ ['--c' as string]: i.color }}>{i.name}</span>)}</div>
