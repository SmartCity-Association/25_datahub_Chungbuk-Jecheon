<template>
  <div class="commerce-industry page-detail">
    <div
      v-if="diagnosisContext"
      class="industry-context"
    >
      <span><b>{{ diagnosisContext }}</b>의 잠재 수요에서 선택한 업종입니다.</span>
      <button
        type="button"
        class="industry-button"
        @click="emit('back-diagnosis')"
      >
        종합 진단으로 돌아가기
      </button>
    </div>
    <div class="sk-card industry-controls">
      <label for="industry-scope">범위</label>
      <select
        id="industry-scope"
        :value="scope"
        @change="changeScope($event.target.value)"
      >
        <option value="ALL">
          {{ areaProfile.name }} 전체
        </option>
        <option
          v-for="region in siguns"
          :key="region.code"
          :value="region.code"
        >
          {{ region.name }}
        </option>
      </select>
      <span class="industry-current">{{ selectedIndustry?.name || '업종 선택' }}</span>
      <span class="industry-period">{{ baseDate }}</span>
      <button
        type="button"
        class="industry-button"
        @click="reset"
      >
        초기화
      </button>
    </div>

    <div class="industry-workspace">
      <div class="industry-map-column">
        <section
          class="sk-card industry-map-card"
          :aria-label="allIndustries ? '전체 업종 기회 지역 지도' : '업종별 잠재수요 지도'"
        >
          <div class="card-hd">
            <h3>업종별 기회 지역</h3>
            <span class="industry-chip">{{ scopeName }}</span>
          </div>
          <div class="industry-map-heading">
            <strong>{{ selectedIndustry?.name }}</strong>
            <label><input
              v-model="opportunitiesOnly"
              type="checkbox"
              @change="clearHiddenSelection"
            > 기회 지역만 보기</label>
          </div>
          <p
            v-if="mapLoading"
            class="industry-map-state"
            role="status"
          >
            지도를 불러오는 중입니다…
          </p>
          <div
            v-else-if="mapError"
            class="industry-map-state"
            role="alert"
          >
            <p>{{ mapError }}</p>
            <button
              type="button"
              class="industry-button"
              @click="loadMap"
            >
              다시 불러오기
            </button>
          </div>
          <region-polygon-map
            v-else
            :features="mapFeatures"
            :style-by-code="mapStyles"
            :tip-by-code="mapTips"
            :overlays="mapLabels"
            :selected-code="selectedDongCode"
            :dark="true"
            height="100%"
            @select="selectDong"
          >
            <div class="industry-legend">
              <strong>{{ allIndustries ? '기회 업종 수' : '잠재수요지수' }}</strong>
              <div class="industry-scale">
                <i
                  v-for="band in legendBands"
                  :key="band.label"
                  :style="{ background: band.color }"
                />
              </div>
              <div class="industry-ticks">
                <span>0</span><span>{{ allIndustries ? '2개 이상' : '100' }}</span>
              </div>
              <span class="industry-opportunity-key"><i /> 기회 지역</span>
            </div>
          </region-polygon-map>
        </section>
      </div>

      <aside
        class="industry-analysis-panel"
        aria-label="업종 맞춤 분석"
        tabindex="0"
      >
        <section class="sk-card">
          <div class="card-hd">
            <h3>업종 선택</h3><span class="hd-unit">{{ options.length }}개 업종</span>
          </div>
          <label
            class="industry-field-label"
            for="industry-search"
          >업종명·코드 검색</label>
          <input
            id="industry-search"
            v-model="search"
            type="search"
            placeholder="예: 음식점, 561"
          >
          <div class="industry-select-row">
            <div>
              <label
                class="industry-field-label"
                for="industry-major"
              >대분류</label>
              <select
                id="industry-major"
                v-model="majorCode"
              >
                <option value="ALL">
                  모든 대분류
                </option>
                <option
                  v-for="category in majors"
                  :key="category.code"
                  :value="category.code"
                >
                  {{ category.name }}
                </option>
              </select>
            </div>
            <div>
              <label
                class="industry-field-label"
                for="industry-choice"
              >업종</label>
              <select
                id="industry-choice"
                :value="industryCode"
                @change="changeIndustry($event.target.value)"
              >
                <option value="ALL">
                  전체 업종
                </option>
                <option
                  v-if="!allIndustries && selectedOutsideSearch"
                  :value="industryCode"
                >
                  {{ selectedIndustry?.name }} (현재 선택)
                </option>
                <option
                  v-for="option in filteredOptions"
                  :key="option.code"
                  :value="option.code"
                >
                  {{ option.name }} ({{ option.code }})
                </option>
              </select>
            </div>
          </div>
          <p
            v-if="search.trim() && filteredOptions.length"
            class="industry-search-results"
          >
            검색 결과 {{ filteredOptions.length }}개
            <button
              v-if="filteredOptions.length === 1 && industryCode !== filteredOptions[0].code"
              type="button"
              class="industry-button"
              @click="changeIndustry(filteredOptions[0].code)"
            >
              {{ filteredOptions[0].name }} 선택
            </button>
          </p>
          <p
            v-if="!filteredOptions.length"
            class="industry-empty"
            role="status"
          >
            검색 결과가 없습니다.
          </p>
        </section>

        <section class="sk-card industry-rank-card">
          <div class="card-hd">
            <h3>{{ opportunitiesOnly ? '기회 지역' : allIndustries ? '지역별 기회 업종' : '업종별 지역 순위' }}</h3><span class="hd-unit">{{ rankings.length }}곳</span>
          </div>
          <div class="industry-rank-list">
            <button
              v-for="(row, index) in rankings"
              :key="row.code"
              type="button"
              class="industry-rank-row"
              :class="{ selected: selectedDongCode === row.code, 'all-industries': allIndustries }"
              :aria-pressed="selectedDongCode === row.code"
              @click="selectDong(row.code)"
            >
              <span class="industry-rank-number">{{ index + 1 }}</span>
              <span class="industry-rank-name">{{ row.label }}<small>{{ allIndustries ? row.opportunityIndustries.map(item => item.name).join(' · ') || '기회 업종 없음' : `공급 ${formatNumber(row.stores, 0)}개` }} <em v-if="row.opportunity">기회</em></small></span>
              <span
                v-if="!allIndustries"
                class="industry-rank-track"
              ><i :style="{ width: scoreWidth(row.demand) }" /></span>
              <strong>{{ allIndustries ? `${row.opportunityCount}개` : formatNumber(row.demand) }}</strong>
            </button>
            <p
              v-if="!rankings.length"
              class="industry-empty"
            >
              선택한 조건에 해당하는 지역이 없습니다.
            </p>
          </div>
        </section>

        <section
          class="sk-card industry-detail"
          aria-label="선택 지역 업종 상세"
        >
          <div class="card-hd">
            <h3>선택 지역 상세</h3><button
              v-if="selectedRow"
              type="button"
              class="industry-clear"
              @click="selectedDongCode = null"
            >
              선택 해제
            </button>
          </div>
          <template v-if="selectedRow">
            <h4>
              {{ selectedRow.label }} <span
                v-if="selectedRow.opportunity"
                class="industry-opportunity"
              >기회 지역</span>
            </h4>
            <p class="industry-detail-name">
              {{ selectedIndustry?.name }}<template v-if="!allIndustries">
                · {{ industryCode }}
              </template>
            </p>
            <dl class="industry-detail-grid">
              <div><dt>{{ allIndustries ? '기회 업종 수' : '잠재수요지수' }}</dt><dd>{{ allIndustries ? formatNumber(selectedRow.opportunityCount, 0) : formatNumber(selectedRow.demand) }}</dd></div>
              <div><dt>{{ allIndustries ? '영업 점포' : '동일 업종 공급 점포' }}</dt><dd>{{ formatNumber(selectedRow.stores, 0) }}<small>개</small></dd></div>
              <div><dt>카드매출 누계</dt><dd>{{ salesInEok(selectedRow.sales) }}<small>억원</small></dd></div>
              <div><dt>카드결제 건수</dt><dd>{{ formatNumber(selectedRow.transactions, 0) }}<small>건</small></dd></div>
              <div><dt>건당 결제금액</dt><dd>{{ formatNumber(averagePayment, 0) }}<small>원</small></dd></div>
              <div v-if="!allIndustries">
                <dt>매출 변동계수</dt><dd>{{ formatNumber(selectedSalesVariation) }}</dd>
              </div>
            </dl>
          </template>
          <p
            v-else
            class="industry-empty"
          >
            지도나 순위에서 지역을 선택하세요.
          </p>
        </section>
      </aside>
    </div>
    <section class="sk-card industry-overview">
      <div class="card-hd">
        <h3>{{ allIndustries ? '전체 업종 현황' : '선택 업종 현황' }}</h3><span class="hd-unit">{{ selectedIndustry?.name }} · {{ focusName }}</span>
      </div>
      <div class="industry-kpis">
        <div><span>{{ allIndustries ? '영업 점포' : '동일 업종 공급 점포' }}</span><strong>{{ formatNumber(focusSummary.stores, 0) }}<small>개</small></strong></div>
        <div><span>{{ allIndustries ? '기회 업종' : '평균 잠재수요지수' }}</span><strong>{{ allIndustries ? formatNumber(focusOpportunityIndustryCount, 0) : formatNumber(focusSummary.demand) }}<small v-if="allIndustries">개</small></strong></div>
        <div><span>기회 지역</span><strong>{{ formatNumber(focusSummary.opportunityCount, 0) }}<small>곳</small></strong></div>
        <div><span>카드매출 누계</span><strong>{{ salesInEok(focusSummary.sales) }}<small>억원</small></strong></div>
      </div>
      <p
        v-if="statisticsLoading"
        class="industry-empty"
        role="status"
      >
        자료를 불러오는 중입니다…
      </p>
      <div
        v-else-if="statisticsError"
        class="industry-empty"
        role="alert"
      >
        <p>{{ statisticsError }}</p>
        <button
          type="button"
          class="industry-button"
          @click="loadStatistics"
        >
          다시 불러오기
        </button>
      </div>
      <div class="industry-charts">
        <section
          v-for="panel in storePanels"
          :key="panel.key"
          class="industry-chart-panel"
        >
          <h4>{{ panel.title }}</h4>
          <div
            v-if="!statisticsLoading && !statisticsError && hasChartData(panel.chart)"
            class="industry-store-chart"
          >
            <Bar
              :data="panel.chart.data"
              :options="storeChartOptions"
            />
          </div>
          <div
            v-else
            class="industry-chart-empty"
          >
            {{ statisticsLoading ? '불러오는 중…' : statisticsError ? '자료를 불러오지 못했습니다.' : '집계 자료가 없습니다.' }}
          </div>
        </section>
        <section
          v-if="allIndustries"
          class="industry-chart-panel"
        >
          <h4>기회 업종</h4>
          <div class="industry-opportunity-list">
            <button
              v-for="item in focusOpportunities"
              :key="`${item.dong}:${item.code}`"
              type="button"
              @click="selectOpportunity(item)"
            >
              <span>{{ item.region }}<small>{{ item.name }} ({{ item.code }})</small></span>
              <strong>{{ formatNumber(item.demand) }}</strong>
            </button>
            <p
              v-if="!focusOpportunities.length"
              class="industry-empty"
            >
              기회 업종이 없습니다.
            </p>
          </div>
        </section>
        <section
          v-else
          class="industry-chart-panel"
        >
          <h4>공급 × 잠재 수요</h4><div
            v-if="scatterRows.length"
            class="industry-scatter"
            role="img"
            :aria-label="`${selectedIndustry?.name} ${scatterRows.length}개 지역의 공급 점포와 잠재 수요 비교`"
          >
            <Scatter
              :data="scatterData"
              :options="scatterOptions"
            />
          </div><div
            v-else
            class="industry-chart-empty"
          >
            집계 자료가 없습니다.
          </div><div class="scatter-key">
            <span><i />행정동</span><span><i class="opportunity" />기회 지역</span>
          </div>
        </section>
      </div>
      <details
        v-if="!allIndustries"
        class="industry-comparison"
      >
        <summary>동일 업종 지역 비교</summary>
        <div class="card-hd">
          <h3>동일 업종 지역 비교</h3>
          <span class="hd-unit">잠재수요 상위 {{ comparisonRows.length }}곳</span>
        </div>
        <div class="industry-table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">
                  지역
                </th><th scope="col">
                  잠재수요지수
                </th><th scope="col">
                  공급 점포
                </th><th scope="col">
                  카드매출 누계
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in comparisonRows"
                :key="row.code"
                :class="{ selected: selectedDongCode === row.code }"
              >
                <th scope="row">
                  <button
                    type="button"
                    :aria-pressed="selectedDongCode === row.code"
                    @click="selectDong(row.code)"
                  >
                    {{ row.label }}
                  </button>
                </th>
                <td>{{ formatNumber(row.demand) }}</td>
                <td>{{ formatNumber(row.stores, 0) }}개</td>
                <td>{{ salesInEok(row.sales) }}억원</td>
              </tr>
              <tr v-if="!comparisonRows.length">
                <td
                  colspan="4"
                  class="industry-empty"
                >
                  선택한 조건에 해당하는 지역이 없습니다.
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </details>
    </section>
  </div>
