import { useState } from 'react'
import { useDrill } from '../components/Drill'
import { LevelButtons, mergeSections, Statement, type Section } from '../components/Statement'
import { Loading, PageHead, Tools, Zero, F } from '../components/ui'
import { MON } from '../fmt'
import { useApp } from '../state'
import { cyPy, statusOf, unmappedOf, useReport } from './common'

function TreeStatement({ kind, id, title, tags, note }: { kind: string; id: string; title: (all: boolean, y: number, m: number) => string; tags?: boolean; note: string }) {
  const st = useReport(kind)
  const drill = useDrill()
  const { year, month } = useApp()
  const [level, setLevel] = useState(3), [zero, setZero] = useState(false)
  return <Loading state={st}>{() => {
    const d = st.data!
    const m = d.all ? d.many!.month : d.one!.month
    const sections: Section[] = d.all ? mergeSections(d.many!.entities.map(e => e.report.sections)) : d.one!.report.sections
    return <>
      <PageHead id={id} title={title(d.all, year, m)} status={statusOf(d)} unmapped={unmappedOf(d)} />
      <Tools><LevelButtons level={level} setLevel={l => setLevel(l)} zero={zero} setZero={setZero} /></Tools>
      <Statement key={level} sections={sections} level={level} zero={zero} onAccount={c => drill(c)} tags={tags && !d.all}
        groups={d.all ? d.many!.entities.map(e => ({ label: e.entity.code, cols: cyPy(year, m) })) : undefined}
        cols={d.all ? undefined : d.one!.report.columns} variance={!d.all} />
      <p className="note">{note}{month !== m ? ` Part-year figures need a reconciled JV for ${year} and ${year - 1} in every entity shown, so the full year is shown.` : ''}</p>
    </>
  }}</Loading>
}

export const IncomeStatement = () => <TreeStatement kind="income-statement" id="Income statement" tags
  title={all => all ? 'Income statement by entity' : 'Income statement'}
  note="Click a heading to open it, or click an account (level 5) to see its monthly movement and every JV line behind it." />

export const BalanceSheet = () => <TreeStatement kind="balance-sheet" id="Balance sheet"
  title={(all, y, m) => `Balance sheet${all ? ' by entity' : ''} as at ${m === 12 ? '31 December' : 'end of ' + MON[m - 1]} ${y}`}
  note="Due from and due to related parties include balances between the group entities, shown as each entity reports them and not eliminated." />

export function CashFlow() {
  const st = useReport('cash-flow')
  const { year } = useApp()
  return <Loading state={st}>{() => {
    const d = st.data!, m = d.all ? d.many!.month : d.one!.month
    const reps = d.all ? d.many!.entities.map(e => e.report) : [d.one!.report]
    const ncol = 1 + reps.length * 2
    return <>
      <PageHead id="Cash flow" title={`Cash flow statement${d.all ? ' by entity' : ''} (indirect method)`} status={statusOf(d)} unmapped={unmappedOf(d)} />
      <Tools />
      <div className="scroll"><table id="tbl" className={d.all ? 'ecmp' : ''}><thead>
        {d.all ? <><tr><th rowSpan={2}>AED</th>{d.many!.entities.map(e => <th key={e.entity.code} colSpan={2} className="ent">{e.entity.code}</th>)}</tr>
          <tr>{d.many!.entities.flatMap(e => cyPy(year, m).map(c => <th key={e.entity.code + c}>{c}</th>))}</tr></>
          : <tr><th>AED</th>{reps[0].columns.map((c: string) => <th key={c}>{c}</th>)}</tr>}
      </thead><tbody>
        {reps[0].rows.map((r: any, i: number) => r.type === 'group' ? <tr key={i} className="grp"><td colSpan={ncol}>{r.label}</td></tr> :
          <tr key={i} className={r.type === 's' ? 'sub' : r.type === 't' ? 'tot' : r.type === 'i' ? 'ind' : ''}><td>{r.label}</td>
            {reps.flatMap((rep: any, j: number) => { const row = rep.rows.find((x: any) => x.key === r.key); const v = row ? row.values : [0, 0]
              return v.map((x: number, k: number) => <td key={j + '-' + k}>{r.key === 'diff' ? <Zero v={x} /> : <F v={x} />}</td>) })}</tr>)}
      </tbody></table></div>
      <p className="note">Movements are taken from the Level 3 groups of the Level Master, as in the Cash Flow sheet of the FMB Financial Pack.</p>
    </>
  }}</Loading>
}
