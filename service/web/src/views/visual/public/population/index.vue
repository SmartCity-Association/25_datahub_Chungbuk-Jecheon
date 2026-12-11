<template>
  <dashboard-layout
    id="population"
    class="population-page"
    :title="`${region.name} 소멸위험 원인진단 분석`"
  >
    <template #actions>
      <dashboard-help service="population" />
      <button
        type="button"
        class="assistant-context-button"
        @click="openAssistant('현재 화면을 설명해줘')"
      >
        현재 화면 설명
      </button>
      <details class="population-score-help">
        <summary>ⓘ 점수 해설</summary>
        <div>
          <strong>소멸위험점수</strong><p>0~100점으로 표시하며, 점수가 높을수록 소멸위험이 높습니다.</p><ul>
            <li
              v-for="band in riskBands"
              :key="band.key"
            >
              <span :style="{ color: band.color }">{{ band.label }}</span> {{ band.range }}점
            </li>
          </ul><p>위험 요인은 점수를 높이고, 방어 요인은 점수를 낮추는 방향의 기여도를 나타냅니다.</p>
        </div>
      </details>
      <template v-if="mapMode === 'index'">
        <button
          type="button"
          class="assistant-context-button"
          @click="methodOpen = true"
        >
          ⓘ 분석 방법
        </button>
        <span class="map-region-chip">기준 {{ mapPeriod }}</span>
      </template>
      <population-welfare-method v-model="methodOpen" />
      <span class="population-badge">행정용</span>
      <div class="population-year">
        <label for="pop-year">기준연도</label>
        <select
          id="pop-year"
          :value="year"
          @change="onYearChange($event.target.value)"
        >
          <option
            v-for="y in years"
            :key="y"
            :value="y"
          >
            {{ y }}년
          </option>
        </select>
      </div>
    </template>
    <data-freshness
      v-if="payload && !isLoading && !loadError"
      :meta="payload.meta"
      :period="`${year}년`"
    >
      <template #actions>
        <dashboard-report-button
          service="population"
          :get-report="buildReport"
        />
      </template>
    </data-freshness>
    <div class="population-wrap">
      <div
        v-if="isLoading"
        class="sk-loading"
        role="status"
      >
        <span
          class="spinner-border"
          aria-hidden="true"
        />
        <p>인구소멸 분석과 행정동 경계를 불러오는 중입니다…</p>
      </div>
      <div
        v-else-if="loadError"
        class="sk-error"
        role="alert"
      >
        <p>{{ loadError }}</p>
        <a
          v-if="authRequired"
          class="assistant-context-button"
          href="/api/auth/login"
        >관리자 로그인</a>
        <button
          type="button"
          class="assistant-context-button"
          @click="loadData"
        >
          다시 조회
        </button>
      </div>
      <boundary-overview v-if="loadError && !authRequired" />
      <div
        v-if="payload"
        v-show="!isLoading && !loadError"
        class="main-grid"
      >
        <section
          class="map-card"
          aria-label="소멸위험 및 고령인구 분석 지도"
        >
          <div class="map-card-heading">
            <div
              class="population-map-tabs"
              role="group"
              aria-label="지도 선택"
            >
              <button
                type="button"
                :aria-pressed="mapMode === 'risk'"
                @click="chooseMap('risk')"
              >
                소멸위험점수 지도
              </button>
              <button
                type="button"
                :aria-pressed="mapMode !== 'risk'"
                :disabled="!hasWelfareGrid(year)"
                :title="!hasWelfareGrid(year) ? '2024년과 2025년 자료를 볼 수 있습니다.' : undefined"
                @click="chooseMap(year === welfareIndexYear ? lastWelfareMode : 'grid')"
              >
                고령인구 복지 취약 지도
              </button>
            </div>
            <span class="map-region-chip">📍 {{ selectedSigun || region.name }} · {{ mapPeriod }}</span>
          </div>
          <region-polygon-map
            v-if="mapMode === 'risk'"
            :features="mapFeatures"
            :style-by-code="styleByCode"
            :tip-by-code="tipByCode"
            :overlays="mapOverlays"
            :selected-code="selectedEmdCode"
            :dark="true"
            height="100%"
            @select="onMapSelect"
          >
            <div class="map-scope-crumb">
              <button
                v-if="selectedSigun"
                type="button"
                class="btn-back"
                @click="backToProvince"
              >
                ← {{ region.shortName }} 전체
              </button>
              <strong>{{ selectedSigun || region.name }}</strong><span>{{ panel.rows.length }}개 {{ selectedSigun ? '읍면동' : region.districtLabel }}</span>
            </div>
            <div class="map-legend">
              <div class="lg-title">
                소멸위험점수
              </div>
              <div
                v-for="b in riskBands"
                :key="b.key"
                class="lg-item"
              >
                <span
                  class="lg-swatch"
                  :style="{ background: b.color }"
                />
                <span class="lg-label">{{ b.label }} ({{ b.range }})</span>
              </div>
            </div>
          </region-polygon-map>
          <div
            v-else
            class="welfare-map-frame"
          >
            <population-welfare-map
              ref="welfareMap"
              :mode="mapMode"
              :year="year"
              :features="allFeatures"
              :district-features="sigunBoundaries.features"
              :rows="welfareRows"
              :selected-sigun="selectedSigun"
              :selected-code="selectedEmdCode"
              :load-grid="fetchWelfareGrid"
              @select="onWelfareMapSelect"
              @reset="backToProvince"
            >
              <div
                class="welfare-map-switch"
                role="group"
                aria-label="고령인구 지도 선택"
              >
                <button
                  type="button"
                  :aria-pressed="mapMode === 'index'"
                  :disabled="year !== welfareIndexYear"
                  :title="year !== welfareIndexYear ? '2025년 12월 기준 자료입니다.' : undefined"
                  @click="chooseMap('index')"
                >
                  고령인구 복지 취약성 지수
                </button>
                <button
                  type="button"
                  :aria-pressed="mapMode === 'grid'"
                  @click="chooseMap('grid')"
                >
                  고령 생활인구(격자)
                </button>
              </div>
            </population-welfare-map>
            <div
              v-if="mapMode === 'index' && (welfareMapLoading || welfareMapError || !welfareRows.length)"
              class="welfare-map-notice"
              role="status"
            >
              {{ welfareMapLoading ? '복지취약지수를 불러오는 중입니다.' : welfareMapError || '이 시점에 조회된 복지취약지수가 없습니다.' }}
              <button
                v-if="welfareMapError"
                type="button"
                class="btn-back"
                @click="mapRetry++"
              >
                다시 조회
              </button>
            </div>
          </div>
          <p class="map-instruction">
            {{ selectedSigun || mapMode !== 'risk' ? '읍면동을 선택하면 상세 분석이 표시됩니다.' : `${region.districtLabel}을 선택하면 읍면동 지도와 상세 분석이 표시됩니다.` }}
          </p>
        </section>

        <aside
          class="side-col"
          aria-label="소멸위험 분석 결과"
          tabindex="0"
        >
          <div class="analysis-scope">
            <span
              class="scope-pin"
              aria-hidden="true"
            ><i class="mdi mdi-map-marker-outline" /></span><strong>{{ panel.scopeLabel }}</strong><span>{{ year }}년 기준</span>
          </div>
          <section class="sk-card">
            <div class="card-hd">
              <div class="hd-left">
                <h3>종합 현황</h3>
              </div>
              <span class="hd-unit">{{ year }}년 기준</span>
            </div>
            <div class="kpi-grid">
              <div
                v-for="k in panel.kpi"
                :key="k.lbl"
                class="kpi"
                :class="k.cls"
              >
                <span class="kpi-lbl">{{ k.lbl }}</span>
                <b
                  class="kpi-val"
                  :style="k.color ? { color: k.color } : null"
                >{{ k.val }}</b>
                <span
                  v-if="k.sub"
                  class="kpi-sub"
                >{{ k.sub }}</span>
              </div>
            </div>
          </section>
          <section class="sk-card">
            <div class="card-hd">
              <div class="hd-left">
                <h3>위험 단계 분포</h3>
              </div>
              <span class="hd-unit">{{ panel.scopeLabel }}</span>
            </div>
            <div class="dist-row">
              <div
                v-for="d in panel.dist"
                :key="d.key"
                class="dist-cell"
                :style="{ '--risk-color': d.color }"
              >
                <b>{{ d.count }}</b>
                <span>{{ d.label }}</span>
              </div>
            </div>
          </section>
          <section class="sk-card compare-card">
            <div class="card-hd">
              <div class="hd-left">
                <h3>{{ panel.listTitle }}</h3>
              </div>
              <span class="hd-unit">위험도 높은 순</span>
            </div>
            <div class="cmp-list">
              <div class="cmp-row avg">
                <span class="cmp-name">{{ selectedSigun ? `${selectedSigun} 평균` : `${region.shortName} 평균` }}</span>
                <div class="cmp-track">
                  <span
                    class="cmp-fill"
                    :style="{ width: panel.avg + '%', background: '#7ceaff' }"
                  />
                </div>
                <span class="cmp-score">{{ displayNumber(panel.avg) }}</span>
              </div>
              <button
                v-for="row in panel.rows"
                :key="row.code || row.name"
                type="button"
                class="cmp-row"
                :class="{ active: selectedSigun ? row.code === selectedEmdCode : row.name === selectedSigun }"
                :aria-pressed="selectedSigun ? row.code === selectedEmdCode : row.name === selectedSigun"
                :aria-label="`${row.name} 소멸위험점수 ${displayNumber(row.score)}점`"
                @click="onRowClick(row)"
              >
                <span class="cmp-name">{{ row.name }}</span>
                <span class="cmp-track"><span
                  class="cmp-fill"
                  :style="{ width: row.score + '%', background: riskColor(row.score) }"
                /></span>
                <span
                  class="cmp-score"
                  :style="{ color: riskColor(row.score) }"
                >{{ displayNumber(row.score) }}</span>
              </button>
            </div>
          </section>
          <population-detail
            class="sk-card"
            :snapshot="snapshot"
            :record="selectedRecord"
            :cluster="selectedCluster"
            :clusters="visibleClusters"
            :all-clusters="selectedSigun ? payload.dongClusters : payload.sigunClusters"
            :siguns="payload.siguns || []"
            :history="history"
            :province-history="provinceHistory"
            :sigun-history="sigunHistory"
            :history-loading="historyLoading"
            :history-error="historyError"
            :sigun="selectedSigun"
            :emd="selectedEmd"
            :year="year"
            :welfare-detail="welfareDetail"
            :welfare-loading="welfareDetailLoading"
            :welfare-error="welfareDetailError"
            @welfare-active="welfareDetailActive = $event"
            @welfare-retry="detailRetry++"
            @tab-change="selectedDetailTab = $event"
          />
        </aside>
      </div>
      <p
        v-if="payload && !isLoading && !loadError && mapMode !== 'risk'"
        class="welfare-source"
      >
        {{ mapMode === 'index'
          ? '읍면동별 고령인구와 복지·의료·교통 접근 지표로 상대적 취약도를 5등급으로 표시합니다.'
          : '50m 격자의 65세 이상 시간대별 생활인구를 해당 연도의 총시간으로 나눈 연평균 추정치입니다.' }}
      </p>
    </div>
  </dashboard-layout>
