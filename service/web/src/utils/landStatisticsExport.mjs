import { observationAt, makeCsv } from './landStatistics.mjs'
import { landUnitName } from './landStatisticsUnits.mjs'
export function buildLandExport({ dataset, areas, unitCode, metricIds, periods, selectedPeriod, type, getMetric, sourceText, filtered = false, conditionsText = '없음', excluded = 0 }) {
  const outputAreas = [...areas]
  const province = dataset.areas.find(area => area.unitCode === 'C')
  if (['S','E','H'].includes(unitCode) && !filtered && province) outputAreas.push(province)
  const headers = ['데이터구분','공간단위','원천지역ID','지역명']
  const cell = obs => obs.status === 'ok' ? obs.value : obs.status === 'suppressed' ? '보안처리' : '미적재'
  if (type === 'periods') {
    const metric = getMetric(metricIds[0])
    periods.forEach(period=>headers.push(`${metric.label} [${metric.id}] (${metric.unit}) · ${period}`))
  } else metricIds.forEach(id=>{const metric=getMetric(id);headers.push(`${metric.label} [${id}] (${metric.unit})`,`실제 기준시점 [${id}]`)})
  const rows = outputAreas.map(area=>{
    const cells=[dataset.mode === 'example' ? '시안 예시':'원천 통계',landUnitName(area.unitCode),area.id,area.name]
    if(type === 'periods')for(const period of periods)cells.push(cell(observationAt(dataset,metricIds[0],area.id,area.unitCode,period,{nearest:false})))
    else for(const id of metricIds){const obs=observationAt(dataset,id,area.id,area.unitCode,selectedPeriod);cells.push(cell(obs),obs.period||'')}
    return cells
  })
  const notes=[sourceText,`선택시점: ${selectedPeriod}`,`제외 항목 ${excluded}개`,`관심지역 조건: ${conditionsText}`,`조건 만족 지역만: ${filtered?'예':'아니오'}`]
  return {csv:makeCsv({headers,rows,notes}),rowCount:rows.length,columnCount:headers.length,headers,rows}
}
