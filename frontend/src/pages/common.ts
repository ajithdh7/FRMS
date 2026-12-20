import { api } from '../api'
import { per } from '../fmt'
import { useApp, useData } from '../state'

export type One = { entity: { code: string; name: string; sample: boolean }; status: string; unmapped_tb: string[]; report: any; year: number; month: number }
export type Many = { year: number; month: number; entities: One[] }

/** One entity's report, or the same report for every entity when "All entities" is selected. */
export function useReport(kind: string) {
  const { entity, year, month, isAll } = useApp()
  return useData<{ all: boolean; one?: One; many?: Many }>(async () => isAll
    ? { all: true, many: await api.get<Many>(`/compare/${kind}`, { year, month }) }
    : { all: false, one: await api.get<One>(`/entities/${entity}/reports/${kind}`, { year, month }) }, [kind, entity, year, month, isAll])
}

export const statusOf = (d: { all: boolean; one?: One; many?: Many }) => d.all
  ? Object.fromEntries(d.many!.entities.map(e => [e.entity.code, e.status])) : d.one!.status
export const unmappedOf = (d: { all: boolean; one?: One; many?: Many }) => d.all
  ? Object.fromEntries(d.many!.entities.map(e => [e.entity.code, e.unmapped_tb])) : { [d.one!.entity.code]: d.one!.unmapped_tb }
export const cyPy = (y: number, m: number) => [`CY ${per(y, m)}`, `PY ${per(y - 1, m)}`]