</template>

<script setup>
import { ref, shallowRef, computed, watch, nextTick, onMounted, onActivated, onDeactivated, onBeforeUnmount } from 'vue'
import { reportDashboardReady } from '@/utils/dashboardEvents.mjs'
import { useAssistantContext, openAssistant } from '@/assistant/context'
import { hasWelfareGrid, welfareIndexYear } from '@/utils/populationWelfareMap.mjs'
import BoundaryOverview from '@/components/map/BoundaryOverview.vue'
import { region, provinceLabel } from '@/utils/region.mjs'
import { loadSigunBoundaries, loadBoundaries, dongName, sigunName, featureCentroid } from '@/utils/boundaries'
import { RISK_BANDS, riskColor, normalizePopulation, snapshotOf, regionKey, factorsOf, escapeHtml, fetchPopulation, displayNumber, annualChange, numeric, welfareDongCode } from '@/utils/populationDatamart.mjs'
import DashboardLayout from '@/components/layout/DashboardLayout.vue'
import DataFreshness from '@/components/visual/DataFreshness.vue'
import DashboardReportButton from '@/components/visual/DashboardReportButton.vue'
import DashboardHelp from '@/components/visual/DashboardHelp.vue'
import RegionPolygonMap from '@/components/map/RegionPolygonMap.vue'
import PopulationDetail from './components/PopulationDetail.vue'
import PopulationWelfareMap from './components/PopulationWelfareMap.vue'
import PopulationWelfareMethod from './components/PopulationWelfareMethod.vue'
import { populationReport } from './populationReport.mjs'

