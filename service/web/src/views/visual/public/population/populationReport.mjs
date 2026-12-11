import { displayNumber, displayShapScore, numeric, populationTrendSeries, rankedFactorsOf, clusterGroups, factorDistributionOf, RISK_BANDS } from '../../../../utils/populationDatamart.mjs'
import { region as serviceRegion, provinceLabel } from '../../../../utils/region.mjs'
import { welfareIndicators } from './components/populationWelfareMeasures.mjs'

const mapNames = { risk: '소멸위험점수 지도', index: '고령인구 복지 취약성 지수', grid: '고령 생활인구(격자)' }
export const detailNames = { factors: '핵심요인 분석', trend: '연도별 추이', cluster: '군집 분포', index: '고령인구 복지취약 지수 구성', registered: '고령 주민등록인구', living: '고령 생활인구' }

function measured(value, digits = 2, unit = '') {
  return numeric(value) == null ? '—' : displayNumber(value, digits) + unit
}

// Ratios use complete, co-dated district counts for exactly the selected scope.
export function demographicMetrics(rows, period, codes) {
  const byCode = new Map(rows.filter(row => String(row.crtr_ym) === period).map(row => [String(row.mois_dong_cd), row]))
  if (!codes.length || codes.some(code => !code || !byCode.has(code))) return []
  const local = codes.map(code => byCode.get(code))
  function total(field) {
    const counts = local.map(row => numeric(row[field]))
    return counts.some(count => count == null || count < 0) ? null : counts.reduce((sum, count) => sum + count, 0)
  }
  const population = total('total_population'), women = total('women_20_39'), elderly = total('eldrly_ppltn_cnt')
  return [
    ['총 주민등록인구', population, 0, '명'], ['65세 이상 인구', elderly, 0, '명'], ['20~39세 여성 인구', women, 0, '명'],
    ['고령인구 비율', population > 0 && elderly != null ? elderly / population * 100 : null, 2, '%'],
    ['인구비율 기준 소멸위험지수', elderly > 0 && women != null ? women / elderly : null, 2, ''],
  ].filter(([, count]) => count != null).map(([label, count, digits, unit]) => ({ label, value: measured(count, digits, unit) }))
}

function trendSection({ history, provinceHistory, sigunHistory, sigun, dong }) {
  const { labels, datasets } = populationTrendSeries({ rows: history, provinceRows: provinceHistory, sigunStatsRows: sigunHistory, sigun, dong })
  if (!labels.length) return null
  return { title: '연도별 소멸위험점수 추이', charts: [{ title: '소멸위험점수', unit: '점', type: 'line', labels,
    series: datasets.map(({ label, data }) => ({ name: label, values: data })) }], tables: [{ headers: ['기준연도', ...datasets.map(dataset => dataset.label)],
    rows: labels.map((label, index) => [label, ...datasets.map(dataset => measured(dataset.data[index], 2, '점'))]) }] }
}

function factorsOrClusters({ tab, record, siguns, clusters, allClusters }) {
  if (tab === 'cluster') {
    return { title: detailNames.cluster, tables: [{ headers: ['군집 유형', '지역 수', '평균 위험점수', '지역'],
      rows: clusterGroups(clusters, allClusters).map(group => [group.name, group.count, measured(group.average, 2, '점'), group.members.map(member => member.name).join(', ')]) }] }
  }
  if (tab !== 'factors') return null
  const directions = ['위험', '방어']
  const tables = record ? directions.map(direction => ({ title: direction + ' 요인', headers: ['요인', '기여 점수', '기여 비중'],
    rows: rankedFactorsOf(record, direction).map(f => [f.name, displayShapScore(f.shap), measured(f.contribution, 2, '%')]) }))
    : directions.map(direction => ({ title: direction + ' 1순위 요인 분포', headers: ['요인', serviceRegion.districtLabel + ' 수', serviceRegion.districtLabel + ' 비율'],
      rows: factorDistributionOf(siguns, direction).rows.map(f => [f.name, f.count, measured(f.share, 2, '%')]) }))
  return { title: detailNames.factors, tables: tables.filter(table => table.rows.length) }
}