</template>

<script setup>
import { region as areaProfile } from '@/utils/region.mjs'
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { Bar, Scatter } from 'vue-chartjs'
import { Chart as ChartJS, CategoryScale, LinearScale, BarElement, PointElement, Tooltip, Legend } from 'chart.js'
import { useAssistantContext } from '@/assistant/context'
import { loadBoundaries, featureCentroid } from '@/utils/boundaries'
import { commerceBoundaryCode, escapeHtml, formatNumber, formatPeriod, scoreWidth, numberOrNull, requestCommerceData, distributionRowsForPeriod } from '@/utils/commerceDatamart.mjs'
import { commerceIndustryOptions, commerceIndustryRows, rankCommerceIndustry, summarizeCommerceIndustry, industryDemandColor, rankAllCommerceIndustries, commerceOpportunityColor, buildIndustryStoreCharts } from '@/utils/commerceIndustry.mjs'
import RegionPolygonMap from '@/components/map/RegionPolygonMap.vue'
import { commerceReportChart, reportMetric } from '../report.mjs'

ChartJS.register(CategoryScale, LinearScale, BarElement, PointElement, Tooltip, Legend)
const emit = defineEmits(['back-diagnosis'])
const diagnosisContext = ref('')
const props = defineProps({ bundle: { type: Object, required: true }, selection: { type: Object, default: null } })
const options = computed(() => commerceIndustryOptions(props.bundle))
const defaultIndustry = () => options.value.find(option => option.code === '478')?.code || options.value[0]?.code || ''
const industryCode = ref(defaultIndustry())
const scope = ref('ALL')
const search = ref('')
const majorCode = ref('ALL')
const selectedDongCode = ref(null)
const opportunitiesOnly = ref(false)
const allFeatures = shallowRef([])
const mapLoading = ref(true)
const mapError = ref('')
const baseDate = computed(() => formatPeriod(props.bundle.meta.period))
const allIndustries = computed(() => industryCode.value === 'ALL')
const selectedIndustry = computed(() => allIndustries.value ? { code: 'ALL', name: '전체 업종' } : options.value.find(option => option.code === industryCode.value))
const majors = computed(() => [...new Map(options.value.map(option => [option.majorCode, { code: option.majorCode, name: option.majorName }])).values()])
const siguns = computed(() => [...new Map(props.bundle.regions.map(region => [region.sgg_cd, { code: region.sgg_cd, name: region.sgg }])).values()])
const scopeName = computed(() => siguns.value.find(region => region.code === scope.value)?.name || `${areaProfile.name} 전체`)
const filteredOptions = computed(() => options.value.filter(option => (majorCode.value === 'ALL' || option.majorCode === majorCode.value) && `${option.code} ${option.name}`.toLocaleLowerCase('ko-KR').includes(search.value.trim().toLocaleLowerCase('ko-KR'))))
const selectedOutsideSearch = computed(() => selectedIndustry.value && !filteredOptions.value.some(option => option.code === industryCode.value))
const rows = computed(() => commerceIndustryRows(props.bundle, industryCode.value, scope.value))
const rowsByCode = computed(() => new Map(rows.value.map(row => [row.code, row])))
const scopeRegions = computed(() => props.bundle.regions.filter(region => scope.value === 'ALL' || region.sgg_cd === scope.value))
const scopeRegionsByCode = computed(() => new Map(scopeRegions.value.map(region => [region.code, region])))
const rankings = computed(() => allIndustries.value ? rankAllCommerceIndustries(rows.value, opportunitiesOnly.value) : rankCommerceIndustry(rows.value, opportunitiesOnly.value))
const summary = computed(() => summarizeCommerceIndustry(rows.value))
const focusSummary = computed(() => summarizeCommerceIndustry(selectedRow.value ? [selectedRow.value] : rows.value))
const selectedRow = computed(() => rowsByCode.value.get(selectedDongCode.value) || null)
const focusName = computed(() => selectedRow.value?.label || scopeName.value)
const focusOpportunities = computed(() => (selectedRow.value ? [selectedRow.value] : rows.value).flatMap(row => (row.opportunityIndustries || []).map(item => ({ ...item, dong: row.code, region: row.label }))))
const focusOpportunityIndustryCount = computed(() => new Set(focusOpportunities.value.map(row => row.code)).size)
const comparisonRows = computed(() => rankings.value.slice(0, 10))
const mapFeatures = computed(() => allFeatures.value.filter(feature => scopeRegionsByCode.value.has(feature.properties.adm_cd)))
const legendBands = computed(() => allIndustries.value ? [0, 1, 2].map(value => ({ label: String(value), color: commerceOpportunityColor(value) })) : [0, 20, 40, 60, 80].map(value => ({ label: String(value), color: industryDemandColor(value) })))
const mapStyles = computed(() => Object.fromEntries(mapFeatures.value.map(feature => {
	const row = rowsByCode.value.get(feature.properties.adm_cd)
	if (!row) return [feature.properties.adm_cd, { fillColor: '#253b4e', fillOpacity: .45, strokeColor: '#58728a', strokeWeight: .8, strokeOpacity: .5 }]
	const visible = !opportunitiesOnly.value || row.opportunity
	return [row.code, { fillColor: allIndustries.value ? commerceOpportunityColor(row.opportunityCount) : industryDemandColor(row.demand), fillOpacity: visible ? .82 : .12, strokeColor: row.opportunity ? '#fde047' : '#94b9d7', strokeWeight: row.opportunity ? 2 : .8, strokeOpacity: visible ? .9 : .2 }]
})))
const mapTips = computed(() => Object.fromEntries(scopeRegions.value.map(region => {
	const row = rowsByCode.value.get(region.code)
	const detail = row && allIndustries.value ? `기회 업종 ${row.opportunityCount}개 · 영업 점포 ${formatNumber(row.stores, 0)}개` : row ? `잠재수요지수 ${formatNumber(row.demand)} · 공급 ${formatNumber(row.stores, 0)}개${row.opportunity ? '<br><b style="color:#fde047">기회 지역</b>' : ''}` : '해당 업종 집계 없음'
	return [region.code, `<div style="padding:8px 12px;color:#e7eef6"><strong>${escapeHtml(`${region.sgg} ${region.name}`)}</strong><br>${escapeHtml(selectedIndustry.value?.name || '')}<br>${detail}</div>`]
})))
const mapLabels = computed(() => {
	const labelCodes = new Set(scope.value === 'ALL' ? rankings.value.slice(0, 5).map(row => row.code) : rows.value.map(row => row.code))
	if (selectedDongCode.value) labelCodes.add(selectedDongCode.value)
	return mapFeatures.value.filter(feature => labelCodes.has(feature.properties.adm_cd)).map(feature => {
		const row = rowsByCode.value.get(feature.properties.adm_cd)
		if (!row) return null
		if (opportunitiesOnly.value && !row.opportunity) return null
		const point = featureCentroid(feature)
		return point && { ...point, html: `${escapeHtml(row.name)}<br><b style="color:#71e4ff">${allIndustries.value ? `${row.opportunityCount}개` : formatNumber(row.demand)}</b>` }
	}).filter(Boolean)
})
const selectedRawIndustry = computed(() => props.bundle.industries.find(row => String(row.mois_dong_cd) === selectedDongCode.value && String(row.ksic_sclsf_cd) === industryCode.value && String(row.crtr_ym) === props.bundle.meta.period))
const selectedSalesVariation = computed(() => numberOrNull(selectedRawIndustry.value?.crcd_use_amt_flctn_cfc))
const averagePayment = computed(() => selectedRow.value?.transactions > 0 && selectedRow.value?.sales !== null ? selectedRow.value.sales / selectedRow.value.transactions : null)
const scatterRows = computed(() => rankings.value.filter(row => row.stores !== null && row.demand !== null))
const scatterData = computed(() => ({ datasets: [{
 label: '행정동', data: scatterRows.value.map(row => ({ x: row.stores, y: row.demand, code: row.code, label: row.label })),
 pointBackgroundColor: scatterRows.value.map(row => row.opportunity ? '#fbbf24' : '#38c4f0'),
 pointBorderColor: scatterRows.value.map(row => row.code === selectedDongCode.value ? '#fff' : 'transparent'),
 pointBorderWidth: 2, pointRadius: scatterRows.value.map(row => row.code === selectedDongCode.value ? 8 : 4),
}] }))
const scatterOptions = {
 responsive: true, maintainAspectRatio: false,
 onClick: (_event, elements) => { if (elements.length) selectDong(scatterRows.value[elements[0].index].code) },
 plugins: { legend: { display: false }, tooltip: { titleFont: { size: 13 }, bodyFont: { size: 13 }, callbacks: { label: ctx => `${ctx.raw.label}: 공급 ${formatNumber(ctx.raw.x, 0)}개 · 잠재수요 ${formatNumber(ctx.raw.y)}` } } },
 scales: {
  x: { title: { display: true, text: '동일 업종 공급 점포 수', color: '#8ea6bf', font: { size: 13 } }, ticks: { color: '#8ea6bf', maxTicksLimit: 5, font: { size: 13 }, precision: 0, callback: value => formatNumber(value, 0) }, grid: { color: '#1b3550' } },
  y: { title: { display: true, text: '잠재수요지수', color: '#8ea6bf', font: { size: 13 } }, ticks: { color: '#8ea6bf', font: { size: 13 }, callback: value => formatNumber(value) }, grid: { color: '#1b3550' } },
 },
}
const salesInEok = value => formatNumber(value === null ? null : value / 1e8)
const statisticsRows = shallowRef([]), statisticsLoading = ref(false), statisticsError = ref('')
const storeCharts = computed(() => buildIndustryStoreCharts(statisticsRows.value, allIndustries.value))
const storePanels = computed(() => [{ key: 'openClose', title: '연도별 개업·폐업', chart: storeCharts.value.openClose }, { key: 'duration', title: '영업기간별 점포 현황', chart: storeCharts.value.duration }])
const hasChartData = chart => chart.data.datasets.some(dataset => dataset.data.some(value => value !== null && Number.isFinite(value)))
const storeChartOptions = {
 responsive: true, maintainAspectRatio: false,
 plugins: { legend: { position: 'bottom', labels: { color: '#9fbed2', boxWidth: 10, font: { size: 13 } } } },
 scales: { x: { ticks: { color: '#8baec5', font: { size: 13 } }, grid: { display: false } }, y: { beginAtZero: true, ticks: { color: '#8baec5', precision: 0, font: { size: 13 } }, grid: { color: '#1b3550' } } },
}
let statisticsController
async function loadStatistics() {
 statisticsController?.abort()
 const request = new AbortController(); statisticsController = request
 const period = props.bundle.meta.period
 statisticsRows.value = []; statisticsLoading.value = true; statisticsError.value = ''
 const params = { period, dong: selectedDongCode.value, sigun: selectedDongCode.value || scope.value === 'ALL' ? null : scope.value }
 try {
  const payload = await requestCommerceData(allIndustries.value ? 'commerce/distributions' : 'commerce/industry-stats', {
   signal: request.signal, params: { ...params, ...(allIndustries.value ? { aggregate: true } : { ksic: industryCode.value }) },
  })
  const result = distributionRowsForPeriod(payload, period)
  if (!request.signal.aborted) statisticsRows.value = result
 } catch (error) {
  if (!request.signal.aborted) statisticsError.value = error.message || '자료를 불러오지 못했습니다.'
 } finally { if (!request.signal.aborted) statisticsLoading.value = false }
}
watch(() => [industryCode.value, scope.value, selectedDongCode.value, props.bundle], loadStatistics, { immediate: true })