const sigunBoundaries = shallowRef({ features: [] })
const riskBands = RISK_BANDS
const allFeatures = shallowRef([])
const payload = shallowRef(null)
const isLoading = ref(true)
const loadError = ref('')
const authRequired = ref(false)
const year = ref(null)
const years = ref([])
const selectedSigun = ref(null)
const selectedEmdCode = ref(null)
const mapMode = ref('risk')
const lastWelfareMode = ref('index')
const selectedDetailTab = ref('factors')
const welfareMap = ref(null)
const methodOpen = ref(false)
const mapPeriod = computed(() => mapMode.value === 'index' ? `${year.value}년 12월` : `${year.value}년${mapMode.value === 'grid' ? ' 연평균' : ''}`)
const welfareRows = shallowRef([])
const welfareMapLoading = ref(false), welfareMapError = ref(''), mapRetry = ref(0)
const welfareDetail = shallowRef(null)
const welfareDetailActive = ref(false), welfareDetailLoading = ref(false), welfareDetailError = ref(''), detailRetry = ref(0)
const selectedWelfareCode = computed(() => welfareDongCode(allFeatures.value.find(f => f.properties.adm_cd === selectedEmdCode.value)))
const history = shallowRef([])
const provinceHistory = shallowRef([])
const sigunHistory = shallowRef([])
const historyLoading = ref(false)
const historyError = ref('')
let dataRequest, historyRequest, active = false
const snapshot = computed(() => snapshotOf(payload.value?.siguns, payload.value?.summary?.[0]?.sigun_avg_extsh_risk_scr))
const emdSnapshot = computed(() => selectedSigun.value ? snapshotOf(payload.value?.dongs.filter(r => r.sigun_nm === selectedSigun.value), payload.value?.sigunStats?.find(r => r.sigun_nm === selectedSigun.value)?.emd_avg_extsh_risk_scr) : null)
const selectedEmd = computed(() => payload.value?.dongs.find(r => r.code === selectedEmdCode.value) || null)
const selectedRecord = computed(() => selectedEmd.value || payload.value?.siguns.find(r => r.name === selectedSigun.value) || null)
const visibleClusters = computed(() => selectedSigun.value ? (payload.value?.dongClusters || []).filter(r => r.sigun_nm === selectedSigun.value) : payload.value?.sigunClusters || [])
const selectedCluster = computed(() => selectedEmd.value
  ? payload.value?.dongClusters?.find(r => regionKey(r.sigun_nm, r.emd_nm) === regionKey(selectedSigun.value, selectedEmd.value.name))
  : payload.value?.sigunClusters?.find(r => r.sigun_nm === selectedSigun.value))
