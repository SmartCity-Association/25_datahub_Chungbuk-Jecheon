<template>
  <dashboard-layout
    id="settlement"
    class="settlement-page"
    title="정주 환경 추천 서비스"
  >
    <template #actions>
      <dashboard-help service="settlement" />
      <button
        type="button"
        class="assistant-context-button"
        @click="explanationDialog?.showModal()"
      >
        지수 해설
      </button>
      <button
        type="button"
        class="assistant-context-button"
        @click="openAssistant('현재 화면을 설명해줘')"
      >
        현재 화면 설명
      </button>
    </template>
    <data-freshness
      v-if="dataset && !isLoading && !loadError"
      :meta="dataset.meta"
    >
      <template #actions>
        <dashboard-report-button
          service="settlement"
          :get-report="buildReport"
        />
      </template>
    </data-freshness>
    <BoundaryOverview v-if="loadError && !isLoading" />
    <div class="settlement-wrap">
      <settlement-filter-bar
        :active-type="activeType"
        :presets="presets"
        @select-type="onSelectType"
      />

      <div
        v-if="isLoading"
        class="sk-loading"
      >
        <span
          class="spinner-border"
          role="status"
        />
        <p>정주환경을 불러오는 중입니다…</p>
      </div>
      <p
        v-else-if="loadError"
        class="sk-error"
        role="alert"
      >
        {{ loadError }}
        <button
          type="button"
          @click="loadDataset"
        >
          다시 불러오기
        </button>
      </p>

      <template v-else>
        <div class="main-grid">
          <div
            ref="mapSlot"
            class="mid-col"
            :style="mapExpanded ? { height: `${mapSlotHeight}px`, minHeight: `${mapSlotHeight}px` } : undefined"
          >
            <Teleport
              to="body"
              :disabled="!mapExpanded"
            >
              <div
                ref="mapStage"
                class="settlement-map-stage"
                :class="{ 'is-expanded': mapExpanded, 'visual-dashboard': mapExpanded, 'settlement-page': mapExpanded }"
                @click.self="closeExpandedMap()"
              >
                <div
                  class="sk-card map-card"
                  :role="mapExpanded ? 'dialog' : undefined"
                  :aria-modal="mapExpanded ? 'true' : undefined"
                  :aria-label="mapExpanded ? '정주환경 지도 확대보기' : undefined"
                >
                  <div class="card-hd">
                    <div class="hd-left">
                      <div>
                        <h3>{{ scope === 'ALL' ? `${areaProfile.name} 전체` : scope }} 정주환경</h3>
                        <p class="map-sub">
                          {{ activeType ? (scope === 'ALL' ? `${areaProfile.districtLabel}별 종합지수` : '읍면동별 종합지수') : '사용자 가중평균 지수' }}
                        </p>
                      </div>
                    </div>
                    <div class="map-card-actions">
                      <button
                        v-if="scope !== 'ALL'"
                        type="button"
                        class="scope-back"
                        @click="onScopeChange('ALL')"
                      >
                        ← 전체보기
                      </button>
                      <button
                        ref="mapExpandButton"
                        type="button"
                        class="map-expand-button"
                        :aria-expanded="mapExpanded"
                        :aria-label="mapExpanded ? '지도 확대보기 닫기' : '지도 크게 보기'"
                        @click="mapExpanded ? closeExpandedMap() : openExpandedMap()"
                      >
                        <span
                          :class="mapExpanded ? 'mdi mdi-close' : 'mdi mdi-arrow-expand-all'"
                          aria-hidden="true"
                        />
                        {{ mapExpanded ? '닫기' : '지도 크게 보기' }}
                      </button>
                    </div>
                  </div>
                  <settlement-map
                    ref="mapRef"
                    :features="mapFeatures"
                    :facility-features="facilityFeatures"
                    :province="scope === 'ALL'"
                    :score-by-code="scoreByCode"
                    :selected-code="selectedCode"
                    :show-heatmap="showHeatmap"
                    :reference="!activeType"
                    @select="onMapSelect"
                    @reset-view="onReanalyze"
                  />
                </div>
              </div>
            </Teleport>
          </div>

          <div
            class="settlement-analysis-panel"
            :tabindex="isAssistantDocked ? 0 : undefined"
            :role="isAssistantDocked ? 'region' : undefined"
            :aria-label="isAssistantDocked ? '정주 분석 지표' : undefined"
          >
            <settlement-weights
              :weights="weights"
              :scope="scope"
              :reference="!activeType"
              @update:scope="onScopeChange"
              @update:weight="onWeightChange"
              @weight-commit="reportResult"
              @reset="onSelectType(lastPreset)"
              @reanalyze="onReanalyze"
            />
            <settlement-infra
              :dong="infrastructureContext"
              :focus-name="focusName"
              :population-mode="populationMode"
              :reference="!activeType"
              @update:population-mode="v => populationMode = v"
            />
            <!-- 우측: 제공 데이터 기반 지역 적합도 랭킹 -->
            <div class="right-col">
              <settlement-ranking
                :ranking="rankingTop"
                :selected-code="selectedCode"
                :reference="!activeType"
                :unit="rankingUnit"
                :show-unit-toggle="scope === 'ALL'"
                @select="onRankSelect"
                @drill="onScopeChange"
                @update:unit="onRankingUnitChange"
              />
            </div>
          </div>
        </div>
      </template>
    </div>
    <dialog
      ref="explanationDialog"
      class="settlement-explanation"
      aria-labelledby="settlement-explanation-title"
      @click="onExplanationBackdrop"
    >
      <div class="explanation-header">
        <h2 id="settlement-explanation-title">
          정주환경 지수 해설
        </h2>
        <button
          type="button"
          aria-label="지수 해설 닫기"
          @click="explanationDialog.close()"
        >
          <span
            class="mdi mdi-close"
            aria-hidden="true"
          />
        </button>
      </div>
      <p>나에게 중요한 정주 여건을 선택하고, {{ areaProfile.shortName }}의 {{ areaProfile.districtLabel }}과 읍면동을 비교해 보세요.</p>
      <h3>8개 부문을 함께 살펴봅니다</h3>
      <div class="explanation-sectors">
        <span
          v-for="item in indicators"
          :key="item.key"
        ><i
          class="mdi"
          :class="item.icon"
          aria-hidden="true"
        />{{ item.label }}</span>
      </div>
      <h3>유형과 중요도 선택</h3>
      <p>7개 추천 유형을 선택하면 해당 유형의 종합지수와 순위를 볼 수 있습니다. 중요도를 직접 조정하면 각 부문지수에 0~10 가중치를 적용한 가중평균으로 추천 순위가 바뀝니다. 값이 없는 부문은 가중평균 계산에서 제외합니다.</p>
      <h3>지도와 추천 지역</h3>
      <p>지도 색은 지수 구간을 나타냅니다. {{ areaProfile.shortName }} 전체에서 {{ areaProfile.districtLabel }}을 선택하면 읍면동 지도로 이동합니다. 추천 지역을 선택하면 8개 부문지수와 인프라 현황을 함께 확인할 수 있습니다.</p>
      <div class="explanation-legend">
        <span
          v-for="band in scoreBands"
          :key="band.label"
        ><i :style="{ background: band.color }" />{{ band.label }}</span>
      </div>
      <h3>평균과 비교하기</h3>
      <p>{{ areaProfile.districtLabel }}은 {{ areaProfile.shortName }} {{ areaProfile.districtLabel }} 평균, 읍면동은 {{ areaProfile.shortName }} 읍면동 평균과 비교합니다. 비율 지표의 차이는 %p로, 시설 수와 인구의 차이는 평균 대비 증감률로 표시합니다.</p>
    </dialog>
  </dashboard-layout>