function selectOpportunity(item) { industryCode.value = item.code; selectedDongCode.value = item.dong; diagnosisContext.value = ''; search.value = ''; majorCode.value = 'ALL' }
function changeScope(value) { scope.value = value; selectedDongCode.value = null }
function changeIndustry(value) { industryCode.value = value; selectedDongCode.value = null; diagnosisContext.value = '' }
function clearHiddenSelection() { if (opportunitiesOnly.value && !selectedRow.value?.opportunity) selectedDongCode.value = null }
function selectDong(code) {
	if (!rowsByCode.value.has(code)) return
	if (opportunitiesOnly.value && !rowsByCode.value.get(code).opportunity) opportunitiesOnly.value = false
	selectedDongCode.value = selectedDongCode.value === code ? null : code
}
function reset() { diagnosisContext.value = ''; scope.value = 'ALL'; industryCode.value = defaultIndustry(); selectedDongCode.value = null; opportunitiesOnly.value = false; search.value = ''; majorCode.value = 'ALL' }
watch(() => props.selection, selection => {
	if (!selection || !options.value.some(option => option.code === selection.ksic)) return
	industryCode.value = selection.ksic
	const region = props.bundle.regions.find(row => row.code === selection.dong)
	const selectedScope = props.bundle.regions.some(row => row.sgg_cd === selection.scope) ? selection.scope : 'ALL'
	scope.value = region?.sgg_cd || selectedScope
	diagnosisContext.value = region ? `${region.sgg} ${region.name}` : scope.value === 'ALL' ? `${areaProfile.name} 전체` : props.bundle.regions.find(row => row.sgg_cd === scope.value).sgg
	selectedDongCode.value = region?.code || null
	search.value = ''; majorCode.value = 'ALL'; opportunitiesOnly.value = false
}, { immediate: true })

