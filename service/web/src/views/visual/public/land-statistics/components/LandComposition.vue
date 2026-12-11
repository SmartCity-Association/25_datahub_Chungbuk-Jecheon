<template>
  <section
    class="land-composition"
    aria-label="선택 지역 인구와 건물 구성"
  >
    <div class="land-composition__intro">
      <strong>{{ areaName }} 구성</strong>
      <span
        v-if="dataset && dataset.mode === 'example'"
        class="land-composition__example"
      >예시 데이터</span>
    </div>
    <p
      v-if="contextMessage"
      class="land-composition__empty"
    >
      {{ contextMessage }}
    </p>
    <template v-else>
      <section
        class="land-composition__card"
        aria-label="성별 연령별 인구 피라미드"
      >
        <header class="land-composition__heading">
          <h3>성별·연령별 인구</h3>
          <span>단위: 명</span>
        </header>
        <p class="land-composition__period">
          {{ periodLabel(population.period) }}
        </p>
        <template v-if="population.hasRecords">
          <table class="land-composition__pyramid">
            <caption class="land-composition__sr-only">
              {{ areaName }} 성별·연령별 원문 인구 수. {{ periodLabel(population.period) }}
            </caption>
            <thead>
              <tr>
                <th
                  scope="col"
                  class="land-composition__male"
                >
                  남자
                </th>
                <th scope="col">
                  연령
                </th>
                <th
                  scope="col"
                  class="land-composition__female"
                >
                  여자
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in population.rows"
                :key="row.label"
              >
                <td>
                  <span
                    class="land-composition__amount land-composition__amount--male"
                    :class="{ 'land-composition__unavailable': row.male.status !== 'ok' }"
                  >{{ valueLabel(row.male, '명') }}</span>
                  <span
                    v-if="row.male.status === 'ok'"
                    class="land-composition__track land-composition__track--male"
                    aria-hidden="true"
                  >
                    <span
                      class="land-composition__bar land-composition__bar--male"
                      :style="barStyle(row.male, population.maximum)"
                    />
                  </span>
                </td>
                <th scope="row">
                  {{ row.label }}
                </th>
                <td>
                  <span
                    class="land-composition__amount"
                    :class="{ 'land-composition__unavailable': row.female.status !== 'ok' }"
                  >{{ valueLabel(row.female, '명') }}</span>
                  <span
                    v-if="row.female.status === 'ok'"
                    class="land-composition__track"
                    aria-hidden="true"
                  >
                    <span
                      class="land-composition__bar land-composition__bar--female"
                      :style="barStyle(row.female, population.maximum)"
                    />
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
          <p
            v-if="population.hasValues"
            class="land-composition__scale"
          >
            양쪽 공통 눈금: 0 ~ {{ numberLabel(population.maximum) }}명
          </p>
          <p
            v-if="population.suppressed"
            class="land-composition__notice"
          >
            보안 처리된 {{ population.suppressed }}개 항목은 값과 막대를 표시하지 않습니다.
          </p>
          <p
            v-if="population.incomplete"
            class="land-composition__note"
          >
            미적재·유효하지 않은 항목은 0으로 표시하지 않습니다.
          </p>
        </template>
        <p
          v-else
          class="land-composition__empty"
        >
          선택한 지역·공간 단위·시점에 표시할 성별 인구 원문값이 없습니다.
        </p>
        <p class="land-composition__note">
          서로 겹치지 않는 3개 연령대의 원문 인구 수입니다.
        </p>
      </section>

      <section
        class="land-composition__card"
        aria-label="사용승인 경과 기간별 건축물 수"
      >
        <header class="land-composition__heading">
          <h3>건물 사용승인 경과 기간</h3>
          <span>단위: 동</span>
        </header>
        <p class="land-composition__period">
          {{ periodLabel(buildings.period) }}
        </p>
        <template v-if="buildings.hasRecords">
          <ul class="land-composition__buildings">
            <li
              v-for="row in buildings.rows"
              :key="row.label"
            >
              <div class="land-composition__building-label">
                <span>{{ row.label }}</span>
                <span :class="{ 'land-composition__unavailable': row.observation.status !== 'ok' }">{{ valueLabel(row.observation, '동') }}</span>
              </div>
              <span
                v-if="row.observation.status === 'ok'"
                class="land-composition__track"
                aria-hidden="true"
              >
                <span
                  class="land-composition__bar land-composition__bar--building"
                  :style="barStyle(row.observation, buildings.maximum)"
                />
              </span>
            </li>
          </ul>
          <p
            v-if="buildings.hasValues"
            class="land-composition__scale"
          >
            공통 눈금: 0 ~ {{ numberLabel(buildings.maximum) }}동
          </p>
          <p
            v-if="buildings.suppressed"
            class="land-composition__notice"
          >
            보안 처리된 {{ buildings.suppressed }}개 항목은 값과 막대를 표시하지 않습니다.
          </p>
          <p
            v-if="buildings.incomplete"
            class="land-composition__note"
          >
            미적재·유효하지 않은 항목은 0으로 표시하지 않습니다.
          </p>
        </template>
        <p
          v-else
          class="land-composition__empty"
        >
          선택한 지역·공간 단위·시점에 표시할 건축물 원문값이 없습니다.
        </p>
        <p class="land-composition__note">
          사용승인 후 경과 기간별 원문 건축물 수입니다.
        </p>
      </section>
    </template>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import catalog from '@/assets/data/land-statistics/catalog.json'