</template>

<script setup>
import BoundaryOverview from '@/components/map/BoundaryOverview.vue'
import { region as areaProfile } from '@/utils/region.mjs'
import { ref, shallowRef, reactive, computed, nextTick, onMounted, onBeforeUnmount, onDeactivated } from 'vue'
import api from '@/api'
import { reportDashboardReady, reportSettlementResult } from '@/utils/dashboardEvents.mjs'
import { useAssistantContext, openAssistant, assistantIsOpen, assistantLayout } from '@/assistant/context'
import DashboardLayout from '@/components/layout/DashboardLayout.vue'
import DataFreshness from '@/components/visual/DataFreshness.vue'
import DashboardHelp from '@/components/visual/DashboardHelp.vue'
import DashboardReportButton from '@/components/visual/DashboardReportButton.vue'
import {
	INDICATOR_KEYS, INDICATORS, INFRA,
	matchScope, formatFullName,
} from '@/utils/settlement'
import { prepareSettlementDatamart, buildSettlementRanking, findSettlementScenario, formatSettlementPeriod, settlementInfrastructureContext, SETTLEMENT_SCORE_BANDS, SETTLEMENT_DETAIL_FIELDS } from '@/utils/settlementDatamart.mjs'
import SettlementFilterBar from './components/SettlementFilterBar.vue'
import SettlementInfra from './components/SettlementInfra.vue'
import SettlementMap from './components/SettlementMap.vue'
import SettlementWeights from './components/SettlementWeights.vue'
import SettlementRanking from './components/SettlementRanking.vue'
import { buildSettlementReport } from './report.mjs'
import { loadSigunBoundaries } from '@/utils/boundaries'
const sigunBoundaries = shallowRef({ features: [] })