let alive = true
async function loadMap() {
	mapLoading.value = true; mapError.value = ''
	try {
		const data = await loadBoundaries()
		if (!alive) return
		allFeatures.value = (data.features || []).map(feature => ({ ...feature, properties: { ...feature.properties, adm_cd: commerceBoundaryCode(feature) } }))
		if (!allFeatures.value.length) throw new Error('행정동 지도를 불러오지 못했습니다.')
	} catch (error) {
		if (alive) mapError.value = error.message || '지도를 불러오지 못했습니다.'
	} finally { if (alive) mapLoading.value = false }
}
onMounted(loadMap)
onBeforeUnmount(() => { alive = false; statisticsController?.abort() })

function buildReport() {
	if (statisticsLoading.value) throw new Error('선택 업종의 통계를 불러오는 중입니다. 잠시 후 다시 시도해 주세요.')
	if (statisticsError.value) throw new Error('선택 업종 현황에서 자료를 다시 불러온 뒤 출력해 주세요.')
	const all = allIndustries.value, stats = focusSummary.value, selected = selectedRow.value
	const name = all ? '전체 업종' : selectedIndustry.value?.name + ' (' + industryCode.value + ')'
	const storeLabel = all ? '영업 점포' : '동일 업종 공급 점포'
	const rankingTitle = all ? '지역별 기회 업종 수' : '업종별 잠재수요 순위'
	const invoice = (label, amount) => reportMetric(label, amount == null ? null : amount / 1e8, '억원')
	const summary = [
		reportMetric(storeLabel, stats.stores, '개', 0),
		all ? reportMetric('기회 업종', focusOpportunityIndustryCount.value, '개', 0) : reportMetric('평균 잠재수요지수', stats.demand, '점'),
		reportMetric('기회 지역', stats.opportunityCount, '곳', 0), invoice('카드매출 누계', stats.sales),
	]
	const selectedMetrics = selected ? [
		all ? reportMetric('기회 업종 수', selected.opportunityCount, '개', 0) : reportMetric('잠재수요지수', selected.demand, '점'),
		reportMetric(storeLabel, selected.stores, '개', 0), invoice('카드매출 누계', selected.sales),
		reportMetric('카드결제 건수', selected.transactions, '건', 0), reportMetric('건당 결제금액', averagePayment.value, '원', 0),
		...(all ? [] : [reportMetric('매출 변동계수', selectedSalesVariation.value, '')]),
	] : []
	const top = comparisonRows.value
	const rankTable = all ? {
		headers: ['순위', '지역', '기회 업종 수', '기회 업종'],
		rows: top.map((row, i) => [i + 1, row.label, row.opportunityCount, row.opportunityIndustries.map(item => item.name).join(' · ') || '—']),
	} : {
		headers: ['순위', '지역', '잠재수요지수', '공급 점포(개)', '카드매출 누계(억원)'],
		rows: top.map((row, i) => [i + 1, row.label, formatNumber(row.demand), formatNumber(row.stores, 0), salesInEok(row.sales)]),
	}
	const charts = storePanels.value.filter(panel => hasChartData(panel.chart))
		.map(panel => commerceReportChart(panel.title, panel.chart.data, '개'))
	return {
		title: '상권 업종 맞춤 탐색 보고서', subtitle: name + ' · ' + focusName.value,
		conditions: [
			{ label: '선택 업종', value: name }, { label: '기준 시점', value: baseDate.value },
			{ label: '선택 지역', value: focusName.value }, { label: '순위 범위', value: scopeName.value },
			{ label: '지도·순위 필터', value: opportunitiesOnly.value ? '기회 지역만' : '전체 지역' },
		],
		sections: [
			{ title: '선택 업종 현황', description: name + ' · ' + focusName.value, metrics: summary,
				tables: selected ? [{ title: selected.label + ' 상세', headers: ['지표', '값'], rows: selectedMetrics.map(item => [item.label, item.value]) }] : [] },
			{ title: rankingTitle, description: scopeName.value + ' · 대상 ' + rankings.value.length + '곳',
				tables: [{ title: '상위 ' + top.length + '곳', ...rankTable }] },
			{ title: '개업·폐업과 영업기간', description: focusName.value, charts,
				notes: charts.length ? [] : ['선택한 지역·업종의 점포 집계 자료가 없습니다.'] },
			{ title: '지표 정의와 자료', tables: [{ headers: ['항목', '산출 기준'], rows: [
				['자료', areaProfile.name + ' 상권 활력 데이터마트 · ' + baseDate.value],
				['기회 지역', '데이터마트에서 해당 업종을 기회 업종으로 분류한 행정동입니다.'],
				['공급 점포', '선택 지역의 기준 시점 영업 점포 수입니다. 개별 업종을 선택하면 동일 업종의 점포 수를 집계합니다.'],
				['카드매출 누계', '분석기간 카드 이용 금액을 합산하여 억원 단위로 표시합니다.'],
			] }] },
		],
	}
}
defineExpose({ buildReport })

