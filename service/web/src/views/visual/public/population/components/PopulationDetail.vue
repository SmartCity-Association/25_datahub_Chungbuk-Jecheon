<template>
  <section class="population-detail">
    <div class="card-hd">
      <h3>지역 상세 분석</h3><span class="map-region-chip">📍 {{ regionTitle }}</span>
    </div>
    <div
      role="tablist"
      aria-label="지역 상세 분석 탭"
    >
      <div
        v-for="(row, rowIndex) in tabRows"
        :key="rowIndex"
        class="dtab-row"
        :class="{ 'welfare-tabs': rowIndex === 1 }"
      >
        <button
          v-for="t in row"
          :id="`dtab-${t.key}`"
          :key="t.key"
          type="button"
          class="dtab"
          :class="{ on: tab === t.key }"
          role="tab"
          :disabled="!!disabledReason(t)"
          :title="disabledReason(t) || undefined"
          :aria-controls="`dpanel-${t.key}`"
          :aria-selected="tab === t.key"
          :tabindex="tab === t.key ? 0 : -1"
          @click="tab = t.key"
          @keydown.left.prevent="moveTab(-1)"
          @keydown.right.prevent="moveTab(1)"
        >
          {{ t.label }}
        </button>
      </div>
    </div>
    <p
      v-if="!emd"
      class="welfare-tab-hint"
    >
      고령인구 관련 분석은 지도나 순위 목록에서 읍면동을 선택하면 볼 수 있습니다.
    </p>
    <div
      v-if="tab === 'factors'"
      id="dpanel-factors"
      class="dtab-body"
      role="tabpanel"
      aria-labelledby="dtab-factors"
    >
      <div class="info-head">
        <div><strong>{{ regionTitle }}</strong><span>{{ year }}년</span></div>
        <div class="score-line">
          <b :style="{ color: riskColor(record ? record.score : snapshot.avg) }">{{ displayNumber(record ? record.score : snapshot.avg) }}<small>점</small></b><span
            class="grade-tag"
            :style="{ color: riskColor(record ? record.score : snapshot.avg) }"
          >{{ record ? record.extsh_risk_grd_nm : region.districtLabel + ' 평균' }}</span>
        </div>
        <p
          v-if="cluster"
          class="cluster-name"
        >
          {{ cluster.clstr_type_nm }}
        </p>
      </div>
      <template v-if="!record">
        <section
          v-for="direction in directions"
          :key="direction.key"
          class="factor-distribution"
          :class="direction.key"
        >
          <div class="factor-section-heading">
            <h4>{{ direction.label }} 1순위 요인 분포</h4><span>{{ region.districtLabel }} 수 · {{ region.districtLabel }} 비율</span>
          </div>
          <p
            v-if="distributions[direction.label].total"
            class="distribution-total"
          >
            전체 {{ distributions[direction.label].total }}개 {{ region.districtLabel }} 기준
          </p>
          <div class="driver-list">
            <div
              v-for="f in distributions[direction.label].rows"
              :key="f.key"
              class="driver-row"
              :class="{ missing: f.missing }"
            >
              <div class="driver-title">
                <strong>{{ f.name }}</strong><b>{{ f.count }}개 · {{ displayNumber(f.share, 2) }}%</b>
              </div>
              <div class="driver-track">
                <span :style="{ width: f.share + '%' }" />
              </div><p>{{ f.members.join(' · ') }}</p>
            </div>
            <p
              v-if="!distributions[direction.label].rows.length"
              class="detail-empty"
            >
              요인 분석이 없습니다.
            </p>
          </div>
        </section>
      </template>
      <template v-else>
        <div
          v-if="hasSplit"
          class="contribution-summary"
        >
          <div class="split-labels">
            <span>위험 주도 <b>{{ displayNumber(record.risk_lead_rt) }}%</b></span><span>위험 방어 <b>{{ displayNumber(record.risk_defns_rt) }}%</b></span>
          </div>
          <div
            class="contribution-split"
            :aria-label="`위험 주도 ${displayNumber(record.risk_lead_rt)}%, 위험 방어 ${displayNumber(record.risk_defns_rt)}%`"
            role="img"
          >
            <span
              class="risk"
              :style="{ width: record.risk_lead_rt + '%' }"
            /><span
              class="defense"
              :style="{ width: record.risk_defns_rt + '%' }"
            />
          </div>
        </div>
        <div class="factor-cols">
          <section
            v-for="direction in directions"
            :key="direction.key"
            class="fcol"
            :class="direction.key"
          >
            <div class="factor-section-heading">
              <h4>{{ direction.label }} 요인</h4><span>기여 점수 · 기여 비중</span>
            </div>
            <div
              v-for="f in visibleFactors(direction.label)"
              :key="f.key"
              class="f-row"
              :title="factorDescription(f)"
            >
              <span class="f-name">{{ f.name }}</span>
              <span class="f-val">
                <b>{{ displayShapScore(f.shap) }}<small v-if="f.shap != null">점</small></b>
                <span>{{ displayNumber(f.contribution, 2) }}<small v-if="f.contribution != null">%</small></span>
              </span>
              <div class="f-track">
                <span
                  class="f-fill"
                  :style="{ width: factorWidth(f, direction.label) + '%' }"
                />
              </div>
            </div>
            <p
              v-if="!factorGroups[direction.label].length"
              class="detail-empty"
            >
              해당 요인이 없습니다.
            </p>
            <button
              v-if="factorGroups[direction.label].length > 5"
              type="button"
              class="factor-toggle"
              :aria-expanded="expanded[direction.label]"
              @click="expanded[direction.label] = !expanded[direction.label]"
            >
              {{ expanded[direction.label] ? '상위 5개만 보기' : `전체 ${factorGroups[direction.label].length}개 보기` }} <span aria-hidden="true">{{ expanded[direction.label] ? '−' : '+' }}</span>
            </button>
          </section>
        </div>
      </template>
    </div>
    <div
      v-else-if="tab === 'trend'"
      id="dpanel-trend"
      class="dtab-body"
      role="tabpanel"
      aria-labelledby="dtab-trend"
    >
      <div class="detail-section-title">
        <strong>{{ regionTitle }} 연도별 추이</strong><span>소멸위험점수</span>
      </div>
      <p
        v-if="historyLoading"
        role="status"
        class="detail-empty"
      >
        연도별 분석을 불러오는 중입니다…
      </p>
      <p
        v-else-if="historyError"
        role="alert"
        class="detail-empty"
      >
        {{ historyError }}
      </p>
      <div
        v-else-if="trendData.labels.length"
        class="chart-box"
      >
        <Line
          :data="trendData"
          :options="trendOptions"
        />
      </div>
      <p
        v-else
        class="detail-empty"
      >
        연도별 분석이 없습니다.
      </p>
    </div>
    <div
      v-else-if="tab === 'cluster'"
      id="dpanel-cluster"
      class="dtab-body"
      role="tabpanel"
      aria-labelledby="dtab-cluster"
    >
      <div class="detail-section-title">
        <strong>{{ sigun ? `${sigun} 읍면동 군집` : `${region.shortName} ${region.districtLabel} 군집` }}</strong><span>{{ groups.length }}개 유형</span>
      </div>
      <div class="cluster-cards">
        <article
          v-for="(g, i) in groups"
          :key="g.name"
          class="cl-card"
          :class="{ selected: emd && cluster && cluster.clstr_type_nm === g.name }"
          :style="{ '--cluster-color': clusterColors[i % clusterColors.length] }"
        >
          <div class="cluster-title">
            <h4>{{ g.name }}</h4><span
              v-if="emd && cluster && cluster.clstr_type_nm === g.name"
              class="selected-tag"
            >선택 지역</span>
          </div>
          <div class="cluster-stats">
            <span>{{ sigun ? `관내 ${g.count}개 · ${region.shortName} 전체 ${g.totalCount}개 읍면동` : `${g.count}개 ${region.districtLabel}` }}</span><b>평균 {{ displayNumber(g.average) }}점</b>
          </div>
          <p class="cluster-members">
            <span
              v-for="(member, index) in g.members"
              :key="member.name"
              :class="{ current: emd ? member.name === emd.name : member.name === sigun }"
            >{{ index ? ' · ' : '' }}{{ member.name }}</span>
          </p>
        </article>
        <p
          v-if="!groups.length"
          class="detail-empty"
        >
          군집 분석이 없습니다.
        </p>
      </div>
    </div>
    <div
      v-else
      :id="`dpanel-${tab}`"
      class="dtab-body"
      role="tabpanel"
      :aria-labelledby="`dtab-${tab}`"
    >
      <p
        v-if="welfareLoading"
        role="status"
        class="detail-empty"
      >
        고령인구 분석을 불러오는 중입니다…
      </p>
      <p
        v-else-if="welfareError"
        role="alert"
        class="detail-empty"
      >
        {{ welfareError }}
        <button
          type="button"
          class="welfare-retry"
          @click="emit('welfare-retry')"
        >
          다시 조회
        </button>
      </p>
      <population-welfare-detail
        v-else
        :tab="tab"
        :data="welfareDetail"
        :dong-name="emd?.name || ''"
        :sigun-name="sigun || ''"
      />
    </div>
  </section>