// ---- state ----
// 좌표 배열이 매우 커서 deep-reactive 프록시 비용을 피하기 위해 shallowRef 사용
const allFeatures = shallowRef([])
const dataset = shallowRef(null)
const isLoading = ref(true)
const loadError = ref('')
const scope = ref(areaProfile.initialScope)
const weights = reactive({})
const lastPreset = ref('industry')
const populationMode = ref('reg')
const selectedCode = ref(null)
const rankingMode = ref('sigun')
const explanationDialog = ref(null)
const indicators = INDICATORS
const scoreBands = SETTLEMENT_SCORE_BANDS
const mapRef = ref(null)
const mapSlot = ref(null)
const mapStage = ref(null)
const mapExpandButton = ref(null)
const mapExpanded = ref(false)
const mapSlotHeight = ref(0)
const isAssistantDocked = computed(() => assistantIsOpen.value && assistantLayout.value === 'docked')
let mapReturnFocus = null
let backgroundState = []
let pageOverflow = null
let pageScrollbarGutter = null

function mapFocusableElements() {
	return [...(mapStage.value?.querySelectorAll('button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])') || [])]
		.filter(element => element.getClientRects().length && !element.closest('[inert]'))
}
function onExpandedMapKeydown(event) {
	if (!mapExpanded.value) return
	if (event.key === 'Escape') {
		event.preventDefault()
		event.stopPropagation()
		closeExpandedMap()
		return
	}
	if (event.key !== 'Tab') return
	const items = mapFocusableElements()
	const first = items[0], last = items[items.length - 1]
	if (!first) { event.preventDefault(); return }
	if (event.shiftKey && (document.activeElement === first || !mapStage.value.contains(document.activeElement))) {
		event.preventDefault(); last.focus()
	} else if (!event.shiftKey && (document.activeElement === last || !mapStage.value.contains(document.activeElement))) {
		event.preventDefault(); first.focus()
	}
}
function containMapFocus(event) {
	if (mapExpanded.value && mapStage.value && !mapStage.value.contains(event.target)) mapExpandButton.value?.focus()
}
async function openExpandedMap() {
	if (mapExpanded.value) return
	mapSlotHeight.value = mapSlot.value?.getBoundingClientRect().height || 0
	mapReturnFocus = document.activeElement
	mapExpanded.value = true
	await nextTick()
	if (!mapExpanded.value || !mapStage.value) return
	pageOverflow = document.documentElement.style.overflow
	pageScrollbarGutter = document.documentElement.style.scrollbarGutter
	document.documentElement.style.overflow = 'hidden'
	document.documentElement.style.scrollbarGutter = 'stable'
	// The same map instance is moved outside the app so docked/modal assistants
	// and page containers cannot clip it or make the expanded map inert.
	backgroundState = [...document.body.children].filter(element => element !== mapStage.value).map(element => [element, element.inert])
	backgroundState.forEach(([element]) => { element.inert = true })
	document.addEventListener('keydown', onExpandedMapKeydown, true)
	document.addEventListener('focusin', containMapFocus, true)
	mapExpandButton.value?.focus()
}
function releaseExpandedMap() {
	if (typeof document === 'undefined') return
	document.removeEventListener('keydown', onExpandedMapKeydown, true)
	document.removeEventListener('focusin', containMapFocus, true)
	backgroundState.forEach(([element, previous]) => { element.inert = previous })
	backgroundState = []
	if (pageOverflow !== null) document.documentElement.style.overflow = pageOverflow
	if (pageScrollbarGutter !== null) document.documentElement.style.scrollbarGutter = pageScrollbarGutter
	pageOverflow = pageScrollbarGutter = null
}
async function closeExpandedMap(restoreFocus = true) {
	if (!mapExpanded.value) return
	mapExpanded.value = false
	releaseExpandedMap()
	await nextTick()
	if (restoreFocus && !mapExpanded.value) {
		const target = mapReturnFocus?.isConnected ? mapReturnFocus : mapExpandButton.value
		if (target?.isConnected) target.focus({ preventScroll: true })
	}
	mapReturnFocus = null
}
onBeforeUnmount(() => { mapExpanded.value = false; releaseExpandedMap() })
onDeactivated(() => { closeExpandedMap(false); explanationDialog.value?.close() })

