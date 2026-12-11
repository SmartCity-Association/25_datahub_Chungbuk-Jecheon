<template>
  <div
    class="commerce-diagnosis page-detail"
    :style="{ '--active-indicator': indicatorColor }"
  >
    <div class="diagnosis-workspace">
      <div class="map-column">
        <div class="sk-card ctrl-bar">
          <div class="fb-scope">
            <span class="fb-label">범위</span>
            <div class="scope-select">
              <select
                :value="scope"
                aria-label="분석 범위 선택"
                @change="onScopeChange($event.target.value)"
              >
                <option value="ALL">
                  {{ areaProfile.name }}
                </option>
                <option
                  v-for="(name, cd) in sggNames"
                  :key="cd"
                  :value="cd"
                >
                  {{ name }}
                </option>
              </select>
              <span class="mdi mdi-chevron-down" />
            </div>
            <span class="fb-base">기준: {{ baseDate }} | {{ areaProfile.name }} {{ bundle.regions.length }}개 행정동</span>
          </div>
          <button
            type="button"
            class="btn-reanalyze"
            @click="onReanalyze"
          >
            <span class="mdi mdi-refresh" /> 초기화
          </button>
        </div>
        <div class="sk-card map-card linked-card">
          <div class="card-hd">
            <div class="hd-left">
              <h3>상권 활력 지도</h3><span class="indicator-chip">{{ indicatorLabel }}</span><span class="region-chip">{{ focusName }}</span>
              <button
                v-if="scope !== 'ALL'"
                type="button"
                class="btn-back"
                @click="backToProvince"
              >
                ↩ {{ areaProfile.shortName }} 전체
              </button>
            </div>
            <div
              class="view-toggle"
              role="group"
              aria-label="지도 단위 전환"
            >
              <button
                type="button"
                :class="{ on: viewMode === 'sgg' }"
                :aria-pressed="viewMode === 'sgg'"

                @click="setViewMode('sgg')"
              >
                {{ areaProfile.districtLabel }}
              </button>
              <button
                type="button"
                :class="{ on: viewMode === 'dong' }"
                :aria-pressed="viewMode === 'dong'"
                @click="setViewMode('dong')"
              >
                행정동
              </button>
            </div>
          </div>
          <div
            class="facility-filters"
            role="group"
            aria-label="지도 시설 유형"
          >
            <span class="facility-filters-label">시설 보기</span>
            <template
              v-for="group in facilityGroups"
              :key="group.label"
            >
              <span
                class="facility-group-label"
              >{{ group.label }}</span>
              <button
                v-for="facility in group.items"
                :key="facility.key"
                type="button"
                :class="{ on: enabledFacilities.includes(facility.key) }"
                :aria-pressed="enabledFacilities.includes(facility.key)"
                :style="{ '--facility-color': facility.color }"
                @click="toggleFacility(facility.key)"
              >
                <i aria-hidden="true" />{{ facility.label }} {{ formatNumber(facilityCounts[facility.key], 0) }}
              </button>
            </template>
            <button
              type="button"
              class="facility-clear"
              @click="enabledFacilities = []"
            >
              모두 해제
            </button>
          </div>
          <data-freshness
            v-if="facilityMeta && !facilitiesLoading && !facilityError"
            label="시설 정보"
            :meta="facilityMeta"
          />
          <p
            v-if="facilitiesLoading"
            class="facility-status"
            role="status"
          >
            시설 위치를 불러오는 중입니다…
          </p>
          <p
            v-else-if="facilityError"
            class="facility-status"
            role="alert"
          >
            {{ facilityError }} <button
              type="button"
              @click="loadFacilities"
            >
              다시 불러오기
            </button>
          </p>
          <div
            v-if="isLoading"
            class="sk-loading"
          >
            <span
              class="spinner-border"
              role="status"
            />
            <p>행정동 경계 데이터를 불러오는 중입니다…</p>
          </div>
          <p
            v-else-if="loadError"
            class="sk-error"
          >
            {{ loadError }}
          </p>
          <commerce-analysis-map
            v-else
            :features="mapFeatures"
            :style-by-code="styleByCode"
            :tip-by-code="tipByCode"
            :overlays="mapOverlays"
            :selected-code="selectedDongCode"
            :markers="facilityMarkers"
            @select="onMapSelect"
          >
            <div class="map-legend">
              <div class="lg-title">
                {{ indicatorLabel }}
              </div>
              <div class="score-bands">
                <span
                  v-for="band in scoreBands"
                  :key="band.label"
                ><i :style="{ background: band.color }" />{{ band.label }}</span>
              </div>
              <!-- 생애주기 테두리는 행정동 뷰에서만 그려지므로 범례도 동일 조건으로 표시 -->
              <template v-if="viewMode === 'dong' || scope !== 'ALL'">
                <div class="lg-title lc">
                  생애주기 (테두리)
                </div>
                <div
                  v-for="lc in lifecycles"
                  :key="lc.key"
                  class="lg-item"
                >
                  <span
                    class="lg-swatch"
                    :style="{ background: lc.color }"
                  />
                  <span class="lg-label">{{ lc.key }}</span>
                </div>
              </template>
            </div>
          </commerce-analysis-map>
          <p class="map-hint">
            {{ viewMode === 'sgg' ? `${areaProfile.districtLabel}을 클릭하면 행정동 단위로 확대됩니다` : '행정동을 클릭하면 상세 지표가 표시됩니다' }}
          </p>
        </div>
      </div>
      <aside
        class="analysis-panel"
        aria-label="상권 분석 결과"
        tabindex="0"
      >
        <div class="analysis-zone">
          <strong>분석 기준 설정</strong>
        </div>
        <section class="sk-card diag-card">
          <div class="card-hd">
            <h3>분석 지표 선택</h3><span class="hd-focus">{{ focusName }}</span>
          </div>
          <div
            class="analysis-lenses"
            role="group"
            aria-label="지도와 순위 지표 선택"
          >
            <button
              type="button"
              class="lens-card lens-total"
              :class="{ on: selectedIndicator === '종합' }"
              :aria-pressed="selectedIndicator === '종합'"
              @click="selectedIndicator = '종합'"
            >
              <span><small class="lens-question">상권 종합 활력</small><b>{{ totalLabel }}</b></span><strong>{{ formatNumber(totalAvg) }}<small>점</small></strong>
            </button>
            <div
              v-for="sector in sectorLenses"
              :key="sector.key"
              class="lens-card"
              :class="{ on: selectedIndicator === sector.field || sector.metrics.includes(selectedIndicator) }"
              :style="{ '--sector-color': sector.color }"
            >
              <button
                type="button"
                class="lens-main"
                :aria-pressed="selectedIndicator === sector.field"
                @click="selectedIndicator = sector.field"
              >
                <small class="lens-sector">부문 {{ sector.order }}</small>
                <small class="lens-question">{{ sector.question }}</small>
                <span class="lens-name">{{ sector.label }}<em v-if="sector.metrics.length === 1"> · {{ metricLabel(sector.metrics[0]) }}</em></span>
                <strong>{{ formatNumber(averageScore(focusRows, sector.field)) }}<small>점</small></strong>
              </button>
              <div
                v-if="sector.metrics.length > 1"
                class="lens-metrics"
              >
                <button
                  v-for="key in sector.metrics"
                  :key="key"
                  type="button"
                  :class="{ on: selectedIndicator === key }"
                  :aria-pressed="selectedIndicator === key"
                  @click="selectedIndicator = key"
                >
                  {{ metricLabel(key) }} {{ formatNumber(averageScore(focusRows, key)) }}
                </button>
              </div>
            </div>
          </div>
        </section>
        <section
          class="sk-card weights-card"
          aria-label="4부문 가중치 설정"
        >
          <div class="card-hd">
            <div class="hd-left">
              <h3>사용자 가중치 설정</h3>
            </div>
            <button
              type="button"
              class="weight-reset"
              @click="resetWeights"
            >
              기본값 복원
            </button>
          </div>
          <div
            v-for="sector in sectors"
            :key="sector.key"
            class="sector-weight"
          >
            <label :for="`commerce-weight-${sector.key}`">{{ sector.label }}</label>
            <input
              :id="`commerce-weight-${sector.key}`"
              type="range"
              min="0"
              max="100"
              step="1"
              :value="weights[sector.key]"
              :aria-valuetext="`반영 비중 ${formatNumber(weightShares[sector.key])}%`"
              @input="setWeight(sector.key, $event.target.value)"
            >
            <output :for="`commerce-weight-${sector.key}`">{{ formatNumber(weightShares[sector.key]) }}%</output>
          </div>
        </section>
        <div class="sk-card rank-card linked-card">
          <div class="card-hd">
            <div class="hd-left">
              <h3>{{ scope === 'ALL' && viewMode === 'sgg' ? `${areaProfile.districtLabel} 순위` : `${focusSggName} 행정동 순위` }}</h3>
            </div>
            <span class="indicator-chip">{{ indicatorLabel }}</span>
          </div>
          <div class="rk-list">
            <div
              v-for="(row, idx) in rankList"
              :key="row.code"
              class="rk-row"
              :class="{ active: row.code === selectedDongCode }"
              role="button"
              tabindex="0"
              :aria-pressed="isRankToggle ? row.code === selectedDongCode : undefined"
              :aria-label="`${idx + 1}위 ${row.name}, ${indicatorLabel} ${formatNumber(row.score)}${isRankToggle ? '' : ', 선택 시 행정동 화면으로 이동'}`"
              @click="onRankClick(row)"
              @keydown.enter.prevent="onRankClick(row)"
              @keydown.space.prevent="onRankClick(row)"
            >
              <span
                class="rk-no"
                :class="{ top: idx < 3 }"
              >{{ idx + 1 }}</span>
              <span class="rk-name">{{ row.name }}</span>
              <span
                v-if="row.lc"
                class="rk-lc"
                :style="{ color: lifecycleColor(row.lc) }"
              >{{ row.lc }}</span>
              <span class="rk-track"><span
                class="rk-fill"
                :style="{ width: scoreWidth(row.score) }"
              /></span>
              <b class="rk-score">{{ formatNumber(row.score) }}</b>
            </div>
            <p
              v-if="!rankList.length"
              class="ds-empty"
            >
              선택 조건에 해당하는 순위가 없습니다.
            </p>
          </div>
        </div>
        <div class="analysis-zone analysis-zone-region">
          <strong>선택 지역 분석 정보</strong><span>{{ focusName }}</span>
        </div>
        <section class="sk-card lifecycle-card">
          <div class="card-hd">
            <div class="hd-left">
              <h3>생애주기 분포</h3><button
                v-if="selectedLifecycle !== '전체'"
                type="button"
                class="weight-reset"
                @click="setLifecycle('전체')"
              >
                전체 보기
              </button>
            </div><span class="hd-unit">{{ scopeCaption }}</span>
          </div>
          <div class="lc-row">
            <div
              v-for="d in lifecycleDist"
              :key="d.key"
              class="sk-card lc-cell"
              :class="{ selected: selectedLifecycle === d.key }"
              role="button"
              tabindex="0"
              :aria-pressed="selectedLifecycle === d.key"
              @click="setLifecycle(selectedLifecycle === d.key ? '전체' : d.key)"
              @keydown.enter.prevent="setLifecycle(selectedLifecycle === d.key ? '전체' : d.key)"
              @keydown.space.prevent="setLifecycle(selectedLifecycle === d.key ? '전체' : d.key)"
            >
              <span class="lc-name">{{ d.key }} <small>{{ lifecycleRanges[d.key] }}</small></span>
              <b :style="{ color: d.color }">{{ formatNumber(d.count, 0) }}<small>개</small></b>
            </div>
          </div>
        </section>
        <div class="sk-card radar-card">
          <div class="card-hd">
            <div class="hd-left">
              <h3>5대 지표 레이더</h3>
            </div><span class="hd-unit">{{ areaProfile.shortName }} 평균 비교</span>
          </div>
          <div
            class="radar-box"
            role="img"
            :aria-label="radarAria"
          >
            <Radar
              :data="radarData"
              :options="radarOptions"
            />
          </div>
        </div>
        <div class="sk-card persona-card">
          <div class="card-hd">
            <div class="hd-left">
              <h3>상권 페르소나 및 기회 업종</h3>
            </div>
          </div>

          <div class="pc-sub">
            상권 페르소나 <span>{{ scopeCaption }}</span>
          </div>
          <div class="pc-donut-row">
            <div
              class="donut-box"
              role="img"
              :aria-label="donutAria"
            >
              <Doughnut
                :data="personaDonut"
                :options="donutOptions"
              />
            </div>
            <ul class="donut-legend">
              <li
                v-for="p in personas"
                :key="p.code"
              >
                <span
                  class="dot"
                  :style="{ background: p.color }"
                />{{ p.name }}
              </li>
            </ul>
          </div>
          <div class="pc-cards">
            <div
              v-for="p in personas"
              :key="p.code"
              class="pc-cell"
              :class="{ selected: selectedDong?.persona === p.name }"
            >
              <div class="pc-top">
                <b>{{ p.name }}</b>
                <span
                  class="pc-cnt"
                  :style="{ color: p.color }"
                >{{ formatNumber(p.count, 0) }}개</span>
              </div>
              <p class="persona-description">
                {{ personaDescriptions[p.code] }}
              </p>
            </div>
          </div>

          <div class="pc-sub mt">
            잠재 수요 업종 상위 10개 <span>{{ focusName }}</span>
          </div>
          <div class="demand-list">
            <div
              v-for="d in demandTop10"
              :key="d.key"
              class="d-row"
              role="button"
              tabindex="0"
              :aria-label="`${d.region} ${d.name} 업종 맞춤 탐색 열기`"
              @click="exploreIndustry(d)"
              @keydown.enter.prevent="exploreIndustry(d)"
              @keydown.space.prevent="exploreIndustry(d)"
            >
              <span class="d-ksic">{{ d.ksic }}</span>
              <span class="d-name">{{ d.name }}</span>
              <span
                class="d-badge"
                :class="{ 'no-opportunity': !d.opportunity }"
              >{{ d.opportunity ? '기회' : '—' }}</span>
              <div class="d-track">
                <span
                  class="d-fill"
                  :style="{ width: scoreWidth(d.score) }"
                />
              </div>
              <b class="d-score">{{ formatNumber(d.score) }}</b>
              <span
                class="d-go"
                aria-hidden="true"
              >›</span>
            </div>
            <p
              v-if="!demandTop10.length"
              class="ds-empty"
            >
              선택 범위에 잠재 수요 자료가 없습니다.
            </p>
          </div>
        </div>
        <div class="sk-card dong-card">
          <div class="card-hd">
            <div class="hd-left">
              <h3>{{ selectedDong ? selectedDong.name : '행정동 상세' }}</h3>
            </div>
            <span
              v-if="selectedDong"
              class="lc-badge"
              :style="{ background: lifecycleColor(selectedDong.lc) }"
            >{{ selectedDong.lc }}</span>
          </div>
          <div
            v-if="selectedDong"
            class="dong-summary"
          >
            <p
              v-if="selectedDong.idct_jgmt_rsn"
              class="data-note"
            >
              {{ selectedDong.idct_jgmt_rsn }}
            </p>
            <div class="ds-row">
              <span>종합활력지수</span><b>{{ selectedDong['종합'] }}</b>
            </div>
            <div class="ds-row">
              <span>상권 페르소나</span><b>{{ selectedDong.persona }}</b>
            </div>
            <div class="detail-values">
              <div
                v-for="item in selectedFacts"
                :key="item.label"
              >
                <span>{{ item.label }}</span><strong>{{ formatNumber(item.value, item.decimals ?? 0) }}<small>{{ item.unit }}</small></strong>
              </div>
            </div>
            <h4 class="detail-heading">
              생활 시설
            </h4>
            <div class="detail-facilities">
              <span
                v-for="item in selectedFacilityCounts"
                :key="item.key"
              >{{ item.label }} <b>{{ formatNumber(item.count, 0) }}</b></span>
            </div>
            <h4 class="detail-heading">
              4부문 지수
            </h4>
            <div class="detail-sectors">
              <div
                v-for="sector in sectors"
                :key="sector.key"
              >
                <span>{{ sector.label }}</span><b>{{ formatNumber(selectedDong[sector.field]) }}</b>
              </div>
            </div>
            <h4 class="detail-heading">
              5대 지표·세부 지표 <small>{{ areaProfile.shortName }} 평균과 비교</small>
            </h4>
            <div
              v-for="m in metrics"
              :key="m.key"
              class="detail-metric-group"
            >
              <div class="ds-bar ds-main">
                <span class="ds-name">{{ m.label }}</span>
                <span class="ds-track"><span
                  class="ds-fill"
                  :style="comparisonBar(selectedDong[m.key], m.key).bar"
                /><i
                  class="ds-average"
                  :style="{ left: comparisonBar(selectedDong[m.key], m.key).baseline }"
                  :title="`${areaProfile.shortName} 평균 ${formatNumber(averageScore(bundle.regions, m.key))}`"
                /></span>
                <b>{{ formatNumber(selectedDong[m.key]) }}</b>
              </div>
              <div
                v-for="item in submetrics.filter(item => item.metric === m.key)"
                :key="item.field"
                class="ds-bar ds-sub"
              >
                <span class="ds-name">{{ item.label }}</span><span class="ds-track"><span
                  class="ds-fill"
                  :style="comparisonBar(selectedDong[item.field], item.field).bar"
                /><i
                  class="ds-average"
                  :style="{ left: comparisonBar(selectedDong[item.field], item.field).baseline }"
                  :title="`${areaProfile.shortName} 평균 ${formatNumber(averageScore(bundle.regions, item.field))}`"
                /></span><b>{{ formatNumber(selectedDong[item.field]) }}</b>
              </div>
            </div>
          </div>
          <p
            v-else
            class="ds-empty"
          >
            지도 또는 순위 목록에서 행정동을 선택하면 상세 정보가 표시됩니다.
          </p>
        </div>
      </aside>
    </div>
    <commerce-data-explorer
      ref="explorer"
      class="sk-card trends-card"
      :scope="scope"
      :dong="selectedDongCode"
      :scope-name="focusName"
      :bundle="bundle"
    />
  </div>
