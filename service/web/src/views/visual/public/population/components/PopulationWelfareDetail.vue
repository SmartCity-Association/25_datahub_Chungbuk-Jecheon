<template>
  <div class="welfare-detail">
    <template v-if="tab === 'index' && welfare">
      <div class="summary">
        <strong>{{ dongName }}</strong>
        <b v-if="numeric(welfare.wlfar_vlnrb_idx) !== null">{{ value(welfare.wlfar_vlnrb_idx, 1) }}점</b>
        <span v-if="welfare.wlfar_vlnrb_grd_nm">{{ welfare.wlfar_vlnrb_grd_nm }}</span>
        <span v-if="welfare.crsp_se_nm">{{ welfare.crsp_se_nm }}</span>
        <small v-if="numeric(welfare.ctpv_rnk) !== null">{{ region.shortName }} 읍면동 중 {{ welfare.ctpv_rnk }}위</small>
      </div>
      <p
        v-if="welfare.wlfar_vlnrb_idx_hotspot_jgmt_nm"
        class="note"
      >
        핫스팟 판정 <strong>{{ welfare.wlfar_vlnrb_idx_hotspot_jgmt_nm }}</strong>
        <span v-if="numeric(welfare.wlfar_vlnrb_idx_hotspot_stndrz_scr) !== null"> · Gi* z {{ value(welfare.wlfar_vlnrb_idx_hotspot_stndrz_scr, 2) }}</span>
        <span v-if="numeric(welfare.wlfar_vlnrb_idx_hotspot_sgnfprb) !== null"> · p {{ value(welfare.wlfar_vlnrb_idx_hotspot_sgnfprb, 3) }}</span>
      </p>
      <p
        v-if="responseCondition"
        class="note"
      >
        충족 조건 · {{ responseCondition }}
      </p>
      <section class="box">
        <h4>영역별 점수 <small>0~100점</small></h4>
        <div
          v-for="domain in domains"
          :key="domain.field"
          class="bar-row"
        >
          <span>{{ domain.name }}</span>
          <span
            class="track"
            aria-hidden="true"
          ><i :style="{ width: width(welfare[domain.field]), background: domain.color }" /></span>
          <b>{{ value(welfare[domain.field], 1) }}</b>
        </div>
      </section>
      <section class="box">
        <h4>지표별 현황</h4>
        <table>
          <thead>
            <tr>
              <th scope="col">
                지표
              </th><th
                v-if="hasNormalized"
                scope="col"
              >
                표준화 값
              </th><th scope="col">
                해당 읍면동
              </th><th
                v-if="hasMedian"
                scope="col"
              >
                {{ region.shortName }} 중앙값
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in welfareIndicators"
              :key="item.field"
            >
              <th
                scope="row"
                :title="item.formula"
              >
                {{ item.name }} <small
                  v-if="factorNames.includes(item.name)"
                  class="factor"
                >취약</small>
              </th>
              <td v-if="hasNormalized">
                <div
                  v-if="numeric(data.normalized[item.field]) !== null"
                  class="scaled"
                >
                  <span
                    class="track"
                    aria-hidden="true"
                  ><i :style="{ width: width(data.normalized[item.field]), background: welfareDomains[item.domain].color }" /></span>
                  <small>{{ value(data.normalized[item.field] / 100, 2) }}</small>
                </div>
                <span v-else>—</span>
              </td>
              <td>{{ value(welfare[item.field], item.digits, item.unit) }}</td>
              <td v-if="hasMedian">
                {{ value(data.medians[item.field], item.digits, item.unit) }}
              </td>
            </tr>
          </tbody>
        </table>
        <p
          v-if="factorNames.length"
          class="note"
        >
          취약 요인 · {{ factorNames.join(', ') }}
        </p>
      </section>
      <dl
        v-if="basics.length"
        class="metrics"
      >
        <div
          v-for="cell in basics"
          :key="cell.name"
        >
          <dt>{{ cell.name }}</dt><dd>{{ cell.text }}</dd>
        </div>
      </dl>
      <p
        v-if="numeric(data?.basics?.excludedAreaPercent) >= 85"
        class="notice"
      >
        자연지·수면 비중이 {{ value(data.basics.excludedAreaPercent, 1, '%') }}여서 생활권 면적에 비해 버스정류장 밀도가 높게 나타날 수 있습니다.
      </p>
      <p
        v-if="numeric(data?.basics?.welfareFacilities) === 0"
        class="notice"
      >
        2025년 말 기준 집계된 노인복지시설이 없는 지역입니다.
      </p>
    </template>
    <template v-else-if="tab === 'registered' && (registeredChart.datasets.length || registeredCounts.length)">
      <h4>{{ dongName }} 고령 주민등록인구 <small>각 연도 12월</small></h4>
      <div
        v-if="registeredChart.datasets.length"
        class="chart"
      >
        <Line
          :data="registeredChart"
          :options="chartOptions"
          :aria-label="`선택 지역과 소속 ${region.districtLabel}, ${region.name}의 65세 이상 주민등록인구 비율`"
        />
      </div>
      <p
        v-if="registeredChart.datasets.length && !hasDongSeries"
        class="note"
      >
        읍면동 추이 자료가 없어 {{ region.districtLabel }}·{{ region.shortName }}에서 확인된 연도를 표시합니다.
      </p>
      <dl
        v-if="registeredCounts.length"
        class="metrics"
      >
        <div
          v-for="cell in registeredCounts"
          :key="cell.name"
        >
          <dt>{{ cell.name }}</dt><dd>{{ cell.text }}</dd>
        </div>
      </dl>
    </template>
    <template v-else-if="tab === 'living' && livingDong">
      <div class="summary">
        <strong>{{ dongName }}</strong><b>{{ value(livingDong.eldrly_avg_dlylvng_ppltn_icdc_rt, 2, '%', true) }}</b>
      </div>
      <p class="note">
        65세 이상 생활인구 증감률 ({{ livingDong.cmpr_yr }}→{{ livingDong.crtr_yr }}년)
        <span v-if="numeric(livingDong.ctpv_rnk) !== null"> · {{ region.shortName }} {{ livingDong.ctpv_rnk }}위</span>
        <span v-if="numeric(livingDong.sigun_rnk) !== null"> · {{ sigunName }} {{ livingDong.sigun_rnk }}위</span>
      </p>
      <dl class="metrics">
        <div
          v-for="cell in livingMetrics"
          :key="cell.name"
        >
          <dt>{{ cell.name }}</dt><dd>{{ cell.text }}</dd>
        </div>
      </dl>
      <section
        v-if="livingGrowth.length"
        class="box"
      >
        <h4>65세 이상 생활인구 증감률 비교</h4>
        <div
          v-for="item in livingGrowth"
          :key="item.name"
          class="bar-row"
        >
          <span>{{ item.name }}</span>
          <span
            class="track diverging"
            aria-hidden="true"
          >
            <i
              :class="{ decline: item.change < 0 }"
              :style="{ width: Math.abs(item.change) / maxChange * 50 + '%' }"
            />
          </span>
          <b>{{ value(item.change, 2, '%', true) }}</b>
        </div>
      </section>
      <section
        v-if="overallLiving.length"
        class="box"
      >
        <h4>전체 생활인구 <small>연평균</small></h4>
        <p>{{ overallLiving.join(' → ') }}</p>
      </section>
      <p
        v-if="smallBase"
        class="notice"
      >
        비교연도 고령 생활인구가 300명 미만입니다. 적은 인원 변화에도 증감률이 크게 달라질 수 있어 증감 인원을 함께 확인하세요.
      </p>
      <p class="note">
        65세 이상 생활인구를 대상으로, 연간 시간대별 합계를 해당 연도의 일수 × 24로 나눈 연평균입니다.
      </p>
    </template>
    <p
      v-else
      role="status"
      class="note"
    >
      선택한 읍면동의 {{ emptyLabel }} 자료가 없습니다.
    </p>
  </div>