// ---- derived ----
const presets = computed(() => dataset.value?.presets || [])
const activeType = computed(() => findSettlementScenario(dataset.value, weights)?.key || null)
const displayPeriod = computed(() => formatSettlementPeriod(dataset.value?.meta.period))
const analysisNote = computed(() => activeType.value
	? '시나리오별 정주환경 종합지수·순위'
	: '사용자 설정 가중평균 지수·순위')

const showHeatmap = true
const scopedFeatures = computed(() => allFeatures.value.filter(f => matchScope(f, scope.value)))
const rankingUnit = computed(() => scope.value === 'ALL' ? rankingMode.value : 'dong')
const ranking = computed(() => buildSettlementRanking(dataset.value, weights, scope.value, lastPreset.value, rankingUnit.value))
const sigunRanking = computed(() => buildSettlementRanking(dataset.value, weights, 'ALL', lastPreset.value, 'sigun'))
const rankingTop = computed(() => rankingUnit.value === 'sigun' ? ranking.value : ranking.value.slice(0, 10))
const selectedRecord = computed(() => selectedCode.value ? ranking.value.find(row => row.code === selectedCode.value) || null : null)
const focusRecord = computed(() => selectedRecord.value || (scope.value !== 'ALL' ? sigunRanking.value.find(row => row.sigun === scope.value) : null))
const infrastructureContext = computed(() => settlementInfrastructureContext(dataset.value, scope.value, focusRecord.value))
const focusName = computed(() => infrastructureContext.value?.name || (scope.value === 'ALL' ? `${areaProfile.name} 전체` : scope.value))
const mapFeatures = computed(() => scope.value === 'ALL' ? sigunBoundaries.value.features : scopedFeatures.value)
const facilityFeatures = computed(() => scope.value === 'ALL' && selectedRecord.value?.unit === 'sigun'
  ? allFeatures.value.filter(feature => matchScope(feature, selectedRecord.value.sigun)) : scopedFeatures.value)
const scoreByCode = computed(() => Object.fromEntries((scope.value === 'ALL' ? sigunRanking.value : ranking.value).map(row => [row.code, row.score])))
function buildReport() {
	return buildSettlementReport({
		scope: scope.value, unit: rankingUnit.value, ranking: rankingTop.value,
		selected: selectedRecord.value, infrastructure: infrastructureContext.value, populationMode: populationMode.value,
		preset: presets.value.find(item => item.key === activeType.value), weights, meta: dataset.value.meta,
	})
}
function onExplanationBackdrop(event) { if (event.target === explanationDialog.value) explanationDialog.value.close() }