</template>

<script setup>
import { region as areaProfile } from '@/utils/region.mjs'
import { ref, shallowRef, reactive, computed, watch, onMounted, onBeforeUnmount, onActivated, onDeactivated } from 'vue'
import { useAssistantContext } from '@/assistant/context'
import { Radar, Doughnut } from 'vue-chartjs'
import {
	Chart as ChartJS, RadialLinearScale, ArcElement, PointElement, LineElement, Filler, Tooltip, Legend,
} from 'chart.js'
import { loadBoundaries, featureCentroid } from '@/utils/boundaries'
import {
	METRICS, LIFECYCLES, PERSONAS, formatNumber, formatPeriod, scoreWidth, escapeHtml, commerceBoundaryCode,
	averageScore, sigunSummaries, scopeRegions, classificationCounts, potentialDemandCases, COMMERCE_SCORE_BANDS, commerceScoreColor, numberOrNull,
	lifecycleColor, sumField, ratioFields, normalizeFacilities, requestCommerceData,
} from '@/utils/commerceDatamart.mjs'
import { COMMERCE_SECTORS, COMMERCE_FACILITY_TYPES, defaultCommerceWeights, equalCommerceWeights, commerceWeightShares, applyCommerceWeights, compareCommerceScores, selectCommerceFacilities, commerceFacilityMarkers } from '@/utils/commerceDiagnosis.mjs'
import CommerceAnalysisMap from './CommerceAnalysisMap.vue'
import DataFreshness from '@/components/visual/DataFreshness.vue'
import CommerceDataExplorer from './CommerceDataExplorer.vue'
import { commerceReportChart, reportMetric } from '../report.mjs'
import { loadSigunBoundaries } from '@/utils/boundaries'
const sigunBoundaries = shallowRef({ features: [] })