import { latestPeriod, observationAt } from '@/utils/landStatistics.mjs'
import { formatCount } from '@/utils/displayNumber.mjs'

const props = defineProps({
  dataset: { type: Object, default: null },
  areaId: { type: String, default: '' },
  unitCode: { type: String, default: 'S' },
  period: { type: String, default: '' },
})

const supportedUnits = new Set(['S', 'E', 'G1', 'C'])

// Find the mutually exclusive age groups and sexes by metadata, not row order.
function populationId(label, item) {
  const matches = catalog.statistics.filter(metric => metric.category === '인구' && metric.label === label && metric.item === item && metric.unit === '명')
  return matches.length === 1 ? matches[0].id : null
}
const populationMetrics = [
  { label: '1~14세', sourceLabel: '유소년 인구 수' },
  { label: '15~64세', sourceLabel: '생산가능 인구 수' },
  { label: '65세 이상', sourceLabel: '고령 인구 수' },
].map(row => ({ label: row.label, maleId: populationId(row.sourceLabel, '남자'), femaleId: populationId(row.sourceLabel, '여자') }))

const buildingMetrics = [
  ['map-054', '9년 이하', '시기별 건축물 수(9년 이하)'],
  ['map-055', '10~14년', '시기별 건축물 수(10년 이상 14년 이하)'],
  ['map-056', '15~19년', '시기별 건축물 수(15년 이상 19년 이하)'],
  ['map-057', '20~24년', '시기별 건축물 수(20년 이상 24년 이하)'],
  ['map-058', '25~29년', '시기별 건축물 수(25년 이상 29년 이하)'],
  ['map-059', '30~34년', '시기별 건축물 수(30년 이상 34년 이하)'],
  ['map-060', '35년 이상', '시기별 건축물 수(35년 이상)'],
].map(([id, label, sourceLabel]) => ({
  label,
  id: catalog.statistics.some(metric => metric.id === id && metric.label === sourceLabel && metric.unit === '동') ? id : null,
}))

const areaName = computed(() => (props.dataset?.areas || []).find(area => area.id === props.areaId && area.unitCode === props.unitCode)?.name || '선택 지역')
const contextMessage = computed(() => {
  if (!supportedUnits.has(props.unitCode)) return '이 공간 단위에는 인구·건물 구성 표시를 지원하지 않습니다.'
  if (!props.dataset || !Array.isArray(props.dataset.observations)) return '인구·건물 구성 원문 데이터가 아직 적재되지 않았습니다.'
  if (!props.areaId) return '지역을 선택하면 인구·건물 구성을 확인할 수 있습니다.'
  if (!props.period) return '기준 시점을 선택하면 인구·건물 구성을 확인할 수 있습니다.'
  return ''
})

function sourceRows(metricId) {
  if (!metricId || contextMessage.value) return []
  const index = props.dataset?.observationIndex
  if (index instanceof Map) return index.get(JSON.stringify([metricId, props.areaId, props.unitCode])) || []
  return (props.dataset.observations || []).filter(row => row.metricId === metricId && row.areaId === props.areaId && row.unitCode === props.unitCode)
}

// All bars within each chart use one actual source period. Missing entries at
// that period remain missing; individual bars never fall back to another year.
function chartPeriod(metricIds) {
  const periods = metricIds.filter(Boolean).flatMap(metricId => sourceRows(metricId).map(row => row.period))
  return latestPeriod(periods, props.period)
}
function sourceValue(metricId, period) {
  if (!metricId || !period || contextMessage.value) return { value: null, status: 'missing', period: null }
  const observation = observationAt(props.dataset, metricId, props.areaId, props.unitCode, period, { nearest: false })
  // Counts cannot be negative. Invalid source records do not become zero bars.
  if (observation.status === 'ok' && observation.value < 0) return { ...observation, value: null, status: 'invalid' }
  return observation
}
function chartState(observations) {
  const values = observations.filter(row => row.status === 'ok').map(row => row.value)
  return {
    hasValues: values.length > 0,
    hasRecords: observations.some(row => row.status === 'ok' || row.status === 'suppressed'),
    maximum: values.length ? Math.max(...values) : null,
    suppressed: observations.filter(row => row.status === 'suppressed').length,
    incomplete: observations.some(row => row.status === 'missing' || row.status === 'invalid'),
  }
}
const population = computed(() => {
  const period = chartPeriod(populationMetrics.flatMap(row => [row.maleId, row.femaleId]))
  const rows = populationMetrics.map(row => ({ label: row.label, male: sourceValue(row.maleId, period), female: sourceValue(row.femaleId, period) }))
  return { period, rows, ...chartState(rows.flatMap(row => [row.male, row.female])) }
})
const buildings = computed(() => {
  const period = chartPeriod(buildingMetrics.map(row => row.id))
  const rows = buildingMetrics.map(row => ({ label: row.label, observation: sourceValue(row.id, period) }))
  return { period, rows, ...chartState(rows.map(row => row.observation)) }
})