useAssistantContext('settlement', () => {
	if (isLoading.value || loadError.value) return null
	const region = scope.value === 'ALL' ? `${areaProfile.name} 전체` : scope.value
	const dong = focusRecord.value
	const infrastructure = infrastructureContext.value
	const period = `분석자료 ${displayPeriod.value}`
	const sections = [{
		id: 'conditions', label: '현재 분석 조건', scope: region, period,
		note: analysisNote.value,
		items: [
			{ label: '분석 범위', value: region },
			{ label: '유형', value: presets.value.find(t => t.key === activeType.value)?.label || '사용자 설정 · 참고 지수' },
			{ label: '선택 지역', value: focusName.value },
		],
	}, {
		id: 'weights', label: '지표 가중치', scope: region, period: '현재 설정',
		note: '항목별 중요도 0~10',
		items: INDICATORS.map(i => ({ label: i.label, value: weights[i.key] })),
	}]
	sections.push({
		id: 'ranking', label: rankingUnit.value === 'sigun' ? `${areaProfile.districtLabel} 정주 적합도 순위` : '정주 적합도 Top 10', scope: region, period,
		note: analysisNote.value,
		items: rankingTop.value.map(d => ({ label: `${d.rank == null ? '순위 없음' : d.rank + '위'} ${formatFullName(d.admNm)}`, value: d.score ?? '미제공', unit: '지수' })),
	})
	if (dong) sections.push({
		id: 'indicators', label: '표시 지역의 지표', scope: focusName.value, period,
		note: dong.xaiReason,
		items: [
			{ label: activeType.value ? '종합지수' : '사용자 참고 지수', value: dong.score ?? '산출 불가', unit: '지수' },
			...INDICATORS.map(i => ({ label: i.label, value: dong.scores[i.key] ?? '미제공·산출 제외', unit: 'T점수' })),
		],
	})
	if (infrastructure) sections.push({
		id: 'population', label: '표시 인구', scope: focusName.value, period,
		note: '주민등록인구 총계·생활인구 월평균',
		items: [{ label: populationMode.value === 'reg' ? '주민등록인구' : '생활인구 월평균', value: (populationMode.value === 'reg' ? infrastructure.popReg : infrastructure.popLive) ?? '미제공', unit: '명' }],
	}, {
		id: 'infra', label: '인프라 현황', scope: focusName.value, period,
		items: INFRA.map(i => ({ label: i.label, value: infrastructure.infra[i.key] ?? '미제공', unit: i.unit })),
	}, {
		id: 'details', label: '인구·주거·경제 상세', scope: focusName.value, period,
		items: SETTLEMENT_DETAIL_FIELDS.map(i => ({ label: i.label, value: infrastructure.details[i.key] ?? '미제공', unit: i.unit })),
	})
	return {
		service: 'settlement', title: '정주 환경 추천', route: '/visual/settlement',
		contextLabel: region === focusName.value ? region : `${region} · ${focusName.value}`,
		dataMode: 'datamart', dataNote: analysisNote.value,
		suggestedQuestions: ['현재 화면을 설명해줘', '현재 가중치와 추천 순위를 설명해줘', '주민등록인구와 생활인구는 어떻게 달라?'],
		sections,
	}
}, () => {
	if (isLoading.value || loadError.value || !dataset.value) return null
	const selected = selectedCode.value ? ranking.value.find(row => row.code === selectedCode.value) : null
	if (selectedCode.value && !selected) return null
	return { selectedMenu: '정주 환경 추천', route: '/visual/settlement',
		selectedAreaName: selected ? (selected.unit === 'sigun' ? selected.name : `${selected.sigun} ${selected.name}`) : scope.value === 'ALL' ? `${areaProfile.name} 전체` : scope.value }
})

// ---- handlers ----
async function reportResult() {
	if (isLoading.value || loadError.value || !dataset.value) return
	const sequence = loadSequence
	await nextTick()
	if (sequence !== loadSequence || isLoading.value || loadError.value || !ranking.value.some(row => Number.isFinite(row.score))) return
	reportSettlementResult({
		dataVersion: dataset.value.meta.dataVersion || dataset.value.meta.datasetSha256 || dataset.value.meta.period,
		scenario: activeType.value || lastPreset.value,
		weights: Object.fromEntries(INDICATOR_KEYS.map(key => [key, weights[key]])),
		region: scope.value, selectedRegion: selectedCode.value, unit: rankingMode.value,
	})
}
async function onScopeChange(v) {
	scope.value = v
	selectedCode.value = null
	rankingMode.value = 'sigun'
	await nextTick()
	if (scope.value === v && !selectedCode.value) mapRef.value?.fitBounds()
	reportResult()
}
function onSelectType(key) {
	const preset = presets.value.find(t => t.key === key)
	if (preset) {
		lastPreset.value = key
		INDICATOR_KEYS.forEach(k => { weights[k] = preset.weights[k] })
		reportResult()
	}
}
function onWeightChange({ key, value }) {
	if (INDICATOR_KEYS.includes(key) && Number.isFinite(value)) weights[key] = Math.max(0, Math.min(10, value))
}
function onMapSelect(code) {
  if (scope.value === 'ALL') {
    const row = sigunRanking.value.find(item => item.code === code)
    if (row) onScopeChange(row.sigun)
  } else { selectedCode.value = code; reportResult() }
}
function onRankSelect(code) {
  const row = ranking.value.find(item => item.code === code)
  if (!row) return
  if (scope.value === 'ALL' && row.unit === 'dong') onScopeChange(row.sigun)
  selectedCode.value = code
  reportResult()
}
async function onRankingUnitChange(unit) {
  rankingMode.value = unit
  selectedCode.value = null
  await nextTick()
  if (!selectedCode.value) mapRef.value?.fitBounds()
  reportResult()
}
async function onReanalyze() {
	selectedCode.value = null
	await nextTick()
	if (!selectedCode.value) mapRef.value?.fitBounds()
}