useAssistantContext('commerce', () => ({
	service: 'commerce', title: '업종 맞춤 탐색', route: '/visual/commerce',
	contextLabel: `업종 맞춤 탐색 · ${selectedIndustry.value?.name || ''} · ${focusName.value} · ${baseDate.value}`,
	dataMode: 'datamart', dataNote: allIndustries.value ? '전체 업종의 기회 지역과 점포·카드매출' : '선택 업종의 지역별 잠재수요와 공급 점포·카드매출',
	suggestedQuestions: ['이 업종의 기회 지역을 비교해줘', '선택 지역의 잠재수요와 공급 점포를 설명해줘', '현재 업종의 매출 규모를 비교해줘'],
	sections: [{
		id: 'industry-conditions', label: '업종 탐색 조건', scope: scopeName.value, period: baseDate.value,
		items: [{ label: '선택 업종', value: allIndustries.value ? '전체 업종' : `${selectedIndustry.value?.name || ''} (${industryCode.value})` }, { label: '지도·순위 필터', value: opportunitiesOnly.value ? '기회 지역만' : '전체 지역' }],
	}, {
		id: 'industry-summary', label: '업종 현황', scope: focusName.value, period: baseDate.value,
		items: [{ label: '기회 지역 수', value: focusSummary.value.opportunityCount, unit: '곳' }, { label: '공급 점포 수', value: focusSummary.value.stores ?? '미제공', unit: '개' }, { label: '카드매출 분석기간 누계', value: focusSummary.value.sales ?? '미제공', unit: '원' }],
	}, {
		id: 'industry-ranking', label: allIndustries.value ? '지역별 기회 업종 수' : '업종별 잠재수요 순위', scope: scopeName.value, period: baseDate.value,
		items: rankings.value.slice(0, 10).map((row, index) => ({ label: `${index + 1}위 ${row.label}${row.opportunity ? ' · 기회' : ''}`, value: allIndustries.value ? row.opportunityCount : row.demand, unit: allIndustries.value ? '개' : '점' })),
	}, ...storePanels.value.map(panel => ({
		id: `industry-${panel.key}`, label: panel.title, scope: focusName.value, period: baseDate.value,
		items: statisticsLoading.value || statisticsError.value ? [] : panel.chart.data.datasets.flatMap(dataset => panel.chart.data.labels.map((label, index) => ({ label: `${dataset.label} ${label}`, value: dataset.data[index] ?? '집계 자료 없음', unit: '개' }))),
	})), ...(selectedRow.value ? [{
		id: 'industry-selected', label: '선택 지역 업종 상세', scope: focusName.value, period: baseDate.value,
		items: [{ label: allIndustries.value ? '기회 업종 수' : '잠재수요지수', value: allIndustries.value ? selectedRow.value.opportunityCount : selectedRow.value.demand ?? '미제공', unit: allIndustries.value ? '개' : '점' }, { label: '공급 점포', value: selectedRow.value.stores ?? '미제공', unit: '개' }, { label: '카드매출 분석기간 누계', value: selectedRow.value.sales ?? '미제공', unit: '원' }, { label: '카드결제 건수', value: selectedRow.value.transactions ?? '미제공', unit: '건' }, { label: '기회 지역', value: selectedRow.value.opportunity ? '해당' : '미해당' }],
	}] : [])],
}), () => ({ selectedMenu: '상권 활력 분석', route: '/visual/commerce', selectedAreaName: focusName.value }))
</script>