ChartJS.register(RadialLinearScale, ArcElement, PointElement, LineElement, Filler, Tooltip, Legend)

const props = defineProps({ bundle: { type: Object, required: true } })
const emit = defineEmits(['reload', 'explore-industry'])
const sectors = COMMERCE_SECTORS
const weights = reactive(defaultCommerceWeights())
const customWeights = computed(() => !equalCommerceWeights(weights))
const weightShares = computed(() => commerceWeightShares(weights))
const totalLabel = computed(() => customWeights.value ? '맞춤 활력지수' : '종합활력지수')
const analysisRegions = computed(() => applyCommerceWeights(props.bundle.regions, weights))
const baseDate = computed(() => formatPeriod(props.bundle.meta.period))
const metrics = METRICS
const lifecycles = LIFECYCLES
const vitality = computed(() => Object.fromEntries(analysisRegions.value.map(row => [row.code, row])))
const sggValues = computed(() => sigunSummaries(analysisRegions.value))
const sggNames = computed(() => Object.fromEntries(Object.entries(sggValues.value).map(([code, row]) => [code, row.name])))
const cbAvg = computed(() => METRICS.map(metric => averageScore(analysisRegions.value, metric.key)))
const cbTotalAvg = computed(() => averageScore(analysisRegions.value, '종합'))
const scopeRows = computed(() => scopeRegions(analysisRegions.value, scope.value))
const focusRows = computed(() => scopeRegions(analysisRegions.value, scope.value, selectedDongCode.value))
const demandTop10 = computed(() => potentialDemandCases(props.bundle, scope.value, selectedDongCode.value))
function sggCodeOf(code) { return sggValues.value[String(code)] ? String(code) : vitality.value[String(code)]?.sgg_cd }
function dongsOfSgg(code, metric) {
	return analysisRegions.value.filter(row => row.sgg_cd === code).sort((a, b) => compareCommerceScores(a, b, metric))
}
const scoreBands = [...COMMERCE_SCORE_BANDS].reverse()
const vitalityColor = commerceScoreColor
const sectorLenses = COMMERCE_SECTORS.map((sector, index) => ({
 ...sector, order: index + 1,
 question: ['유동·체류 인구 수준', '매출 규모 및 점포 지속성', '생활시설 다양성', '교통 접근성'][index],
 metrics: [['집객'], ['운영', '안정'], ['환경'], ['공간']][index],
 color: index === 3 ? '#ef4444' : sector.color,
}))
const metricLabel = key => METRICS.find(metric => metric.key === key)?.label || key
const lifecycleRanges = { 활성: '상위 25%', 성장: '25~50%', 안정: '50~75%', 전환: '하위 25%' }
const personaDescriptions = { P1: '20~30대, 주말소비', P2: '30~40대, 주거중심', P3: '50대 이상, 의료·근린', P4: '평일 점심·저녁', P5: '외지인·관광 여가', P6: '복합 특성 지역' }
const submetrics = [
 ['attract_stay_scr', '체류', '#8b5cf6'], ['attract_dnsty_scr', '인구 밀도', '#8b5cf6'],
 ['oper_cnsm_scr', '소비', '#f59e0b'], ['oper_prdctv_scr', '매출 생산성', '#f59e0b'],
 ['stbl_stup_scr', '창업', '#3b82f6'], ['stbl_srvl_scr', '생존', '#3b82f6'],
 ['env_infra_scr', '생활 인프라', '#10b981'], ['env_mix_scr', '업종 다양성', '#10b981'],
 ['spce_pbtr_scr', '대중교통', '#ef4444'], ['spce_car_scr', '차량 접근', '#ef4444'],
].map(([field, label, color], index) => ({ field, label, color, metric: ['집객', '운영', '안정', '환경', '공간'][Math.floor(index / 2)] }))
function comparisonBar(value, field) {
 const score = numberOrNull(value)
 const mean = averageScore(props.bundle.regions, field)
 // Keep the source score unchanged; only the visual scale is clipped to the chart bounds.
 const position = input => Math.max(0, Math.min(100, (input - 20) / 60 * 100))
 const baseline = mean === null ? 50 : position(mean)
 const point = score === null ? baseline : position(score)
 return { baseline: `${baseline}%`, bar: { left: `${Math.min(point, baseline)}%`, width: `${Math.abs(point - baseline)}%`, background: score >= mean ? '#38c4f0' : '#f87171' } }
}
const selectedFacts = computed(() => {
 const row = selectedDong.value
 if (!row) return []
 return [
  { label: '주민등록인구', value: row.ppltn_cnt, unit: '명' }, { label: '평균 생활인구', value: row.avg_dlylvng_ppltn_cnt, unit: '명', decimals: 2 },
  { label: '가구 수', value: row.hh_cnt, unit: '가구' }, { label: '1인 가구', value: row.onepsn_hh_cnt, unit: '가구' },
  { label: '영업 점포', value: row.crtr_sals_stor_cnt, unit: '개' }, { label: '개업 점포', value: row.opbiz_stor_cnt, unit: '개' },
  { label: '폐업 점포', value: row.clsbiz_stor_cnt, unit: '개' }, { label: '카드매출 누계', value: numberOrNull(row.crcd_use_amt) === null ? null : Number(row.crcd_use_amt) / 1e8, unit: '억원', decimals: 2 },
  { label: '외지인 매출 비중', value: ratioFields([row], 'otsd_sigun_crcd_use_amt', 'crcd_use_amt'), unit: '%', decimals: 2 },
  { label: '주말 매출 비중', value: ratioFields([row], 'wknd_crcd_use_amt', 'crcd_use_amt'), unit: '%', decimals: 2 },
 ]
})
const selectedFacilityCounts = computed(() => facilityTypes.map(item => ({ ...item, count: facilitiesLoading.value || facilityError.value ? '—' : facilities.value.filter(facility => facility.dongCode === selectedDongCode.value && facility.type === item.key).length })))