// ---- init ----
let loadSequence = 0
async function loadDataset() {
	const sequence = ++loadSequence
	isLoading.value = true
	loadError.value = ''
	try {
		const [geojson, payload, siguns] = await Promise.all([api.visualSettlement.getBoundaries(), api.visualSettlement.getDataset(), loadSigunBoundaries()])
		if (sequence !== loadSequence) return
		sigunBoundaries.value = siguns
		allFeatures.value = geojson.features || []
		if (!allFeatures.value.length) throw new Error('행정동 경계 데이터가 비어 있습니다.')
		dataset.value = prepareSettlementDatamart(payload, allFeatures.value)
		allFeatures.value = dataset.value.features
		onSelectType(dataset.value.presets.find(preset => preset.key === lastPreset.value)?.key || dataset.value.presets[0].key)
	} catch (e) {
		if (sequence === loadSequence) loadError.value = e.message || '정주환경 데이터마트를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.'
	} finally {
		if (sequence === loadSequence) isLoading.value = false
	}
	await nextTick()
	if (sequence === loadSequence && !loadError.value && dataset.value) {
		reportDashboardReady('settlement')
		reportResult()
	}
}
onMounted(loadDataset)
onBeforeUnmount(() => { loadSequence++ })
</script>

<style lang="scss">
.settlement-page {
	.sk-error button { margin-left: 10px; padding: 6px 10px; border: 1px solid var(--dash-control-line, #415e84); border-radius: 6px; background: var(--dash-selected, #1b2942); color: var(--dash-control-text, #c8ddf2); }
	--settlement-map-height: 560px;
	.assistant-context-button { padding: 8px 12px; border: 1px solid var(--dash-control-line, #415e84); border-radius: 9px; background: var(--dash-selected, #1b2942); color: var(--dash-control-text, #c8ddf2); font-size: var(--dash-font-body); font-weight: 600; }
	.assistant-context-button:hover { background: var(--dash-hover, #22324c); }
	.settlement-wrap { width: 100%; min-width: 0; }
	.sk-card { min-width: 0; padding: 17px; border: 1px solid var(--dash-line, #283952); border-radius: 10px; background: var(--dash-panel, #172131); box-shadow: none; }
	.card-hd { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }
	.card-hd .hd-left { display: flex; align-items: center; gap: 7px; min-width: 0; }
	.card-hd h3 { margin: 0; color: var(--dash-text, #e7eef6); font-size: var(--dash-font-section); font-weight: 600; }
	.hd-focus { color: var(--dash-cyan, #71c8f4); font-size: 13px; font-weight: 600; }
	.help-btn {
		position: relative; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0;
		width: 15px; height: 15px; padding: 0; border: 1px solid var(--dash-control-line, #415e84); border-radius: 50%;
		background: transparent; color: var(--dash-muted, #9db2c7); font-size: 13px; line-height: 1; cursor: help;
		.help-pop { display: none; position: absolute; left: -50px; bottom: calc(100% + 8px); width: 225px; padding: 11px 12px; border: 1px solid var(--dash-control-line, #415e84); border-radius: 10px; z-index: 50; background: var(--dash-panel-alt, #111a2a); color: var(--dash-text, #e7eef6); font-size: 13px; font-weight: 400; line-height: 1.6; white-space: normal; text-align: left; box-shadow: 0 15px 30px rgba(0,0,0,.4); }
		&:hover .help-pop, &:focus .help-pop { display: block; }
	}
	.main-grid { display: grid; grid-template-columns: 300px minmax(0, 1fr) 390px; grid-template-rows: auto auto; gap: 16px; margin-top: 18px; align-items: stretch; }
	.settlement-analysis-panel { display: contents; }
	.settlement-weights { grid-column: 1; grid-row: 1 / 3; }
	.mid-col { display: flex; flex-direction: column; gap: 16px; min-width: 0; grid-column: 2; grid-row: 1; }
	.settlement-infra { grid-column: 2; grid-row: 2; }
	.right-col { min-width: 0; grid-column: 3; grid-row: 1 / 3; }
	.settlement-ranking { height: 100%; max-height: 910px; }
	.map-card { display: flex; flex-direction: column; padding: 0; overflow: hidden; flex: 1; min-height: 0; }
	.map-card-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; align-items: center; gap: 8px; }
	.map-expand-button { display: inline-flex; align-items: center; justify-content: center; gap: 5px; flex-shrink: 0; padding: 5px 10px; border: 1px solid var(--dash-control-line, #415e84); border-radius: 7px; background: var(--dash-selected, #1b2942); color: var(--dash-control-text, #c8ddf2); font-size: 13px; cursor: pointer; white-space: nowrap; }
	.map-expand-button:hover { background: var(--dash-hover, #22324c); }
	.map-card > .card-hd { margin: 0; padding: 16px 18px 10px; }
	.map-sub { margin: 2px 0 0; font-size: 13px; line-height: 1.5; color: var(--dash-muted, #9db2c7); }
	.scope-back { flex-shrink: 0; padding: 6px 9px; background: var(--dash-selected, #1b2942); border: 1px solid var(--dash-control-line, #415e84); border-radius: 7px; color: var(--dash-control-text, #c8ddf2); font-size: var(--dash-font-body); cursor: pointer; }
	.map-card > .card-hd { flex-shrink: 0; flex-wrap: wrap; }
	.settlement-map { display: flex; flex-direction: column; flex: 1; min-height: 0; }
	.settlement-map > .dark-boundary-map { flex: 0 0 var(--settlement-map-height); min-height: var(--settlement-map-height); max-height: var(--settlement-map-height); }
	.settlement-map .map-mode, .settlement-map .map-footer { flex-shrink: 0; }
	.settlement-map .settlement-kakao-map { flex: 0 0 var(--settlement-map-height); min-height: var(--settlement-map-height); max-height: var(--settlement-map-height); }
	.settlement-map .settlement-kakao-map .skmap { height: var(--settlement-map-height); min-height: var(--settlement-map-height); }
	.sk-loading { text-align: center; padding: 120px 0; color: var(--dash-muted, #9db2c7); }
	.sk-loading .spinner-border { color: var(--dash-cyan, #71c8f4); width: 2.4rem; height: 2.4rem; }
	.sk-loading p { margin-top: 16px; }
	.sk-error { padding: 80px 24px; text-align: center; color: #ff9ba5; font-weight: 600; line-height: 1.6; }
	button:focus-visible, select:focus-visible, input:focus-visible { outline: 2px solid var(--dash-cyan, #71c8f4); outline-offset: 3px; }
}
@media (min-width: 1001px) {
	.settlement-page {
		.main-grid { grid-template-rows: auto auto; height: auto; min-height: 0; }
		.settlement-weights { min-height: 0; overflow-y: auto; contain: size; }
		.mid-col, .right-col { min-height: 0; }
		.right-col { contain: size; }
		.settlement-ranking { height: 100%; max-height: none; }
		.settlement-infra { flex-shrink: 0; padding-top: 14px; padding-bottom: 14px; }
	}
}
@media (min-width: 1001px) and (max-width: 1280px) { .settlement-page .main-grid { grid-template-columns: 280px minmax(0, 1fr) 340px; } }
@media (max-width: 1000px) {
	.settlement-page { --settlement-map-height: 440px; }
	.settlement-page .main-grid { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto; }
	.settlement-page .settlement-weights { grid-column: 1; grid-row: 1; }
	.settlement-page .mid-col { grid-column: 1; grid-row: 2; }
	.settlement-page .settlement-infra { grid-column: 1; grid-row: 3; }
	.settlement-page .right-col { grid-column: 1; grid-row: 4; contain: none; }
	.settlement-page .settlement-ranking { max-height: none; }
	.settlement-page .settlement-ranking .ranks { max-height: 520px; }
}
@media (min-width: 1280px) {
	#app-wrap.assistant-docked .settlement-page {
		.theme-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
		.theme-card { padding: 10px 12px; flex-wrap: nowrap; }
		.theme-copy { min-width: 0; }
		.theme-heading .live-state { margin-left: 0; }
		.main-grid { grid-template-columns: minmax(0, 1fr) clamp(330px, 27vw, 380px); grid-template-rows: auto; gap: 14px; height: auto; min-height: 0; }
		.mid-col { grid-column: 1; grid-row: 1; }
		.settlement-analysis-panel { display: flex; flex-direction: column; gap: 14px; grid-column: 2; grid-row: 1; min-width: 0; min-height: 0; max-height: max(720px, calc(100dvh - 320px)); overflow-y: auto; padding: 2px 4px 2px 2px; scrollbar-width: thin; scrollbar-color: var(--dash-control-line, #415e84) transparent; }
		.settlement-analysis-panel:focus-visible { outline: 2px solid var(--dash-cyan, #71c8f4); outline-offset: 2px; border-radius: 12px; }
		.settlement-analysis-panel > * { flex: 0 0 auto; min-width: 0; }
		.settlement-weights, .right-col { contain: none; }
		.settlement-weights { overflow: visible; }
		.settlement-weights .sliders { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px 16px; }
		.settlement-ranking { height: auto; max-height: none; }
		.settlement-ranking .ranks { overflow: visible; }
		.settlement-infra .infra-cells { grid-template-columns: repeat(3, minmax(0, 1fr)); }
		.settlement-infra .infra-cell { flex-direction: column; align-items: flex-start; }
		.settlement-infra .pop-meta { order: 3; width: 100%; }
		.map-card > .card-hd { flex-wrap: wrap; }
	}
}
.settlement-map-stage { display: flex; flex-direction: column; flex: 1; min-width: 0; }
.settlement-map-stage.is-expanded {
	--settlement-map-height: auto;
	position: fixed; inset: 0; z-index: 3000; min-height: 0; padding: 16px; overflow: hidden; box-sizing: border-box; background: #020b16de;
	.map-card { min-height: 0; width: 100%; border-color: var(--dash-control-line, #415e84); box-shadow: 0 18px 70px #0009; }
	.map-card > .card-hd { padding: 12px 16px; }
	.settlement-map { min-height: 0; }
	.settlement-map > .dark-boundary-map, .settlement-map .settlement-kakao-map { flex: 1; height: auto; min-height: 120px; max-height: none; }
	.settlement-map .settlement-kakao-map .skmap { height: 100%; min-height: 120px; }
	.settlement-map .map-footer { max-height: min(22dvh, 160px); overflow-y: auto; }
}
@media (max-width: 600px) {
	.settlement-map-stage.is-expanded { padding: max(8px, env(safe-area-inset-top)) 8px max(8px, env(safe-area-inset-bottom)); }
	.settlement-map-stage.is-expanded .map-card > .card-hd { padding: 9px 11px; gap: 6px; }
	.settlement-map-stage.is-expanded .map-sub { display: none; }
	.settlement-map-stage.is-expanded .map-card-actions { margin-left: auto; }
}
@media (max-height: 550px) {
	.settlement-map-stage.is-expanded .map-sub { display: none; }
	.settlement-map-stage.is-expanded .map-card > .card-hd { padding-block: 8px; }
}
.settlement-explanation {
  width: min(860px, 92vw); max-height: 86dvh; overflow-y: auto; padding: 22px 26px; border: 1px solid var(--dash-control-line, #415e84); border-radius: 10px; background: var(--dash-panel, #172131); color: var(--dash-text, #e7eef6); box-shadow: 0 20px 70px #0008;
  &::backdrop { background: #020b16c7; }
  .explanation-header { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  h2 { font-size: 20px; margin: 0; }
  h3 { font-size: 16px; color: var(--dash-cyan, #71c8f4); margin: 24px 0 8px; }
  p { font-size: 14px; line-height: 1.8; color: var(--dash-muted, #9db2c7); margin: 10px 0; }
  button { border: 1px solid var(--dash-control-line, #415e84); border-radius: 6px; background: var(--dash-selected, #1b2942); color: var(--dash-control-text, #c8ddf2); font-size: 20px; width: 32px; height: 32px; cursor: pointer; }
  .explanation-sectors { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
  .explanation-sectors span { display: flex; gap: 7px; align-items: center; padding: 10px; background: var(--dash-panel-alt, #111a2a); border: 1px solid var(--dash-line, #283952); border-radius: 8px; font-size: 13px; }
  .explanation-legend { display: flex; flex-wrap: wrap; gap: 8px 15px; font-size: 13px; }
  .explanation-legend span { display: flex; align-items: center; gap: 6px; }
  .explanation-legend i { display: inline-block; width: 16px; height: 10px; border-radius: 2px; }
}
@media (max-width: 600px) { .settlement-explanation .explanation-sectors { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