function periodLabel(period) {
  if (!period) return '원문 기준 시점 없음'
  return period === props.period ? `${period} 기준` : `${period} 기준 · 조회 시점 ${props.period} 이내 최근 자료`
}
function numberLabel(value) { return formatCount(value) }
function valueLabel(observation, unit) {
  if (observation.status === 'suppressed') return '비공개'
  if (observation.status === 'invalid') return '유효하지 않음'
  if (observation.status !== 'ok') return '미적재'
  return `${numberLabel(observation.value)}${unit}`
}
function barStyle(observation, maximum) {
  // A shared visual scale, not a population/building share or derived statistic.
  return { width: `${maximum > 0 ? observation.value / maximum * 100 : 0}%` }
}
</script>

<style scoped>
.land-composition { display: grid; gap: 12px; min-width: 0; color: var(--land-text, #e7eef6); font-size: var(--dash-font-body, 14px); }
.land-composition__intro { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.land-composition__intro strong { font-size: var(--dash-font-body, 14px); font-weight: 600; }
.land-composition__example { padding: 3px 7px; border: 1px solid #64629b; border-radius: 5px; color: #ddd3ff; background: #292744; font-size: 13px; }
.land-composition__card { min-width: 0; padding: 14px; border: 1px solid var(--land-line, #283952); border-radius: 10px; background: var(--land-surface, #111a2a); }
.land-composition__heading { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 5px 10px; align-items: baseline; }
.land-composition__heading h3 { margin: 0; color: var(--land-text, #e7eef6); font-size: var(--dash-font-section, 16px); font-weight: 600; line-height: 1.5; }
.land-composition__heading > span { color: var(--land-muted, #9db2c7); font-size: 13px; }
.land-composition__period { margin: 5px 0 12px; color: var(--land-muted, #9db2c7); font-size: 13px; line-height: 1.5; }
.land-composition__pyramid { width: 100%; table-layout: fixed; border-collapse: collapse; color: var(--land-text, #e7eef6); font-size: var(--dash-font-body, 14px); }
.land-composition__pyramid th, .land-composition__pyramid td { border: 0; background: transparent; padding: 7px 0; }
.land-composition__pyramid thead th { color: var(--land-muted, #9db2c7); text-align: center; font-size: 13px; font-weight: 600; }
.land-composition__pyramid th:first-child, .land-composition__pyramid th:last-child { width: 36%; }
.land-composition__pyramid tbody th { padding: 7px 4px; text-align: center; font-weight: 400; white-space: nowrap; }
.land-composition__pyramid thead .land-composition__male { color: #79a6ee; }
.land-composition__pyramid thead .land-composition__female { color: #f4a0ca; }
.land-composition__amount { display: block; padding-bottom: 3px; text-align: left; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.land-composition__amount--male { text-align: right; }
.land-composition__track { display: flex; height: 9px; width: 100%; border-radius: 2px; background: var(--land-line, #283952); overflow: hidden; }
.land-composition__track--male { justify-content: flex-end; }
.land-composition__bar { display: block; flex: none; height: 100%; border-radius: 2px; }
.land-composition__bar--male { background: #3b82f6; }
.land-composition__bar--female { background: #f472b6; }
.land-composition__bar--building { background: var(--land-accent, #7cc4ef); }
.land-composition__buildings { display: grid; gap: 9px; margin: 0; padding: 0; list-style: none; }
.land-composition__building-label { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 3px 8px; margin-bottom: 5px; font-size: var(--dash-font-body, 14px); line-height: 1.5; font-variant-numeric: tabular-nums; }
.land-composition__buildings .land-composition__track { height: 7px; }
.land-composition__scale { margin: 10px 0 0; color: var(--land-muted, #9db2c7); font-size: 13px; }
.land-composition__note { margin: 9px 0 0; color: var(--land-muted, #9db2c7); font-size: 13px; line-height: 1.5; }
.land-composition__notice { margin: 9px 0 0; color: #f1c98d; font-size: 13px; line-height: 1.5; }
.land-composition__unavailable { color: var(--land-muted, #9db2c7); font-size: 13px; }
.land-composition__empty { margin: 0; padding: 15px 10px; border: 1px dashed var(--land-line, #283952); border-radius: 6px; color: var(--land-muted, #9db2c7); background: var(--land-bg, #0c121e); line-height: 1.7; font-size: 13px; overflow-wrap: anywhere; }
.land-composition__sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
@media (prefers-contrast: more) { .land-composition__card { border-color: var(--land-muted, #9db2c7); } .land-composition__bar--male { background: #7feeff; } .land-composition__bar--female { background: #d3bfff; } }
</style>