// 좌표 배열이 매우 커서 deep-reactive 프록시 비용을 피하기 위해 shallowRef 사용
const allFeatures = shallowRef([])
const isLoading = ref(true)
const loadError = ref('')
const scope = ref('ALL')             // 'ALL' | 시군 코드
const viewMode = ref('sgg')          // 'sgg' | 'dong' (지도 단위 토글)
const isProvinceMap = computed(() => scope.value === 'ALL' && viewMode.value === 'sgg')
const selectedDongCode = ref(null)
const selectedIndicator = ref('종합')
const selectedLifecycle = ref('전체')
const indicatorOptions = computed(() => [{ key: '종합', label: totalLabel.value }, ...sectorLenses.map(sector => ({ ...sector, key: sector.field })), ...METRICS])
const indicatorLabel = computed(() => indicatorOptions.value.find(m => m.key === selectedIndicator.value)?.label)
const indicatorColor = computed(() => indicatorOptions.value.find(metric => metric.key === selectedIndicator.value)?.color || '#38c4f0')
const facilityColors = { market: '#f472b6', mall: '#fb923c', univ: '#a78bfa', hospital: '#f87171', clinic: '#fca5a5', pharmacy: '#fecaca', bus: '#60a5fa', rail: '#22d3ee', terminal: '#38bdf8', parking: '#facc15', culture: '#34d399', sports: '#4ade80' }
const facilityTypes = COMMERCE_FACILITY_TYPES.map(item => ({ ...item, color: facilityColors[item.key] }))
const facilityGroups = [
 ['상권 앵커', ['market', 'mall', 'univ']], ['의료', ['hospital', 'clinic', 'pharmacy']],
 ['교통', ['bus', 'rail', 'terminal', 'parking']], ['문화·체육', ['culture', 'sports']],
].map(([label, keys]) => ({ label, items: keys.map(key => facilityTypes.find(item => item.key === key)) }))
const enabledFacilities = ref(['market'])
const facilities = shallowRef([])
const facilityMeta = shallowRef(null)
const facilitiesLoading = ref(false)
const facilityError = ref('')
const facilityRegions = computed(() => focusRows.value.filter(row => selectedLifecycle.value === '전체' || row.lc === selectedLifecycle.value))
const scopedFacilities = computed(() => selectCommerceFacilities(facilities.value, facilityRegions.value))
const facilityCounts = computed(() => Object.fromEntries(facilityTypes.map(item => [item.key,
 facilitiesLoading.value || facilityError.value ? null : scopedFacilities.value.filter(facility => facility.type === item.key).length,
])))
const facilityMarkers = computed(() => commerceFacilityMarkers(scopedFacilities.value, facilityRegions.value, enabledFacilities.value)
	.map(marker => {
		const color = facilityColors[marker.category] || marker.color
		return { ...marker, color, html: marker.html.replace(marker.color, color) }
	}))
let facilityController
let facilitiesPeriod = ''
async function loadFacilities() {
	facilityController?.abort()
	const controller = new AbortController()
	facilityController = controller
	const period = props.bundle.meta.period
	facilities.value = []; facilitiesLoading.value = true; facilityError.value = ''; facilitiesPeriod = ''
	facilityMeta.value = null
	try {
		const payload = await requestCommerceData('facilities', { signal: controller.signal, params: { service: 'commerce', period } })
		if (!Array.isArray(payload.rows) || String(payload.meta.period) !== period) throw new Error('시설 위치의 기준월을 확인해 주세요.')
		if (!controller.signal.aborted) {
			facilities.value = normalizeFacilities(payload.rows, props.bundle.regions, period, payload.meta)
			facilitiesPeriod = period
			facilityMeta.value = payload.meta
		}
	} catch (error) {
		if (!controller.signal.aborted) facilityError.value = error.message || '시설 위치를 불러오지 못했습니다.'
	} finally {
		if (facilityController === controller) facilitiesLoading.value = false
	}
}
function toggleFacility(key) {
	enabledFacilities.value = enabledFacilities.value.includes(key) ? enabledFacilities.value.filter(value => value !== key) : [...enabledFacilities.value, key]
}
watch(() => props.bundle.meta.period, loadFacilities, { immediate: true })
onActivated(() => { if (!facilitiesLoading.value && facilitiesPeriod !== props.bundle.meta.period) loadFacilities() })
onDeactivated(() => { facilityController?.abort(); facilitiesLoading.value = false })

const focusSggName = computed(() => sggValues.value[scope.value]?.name || areaProfile.shortName)
const focusName = computed(() => {
	if (selectedDong.value) {
		// 도 전체+행정동 모드에서도 실제 소속 시군명 표기 (vitality.value.sgg)
		return `${selectedDong.value.sgg || focusSggName.value} ${selectedDong.value.name}`
	}
	return scope.value === 'ALL' ? `${areaProfile.name} 전체` : focusSggName.value
})
const scopeCaption = computed(() =>
	scope.value === 'ALL' ? `${props.bundle.regions.length}개 행정동` : `${focusSggName.value} ${sggValues.value[scope.value]?.dong_count}개 행정동`
)

// KPI: 도 전체 / 시군 / 행정동 선택 반영
const kpiValues = computed(() => {
	if (selectedDong.value) return METRICS.map(m => selectedDong.value[m.key])
	if (scope.value !== 'ALL' && sggValues.value[scope.value]) return METRICS.map(m => sggValues.value[scope.value][m.key])
	return cbAvg.value
})
const totalAvg = computed(() => {
	if (selectedDong.value) return selectedDong.value['종합']
	if (scope.value !== 'ALL' && sggValues.value[scope.value]) return sggValues.value[scope.value]['종합']
	return cbTotalAvg.value
})

// 생애주기·페르소나 (스코프 집계)
const lifecycleDist = computed(() => classificationCounts(scopeRows.value, 'lc', LIFECYCLES))
const personas = computed(() => classificationCounts(scopeRows.value, 'persona', PERSONAS))

// 레이더: 충북 평균 vs 현재 선택
const radarData = computed(() => {
	const datasets = [{
		label: `${areaProfile.shortName} 평균`,
		data: cbAvg.value,
		borderColor: '#f87171',
		borderDash: [5, 4],
		backgroundColor: 'transparent',
		pointRadius: 3,
	}]
	if (selectedDong.value || scope.value !== 'ALL') {
		datasets.push({
			label: selectedDong.value ? selectedDong.value.name : focusSggName.value,
			data: kpiValues.value,
			borderColor: '#38c4f0',
			backgroundColor: 'rgba(33,212,253,0.2)',
			pointRadius: 3,
		})
	} else {
		datasets[0].label = `현재 선택 (${areaProfile.shortName} 전체)`
		datasets[0].borderColor = '#38c4f0'
		datasets[0].backgroundColor = 'rgba(33,212,253,0.16)'
	}
	return { labels: METRICS.map(m => m.label), datasets }
})
// 스크린리더용 차트 요약 텍스트
const radarAria = computed(() =>
	`5대 지표 레이더 차트. ${focusName.value}: ` +
	METRICS.map((m, i) => `${m.label} ${formatNumber(kpiValues.value[i])}점`).join(', ')
)
const donutAria = computed(() =>
	`상권 페르소나 분포 도넛 차트. ` +
	personas.value.map(p => `${p.name} ${formatNumber(p.count, 0)}개`).join(', ')
)

const radarOptions = computed(() => ({
	responsive: true,
	maintainAspectRatio: false,
	scales: {
		r: {
			min: Math.floor(Math.min(20, ...kpiValues.value.filter(Number.isFinite), ...cbAvg.value.filter(Number.isFinite)) / 10) * 10,
			max: Math.ceil(Math.max(80, ...kpiValues.value.filter(Number.isFinite), ...cbAvg.value.filter(Number.isFinite)) / 10) * 10,
			ticks: { stepSize: 10, callback: value => formatNumber(value), color: '#5d7894', backdropColor: 'transparent', font: { size: 13 } },
			grid: { color: 'rgba(113,179,216,.18)' },
			angleLines: { color: 'rgba(113,179,216,.18)' },
			pointLabels: { color: '#a7c4d7', font: { size: 13, weight: '600' } },
		},
	},
	plugins: { legend: { position: 'bottom', labels: { boxWidth: 12, color: '#a7c4d7', font: { size: 13 } } }, tooltip: { titleFont: { size: 13 }, bodyFont: { size: 13 }, callbacks: { label: context => `${context.dataset.label}: ${formatNumber(context.parsed.r)}점` } } },
}))

// 페르소나 도넛
const personaDonut = computed(() => ({
	labels: personas.value.map(p => p.name),
	datasets: [{
		data: personas.value.map(p => p.count),
		backgroundColor: personas.value.map(p => p.color),
		borderWidth: 2,
		borderColor: '#0c2237',
	}],
}))
const donutOptions = {
	responsive: true,
	maintainAspectRatio: false,
	cutout: '58%',
	plugins: { legend: { display: false }, tooltip: { titleFont: { size: 13 }, bodyFont: { size: 13 }, callbacks: { label: context => `${context.label}: ${formatNumber(context.parsed, 0)}개` } } },
}

// ---- 지도 ----
const mapFeatures = computed(() => {
	if (isProvinceMap.value) return sigunBoundaries.value.features.map(feature => ({ ...feature, properties: { ...feature.properties, adm_cd: String(feature.properties.sigun_cd) } }))
	if (scope.value === 'ALL') return allFeatures.value
	return allFeatures.value.filter(f => sggCodeOf(f.properties.adm_cd) === scope.value)
})

const styleByCode = computed(() => {
	const m = {}
	mapFeatures.value.forEach(f => {
		const code = f.properties.adm_cd
		if (viewMode.value === 'sgg' && scope.value === 'ALL') {
			const s = sggValues.value[sggCodeOf(code)]
			m[code] = { fillColor: vitalityColor(s?.[selectedIndicator.value]), strokeColor: '#94d4f2', strokeWeight: 1, fillOpacity: 0.9 }
		} else {
			const d = vitality.value[code]
			if (!d) { m[code] = { fillColor: '#EDE9FE' }; return }
			const visible = selectedLifecycle.value === '전체' || d.lc === selectedLifecycle.value
			m[code] = {
				fillColor: visible ? vitalityColor(d[selectedIndicator.value]) : '#173043',
				strokeColor: lifecycleColor(d.lc),
				strokeWeight: 2.2,
				strokeOpacity: visible ? 1 : 0.2,
				fillOpacity: visible ? 0.66 : 0.16,
			}
		}
	})
	return m
})

