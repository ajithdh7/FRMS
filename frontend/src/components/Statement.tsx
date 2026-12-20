import { useState } from 'react'
import { F, Zero } from './ui'

export type TreeRow = { id: string; code: string; name: string; lvl: number; parent: string | null; leaf: boolean; values: number[]; tag?: string | null }
export type Section = { type: 'tree'; rows: TreeRow[]; indent?: number } | { type: 'total' | 'heading' | 'line' | 'check'; label: string; values: number[]; key?: string }
export type ColGroup = { label: string; cols: string[] }

/** Merge the same statement from several entities into one set of sections with their values side by side. */
export function mergeSections(list: Section[][]): Section[] {
  return list[0].map((s, i) => {
    if (s.type === 'tree') {
      const maps = list.map(l => new Map((l[i] as { rows: TreeRow[] }).rows.map(r => [r.id, r.values])))
      return { ...s, rows: s.rows.map(r => ({ ...r, values: maps.flatMap(m => m.get(r.id) ?? r.values.map(() => 0)) })) }
    }
    return { ...s, values: list.flatMap(l => (l[i] as { values: number[] }).values) }
  })
}

type Props = { sections: Section[]; groups?: ColGroup[]; cols?: string[]; variance?: boolean; tags?: boolean; level: number; zero: boolean;
  onAccount: (code: string) => void; firstCol?: string }

export function Statement({ sections, groups, cols, variance, tags, level, zero, onAccount, firstCol = 'AED' }: Props) {
  const [open, setOpen] = useState<Record<string, boolean>>({})
  const cells = (v: number[], check = false) => {
    const out = v.map((x, i) => <td key={i}>{check ? <Zero v={x} /> : <F v={x} />}</td>)
    if (variance && v.length === 2) {
      const d = v[0] - v[1]
      out.push(<td key="d">{check ? '' : <F v={d} />}</td>, <td key="p">{check || !v[1] ? '–' : pctCell(d / Math.abs(v[1]))}</td>)
    }
    return out
  }
  const ncols = 1 + (groups ? groups.reduce((s, g) => s + g.cols.length, 0) : (cols?.length ?? 0)) + (tags ? 1 : 0)
  const body: JSX.Element[] = []
  sections.forEach((s, si) => {
    if (s.type === 'tree') {
      const hidden = new Set<string>()
      for (const r of s.rows) {
        if (r.parent && hidden.has(r.parent)) { hidden.add(r.id); continue }
        if (!zero && r.lvl > 1 && r.values.every(x => Math.abs(x) < 0.5)) { hidden.add(r.id); continue }
        const isOpen = open[r.id] ?? r.lvl < level
        const lvl = Math.min(5, r.lvl + (s.indent ?? 0))
        body.push(<tr key={`${si}-${r.id}`} className={`l${lvl}`} onClick={() => r.leaf ? onAccount(r.code) : setOpen(o => ({ ...o, [r.id]: !isOpen }))}
          tabIndex={0} onKeyDown={e => { if (e.key === 'Enter') (e.currentTarget as HTMLElement).click() }}>
          <td><span className="car">{r.leaf ? '›' : isOpen ? '▾' : '▸'}</span><span className="code">{r.code.length > 12 ? 'L1' : r.code}</span>{r.name}</td>
          {cells(r.values)}{tags && <td className="l">{r.tag ?? ''}</td>}
        </tr>)
        if (!r.leaf && !isOpen) hidden.add(r.id) // rows are depth-first, so this hides the whole subtree
      }
    } else if (s.type === 'heading') {
      body.push(<tr key={si} className="l1"><td><span className="car"></span>{s.label}</td>{cells(s.values)}{tags && <td />}</tr>)
    } else if (s.type === 'line') {
      body.push(<tr key={si} className="l2"><td><span className="car"></span>{s.label}</td>{cells(s.values)}{tags && <td />}</tr>)
    } else if (s.type === 'check') {
      body.push(<tr key={si}><td>{s.label}</td>{cells(s.values, true)}{tags && <td />}</tr>)
    } else {
      body.push(<tr key={si} className="tot"><td>{s.label}</td>{cells(s.values)}{tags && <td />}</tr>)
    }
  })
  return <div className="scroll"><table id="tbl" className={groups ? 'ecmp' : ''}>
    <thead>{groups ? <>
      <tr><th rowSpan={2}>{firstCol}</th>{groups.map(g => <th key={g.label} colSpan={g.cols.length} className="ent">{g.label}</th>)}{tags && <th rowSpan={2} className="l">Fixed / Var</th>}</tr>
      <tr>{groups.flatMap(g => g.cols.map((c, i) => <th key={g.label + i}>{c}</th>))}</tr></> :
      <tr><th>{firstCol}</th>{(cols ?? []).map(c => <th key={c}>{c}</th>)}{variance && <><th>Variance</th><th>Var %</th></>}{tags && <th className="l">Fixed / Var</th>}</tr>}
    </thead>
    <tbody>{body.length ? body : <tr><td colSpan={ncols} className="l">No figures for this period.</td></tr>}</tbody>
  </table></div>
}

const pctCell = (v: number) => !Number.isFinite(v) ? '–' : v < 0 ? <span className="neg">({Math.abs(v * 100).toFixed(1)}%)</span> : (v * 100).toFixed(1) + '%'

export function LevelButtons({ level, setLevel, zero, setZero }: { level: number; setLevel: (n: number) => void; zero: boolean; setZero: (z: boolean) => void }) {
  return <><span style={{ fontSize: 13, color: 'var(--mute)' }}>Show to level</span>
    {[1, 2, 3, 4, 5].map(l => <button key={l} className={`btn sm ${level === l ? 'on' : ''}`} onClick={() => setLevel(l)}>{l}</button>)}
    <button className={`btn sm ${zero ? 'on' : ''}`} onClick={() => setZero(!zero)}>{zero ? 'Hide' : 'Show'} zero lines</button></>
}
