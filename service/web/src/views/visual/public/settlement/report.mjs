import { region as reportRegion } from '../../../../utils/region.mjs'
import { INDICATORS, formatFullName } from '../../../../utils/settlement.js'
import { formatDisplayNumber, formatMetricNumber } from '../../../../utils/displayNumber.mjs'
import { freshnessItems } from '../../../../utils/dataFreshness.mjs'
import { formatSettlementPeriod } from '../../../../utils/settlementDatamart.mjs'

function regionName(row) {
  return formatFullName(row.admNm)
}

function evidenceText(row) {
  return row.evidence.map(({ label, value, unit }) =>
    `${label} ${formatMetricNumber(value, unit, { average: label === '생활인구' })}${unit}`,
  ).join(' · ')
}

// Use the rows that drove the dashboard, including its source ranks and tied positions.
export function buildSettlementReport({ scope, unit, ranking, selected, infrastructure, populationMode, preset, weights, meta }) {
  const region = scope === 'ALL' ? reportRegion.name + ' 전체' : scope
  const unitLabel = unit === 'sigun' ? reportRegion.districtLabel : '읍면동'
  const scenario = preset?.label || '사용자 설정'
  const scoreLabel = preset ? '정주환경 종합지수' : '가중평균 참고 지수'
  const recommended = ranking.filter(row => row.rank != null && row.score != null).slice(0, 3)
  const compared = [...ranking]
  if (selected && !compared.some(row => row.code === selected.code)) compared.push(selected)
  const sectors = INDICATORS.map(item => item.label)
  const population = populationMode === 'live'
    ? { label: '생활인구 월평균', value: infrastructure?.popLive, digits: 2 }
    : { label: '주민등록인구 총계', value: infrastructure?.popReg, digits: 0 }
  const focusNotes = []
  if (population.value != null) {
    focusNotes.push(`${infrastructure.name} ${population.label} ${formatDisplayNumber(population.value, population.digits)}명`)
  }
  if (selected?.score != null) {
    focusNotes.push(`선택 지역 · ${regionName(selected)} · ${scoreLabel} ${formatDisplayNumber(selected.score)}`)
  }
  const rankingTable = {
    headers: ['순위', '지역', scoreLabel, '상위 부문지수', '생활 인프라·인구·경제'],
    rows: recommended.map(row => [
      row.rank, regionName(row), formatDisplayNumber(row.score), row.xaiReason.replace(/^상위 부문지수: /u, ''), evidenceText(row),
    ]),
  }
  const indexNotes = preset
    ? ['종합지수와 순위는 선택한 시나리오의 데이터마트 분석 결과입니다.']
    : ['가중평균 참고 지수 = Σ(부문지수 × 중요도) ÷ Σ(적용 중요도). 점수가 없거나 분석에서 제외된 부문과 중요도가 0인 부문은 분자와 분모에서 제외합니다.']
  if (recommended[0]?.calculation?.total > 0) {
    const row = recommended[0]
    indexNotes.push(`${regionName(row)} · 가중합 ${formatDisplayNumber(row.calculation.sum)} ÷ 적용 가중치 합 ${row.calculation.total} = ${formatDisplayNumber(row.score)}`)
  }
  const rankingChart = {
    title: `${unitLabel}별 ${scoreLabel}`, type: 'bar', labels: ranking.map(row => row.name),
    series: [{ name: scoreLabel, values: ranking.map(row => row.score) }],
  }
  const comparisonCharts = [rankingChart, {
    title: '8개 부문 중요도 (0~10)', type: 'bar', labels: sectors,
    series: [{ name: '중요도', values: INDICATORS.map(item => weights[item.key]) }],
  }]
  if (recommended.length) {
    comparisonCharts.push({
      title: '추천 지역 부문지수 비교', type: 'radar', labels: sectors,
      series: recommended.map(row => ({ name: regionName(row), values: INDICATORS.map(item => row.scores[item.key]) })),
    })
  }
  return {
    title: '정주환경 추천 분석 보고서',
    subtitle: `${region} · ${scenario}`,
    conditions: [
      { label: '분석 지역', value: region }, { label: '분석 단위', value: unitLabel },
      { label: '분석 시나리오', value: scenario },
      ...(selected ? [{ label: '선택 지역', value: regionName(selected) }] : []),
      { label: '인구 기준', value: population.label },
      { label: '분석자료 생성월', value: formatSettlementPeriod(meta.period) }, ...freshnessItems(meta),
    ],
    sections: [{
      title: '추천 지역과 선정 사유',
      description: `${region} ${unitLabel} 중 ${scenario} 기준 상위 지역입니다.`,
      metrics: recommended.map(row => ({ label: `${row.rank}위 · ${regionName(row)}`, value: formatDisplayNumber(row.score) })),
      tables: recommended.length ? [rankingTable] : [],
      notes: recommended.length ? focusNotes : ['현재 중요도로 산출한 추천 순위가 없습니다.', ...focusNotes],
    }, {
      title: '지역 순위와 부문별 중요도', charts: comparisonCharts,
    }, {
      title: '지역별 8개 부문지수',
      description: `${region}의 ${unitLabel} 단위 적합도 랭킹과 선택 지역을 표시합니다.`,
      tables: [{
        headers: ['지역', ...sectors], heatmapFrom: 1,
        rows: compared.map(row => [regionName(row), ...INDICATORS.map(item => formatDisplayNumber(row.scores[item.key]))]),
      }],
    }, {
      title: '지표 정의와 자료 출처',
      tables: [{
        headers: ['지표', '정의'],
        rows: [
          ['부문지수', '인구·경제·주거·토지·교통 인프라·교육 인프라·보건·의료·자연·건강 8개 부문의 T점수'],
          ['상위 부문지수', '집계 가능한 부문 중 점수가 높은 두 부문'],
          ['중요도', '부문별 선호 조건에 적용한 가중치 (0~10)'],
          ['자료 출처', reportRegion.name + ' 정주환경 데이터마트 · '+ reportRegion.districtLabel + '·읍면동 정주환경 분석 결과 및 정주환경 인프라 현황'],
        ],
      }],
      notes: indexNotes,
    }],
  }
}