const tipByCode = computed(() => {
	const m = {}
	mapFeatures.value.forEach(f => {
		const code = f.properties.adm_cd
		if (viewMode.value === 'sgg' && scope.value === 'ALL') {
			const s = sggValues.value[sggCodeOf(code)]
			if (s) m[code] = tipHtml(s.name, s[selectedIndicator.value], null)
		} else {
			const d = vitality.value[code]
			if (d) m[code] = tipHtml(d.name, d[selectedIndicator.value], d.lc)
		}
	})
	return m
})
function tipHtml(name, score, lc) {
	const lcHtml = lc ? `<span style="color:${lifecycleColor(lc)};font-weight:700;"> · ${escapeHtml(lc)}</span>` : ''
	return `<div style="padding:8px 12px;font-size:13px;line-height:1.5;min-width:120px;">
		<strong style="font-size:13px;color:#edf8ff;">${escapeHtml(name)}</strong>${lcHtml}<br/>
		<span style="color:#71e4ff;font-weight:700;">${indicatorLabel.value} ${formatNumber(score)}</span></div>`
}

const mapOverlays = computed(() => {
	if (!allFeatures.value.length) return []
	if (viewMode.value === 'sgg' && scope.value === 'ALL') {
		return mapFeatures.value.map(feature => {
			const cd = feature.properties.adm_cd
			const point = featureCentroid(feature)
			const s = sggValues.value[cd]
			return point && {
				...point,
				html: `${escapeHtml(s?.name || feature.properties.adm_nm)}<br/><b style="color:#71e4ff">${formatNumber(s?.[selectedIndicator.value])}</b>`,
			}
		}).filter(Boolean)
	}
	// 행정동 모드: 도 전체(153개)는 과밀 방지를 위해 라벨 생략, 시군 스코프에서만 표시
	if (scope.value === 'ALL') return []
	return mapFeatures.value.map(f => {
		const code = f.properties.adm_cd
		const d = vitality.value[code]
		if (!d) return null
		const c = featureCentroid(f)
		return c && { lat: c.lat, lng: c.lng, html: `${escapeHtml(d.name)} <b style="color:#71e4ff">${formatNumber(d[selectedIndicator.value])}</b>` }
	}).filter(Boolean)
})

const selectedDong = computed(() =>
	vitality.value[selectedDongCode.value] || null
)

// 순위 리스트 (시군 모드=드릴다운 내비게이션, 그 외=행정동 선택 토글)
const isRankToggle = computed(() => !(scope.value === 'ALL' && viewMode.value === 'sgg'))
const rankList = computed(() => {
	if (scope.value === 'ALL' && viewMode.value === 'sgg') {
		return Object.entries(sggValues.value)
			.map(([cd, s]) => ({ code: cd, name: s.name, lc: null, score: s[selectedIndicator.value] }))
			.filter(row => Number.isFinite(row.score))
			.sort(compareCommerceScores)
	}
	if (scope.value === 'ALL') {
		// 도 전체 행정동 순위도 선택 범위의 모든 관측치를 제공한다.
		return Object.entries(vitality.value)
			.filter(([, v]) => selectedLifecycle.value === '전체' || v.lc === selectedLifecycle.value)
			.map(([code, v]) => ({ code, name: v.name, lc: v.lc, score: v[selectedIndicator.value] }))
			.filter(row => Number.isFinite(row.score))
			.sort(compareCommerceScores)
	}
	return dongsOfSgg(scope.value, selectedIndicator.value)
		.filter(d => selectedLifecycle.value === '전체' || d.lc === selectedLifecycle.value)
		.map(d => ({ code: d.code, name: d.name, lc: d.lc, score: d[selectedIndicator.value] }))
		.filter(row => Number.isFinite(row.score))
})

const explorer = ref(null)
function buildReport() {
	const area = focusName.value
	const rankScope = scope.value === 'ALL' ? areaProfile.name + ' 전체' : focusSggName.value
	const unit = isProvinceMap.value ? '시군' : '행정동'
	const explorerReport = explorer.value?.reportSection()
	if (!explorerReport) throw new Error('상권 데이터 탐색을 불러온 뒤 다시 시도해 주세요.')
	const sectorRows = sectors.map(sector => [
		sector.label, formatNumber(averageScore(focusRows.value, sector.field)), formatNumber(weightShares.value[sector.key]),
	])
	const selectedFacilities = facilityTypes.filter(item => enabledFacilities.value.includes(item.key))
	return {
		title: '상권 종합 활력 진단 보고서', subtitle: area,
		conditions: [
			{ label: '선택 지역', value: area }, { label: '기준 시점', value: baseDate.value },
			{ label: '순위 범위', value: rankScope + ' · ' + unit }, { label: '분석 지표', value: indicatorLabel.value },
			{ label: '생애주기 필터', value: selectedLifecycle.value }, { label: '지도 시설', value: selectedFacilities.map(row => row.label).join(' · ') || '선택 없음' },
			{ label: '데이터 탐색', value: explorerReport.title },
		],
		sections: [
			{ title: '선택 지역 상권 활력', description: area + ' · ' + baseDate.value,
				metrics: [reportMetric(totalLabel.value, totalAvg.value, '점'), ...metrics.map((metric, i) => reportMetric(metric.label, kpiValues.value[i], '점'))],
				tables: [{ title: '부문별 지수와 반영 비중', headers: ['부문', '지수(점)', '반영 비중(%)'], rows: sectorRows }],
				charts: [commerceReportChart('선택 지역과 ' + areaProfile.shortName + ' 평균 비교', radarData.value, '점')],
				notes: [selectedDong.value?.idct_jgmt_rsn].filter(Boolean) },
			{ title: '지역별 순위와 생애주기', description: rankScope + ' · ' + indicatorLabel.value,
				tables: [{ title: unit + ' 상위 ' + Math.min(rankList.value.length, 10) + '곳', headers: ['순위', '지역', indicatorLabel.value + '(점)'],
					rows: rankList.value.slice(0, 10).map((row, i) => [i + 1, row.name, formatNumber(row.score)]) },
				{ title: scopeCaption.value + ' 생애주기 분포', headers: ['생애주기', '구간', '행정동 수'], rows: lifecycleDist.value.map(row => [row.key, lifecycleRanges[row.key], row.count]) },
				{ title: '잠재 수요 업종 상위 ' + demandTop10.value.length + '개 · ' + area, headers: ['업종 코드', '업종', '잠재수요지수', '기회'],
					rows: demandTop10.value.map(row => [row.ksic, row.name, formatNumber(row.score), row.opportunity ? '해당' : '—']) }] },
			explorerReport,
			{ title: '지표 정의와 자료', tables: [{ headers: ['항목', '산출 기준'], rows: [
				['자료', areaProfile.name + ' 상권 활력 데이터마트 · ' + baseDate.value],
				['종합활력지수', '동일 가중치에서 데이터마트의 종합활력지수를 사용합니다.'],
				['맞춤 활력지수', '반영하는 부문별 점수와 가중치의 곱을 합산해 가중치 합계로 나눕니다.'],
				['지역 평균', '선택 범위에서 해당 지수 값이 있는 행정동의 산술평균입니다.'],
				['생애주기', '선택 범위 내 행정동을 데이터마트의 생애주기 분류별로 집계합니다.'],
			] }] },
		],
	}
}
defineExpose({ buildReport })