</template>

<script setup>
import { region } from '@/utils/region.mjs'
import { computed } from 'vue'
import { Line } from 'vue-chartjs'
import { displayNumber, numeric } from '@/utils/populationDatamart.mjs'
import { welfareDomains, welfareIndicators } from './populationWelfareMeasures.mjs'

const props = defineProps({
  tab: { type: String, required: true }, data: { type: Object, default: null },
  dongName: { type: String, required: true }, sigunName: { type: String, required: true },
})
const welfare = computed(() => props.data?.welfare)
const emptyLabel = computed(() => ({ index: '복지취약지수', registered: '고령 주민등록인구', living: '고령 생활인구' }[props.tab]))
const domains = computed(() => welfareDomains.filter(item => numeric(welfare.value?.[item.field]) !== null))
const hasMedian = computed(() => welfareIndicators.some(item => numeric(props.data?.medians?.[item.field]) !== null))
const hasNormalized = computed(() => welfareIndicators.some(item => numeric(props.data?.normalized?.[item.field]) !== null))
const factorNames = computed(() => (welfare.value?.vlnrb_fctr_cn || '').split(',').map(s => s.trim()).filter(Boolean))
const responseCondition = computed(() => {
  const row = welfare.value
  if (row?.crsp_se_nm === '최우선 대응') return '지수 1등급 · 95% 이상 핫스팟'
  if (row?.crsp_se_nm !== '우선 대응') return ''
  if (row.wlfar_vlnrb_grd_nm === '1등급') return '지수 1등급'
  return row.wlfar_vlnrb_grd_nm === '2등급' ? '지수 2등급 · 95% 이상 핫스팟' : ''
})
function width(number) { return Math.max(0, Math.min(100, number)) + '%' }
function value(raw, digits = 2, unit = '', signed = false) {
  const number = numeric(raw)
  if (number === null) return '—'
  return (signed && number > 0 ? '+' : '') + displayNumber(number, digits) + unit
}
function metrics(rows) {
  return rows.filter(([, number]) => numeric(number) !== null)
    .map(([name, number, digits, unit, signed]) => ({ name, text: value(number, digits, unit, signed) }))
}
const basics = computed(() => {
  const b = props.data?.basics || {}
  return metrics([
    ['총인구', b.totalPopulation, 0, '명'], ['65세 이상 인구', welfare.value?.eldrly_ppltn_cnt, 0, '명'],
    ['노인복지시설', b.welfareFacilities, 0, '개'], ['병원·의원', b.hospitals, 0, '개'], ['버스정류장', b.busStops, 0, '개'],
    ['생활권 면적', b.livingAreaKm2, 2, '㎢'],
  ])
})
const registeredChart = computed(() => {
  const scopes = [['DONG', props.dongName, '#f472b6', []], ['SGG', props.sigunName + ' 전체', '#fb923c', [5, 4]], ['CTPV', region.name, '#38c4f0', [2, 3]]]
  const rows = props.data?.registered || []
  const registeredYears = [...new Set(rows.map(row => Number(row.crtr_yr)))].sort((a, b) => a - b)
  const datasets = scopes.map(([unit, label, color, borderDash]) => ({
    unit, label, borderColor: color, backgroundColor: color, borderDash, borderWidth: 2, pointRadius: 3, spanGaps: false,
    data: registeredYears.map(year => numeric(rows.find(row => row.anls_unit_se_cd === unit && Number(row.crtr_yr) === year)?.eldrly_ppltn_rt)),
  })).filter(series => series.data.some(number => number !== null))
  return { labels: registeredYears, datasets }
})
const hasDongSeries = computed(() => registeredChart.value.datasets.some(s => s.unit === 'DONG'))
const chartOptions = {
  responsive: true, maintainAspectRatio: false,
  scales: {
    y: { ticks: { color: '#bdcfde', callback: n => n + '%' }, grid: { color: '#294056' } },
    x: { ticks: { color: '#bdcfde' }, grid: { display: false } },
  },
  plugins: { legend: { position: 'bottom', labels: { color: '#d1e1ee', boxWidth: 12 } }, tooltip: { callbacks: { label: ctx => ctx.dataset.label + ': ' + value(ctx.parsed.y, 2, '%') } } },
}
const registeredCounts = computed(() => metrics([
  ['2020년 65세 이상 인구', props.data?.basics?.elderly2020, 0, '명'],
  ['2025년 65세 이상 인구', props.data?.basics?.elderly2025 ?? welfare.value?.eldrly_ppltn_cnt, 0, '명'],
  ['2020→2025년 증감률', welfare.value?.eldrly_ppltn_icdc_rt, 2, '%', true],
]))
const livingRows = computed(() => props.data?.living || [])
const livingDong = computed(() => livingRows.value.find(row => row.anls_unit_se_cd === 'DONG'))
const livingGrowth = computed(() => ['DONG', 'SGG', 'CTPV'].map(unit => livingRows.value.find(row => row.anls_unit_se_cd === unit))
  .filter(row => numeric(row?.eldrly_avg_dlylvng_ppltn_icdc_rt) !== null)
  .map(row => ({ name: row.rgn_nm, change: Number(row.eldrly_avg_dlylvng_ppltn_icdc_rt) })))