</template>
<script setup>
import { ref, reactive, computed, watch } from 'vue'
import { welfareIndexYear, welfareGridYears } from '@/utils/populationWelfareMap.mjs'
import { region, provinceLabel } from '@/utils/region.mjs'
import PopulationWelfareDetail from './PopulationWelfareDetail.vue'
import { Line } from 'vue-chartjs'
import { Chart as ChartJS, CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend } from 'chart.js'
import { rankedFactorsOf, factorDistributionOf, clusterGroups, displayNumber, displayShapScore, numeric, riskColor, populationTrendSeries } from '@/utils/populationDatamart.mjs'
ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend)
const props = defineProps({ snapshot: { type: Object, required: true }, sigun: { type: String, default: null }, emd: { type: Object, default: null }, year: { type: Number, required: true }, record: { type: Object, default: null }, cluster: { type: Object, default: null }, clusters: { type: Array, default: () => [] }, allClusters: { type: Array, default: () => [] }, siguns: { type: Array, default: () => [] }, history: { type: Array, default: () => [] }, provinceHistory: { type: Array, default: () => [] }, sigunHistory: { type: Array, default: () => [] }, historyLoading: Boolean, historyError: { type: String, default: '' }, welfareDetail: { type: Object, default: null }, welfareLoading: Boolean, welfareError: { type: String, default: '' } })
const emit = defineEmits(['welfare-active', 'welfare-retry', 'tab-change'])
const tabs = [{ key: 'factors', label: '핵심요인 분석' }, { key: 'trend', label: '연도별 추이' }, { key: 'cluster', label: '군집 분포' }]
const welfareTabs = [
  { key: 'index', label: '고령인구 복지취약 지수 구성', years: [welfareIndexYear] },
  { key: 'registered', label: '고령 주민등록인구', years: [welfareIndexYear] },
  { key: 'living', label: '고령 생활인구', years: welfareGridYears },
]
const tabRows = [tabs, welfareTabs]
const directions = [{ key: 'risk', label: '위험' }, { key: 'defense', label: '방어' }]
const clusterColors = ['#f43f5e', '#fb923c', '#facc15', '#38bdf8', '#34d399']
const tab = ref('factors'), expanded = reactive({ 위험: false, 방어: false })
function disabledReason(t) {
  if (!t.years) return ''
  if (!t.years.includes(props.year)) return `기준연도 ${t.years.join('·')}년에서 볼 수 있습니다.`
  return props.emd ? '' : '읍면동을 선택하면 볼 수 있습니다.'
}
const enabledTabs = computed(() => tabRows.flat().filter(t => !disabledReason(t)))
function moveTab(delta) {
  const options = enabledTabs.value
  const nextIndex = (options.findIndex(t => t.key === tab.value) + delta + options.length) % options.length
  tab.value = options[nextIndex].key
  document.getElementById(`dtab-${tab.value}`)?.focus()
}
watch(enabledTabs, choices => {
  if (!choices.some(t => t.key === tab.value)) tab.value = 'factors'
})
watch(() => welfareTabs.some(t => t.key === tab.value), active => emit('welfare-active', active))
watch(tab, key => emit('tab-change', key), { immediate: true })
watch(() => props.record, () => { expanded.위험 = false; expanded.방어 = false })
const regionTitle = computed(() => props.emd ? `${props.sigun} ${props.emd.name}` : props.sigun || provinceLabel)
const groups = computed(() => clusterGroups(props.clusters, props.allClusters.length ? props.allClusters : props.clusters))
const factorGroups = computed(() => ({ 위험: rankedFactorsOf(props.record, '위험'), 방어: rankedFactorsOf(props.record, '방어') }))
const hasSplit = computed(() => numeric(props.record?.risk_lead_rt) != null && numeric(props.record?.risk_defns_rt) != null)
const distributions = computed(() => ({ 위험: factorDistributionOf(props.siguns, '위험'), 방어: factorDistributionOf(props.siguns, '방어') }))
function visibleFactors(direction) { const rows = factorGroups.value[direction]; return expanded[direction] ? rows : rows.slice(0, 5) }
function factorWidth(factor, direction) { const max = Math.max(...factorGroups.value[direction].map(f => f.contribution || 0), 0); return max ? 100 * (factor.contribution || 0) / max : 0 }
function factorDescription(factor) { return `${factor.name} · SHAP 기여 점수 ${displayShapScore(factor.shap)}${factor.shap == null ? '' : '점'} · 기여 비중 ${displayNumber(factor.contribution)}${factor.contribution == null ? '' : '%'}` }
const trendData = computed(() => populationTrendSeries({ rows: props.history, provinceRows: props.provinceHistory, sigunStatsRows: props.sigunHistory, sigun: props.sigun, dong: props.emd?.name }))
const trendOptions = { responsive: true, maintainAspectRatio: false, scales: { y: { min: 0, max: 100, ticks: { color: '#8ea6bf', font: { size: 13 }, callback: value => displayNumber(value) }, grid: { color: '#1b3550' } }, x: { ticks: { color: '#8ea6bf', maxTicksLimit: 9, font: { size: 13 } }, grid: { display: false } } }, plugins: { legend: { position: 'bottom', labels: { color: '#c7d8e8', usePointStyle: true, boxWidth: 7, font: { size: 13 } } }, tooltip: { backgroundColor: '#07121f', titleColor: '#e7eef6', bodyColor: '#c7d8e8', titleFont: { size: 13 }, bodyFont: { size: 13 }, callbacks: { label: context => `${context.dataset.label}: ${displayNumber(context.parsed.y)}점` } } } }
</script>
<style scoped lang="scss">
.population-page .population-detail {
  .card-hd { justify-content: flex-start; gap: 6px; flex-wrap: wrap; }
  .dtab-row { display: flex; flex-wrap: wrap; gap: 4px; margin: 0 0 10px; }
  .dtab { border: 1px solid #2a6b98; background: #091a2c; color: #bcd3ea; border-radius: 7px; padding: 7px 10px; font-size: var(--dash-font-body, 14px); font-weight: 500; line-height: 1.5; cursor: pointer; &.on { background: #1b7bd0; color: #fff; border-color: #1b7bd0; } }
  .dtab-body { min-width: 0; }
  .welfare-tabs .dtab { border-color: #b97748; color: #ffc29f; }
  .welfare-tabs .dtab.on { background: #773b1e; color: #fff2e9; }
  .dtab:disabled { opacity: .52; cursor: default; }
  .welfare-tab-hint { margin: -2px 0 10px; color: #adc2d4; font-size: 13px; }
  .welfare-retry { margin-left: 6px; padding: 3px 8px; border: 1px solid #597a95; border-radius: 5px; background: #172c40; color: #dfedfa; cursor: pointer; }
  .info-head { margin-bottom: 13px; > div:first-child { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; strong { font-size: var(--dash-font-section, 16px); font-weight: 600; overflow-wrap: anywhere; } > span { color: #8ea6bf; font-size: 13px; } } }
  .score-line { display: flex; align-items: center; gap: 10px; margin-top: 4px; > b { font-size: 28px; line-height: 1.3; font-weight: 700; } small { font-size: 13px; font-weight: 400; margin-left: 3px; } }
  .grade-tag { border: 1px solid currentColor; padding: 2px 8px; border-radius: 10px; font-size: 13px; font-weight: 700; }
  .cluster-name { display: inline-block; margin: 6px 0 0; padding: 2px 9px; border: 1px solid #6d28d9; border-radius: 10px; background: #2e1065aa; font-size: 13px; line-height: 1.6; color: #c4b5fd; }
  .factor-section-heading, .detail-section-title { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; h4, strong { margin: 0; font-size: var(--dash-font-body, 14px); font-weight: 600; } > span { font-size: 13px; color: #8ea6bf; } }
  .factor-distribution + .factor-distribution { margin-top: 16px; }
  .distribution-total { margin: -2px 0 8px; color: #8ea6bf; font-size: 13px; }
  .driver-row { padding: 8px 10px; margin-bottom: 7px; background: #091a2c; border: 1px solid #1b3550; border-radius: 8px; p { margin: 5px 0 0; color: #9fb6cb; font-size: 13px; line-height: 1.6; } }
  .driver-title { display: flex; justify-content: space-between; gap: 8px; font-size: var(--dash-font-body, 14px); strong { min-width: 0; overflow-wrap: anywhere; } b { color: #fb923c; white-space: nowrap; font-variant-numeric: tabular-nums; } }
  .driver-track { height: 5px; background: #152d43; border-radius: 4px; margin-top: 7px; span { display: block; height: 100%; background: #fb923c; border-radius: inherit; } }
  .defense .driver-title b { color: #93c5fd; }
  .defense .driver-track span { background: #3b82f6; }
  .driver-row.missing { .driver-title b { color: #9fb6cb; } .driver-track span { background: #64748b; } }
  .contribution-summary { margin-bottom: 13px; }
  .split-labels { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 4px; font-size: 13px; margin-bottom: 5px; > span:first-child { color: #fda4af; } > span:last-child { color: #93c5fd; } }
  .contribution-split { display: flex; height: 10px; overflow: hidden; border-radius: 5px; background: #152d43; .risk { background: #ef4444; } .defense { background: #3b82f6; } }
  .factor-cols { display: grid; gap: 9px; }
  .fcol { min-width: 0; padding: 8px 10px; border: 1px solid #1b3550; border-radius: 9px; background: #091a2c; &.risk h4 { color: #fda4af; } &.defense h4 { color: #93c5fd; } }
  .f-row { display: grid; grid-template-columns: minmax(90px, 1fr) auto; align-items: center; gap: 5px 8px; margin: 12px 0; }
  .f-name { font-size: var(--dash-font-body, 14px); line-height: 1.5; color: #c7d8e8; overflow-wrap: anywhere; }
  .f-track { grid-column: 1 / -1; height: 5px; border-radius: 4px; background: #183450; overflow: hidden; }
  .f-fill { height: 100%; display: block; border-radius: inherit; background: #ef4444; }
  .defense .f-fill { background: #3b82f6; }
  .f-val { display: flex; align-items: baseline; gap: 8px; text-align: right; white-space: nowrap; font-size: var(--dash-font-body, 14px); font-variant-numeric: tabular-nums; color: #e7eef6; b { font-weight: 500; } > span { min-width: 60px; } small { font-size: 13px; } }
  .factor-toggle { width: 100%; display: flex; justify-content: space-between; margin-top: 6px; border: 0; border-top: 1px solid #1b3550; padding: 7px 0 0; background: transparent; color: #7dd3fc; font-size: 13px; cursor: pointer; }
  .detail-empty { color: #8ea6bf; font-size: 13px; padding: 8px 0; margin: 0; }
  .chart-box { height: 230px; }
  .cluster-cards { display: grid; gap: 8px; }
  .cl-card { padding: 8px 10px; border: 1px solid #1b3550; border-radius: 9px; background: #091a2c; &.selected { border: 2px solid #38c4f0; background: #0d2f4d; } }
  .cluster-title { display: flex; align-items: flex-start; justify-content: space-between; gap: 7px; h4 { margin: 0; font-size: var(--dash-font-body, 14px); font-weight: 600; line-height: 1.6; color: #e7eef6; } }
  .selected-tag { color: #7dd3fc; background: #123c59; padding: 2px 5px; border-radius: 4px; font-size: 13px; white-space: nowrap; }
  .cluster-stats { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 5px; margin-top: 5px; font-size: 13px; color: #8ea6bf; b { color: var(--cluster-color); } }
  .cluster-members { margin: 7px 0 0; font-size: var(--dash-font-body, 14px); line-height: 1.8; color: #a9c0d4; .current { color: #7dd3fc; font-weight: 700; } }
}
</style>