// Only the visible tab is registered by the shared keep-alive-aware composable.
useAssistantContext('commerce', () => {
	if (isLoading.value || loadError.value) return null
	return {
		service: 'commerce', title: '상권 종합 활력 진단', route: '/visual/commerce',
		contextLabel: `종합 진단 · ${focusName.value} · ${baseDate.value}`,
		dataMode: 'datamart', dataNote: '지역별 상권 활력지수·생애주기·페르소나 분석',
		suggestedQuestions: ['현재 화면을 설명해줘', '선택 지역의 강점과 감점 요인을 설명해줘', '생애주기와 페르소나를 설명해줘', '기회업종 지수는 어떻게 해석해야 해?'],
		sections: [{
			id: 'conditions', label: '상권 분석 조건', scope: focusName.value, period: baseDate.value,
			items: [{ label: '지도·순위 지표', value: indicatorLabel.value }, { label: '생애주기 필터', value: selectedLifecycle.value },
				...sectors.map(sector => ({ label: `${sector.label} 가중치`, value: weightShares.value[sector.key], unit: '%' }))],
		}, {
			id: 'indicators', label: '선택 지역 상권 지표', scope: focusName.value, period: baseDate.value,
			note: '기준년도 평균 50인 T점수. 행정동 미선택 시 해당 범위의 단순평균입니다.',
			items: [{ label: totalLabel.value, value: totalAvg.value ?? '미제공', unit: '점' }, ...METRICS.map((metric, index) => ({ label: metric.label, value: kpiValues.value[index] ?? '미제공', unit: '점' })),
				...sectors.map(sector => ({ label: sector.label, value: averageScore(focusRows.value, sector.field) ?? '미제공', unit: '점' })),
				...(selectedDong.value ? [{ label: '판정 사유', value: selectedDong.value.idct_jgmt_rsn || '미제공' }] : [])],
		}, {
			id: 'lifecycle', label: '생애주기 분포', scope: focusSggName.value, period: baseDate.value,
			note: `${areaProfile.districtLabel} 또는 도 전체 행정동의 종합지수 4분위 분류. 개별 행정동 선택·필터와 별도 집계.`,
			items: lifecycleDist.value.map(row => ({ label: row.key, value: row.count, unit: '개 행정동' })),
		}, {
			id: 'persona', label: '페르소나 분포', scope: focusSggName.value, period: baseDate.value,
			items: personas.value.map(row => ({ label: row.name, value: row.count, unit: '개 행정동' })),
		}, {
			id: 'ranking', label: `${indicatorLabel.value} 순위`, scope: focusSggName.value, period: baseDate.value,
			items: rankList.value.slice(0, 12).map((row, index) => ({ label: `${index + 1}위 ${row.name}`, value: row.score ?? '미제공', unit: '점' })),
		}, {
			id: 'opportunity', label: '잠재 수요 업종 TOP 10', scope: focusName.value, period: baseDate.value,
			note: '업종별 잠재수요지수와 기회지역 현황입니다. 행정동 미선택 시 선택 범위의 업종별 평균이며, 기회 표시는 제공된 Y 관측치가 있는 업종입니다.',
			items: demandTop10.value.map(row => ({ label: `${row.region} ${row.name} (${row.ksic})${row.opportunity ? ' · 기회' : ''}`, value: row.score, unit: '점' })),
		}, {
			id: 'observations', label: '원천 관측 요약', scope: focusName.value, period: baseDate.value,
			note: '카드매출은 분석기간 누계, 생활인구는 시간대 평균입니다.',
			items: [
				{ label: '분석기간 누계 카드매출', value: sumField(focusRows.value, 'crcd_use_amt') ?? '미제공', unit: '원' },
				{ label: '주말 카드매출 비중', value: ratioFields(focusRows.value, 'wknd_crcd_use_amt', 'crcd_use_amt') ?? '미제공', unit: '%' },
				{ label: '평균 생활인구', value: sumField(focusRows.value, 'avg_dlylvng_ppltn_cnt') ?? '미제공', unit: '명' },
				{ label: '기준일 영업 점포', value: sumField(focusRows.value, 'crtr_sals_stor_cnt') ?? '미제공', unit: '개' },
			],
		}, ...(selectedDong.value ? [{
			id: 'detail-scores', label: '행정동 부문·세부 지표', scope: focusName.value, period: baseDate.value,
			items: [...sectors, ...submetrics].map(item => ({ label: item.label, value: numberOrNull(selectedDong.value[item.field]) ?? '미제공', unit: '점' })),
		}] : [])],
	}
}, () => {
	if (isLoading.value || loadError.value) return null
	if (selectedDongCode.value && !selectedDong.value) return null
	const city = sggNames.value[scope.value]
	if (scope.value !== 'ALL' && !city) return null
	return { selectedMenu: '상권 활력 분석', route: '/visual/commerce',
		selectedAreaName: selectedDong.value ? `${selectedDong.value.sgg} ${selectedDong.value.name}` : scope.value === 'ALL' ? `${areaProfile.name} 전체` : city }
})

// ---- handlers ----
function setWeight(key, value) {
	weights[key] = Math.max(0, Math.min(100, Number(value) || 0))
	selectedIndicator.value = '종합'
}
function resetWeights() {
	Object.assign(weights, defaultCommerceWeights())
	selectedIndicator.value = '종합'
}
function exploreIndustry(row) { emit('explore-industry', { ksic: row.ksic, dong: selectedDongCode.value, scope: scope.value }) }
function setViewMode(mode) {
	if (mode === 'sgg') scope.value = 'ALL'
	viewMode.value = mode
	selectedLifecycle.value = '전체'
	// 모드 전환 시 이전 모드의 행정동 선택이 남으면 KPI/레이더/지도 강조가 불일치하므로 해제
	selectedDongCode.value = null
}
function onScopeChange(v) {
	scope.value = v
	selectedLifecycle.value = '전체'
	selectedDongCode.value = null
	// 복귀 경로(↩ 버튼/select ALL 재선택) 상태 통일: ALL=시군 뷰, 시군 선택=행정동 뷰
	viewMode.value = v === 'ALL' ? 'sgg' : 'dong'
}
function onMapSelect(code) {
	if (viewMode.value === 'sgg' && scope.value === 'ALL') {
		onScopeChange(sggCodeOf(code))
	} else {
		if (selectedLifecycle.value !== '전체' && vitality.value[code]?.lc !== selectedLifecycle.value) selectedLifecycle.value = '전체'
		selectedDongCode.value = selectedDongCode.value === code ? null : code
	}
}
function setLifecycle(lifecycle) {
	selectedLifecycle.value = lifecycle
	if (lifecycle !== '전체') viewMode.value = 'dong'
	selectedDongCode.value = null
}
function onRankClick(row) {
	if (scope.value === 'ALL' && viewMode.value === 'sgg') {
		onScopeChange(row.code)
	} else {
		selectedDongCode.value = selectedDongCode.value === row.code ? null : row.code
	}
}
function backToProvince() {
	onScopeChange('ALL')
}
function onReanalyze() {
	onScopeChange('ALL')
	resetWeights()
	enabledFacilities.value = ['market']
}

let alive = true
onBeforeUnmount(() => { alive = false; facilityController?.abort() })
onMounted(async () => {
	try {
		const [geojson, siguns] = await Promise.all([loadBoundaries(), loadSigunBoundaries()])
		if (!alive) return
		sigunBoundaries.value = siguns
		// Map selection uses the supplied 10-digit MOIS code, never a sliced statistical code.
		allFeatures.value = (geojson.features || []).map(feature => ({ ...feature, properties: { ...feature.properties, adm_cd: commerceBoundaryCode(feature) } }))
		if (props.bundle.regions.some(row => !allFeatures.value.some(feature => feature.properties.adm_cd === row.code))) throw new Error('분석 행정동과 지도 경계 코드가 일치하지 않습니다.')
		if (!allFeatures.value.length) throw new Error('행정동 경계 데이터가 비어 있습니다.')
	} catch (e) {
		console.error(e)
		loadError.value = `${e.message || '데이터를 불러오지 못했습니다.'}`
	} finally {
		isLoading.value = false
	}
})
</script>