const maxChange = computed(() => Math.max(1, ...livingGrowth.value.map(item => Math.abs(item.change))))
const smallBase = computed(() => {
  const count = numeric(livingDong.value?.cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt)
  return count !== null && count < 300
})
const livingMetrics = computed(() => {
  const r = livingDong.value
  if (!r) return []
  return metrics([
    [r.cmpr_yr + '년 65세 이상 생활인구', r.cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt, 1, '명'],
    [r.crtr_yr + '년 65세 이상 생활인구', r.crtr_yr_eldrly_avg_dlylvng_ppltn_cnt, 1, '명'],
    ['증감 인원', r.eldrly_avg_dlylvng_ppltn_icdc_cnt, 1, '명', true],
    [r.cmpr_yr + '년 65세 이상 비중', r.cmpr_yr_eldrly_dlylvng_ppltn_rt, 2, '%'],
    [r.crtr_yr + '년 65세 이상 비중', r.crtr_yr_eldrly_dlylvng_ppltn_rt, 2, '%'],
    ['비중 변화', r.eldrly_dlylvng_ppltn_rt_icdc_nvl, 2, '%p', true],
  ])
})
const overallLiving = computed(() => {
  const r = livingDong.value
  if (!r) return []
  return [[r.cmpr_yr, r.cmpr_yr_avg_dlylvng_ppltn_cnt], [r.crtr_yr, r.crtr_yr_avg_dlylvng_ppltn_cnt]]
    .filter(([, number]) => numeric(number) !== null).map(([year, number]) => year + '년 ' + value(number, 1, '명'))
})
</script>