const panel = computed(() => {
  const s = emdSnapshot.value || snapshot.value
  const unit = selectedSigun.value ? '읍면동' : region.districtLabel
  const sigunRecord = payload.value?.siguns.find(row => row.name === selectedSigun.value)
  const sigunStats = payload.value?.sigunStats.find(row => row.sigun_nm === selectedSigun.value)
  const change = annualChange(provinceHistory.value, year.value)
  const common = [
    { lbl: `최고위험 ${unit}`, val: s.top?.name || '—', sub: `${displayNumber(s.top?.score)}점`, cls: 'red' },
    { lbl: `최저위험 ${unit}`, val: s.bottom?.name || '—', sub: `${displayNumber(s.bottom?.score)}점`, cls: 'green' },
    { lbl: `고위험 ${unit} 수`, val: `${s.highCount}개`, sub: '80점 이상', cls: 'orange' },
  ]
  return {
    scopeLabel: selectedSigun.value || provinceLabel,
    kpi: selectedSigun.value ? [
      { lbl: `${selectedSigun.value} 위험점수`, val: displayNumber(sigunRecord?.score), sub: `점 · ${sigunRecord?.extsh_risk_grd_nm || ''}`, cls: 'main', color: riskColor(sigunRecord?.score) },
      { lbl: '관내 읍면동 평균', val: displayNumber(s.avg), sub: `점 · ${sigunStats?.emd_avg_extsh_risk_grd_nm || ''}`, cls: 'purple', color: riskColor(s.avg) },
      common[2], common[0], common[1],
    ] : [
      { lbl: `${region.shortName} ${region.districtLabel} 평균 위험점수`, val: displayNumber(s.avg), sub: `점 · ${payload.value?.summary?.[0]?.sigun_avg_extsh_risk_grd_nm || ''}`, cls: 'main', color: riskColor(s.avg) },
      ...common,
      { lbl: '전년 대비', val: change == null ? '—' : `${change > 0 ? '+' : ''}${displayNumber(change)}`, sub: change == null ? '비교 연도 없음' : `${year.value - 1}년 대비 · 점`, cls: change > 0 ? 'red' : 'green' },
    ], dist: s.dist, listTitle: selectedSigun.value ? `${selectedSigun.value} 읍면동 순위` : region.districtLabel + '별 비교', avg: s.avg, rows: s.rows,
  }
})
const provinceFeatures = computed(() => sigunBoundaries.value.features.map(feature => ({
  ...feature, properties: { ...feature.properties, adm_cd: feature.properties.sigun_cd },
})))
const mapFeatures = computed(() => selectedSigun.value ? allFeatures.value.filter(f => sigunName(f) === selectedSigun.value) : provinceFeatures.value)
const recordByRegion = computed(() => new Map((selectedSigun.value ? payload.value?.dongs || [] : payload.value?.siguns || []).map(r => [regionKey(r.sigun_nm, selectedSigun.value ? r.emd_nm : ''), r])))
function mapRecord(f) { return recordByRegion.value.get(regionKey(sigunName(f), selectedSigun.value ? dongName(f) : '')) }
const styleByCode = computed(() => Object.fromEntries(mapFeatures.value.map(f => [f.properties.adm_cd, {
  fillColor: riskColor(mapRecord(f)?.score), strokeColor: '#b8dcf2', strokeWeight: selectedSigun.value ? 1 : .7, fillOpacity: .8,
}])))
const tipByCode = computed(() => Object.fromEntries(mapFeatures.value.map(f => {
  const row = mapRecord(f)
  return [f.properties.adm_cd, `<div style="padding:8px 12px;background:#0a2238;color:#edf8ff"><strong>${escapeHtml(row?.name || dongName(f))}</strong><br>${year.value}년 · <span style="color:${riskColor(row?.score)}">위험점수 ${displayNumber(row?.score)}점</span></div>`]
})))
const mapOverlays = computed(() => {
  const groups = new Map()
  for (const f of mapFeatures.value) {
    const center = featureCentroid(f), row = mapRecord(f)
    if (!center || !row) continue
    const key = selectedSigun.value ? row.code : row.name
    const g = groups.get(key) || { lat: 0, lng: 0, count: 0, row }
    g.lat += center.lat; g.lng += center.lng; g.count++
    groups.set(key, g)
  }
  return [...groups.values()].map(g => ({ lat: g.lat / g.count, lng: g.lng / g.count,
    html: `${escapeHtml(g.row.name)}<br><b style="color:${riskColor(g.row.score)}">${displayNumber(g.row.score)}</b>` }))
})
function onMapSelect(code) {
  const f = mapFeatures.value.find(x => x.properties.adm_cd === code)
  if (!f) return
  if (!selectedSigun.value) { selectedSigun.value = sigunName(f); selectedEmdCode.value = null }
  else selectedEmdCode.value = selectedEmdCode.value === code ? null : code
}
function onWelfareMapSelect(code) {
  const feature = allFeatures.value.find(f => f.properties.adm_cd === code)
  if (!feature) return
  selectedSigun.value = sigunName(feature)
  selectedEmdCode.value = code
}
function chooseMap(mode) {
  if ((mode === 'index' && year.value !== welfareIndexYear) || (mode === 'grid' && !hasWelfareGrid(year.value))) return
  mapMode.value = mode
  if (mode !== 'risk') lastWelfareMode.value = mode
  if (mode !== 'index') methodOpen.value = false
}
function fetchWelfareGrid(params, signal) {
  return fetchPopulation('/welfare-grid', params, signal)
}
function onRowClick(row) {
  if (selectedSigun.value) selectedEmdCode.value = selectedEmdCode.value === row.code ? null : row.code
  else { selectedSigun.value = row.name; selectedEmdCode.value = null }
}
function backToProvince() { selectedSigun.value = null; selectedEmdCode.value = null }
function onYearChange(value) {
  year.value = Number(value)
  if (!hasWelfareGrid(year.value)) chooseMap('risk')
  else if (year.value !== welfareIndexYear && mapMode.value === 'index') chooseMap('grid')
  loadData()
}
async function loadData() {
  dataRequest?.abort(); historyRequest?.abort()
  const request = dataRequest = new AbortController()
  isLoading.value = true; loadError.value = ''; authRequired.value = false
  try {
    const [data, geojson, siguns] = await Promise.all([fetchPopulation('', { year: year.value }, request.signal), loadBoundaries(), loadSigunBoundaries()])
    if (request.signal.aborted) return
    if (!data.siguns?.length || !geojson.features?.length || !siguns.features?.length) throw new Error('해당 연도의 분석 데이터가 없습니다.')
    year.value = Number(data.meta.year)
    sigunBoundaries.value = siguns
    allFeatures.value = geojson.features
    payload.value = normalizePopulation(data, geojson.features)
    years.value = data.availableYears.map(Number).sort((a, b) => b - a)
  } catch (error) {
    if (request.signal.aborted) return
    payload.value = null; welfareDetailActive.value = false
    loadError.value = error.message
    authRequired.value = error.status === 401 || error.status === 403
  } finally { if (!request.signal.aborted) isLoading.value = false }
  await nextTick()
  if (!request.signal.aborted && payload.value && !loadError.value) reportDashboardReady('population')
}
const welfareMapVisible = computed(() => Boolean(payload.value && !isLoading.value && mapMode.value === 'index'))
watch([welfareMapVisible, mapRetry], async ([visible], _, onCleanup) => {
  welfareRows.value = []; welfareMapError.value = ''; welfareMapLoading.value = Boolean(visible)
  if (!visible) return
  const request = new AbortController()
  onCleanup(() => request.abort())
  try {
    const result = await fetchPopulation('/welfare-map', { year: year.value }, request.signal)
    if (!request.signal.aborted) welfareRows.value = result.rows || []
  } catch (error) {
    if (!request.signal.aborted) welfareMapError.value = error.message
  } finally {
    if (!request.signal.aborted) welfareMapLoading.value = false
  }
})
const welfareDetailVisible = computed(() => Boolean(payload.value && !isLoading.value && (welfareDetailActive.value || mapMode.value !== 'risk') && hasWelfareGrid(year.value)))
watch([welfareDetailVisible, selectedWelfareCode, year, detailRetry], async ([visible, dong, selectedYear], _, onCleanup) => {
  welfareDetail.value = null; welfareDetailError.value = ''; welfareDetailLoading.value = Boolean(visible && dong)
  if (!visible || !dong) return
  const request = new AbortController()
  onCleanup(() => request.abort())
  try {
    const result = await fetchPopulation('/welfare-detail', { year: selectedYear, dong }, request.signal)
    if (!request.signal.aborted) welfareDetail.value = result
  } catch (error) {
    if (!request.signal.aborted) welfareDetailError.value = error.message
  } finally {
    if (!request.signal.aborted) welfareDetailLoading.value = false
  }
})
watch([payload, selectedSigun, selectedEmdCode], async () => {
  historyRequest?.abort(); history.value = []; provinceHistory.value = []; sigunHistory.value = []; historyError.value = ''; historyLoading.value = false
  if (!payload.value || !active) return
  const request = historyRequest = new AbortController()
  historyLoading.value = true
  try {
    const data = await fetchPopulation('/history', { sigunName: selectedSigun.value, dongName: selectedEmd.value?.name }, request.signal)
    if (!request.signal.aborted) {
      history.value = (data.rows || []).sort((a, b) => Number(a.crtr_yr) - Number(b.crtr_yr))
      provinceHistory.value = data.provinceRows || (!selectedSigun.value ? history.value : [])
      sigunHistory.value = data.sigunStatsRows || []
    }
  } catch (error) { if (!request.signal.aborted) historyError.value = error.message }
  finally { if (!request.signal.aborted) historyLoading.value = false }
})
function activate() { if (!active) { active = true; loadData() } }
function deactivate() { active = false; dataRequest?.abort(); historyRequest?.abort(); payload.value = null; welfareDetailActive.value = false; methodOpen.value = false; history.value = []; provinceHistory.value = []; sigunHistory.value = [] }
onMounted(activate); onActivated(activate); onDeactivated(deactivate); onBeforeUnmount(deactivate)