<style lang="scss">
.commerce-industry {
 .industry-search-results { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; color: var(--dash-muted); font-size: 13px; margin-top: 10px; }
 .industry-store-chart { height: 220px; position: relative; }
 .industry-opportunity-list { max-height: 240px; overflow-y: auto; }
 .industry-opportunity-list button { display: flex; justify-content: space-between; align-items: center; gap: 12px; width: 100%; background: transparent; border: 0; border-bottom: 1px solid var(--dash-line); color: var(--dash-text); padding: 9px 0; text-align: left; font-size: 13px; }
 .industry-opportunity-list small { display: block; color: var(--dash-muted); }

 .industry-context { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; padding: 10px 14px; border: 1px solid var(--dash-control-line); border-radius: 8px; background: var(--dash-selected); color: var(--dash-control-text); font-size: 13px; } .industry-context b { color: var(--dash-cyan); }
 .industry-overview > .industry-kpis { grid-template-columns: repeat(4, minmax(0, 1fr)); }
 .industry-charts { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px; margin-top: 12px; }
 .industry-chart-panel { min-width: 0; } .industry-chart-panel h4 { margin: 0 0 6px; color: var(--dash-text); font-size: var(--dash-font-section); font-weight: 600; line-height: 1.5; }
 .industry-chart-empty { display: grid; place-items: center; min-height: 220px; color: var(--dash-muted); font-size: 13px; } .industry-scatter { position: relative; height: 220px; min-width: 0; }
 .scatter-key { display: flex; justify-content: center; gap: 15px; color: var(--dash-muted); font-size: 13px; margin-top: 8px; } .scatter-key span { display: flex; align-items: center; gap: 4px; } .scatter-key i { width: 7px; height: 7px; border-radius: 50%; background: #38c4f0; } .scatter-key .opportunity { background: #fbbf24; }
 .industry-comparison { margin-top: 15px; } .industry-comparison summary { color: var(--dash-muted); font-size: 13px; cursor: pointer; padding: 8px 0; } .industry-comparison[open] > .card-hd { margin-top: 12px; }

	display: flex; flex-direction: column; gap: 12px;
	select, input[type=search] { width: 100%; min-width: 0; background: var(--dash-panel-alt); color: var(--dash-text); border: 1px solid var(--dash-control-line); border-radius: 7px; padding: 8px 10px; font-size: var(--dash-font-body); line-height: 1.5; }
	.industry-controls { display: flex; align-items: center; gap: 10px; label { margin: 0; color: var(--dash-muted); } select { width: 170px; } .industry-period { margin-left: auto; color: var(--dash-muted); font-size: 13px; } }
	.industry-current { color: var(--dash-cyan); font-size: var(--dash-font-body); font-weight: 600; }
	.industry-button { flex-shrink: 0; border: 1px solid var(--dash-control-line); background: var(--dash-selected); color: var(--dash-control-text); border-radius: 7px; padding: 7px 12px; font-size: var(--dash-font-body); font-weight: 500; }
	.industry-workspace { display: grid; grid-template-columns: minmax(0, 1fr) 470px; gap: 14px; align-items: start; }
	.industry-map-column { min-width: 0; display: flex; flex-direction: column; gap: 12px; }
	.industry-map-card { display: flex; flex-direction: column; .region-polygon-map { height: 770px; min-height: 0; overflow: hidden; border-radius: 10px; } }
	.industry-map-heading { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin: 0 0 12px; color: var(--dash-cyan); label { display: flex; align-items: center; gap: 5px; margin: 0; font-size: 13px; color: var(--dash-control-text); cursor: pointer; } input { accent-color: var(--dash-cyan); } }
	.industry-map-state { display: grid; place-content: center; gap: 12px; flex: 1; text-align: center; min-height: 350px; color: var(--dash-muted); }
	.industry-chip { color: var(--dash-text); background: var(--dash-selected); border: 1px solid var(--dash-control-line); border-radius: 12px; padding: 2px 9px; font-size: 13px; }
	.industry-analysis-panel { min-width: 0; display: flex; flex-direction: column; gap: 12px; max-height: 1060px; overflow-y: auto; padding-right: 4px; }
	.industry-field-label { display: block; color: var(--dash-muted); font-size: 13px; margin: 0 0 5px; }
	.industry-select-row { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 10px; > div { min-width: 0; } }
	.industry-kpis, .industry-detail-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 0; > div { min-width: 0; background: var(--dash-panel-alt); border: 1px solid var(--dash-line); border-radius: 9px; padding: 9px 10px; } span, dt { display: block; color: var(--dash-muted); font-size: var(--dash-font-body); font-weight: 400; line-height: 1.5; } strong, dd { display: block; margin: 4px 0 0; color: var(--dash-text); font-size: 24px; font-weight: 700; overflow-wrap: anywhere; line-height: 1.35; } small { font-size: 13px; color: var(--dash-muted); margin-left: 3px; } }
	.industry-rank-list { max-height: 330px; overflow: auto; }
	.industry-rank-row { display: grid; grid-template-columns: 22px minmax(0, 1fr) 60px 44px; width: 100%; align-items: center; gap: 8px; padding: 9px 2px; border: 0; border-bottom: 1px solid var(--dash-line); background: transparent; color: var(--dash-text); text-align: left; font-size: var(--dash-font-body); line-height: 1.5; > strong { text-align: right; font-size: var(--dash-font-body); color: var(--dash-cyan); font-weight: 600; } &:hover, &.selected { background: var(--dash-selected); } &.selected { outline: 1px solid var(--dash-cyan); outline-offset: -1px; } }
	.industry-rank-number { color: var(--dash-muted); font-weight: 600; }
	.industry-rank-row.all-industries { grid-template-columns: 22px minmax(0, 1fr) 44px; }
	.industry-rank-name { overflow-wrap: anywhere; small { display: block; margin-top: 3px; color: var(--dash-muted); font-size: 13px; } em { margin-left: 4px; font-style: normal; color: #86efac; background: #14532d66; padding: 1px 5px; border-radius: 4px; } }
	.industry-rank-track { height: 5px; background: var(--dash-selected); border-radius: 3px; i { display: block; height: 100%; border-radius: 3px; background: var(--dash-cyan); } }
	.industry-detail h4 { color: var(--dash-text); font-size: var(--dash-font-section); font-weight: 600; line-height: 1.6; }
	.industry-detail-name { color: var(--dash-muted); font-size: var(--dash-font-body); margin: 3px 0 12px; }
	.industry-opportunity { font-size: 13px; color: #86efac; background: #14532d66; border-radius: 10px; padding: 3px 7px; white-space: nowrap; }
	.industry-clear { color: var(--dash-cyan); font-size: 13px; border: 0; background: none; padding: 3px; }
	.industry-empty { padding: 14px 0; color: var(--dash-muted); font-size: 13px; }
	.industry-legend { position: absolute; left: 14px; bottom: 14px; width: 180px; padding: 9px 11px; border: 1px solid var(--dash-control-line); border-radius: 9px; background: var(--dash-panel-alt); color: var(--dash-control-text); font-size: 13px; > strong { display: block; margin-bottom: 6px; font-size: var(--dash-font-body); font-weight: 600; } }
	.industry-scale { display: flex; height: 8px; i { flex: 1; } }
	.industry-ticks { display: flex; justify-content: space-between; margin-top: 3px; color: var(--dash-muted); }
	.industry-opportunity-key { display: flex; gap: 5px; align-items: center; margin-top: 6px; i { width: 10px; height: 10px; border: 2px solid #fde047; } }
	.industry-table-scroll { overflow-x: auto; }
	table { width: 100%; border-collapse: collapse; font-size: var(--dash-font-body); color: var(--dash-control-text); th, td { padding: 10px 8px; border-bottom: 1px solid var(--dash-line); text-align: right; white-space: nowrap; } th:first-child { text-align: left; } thead th { color: var(--dash-muted); font-weight: 600; } tbody th { font-weight: 500; } button { background: none; color: inherit; border: 0; padding: 0; text-align: left; } tr.selected { background: var(--dash-selected); color: var(--dash-cyan); } }
}
@media (max-width: 1300px) { .commerce-industry .industry-workspace { grid-template-columns: minmax(0, 1fr) 410px; } }
@media (max-width: 1100px) { .commerce-industry { .industry-charts { grid-template-columns: 1fr; } .industry-workspace { grid-template-columns: 1fr; } .industry-analysis-panel { max-height: none; overflow: visible; padding-right: 0; } .industry-map-card { height: 540px; min-height: 540px; .region-polygon-map { flex: 1; height: auto; } } } }
@media (max-width: 600px) { .commerce-industry { .industry-overview > .industry-kpis { grid-template-columns: 1fr 1fr; } .industry-controls { flex-wrap: wrap; .industry-current { flex-basis: calc(100% - 100px); font-size: var(--dash-font-body); font-weight: 600; } .industry-period { margin-left: 0; } .industry-button { margin-left: auto; font-size: var(--dash-font-body); font-weight: 500; } } .industry-select-row { grid-template-columns: 1fr; } .industry-map-card { height: 470px; min-height: 470px; } .industry-rank-row { grid-template-columns: 20px minmax(0, 1fr) 40px 44px; gap: 6px; } } }
@media (min-width: 1280px) { .assistant-docked .commerce-industry { .industry-workspace { grid-template-columns: minmax(0, 1fr) clamp(340px, 27vw, 390px); } .industry-rank-row { grid-template-columns: 20px minmax(0, 1fr) 34px 42px; gap: 5px; } } }
</style>