<style lang="scss">
.commerce-diagnosis {
 .analysis-zone { display: flex; align-items: center; gap: 8px; margin: 4px 2px -4px; color: var(--dash-text); font-size: var(--dash-font-body); }
 .analysis-zone span { color: var(--dash-muted); font-size: 13px; }
 .analysis-lenses { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
 .lens-card { position: relative; min-width: 0; padding: 12px; border: 1px solid var(--dash-line); border-radius: 10px; background: var(--dash-panel-alt); color: var(--dash-text); }
 .lens-card.on { background: var(--dash-selected); border-color: var(--active-indicator); }
 .lens-card button, button.lens-card { cursor: pointer; }
 .lens-total { grid-column: 1 / -1; display: flex; justify-content: space-between; align-items: center; text-align: left; }
 .lens-total b { display: block; margin: 1px 0; font-size: var(--dash-font-body); font-weight: 600; }
 .lens-question { display: block; color: var(--dash-muted); font-size: 13px; font-weight: 400; }
 .lens-sector { display: block; margin-bottom: 3px; color: var(--dash-muted); font-size: 13px; font-weight: 400; }
 .lens-card strong { font-size: 24px; font-weight: 700; line-height: 1.35; } .lens-card strong small { color: var(--dash-muted); font-size: 13px; margin-left: 2px; }
 .lens-main { display: block; width: 100%; padding: 0; border: 0; color: var(--dash-text); background: transparent; text-align: left; font-size: var(--dash-font-body); font-weight: 600; }
 .lens-name { display: block; margin: 1px 0; line-height: 1.5; overflow-wrap: anywhere; } .lens-name em { color: var(--sector-color); font-style: normal; }
 .lens-main strong { display: block; margin-top: 2px; }
 .lens-metrics { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 6px; } .lens-metrics button { flex: 1 1 70px; font-size: 13px; border: 1px solid var(--dash-control-line); border-radius: 6px; background: var(--dash-panel-alt); padding: 4px; color: var(--dash-control-text); } .lens-metrics button.on { color: #fff; border-color: var(--dash-blue); background: var(--dash-blue); }
 .indicator-chip, .region-chip { display: inline-block; border: 1px solid var(--active-indicator); border-radius: 12px; padding: 2px 8px; color: var(--active-indicator); font-size: 13px; white-space: nowrap; }
 .region-chip { border-color: var(--dash-control-line); color: var(--dash-control-text); }
 .score-bands { display: grid; grid-template-columns: 1fr; gap: 4px; font-size: 13px; color: var(--dash-text); } .score-bands > span { display: flex; align-items: center; gap: 6px; white-space: nowrap; } .score-bands i { width: 14px; height: 10px; border-radius: 2px; }
 .lc-cell { cursor: pointer; } .lc-cell.selected { background: var(--dash-selected); outline: 1px solid var(--dash-cyan); }
 .pc-cell.selected { border-color: var(--dash-cyan); background: var(--dash-selected); } .persona-description { color: var(--dash-muted); font-size: 13px; line-height: 1.5; margin: 5px 0 0; }
 .detail-heading { margin: 15px 0 10px; color: var(--dash-text); font-size: var(--dash-font-section); font-weight: 600; } .detail-heading small { color: var(--dash-muted); font-size: 13px; font-weight: 400; }
 .detail-values { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; margin-top: 10px; } .detail-values > div { background: var(--dash-panel-alt); border: 1px solid var(--dash-line); border-radius: 7px; padding: 6px 8px; } .detail-values span { display: block; color: var(--dash-muted); font-size: 13px; } .detail-values strong { display: block; color: var(--dash-text); font-size: 20px; margin-top: 1px; overflow-wrap: anywhere; font-weight: 600; } .detail-values small { color: var(--dash-muted); font-size: 13px; margin-left: 3px; }
 .detail-facilities { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 5px; } .detail-facilities span { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 3px; border: 1px solid var(--dash-line); border-radius: 6px; padding: 4px 6px; color: var(--dash-muted); font-size: 13px; } .detail-facilities b { color: var(--dash-text); }
 .detail-sectors { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; } .detail-sectors > div { background: var(--dash-panel-alt); border: 1px solid var(--dash-line); border-radius: 7px; padding: 5px 2px; color: var(--dash-muted); font-size: 13px; text-align: center; } .detail-sectors b { display: block; color: #fff; font-size: 18px; font-weight: 600; }
 .ds-track { position: relative; } .ds-average { position: absolute; top: -3px; bottom: -3px; width: 1px; background: #c7d5e4; }

	.data-note { color: var(--dash-muted); font-size: 13px; line-height: 1.65; margin: 0 0 12px; }
	.facility-filters { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; margin: -2px 0 8px; flex-shrink: 0; }
	.facility-filters-label, .facility-group-label { color: var(--dash-muted); font-size: 13px; } .facility-group-label { margin-left: 6px; }
	.facility-filters button { display: inline-flex; align-items: center; gap: 4px; padding: 3px 9px; border: 1px solid var(--dash-control-line); border-radius: 14px; background: var(--dash-panel-alt); color: var(--dash-control-text); font-size: 13px; }
	.facility-filters button.on { background: var(--dash-selected); border-color: var(--dash-cyan); color: #fff; }
	.facility-filters button i { width: 8px; height: 8px; flex-shrink: 0; border-radius: 50%; background: var(--facility-color); }
	.facility-filters .facility-clear { margin-left: auto; border-color: transparent; background: transparent; }
	.facility-status { color: var(--dash-muted); font-size: 13px; margin: 0 0 8px; }
	.facility-status button, .weight-reset { padding: 0; color: var(--dash-cyan); font-size: 13px; background: transparent; border: 0; }
	.sector-weight { display: grid; grid-template-columns: 108px minmax(0, 1fr) 40px; gap: 8px; align-items: center; margin: 9px 0; font-size: var(--dash-font-body); }
	.sector-weight label { margin: 0; color: var(--dash-control-text); }
	.sector-weight input { width: 100%; min-width: 0; accent-color: var(--dash-cyan); }
	.sector-weight output { text-align: right; color: var(--dash-cyan); font-variant-numeric: tabular-nums; }
	.sector-scores { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; margin-top: 12px; }
	.sector-scores > div { padding: 6px 2px; border: 1px solid var(--dash-line); border-radius: 7px; background: var(--dash-panel-alt); text-align: center; }
	.sector-scores span { display: block; color: var(--dash-muted); font-size: 13px; }
	.sector-scores strong { display: block; margin-top: 3px; color: var(--dash-text); font-size: 18px; font-weight: 600; }
	.sector-scores small { margin-left: 2px; color: var(--dash-muted); font-size: 13px; font-weight: 400; }
	.d-region { display: block; color: var(--dash-muted); font-size: 13px; }
	display: flex; flex-direction: column; gap: 18px;
	.diagnosis-workspace { display: grid; grid-template-columns: minmax(0, 1fr) 470px; gap: 14px; align-items: start; }
	.map-column { display: flex; flex-direction: column; gap: 12px; min-height: 0; min-width: 0; }
	.analysis-panel { display: flex; flex-direction: column; gap: 12px; min-width: 0; max-height: 1060px; overflow-y: auto; scrollbar-width: thin; scrollbar-color: var(--dash-control-line) transparent; padding-right: 4px; outline-offset: -3px; }
	.analysis-panel > * { flex-shrink: 0; }
	.ctrl-bar { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 14px 16px; border-radius: 12px; }
	.fb-scope { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
	.fb-label { color: var(--dash-muted); font-size: 13px; }
	.fb-base { color: var(--dash-muted); font-size: 13px; }
	.scope-select { position: relative; display: inline-flex; align-items: center; }
	.scope-select select { appearance: none; background: var(--dash-panel-alt); color: #fff; border: 1px solid var(--dash-control-line); border-radius: 7px; padding: 7px 30px 7px 10px; font-size: var(--dash-font-body); font-weight: 500; cursor: pointer; }
	.scope-select .mdi { position: absolute; right: 10px; pointer-events: none; color: var(--dash-cyan); }
	.btn-reanalyze { display: inline-flex; align-items: center; gap: 5px; border: 1px solid var(--dash-control-line); border-radius: 8px; background: var(--dash-selected); color: var(--dash-cyan); padding: 7px 12px; font-size: var(--dash-font-body); font-weight: 500; cursor: pointer; }
	.btn-back { background: var(--dash-selected); border: 1px solid var(--dash-control-line); color: var(--dash-cyan); border-radius: 7px; padding: 5px 9px; font-size: 13px; cursor: pointer; }
	.map-card { display: flex; flex-direction: column; flex: 1; min-height: 0; padding: 14px 16px; border-radius: 12px; background: var(--dash-panel); box-shadow: none; }
	.map-card > .region-polygon-map { border-radius: 10px; background: var(--dash-map); }
	.map-card > .region-polygon-map { flex: none; height: 770px; min-height: 770px; }
	.map-card > .card-hd { flex-wrap: wrap; gap: 10px; }
	.map-card .hd-left { flex-wrap: wrap; }
	.view-toggle { display: inline-flex; padding: 0; border: 1px solid var(--dash-control-line); background: transparent; border-radius: 8px; overflow: hidden; }
	.view-toggle button { border: 0; background: transparent; color: var(--dash-muted); padding: 6px 13px; border-radius: 0; font-size: var(--dash-font-body); font-weight: 500; cursor: pointer; }
	.view-toggle button.on { background: var(--dash-blue); color: #fff; }
	.view-toggle button:disabled { opacity: .4; cursor: not-allowed; }
	.map-hint { margin: 8px 0 0; color: var(--dash-muted); font-size: 13px; text-align: center; }
	.map-legend { left: 14px; bottom: 14px; background: var(--dash-panel-alt); border: 1px solid var(--dash-control-line); border-radius: 9px; padding: 9px 11px; font-size: 13px; }
	.lg-title { color: var(--dash-text); font-weight: 600; margin-bottom: 4px; }
	.lg-title.lc { margin-top: 10px; }
	.lg-grad { display: flex; align-items: center; gap: 7px; color: var(--dash-muted); }
	.lg-item { display: flex; align-items: center; gap: 7px; padding: 2px 0; color: var(--dash-control-text); }
	.lg-swatch { width: 10px; height: 10px; border-radius: 3px; }
	.diag-card .card-hd, .radar-card .card-hd, .rank-card .card-hd { margin-bottom: 10px; }
	.diag-card .kpi-cells { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
	.kpi-cell { padding: 9px 10px; border-radius: 9px; border: 1px solid var(--dash-line); background: var(--dash-panel-alt); }
	.kc-name { display: block; color: var(--dash-muted); font-size: var(--dash-font-body); margin-bottom: 5px; }
	.kc-val { color: var(--dash-text); font-size: 24px; font-weight: 700; letter-spacing: -.03em; line-height: 1.35; }
	.kc-val small { font-size: 13px; color: var(--dash-muted); font-weight: 500; margin-left: 4px; }
	.kpi-cell.total { border-color: var(--dash-control-line); background: var(--dash-selected); }
	.kpi-cell.total .kc-val, .kpi-cell.total .kc-name { color: var(--dash-cyan); }
	.indicator-filters { display: flex; align-items: center; flex-wrap: wrap; gap: 5px; padding-top: 11px; }
	.indicator-filters > span { color: var(--dash-muted); font-size: 13px; min-width: 42px; }
	.indicator-filters button { padding: 5px 9px; border-radius: 6px; border: 1px solid var(--dash-control-line); background: var(--dash-panel-alt); color: var(--dash-control-text); font-size: 13px; cursor: pointer; }
	.indicator-filters button.on { color: #fff; border-color: var(--dash-blue); background: var(--dash-blue); }
	.radar-card { width: 100%; min-width: 0; max-width: 100%; }
	.radar-box { position: relative; width: 100%; min-width: 0; max-width: 100%; height: 250px; }
	.radar-box canvas { max-width: 100%; }
	.lc-row { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
	.lc-row .lc-cell { display: flex; flex-direction: column; align-items: center; gap: 3px; min-width: 0; padding: 12px 6px; text-align: center; }
	.lc-name { display: flex; flex-direction: column; gap: 2px; color: var(--dash-muted); font-size: var(--dash-font-body); line-height: 1.5; }
	.lc-cell b { font-size: 24px; font-weight: 700; line-height: 1.35; }
	.lc-cell small { margin-left: 3px; font-size: 13px; color: var(--dash-muted); font-weight: 500; }
	.pc-sub { font-size: var(--dash-font-body); font-weight: 600; color: var(--dash-text); margin: 4px 0 6px; line-height: 1.5; }
	.pc-sub > span { color: var(--dash-muted); font-size: 13px; font-weight: 500; margin-left: 7px; }
	.pc-sub.mt { margin-top: 12px; }
	.pc-donut-row { display: flex; align-items: center; gap: 12px; margin-bottom: 8px; }
	.donut-box { width: 150px; height: 150px; flex-shrink: 0; }
	.donut-legend { display: flex; flex-direction: column; gap: 5px; padding: 0; margin: 0; list-style: none; color: var(--dash-control-text); font-size: 13px; }
	.donut-legend li { display: flex; align-items: center; gap: 7px; }
	.donut-legend .dot { width: 7px; height: 7px; border-radius: 2px; flex-shrink: 0; }
	.pc-cards { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }
	.pc-cell { padding: 7px 9px; border: 1px solid var(--dash-line); border-radius: 8px; background: var(--dash-panel-alt); }
	.pc-top { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 4px; }
	.pc-top b { font-size: var(--dash-font-body); color: var(--dash-text); font-weight: 600; }
	.pc-cnt { font-size: var(--dash-font-body); font-weight: 600; white-space: nowrap; }
	.d-row { display: grid; grid-template-columns: 46px minmax(0, 1fr) 34px 70px 46px 14px; align-items: center; gap: 6px; padding: 9px 0; border-bottom: 1px solid var(--dash-line); cursor: pointer; font-size: var(--dash-font-body); line-height: 1.5; }
	.d-row:hover, .d-row:focus-visible { background: var(--dash-selected); }
	.d-row:last-child { border-bottom: 0; }
	.d-ksic { font-size: 13px; color: var(--dash-muted); }
	.d-name { color: var(--dash-text); min-width: 0; overflow-wrap: anywhere; }
	.d-badge { border-radius: 4px; background: #14532d66; color: #86efac; padding: 1px 0; font-size: 13px; text-align: center; } .d-badge.no-opportunity { color: var(--dash-muted); background: none; }
	.d-track { height: 4px; border-radius: 2px; background: var(--dash-selected); overflow: hidden; }
	.d-fill, .rk-fill { display: block; height: 100%; border-radius: 4px; background: var(--dash-cyan); }
	.d-score { text-align: right; color: var(--dash-cyan); font-size: var(--dash-font-body); font-weight: 600; } .d-go { color: var(--dash-muted); text-align: right; font-weight: 600; }
	.rk-list { max-height: 250px; overflow-y: auto; scrollbar-width: thin; scrollbar-color: var(--dash-control-line) transparent; }
	.rk-row { display: flex; align-items: center; gap: 8px; padding: 9px 2px; border-bottom: 1px solid var(--dash-line); cursor: pointer; min-height: 40px; }
	.rk-row:hover, .rk-row.active { background: var(--dash-selected); }
	.rk-row:focus-visible { outline: 2px solid var(--dash-cyan); outline-offset: -2px; }
	.rk-no { flex: 0 0 20px; text-align: center; color: var(--dash-muted); font-size: 13px; }
	.rk-no.top { color: var(--dash-cyan); font-weight: 600; }
	.rk-name { flex: 0 0 150px; color: var(--dash-text); font-size: var(--dash-font-body); white-space: normal; overflow: hidden; text-overflow: ellipsis; overflow-wrap: anywhere; line-height: 1.5; }
	.rk-lc { font-size: 13px; }
	.rk-track { flex: 1; height: 4px; background: var(--dash-selected); border-radius: 4px; overflow: hidden; }
	.rk-score { width: 44px; text-align: right; color: var(--dash-text); font-size: var(--dash-font-body); flex-shrink: 0; font-weight: 600; }
	.lc-badge { font-size: 13px; padding: 3px 8px; border-radius: 6px; color: #fff; }
	.ds-row { display: flex; justify-content: space-between; padding: 9px 0; border-bottom: 1px solid var(--dash-line); font-size: var(--dash-font-body); color: var(--dash-control-text); gap: 12px; line-height: 1.5; }
	.ds-row b { color: var(--dash-text); }
	.ds-bar { display: grid; grid-template-columns: 100px minmax(0, 1fr) 40px; align-items: center; gap: 8px; margin: 7px 0 2px; }
	.ds-name { font-size: var(--dash-font-body); color: var(--dash-text); font-weight: 600; }
	.ds-track { height: 6px; background: var(--dash-selected); border-radius: 3px; }
	.ds-fill { position: absolute; top: 0; display: block; height: 100%; border-radius: 3px; }
	.ds-bar b { text-align: right; font-size: var(--dash-font-body); font-weight: 600; }
	.ds-sub { margin: 2px 0; padding-left: 10px; grid-template-columns: 90px minmax(0, 1fr) 40px; } .ds-sub .ds-name { font-size: 13px; color: var(--dash-muted); font-weight: 400; }
	.ds-empty { font-size: 13px; color: var(--dash-muted); line-height: 1.7; padding: 12px 0; margin: 0; }
}
@media (max-width: 1300px) {
	.commerce-diagnosis .diagnosis-workspace { grid-template-columns: minmax(0, 1fr) 410px; }
	.commerce-diagnosis .rk-name { flex-basis: 110px; }
	.commerce-diagnosis .d-row { grid-template-columns: 40px minmax(0, 1fr) 30px 44px 46px 12px; }
}
@media (max-width: 1100px) {
	.commerce-diagnosis {
		.diagnosis-workspace { grid-template-columns: 1fr; height: auto; }
		.map-card { min-height: 580px; }
		.map-card > .region-polygon-map { min-height: 470px; height: 470px; }
		.analysis-panel { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); max-height: none; overflow: visible; padding: 0; align-items: start; }
		.analysis-zone { grid-column: 1 / -1; }
		.persona-card, .dong-card { grid-column: auto; }
	}
}
@media (max-width: 767px) {
	.commerce-diagnosis {
		.diagnosis-workspace { gap: 12px; }
		.analysis-panel { display: flex; align-items: stretch; }
		.map-card { min-height: 490px; }
		.map-card > .region-polygon-map { min-height: 380px; height: 380px; }
		.ctrl-bar { padding: 10px 12px; }
		.kpi-cell { padding: 10px; }
		.detail-facilities { grid-template-columns: repeat(3, minmax(0, 1fr)); }
		.map-legend { left: 10px; bottom: 10px; padding: 10px; }
	}
}
@media (max-width: 600px) {
	.commerce-diagnosis .map-legend {
		left: 8px; right: 8px; bottom: 8px; display: flex; align-items: center; flex-wrap: wrap; gap: 5px 10px; padding: 8px 10px; font-size: 13px;
		.lg-title { margin: 0; font-size: 13px; font-weight: 600; }
		.lg-title.lc { margin: 0; }
		.score-bands { grid-template-columns: repeat(3, 1fr); font-size: 13px; }
		.lg-grad { gap: 5px; }
		.lg-item { gap: 4px; padding: 0; }
		.lg-swatch { width: 7px; height: 7px; border-radius: 2px; }
	}
}
@media (min-width: 1280px) {
	#app-wrap.assistant-docked .commerce-diagnosis {
		.diagnosis-workspace { grid-template-columns: minmax(0, 1fr) clamp(340px, 27vw, 390px); gap: 14px; }
		.map-column, .analysis-panel { min-width: 0; min-height: 0; }
		.analysis-panel .sk-card { padding: 14px; }
		.diag-card .kpi-cells { grid-template-columns: repeat(2, minmax(0, 1fr)); }
		.kpi-cell { min-width: 0; padding: 10px; }
		.lc-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
		.pc-donut-row { gap: 10px; flex-wrap: wrap; }
		.donut-box { width: 104px; height: 104px; }
		.donut-legend { flex: 1; min-width: 140px; }
		.pc-top { flex-wrap: wrap; }
		.d-row { grid-template-columns: 36px minmax(0, 1fr) 30px 30px 46px 10px; gap: 4px; }
		.rk-name { flex-basis: 78px; }
		.map-card { padding: 12px; }
		.fb-base { display: none; }
		.commerce-trends .tr-grid { grid-template-columns: 1fr; gap: 18px; }
	}
}
</style>