function buildReport() {
  if (!payload.value || isLoading.value || historyLoading.value || welfareMapLoading.value || welfareDetailLoading.value) {
    throw new Error('분석 자료 조회가 끝나면 다시 출력해 주세요.')
  }
  const error = loadError.value || historyError.value || welfareMapError.value || welfareDetailError.value
  if (error) throw new Error(error)
  const boundaries = selectedSigun.value ? allFeatures.value.filter(f => sigunName(f) === selectedSigun.value) : allFeatures.value
  const codes = selectedEmdCode.value ? [selectedWelfareCode.value] : boundaries.map(welfareDongCode)
  return populationReport({ year: year.value, sigun: selectedSigun.value, dong: selectedEmd.value?.name, mode: mapMode.value, tab: selectedDetailTab.value,
    panel: panel.value, record: selectedRecord.value, siguns: payload.value.siguns, demographics: payload.value.reportPopulation || [], codes,
    history: history.value, provinceHistory: provinceHistory.value, sigunHistory: sigunHistory.value, clusters: visibleClusters.value,
    allClusters: selectedSigun.value ? payload.value.dongClusters : payload.value.sigunClusters, welfareRows: welfareRows.value,
    detail: welfareDetail.value, map: mapMode.value === 'risk' ? null : welfareMap.value?.reportMap() })
}