<style scoped>
.welfare-detail { font-size: var(--dash-font-body, 14px); color: #dbe8f2; font-variant-numeric: tabular-nums; }
.welfare-detail h4 { margin: 0 0 8px; font-size: 15px; }
.welfare-detail small, .welfare-detail .note { font-size: 13px; color: #b2c7d9; font-weight: 400; }
.welfare-detail p { margin: 6px 0; }
.summary { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 8px; }
.summary strong { font-size: 17px; }
.summary b { font-size: 23px; color: #ffb88e; }
.summary span { border: 1px solid #956749; border-radius: 8px; padding: 1px 6px; }
.box { margin: 10px 0; padding: 9px; background: #102235; border: 1px solid #30465b; border-radius: 7px; }
.bar-row { display: grid; grid-template-columns: minmax(80px, 1fr) 2fr auto; gap: 8px; align-items: center; margin: 4px 0; }
.track { height: 6px; display: block; background: #253b50; border-radius: 4px; }
.track i { display: block; height: 100%; border-radius: inherit; }
.diverging { position: relative; }
.diverging::after { content: ''; position: absolute; left: 50%; top: -2px; bottom: -2px; width: 1px; background: #a3b5c4; }
.diverging i { position: absolute; left: 50%; background: #ef9470; }
.diverging i.decline { left: auto; right: 50%; background: #7eb6ff; }
.scaled { display: grid; gap: 3px; }
.welfare-detail table { width: 100%; border-collapse: collapse; font-size: 13px; }
.welfare-detail th, .welfare-detail td { padding: 4px 3px; border-bottom: 1px solid #30465b; text-align: right; }
.welfare-detail tr th:first-child { text-align: left; }
.welfare-detail .factor { color: #ffc6a3; }
.metrics { margin: 9px 0; display: grid; gap: 5px; grid-template-columns: repeat(auto-fit, minmax(112px, 1fr)); }
.metrics div { padding: 7px; background: #162b40; border-radius: 5px; }
.metrics dt { color: #b7cbdc; font-size: 13px; }
.metrics dd { font-weight: 600; margin: 3px 0 0; }
.chart { height: 215px; }
.notice { padding: 6px 9px; border-left: 3px solid #e5ad74; color: #ffddbc; font-size: 13px; }
</style>