function welfareSection({ tab, mode, detail, map, region, welfareRows, codes }) {
  if (!map && !['index', 'registered', 'living'].includes(tab)) return null
  const tables = [], metrics = []
  const welfare = detail?.welfare
  if (mode === 'index' && !welfare) {
    const scope = new Set(codes)
    const local = welfareRows.filter(row => scope.has(String(row.mois_dong_cd)))
    const grades = ['1등급', '2등급', '3등급', '4등급', '5등급']
    if (local.length) tables.push({ title: '선택 지역의 복지 취약성 등급 분포', headers: ['등급', '읍면동 수'], rows: grades.map(grade => [grade, local.filter(r => r.wlfar_vlnrb_grd_nm === grade).length]) })
  }
  if (welfare && (mode === 'index' || tab === 'index')) {
    metrics.push({ label: '복지 취약성 지수', value: measured(welfare.wlfar_vlnrb_idx, 1, '점') }, { label: '취약성 등급', value: welfare.wlfar_vlnrb_grd_nm || '—' }, { label: '대응 구분', value: welfare.crsp_se_nm || '—' })
    tables.push({ title: region + ' 지표별 현황', headers: ['지표', '해당 읍면동', serviceRegion.shortName + ' 중앙값'], rows: welfareIndicators.map(item => [item.name, measured(welfare[item.field], item.digits, item.unit), measured(detail.medians?.[item.field], item.digits, item.unit)]) })
  }
  if (tab === 'registered' && detail?.registered?.length) {
    tables.push({ title: '65세 이상 주민등록인구 비율 · 각 연도 12월', headers: ['연도', '지역', '비율'],
      rows: detail.registered.map(r => [r.crtr_yr, r.rgn_nm, measured(r.eldrly_ppltn_rt, 2, '%')]) })
  }
  if ((mode === 'grid' || tab === 'living') && detail?.living?.length) {
    const [first] = detail.living
    tables.push({ title: '65세 이상 연평균 생활인구', headers: ['지역', first.cmpr_yr + '년', first.crtr_yr + '년', '증감률'],
      rows: detail.living.map(row => [row.rgn_nm, measured(row.cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt, 1, '명'), measured(row.crtr_yr_eldrly_avg_dlylvng_ppltn_cnt, 1, '명'), measured(row.eldrly_avg_dlylvng_ppltn_icdc_rt, 2, '%')]) })
  }
  return { title: mode === 'risk' ? detailNames[tab] : mapNames[mode], description: region, map, metrics, tables }
}

export function populationReport(input) {
  const { year, sigun, dong, mode, tab, panel, record } = input
  const region = [sigun, dong].filter(Boolean).join(' ') || provinceLabel
  const counts = demographicMetrics(input.demographics, year + '12', input.codes)
  const summary = { title: '소멸위험 종합 현황', description: `${panel.scopeLabel} · ${year}년`,
    metrics: panel.kpi.map(k => ({ label: k.lbl, value: k.sub?.startsWith('점') ? k.val + k.sub : [k.val, k.sub].filter(Boolean).join(' · ') })), tables: [] }
  if (record) summary.tables.push({ title: region, headers: ['소멸위험점수', '위험 등급', '위험 주도 비중', '위험 방어 비중'],
    rows: [[measured(record.score, 2, '점'), record.extsh_risk_grd_nm, measured(record.risk_lead_rt, 2, '%'), measured(record.risk_defns_rt, 2, '%')]] })
  if (counts.length) summary.tables.push({ title: region + ' 주민등록인구 · ' + year + '년 12월', headers: ['지표', '값'], rows: counts.map(m => [m.label, m.value]) })
  const ranking = { title: panel.listTitle, description: `${panel.scopeLabel} · 소멸위험점수가 높은 순`, tables: [
    { title: '위험 단계 분포', headers: ['단계', '점수 구간', '지역 수'], rows: panel.dist.map(b => [b.label, b.range, b.count]) },
    { title: '지역별 비교', headers: ['순서', '지역', '소멸위험점수', '등급'], rows: panel.rows.map((r, index) => [index + 1, r.name, measured(r.score, 2, '점'), r.extsh_risk_grd_nm || '—']) },
  ] }
  const sources = [`소멸위험점수는 데이터마트의 ${serviceRegion.districtLabel}·읍면동별 분석 결과이며, 점수가 높을수록 위험도가 높습니다.`,
    RISK_BANDS.map(b => b.label + ' ' + b.range + '점').join(' · ')]
  if (counts.length) sources.push('행정안전부 주민등록인구 · 선택 연도 12월. 고령인구 비율은 65세 이상 인구 ÷ 총인구 × 100입니다. 인구비율 기준 소멸위험지수는 20~39세 여성 인구 ÷ 65세 이상 인구이며, 값이 낮을수록 위험도가 높습니다.')
  if (mode === 'index' || tab === 'index') sources.push('복지 취약성 지수는 선택 연도 읍면동의 고령인구 밀집, 복지·의료 접근, 이동 접근을 종합한 상대지수입니다.')
  if (mode === 'grid' || tab === 'living') sources.push('고령 생활인구는 50m 격자의 65세 이상 시간대별 인구를 해당 연도의 총시간으로 나눈 연평균입니다.')
  return { title: serviceRegion.name + ' 인구소멸 위험 진단 보고서', subtitle: region, conditions: [{ label: '분석 지역', value: region }, { label: '기준연도', value: year + '년' },
    { label: '지도', value: mapNames[mode] }, { label: '지역 상세', value: detailNames[tab] }],
  sections: [summary, trendSection(input), ranking, factorsOrClusters(input), welfareSection({ ...input, region }), { title: '지표 정의와 자료 출처', notes: sources }].filter(Boolean) }
}