useAssistantContext('population', () => {
  if (isLoading.value || loadError.value || !payload.value) return null
  const scope = selectedEmd.value ? `${selectedSigun.value} ${selectedEmd.value.name}` : selectedSigun.value || provinceLabel
  const period = `${year.value}년`
  const sections = [
    { id: 'province-summary', label: `${region.shortName} ${region.districtLabel} 평균 소멸위험지수`, scope: provinceLabel, period,
      note: `해당 연도의 ${region.districtLabel} 평균값입니다. 선택 지역 점수와 관내 읍면동 평균을 함께 표시합니다.`,
      items: [{ label: `${region.shortName} ${region.districtLabel} 평균 소멸위험지수`, value: snapshot.value.avg ?? '미제공', unit: '점' }] },
    { id: 'summary', label: '소멸위험 종합 현황', scope: panel.value.scopeLabel, period, note: `고위험은 80점 이상입니다. ${region.districtLabel} 모델 점수와 관내 읍면동 평균을 표시합니다.`, items: panel.value.kpi.map(k => ({ label: `${k.lbl} · ${k.sub}`, value: k.val })) },
    { id: 'distribution', label: '위험 단계 분포', scope: panel.value.scopeLabel, period, items: panel.value.dist.map(b => ({ label: `${b.label} (${b.range}점)`, value: b.count, unit: '개' })) },
    { id: 'ranking', label: panel.value.listTitle, scope: panel.value.scopeLabel, period, note: '점수가 높은 순 상위 12곳입니다.', items: panel.value.rows.slice(0, 12).map(r => ({ label: r.name, value: r.score ?? '미제공', unit: '점' })) },
  ]
  if (selectedRecord.value) {
    const record = selectedRecord.value
    sections.unshift({ id: 'selected-region', label: '현재 선택 지역 핵심 지표', scope, period, items: [
      { label: '소멸위험점수', value: record.score ?? '미제공', unit: '점' },
      { label: '소멸위험등급', value: record.extsh_risk_grd_nm || '미제공' },
      { label: '인구감소지수', value: numeric(record.ppltn_dcrs_idx) ?? '미제공', unit: '지수' },
      { label: '위험 주도 비중', value: numeric(record.risk_lead_rt) ?? '미제공', unit: '%' },
      { label: '위험 방어 비중', value: numeric(record.risk_defns_rt) ?? '미제공', unit: '%' },
    ] })
    sections.push({ id: 'factors', label: '선택 지역의 모델 기여도', scope, period,
      note: 'SHAP 부호가 양수면 위험 주도, 음수면 방어입니다. 원인이나 실제 인구 비율이 아닌 모델 기여 비중입니다.',
      items: factorsOf(record).map(f => ({ label: `${f.direction} · ${f.name}`, value: f.contribution, unit: '%' })) })
  }
  return { service: 'population', title: '인구소멸 위험 진단', route: '/visual/population', contextLabel: `${scope} · ${year.value}년`, dataMode: 'datamart',
    dataNote: '지역별 소멸위험지수·인구감소지수·위험 및 방어 요인',
    suggestedQuestions: [`${region.shortName} ${region.districtLabel}의 평균 소멸위험지수는 몇인가요?`, region.districtLabel + ' 점수와 읍면동 평균은 어떻게 달라?', '선택 지역의 위험·방어 요인을 설명해줘'], sections }
}, () => {
  if (isLoading.value || loadError.value || !payload.value) return null
  if (selectedEmdCode.value && !selectedEmd.value) return null
  return { selectedMenu: '인구 소멸 위험 진단', route: '/visual/population',
    selectedAreaName: selectedEmd.value ? `${selectedEmd.value.sigun_nm} ${selectedEmd.value.name}` : selectedSigun.value || provinceLabel }
})
</script>

<style lang="scss" src="./styles.scss" />
