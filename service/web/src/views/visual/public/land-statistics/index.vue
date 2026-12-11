<template>
  <DashboardLayout
    class="land-statistics"
    :title="`${areaProfile.shortName} 국토 통계 현황`"
  >
    <template #actions>
      <div class="land-heading-actions">
        <span>국토통계지도 65종 · 국토지표 141종 · 총 206종</span>
        <DashboardHelp service="land" />
      </div>
    </template>

    <DataFreshness
      v-if="dataset.status === 'ready' && !loading && !loadError"
      :meta="dataset.meta"
      :source-name="selectedMetric.label"
      :period="period || ''"
      :update-cycle="selectedMetric.updateCycle"
    />

    <div
      v-if="loadError"
      class="land-error"
      role="alert"
    >
      {{ loadError }} <button
        class="land-btn"
        @click="loadData"
      >
        다시 불러오기
      </button>
    </div>

    <section
      class="land-card land-filters"
      aria-label="국토 통계 분석 조건"
    >
      <div class="land-filter-row">
        <label>지역 범위<select
          v-model="scope"
          aria-label="지역 범위"
        ><option value="">{{ areaProfile.name }} 전체</option><option
          v-for="area in cities"
          :key="area.id"
          :value="area.id"
        >{{ area.name }}</option></select></label>
        <div>
          <span class="land-label">공간단위</span><div class="land-toggle">
            <button
              v-for="u in mainUnits"
              :key="u.id"
              :aria-pressed="unit === u.id"
              :disabled="!unitAvailable(u.id)"
              @click="unit = u.id"
            >
              {{ u.label }}<small>{{ u.note }}</small>
            </button>
          </div>
        </div>
        <label v-if="unit === 'grid'">격자 크기<select v-model="gridUnit"><option
          :disabled="!sourceUnitAvailable('G1')"
          value="G1"
        >1km</option><option
          :disabled="!sourceUnitAvailable('G5')"
          value="G5"
        >500m</option></select></label>
        <label v-if="unit === 'town'">읍면동<select v-model="selectedArea"><option value="">지역 범위 전체</option><option
          v-for="a in currentAreas"
          :key="a.id"
          :value="a.id"
        >{{ a.name }}</option></select></label>
        <div class="land-period-control">
          <span class="land-label">기준 시점</span><div class="land-periods">
            <button
              v-for="p in periods"
              :key="p"
              :aria-pressed="period === p"
              @click="period = p"
            >
              <span class="land-period-year">{{ p.split('.')[0] }}</span><small v-if="p.includes('.')">{{ p.split('.')[1] }}월</small>
            </button><span
              v-if="!periods.length"
              class="land-muted"
            >조회 가능한 시점 없음</span><button
              class="land-btn"
              :disabled="periods.length < 2"
              :aria-label="playing ? '시점 재생 중지' : '시점 재생'"
              @click="togglePlay"
            >
              {{ playing ? 'Ⅱ' : '▶' }}
            </button>
          </div>
        </div>
        <div class="land-filter-actions">
          <button
            class="land-btn primary"
            :disabled="loading || !exportable"
            @click="openDownload"
          >
            <span
              class="mdi mdi-download"
              aria-hidden="true"
            /> 데이터 내려받기
          </button><button
            class="land-btn"
            @click="reset"
          >
            ↻ 초기화
          </button>
        </div>
      </div>
      <div class="land-filter-status">
        <p
          class="land-current"
          aria-live="polite"
        >
          <b>지금 보는 화면</b> {{ scopeName }} · {{ unitName(currentUnit) }} · {{ period || '시점 없음' }} · <strong>{{ selectedMetric.label }}</strong> 지도 · 담은 항목 {{ picked.length }}개<span v-if="conditions.length"> · 관심지역 조건 {{ conditions.length }}개</span>
        </p>
      </div>
    </section>

    <section
      class="land-card land-summary"
      aria-label="국토 통계 핵심 요약"
    >
      <header class="land-section-heading">
        <h2>{{ scopeName }} 국토 통계 요약</h2><div class="land-summary-actions">
          <span>항목별 최근 시점</span><button
            class="land-link"
            :aria-expanded="!summaryFolded"
            @click="summaryFolded = !summaryFolded"
          >
            {{ summaryFolded ? '펼치기' : '접기' }}
          </button>
        </div>
      </header>
      <div
        v-if="!summaryFolded"
        class="land-kpis"
      >
        <button
          v-for="item in summary"
          :key="item.id"
          :class="{active:mapId === item.id}"
          :aria-pressed="mapId === item.id"
          @click="chooseMap(item.id)"
        >
          <span :title="item.label">{{ summaryLabel(item.id) }}<i v-if="mapId === item.id">지도에 표시 중</i></span><strong>{{ formatValue(item.obs, item, scope ? 'S' : 'C') }} <small v-if="item.obs.status === 'ok'">{{ item.unit }}</small></strong><footer>
            <span>{{ item.obs.period || '—' }}</span><span
              v-if="item.delta !== null"
              :class="item.delta > 0 ? 'land-up' : 'land-down'"
            >{{ deltaText(item.delta, item, scope ? 'S' : 'C') }}</span><span v-if="item.rank">{{ item.rankCount }}개 {{ areaProfile.municipalityLabel }} 중 {{ item.rank }}위</span>
          </footer>
        </button>
      </div>
    </section>

    <div
      class="land-workspace"
      :aria-busy="loading"
    >
      <aside
        class="land-catalog-column"
        aria-label="통계 항목 선택"
      >
        <section class="land-card land-catalog">
          <header class="land-section-heading">
            <h2>데이터 선택</h2><span>{{ allCatalog.length }}개 항목</span>
          </header>
          <div class="land-search-field">
            <span
              class="mdi mdi-magnify"
              aria-hidden="true"
            />
            <input
              v-model="search"
              class="land-search"
              type="search"
              aria-label="전체 통계 항목 검색"
              placeholder="항목 찾기 (예: 어린이집, 노후, 고령)"
            >
          </div>
          <div class="land-picked">
            <header>
              <strong>담은 항목 {{ picked.length }}</strong><button
                class="land-link"
                @click="picked = [mapId]"
              >
                모두 해제
              </button>
            </header><div
              ref="chipsRef"
              class="land-chips"
              :class="{collapsed:!chipsExpanded}"
            >
              <div
                v-for="(id,index) in orderedPicked"
                v-show="chipsExpanded || index < visibleChipCount"
                :key="id"
                class="land-chip"
                :class="{active:mapId === id, unavailable:!metricAvailable(id), indicator:metric(id).family === 'indicators'}"
              >
                <button
                  :aria-label="`${metric(id).label} 지도 표시`"
                  :aria-pressed="mapId === id"
                  @click="chooseMap(id)"
                >
                  <span
                    class="mdi mdi-map-outline"
                    aria-hidden="true"
                  />
                </button><button
                  class="land-chip-name"
                  @click="locateMetric(id)"
                >
                  <small>{{ sourceLabel(metric(id)) }}</small> {{ metric(id).label }}
                </button><button
                  v-if="id !== mapId"
                  :aria-label="`${metric(id).label} 담기 해제`"
                  @click="togglePicked(id)"
                >
                  ×
                </button>
              </div>
            </div><button
              v-if="hiddenChipCount > 0"
              ref="chipsToggleRef"
              class="land-link"
              @click="chipsExpanded = !chipsExpanded"
            >
              {{ chipsExpanded ? '접기' : `+${hiddenChipCount}개 더 보기` }}
            </button>
          </div>
          <div
            v-if="!search"
            class="land-category-tabs"
            role="group"
            aria-label="자료 분류"
          >
            <button
              v-for="tab in tabs"
              :key="tab"
              :aria-pressed="category === tab"
              @click="category = tab"
            >
              {{ tab }}<small v-if="pickedCount(tab)">{{ pickedCount(tab) }}</small>
            </button>
          </div>
          <p class="land-muted land-catalog-hint">
            체크는 상세·추이에 담기, <b>지도</b> 버튼은 지도 항목을 바꿉니다.
          </p>
          <div
            v-if="category === '국토모니터링' && !search"
            class="land-empty small"
          >
            조회할 항목이 없습니다.
          </div>
          <p
            v-if="search"
            class="land-muted"
          >
            전체 분류에서 {{ filteredCatalog.length }}개 항목을 찾았습니다.
          </p>
          <div class="land-metric-list">
            <details
              v-for="group in catalogGroups"
              :key="group.name"
              open
            >
              <summary>{{ group.name }} <small>{{ group.items.length }}</small></summary><div
                v-for="item in group.items"
                :id="`metric-${item.id}`"
                :key="item.id"
                class="land-metric"
                :class="{active:baseId(mapId) === item.id}"
              >
                <div class="land-metric-title">
                  <label><input
                    type="checkbox"
                    :checked="picked.includes(itemKey(item.id))"
                    :disabled="itemKey(item.id) === mapId"
                    @change="togglePicked(itemKey(item.id))"
                  >{{ item.label }}<small v-if="item.item && item.item !== '-'"> · {{ item.item }}</small></label><button
                    class="land-info"
                    :aria-label="`${item.label} 정의 보기`"
                    @click="openDefinition(item.id)"
                  >
                    ⓘ
                  </button>
                </div>
                <div class="land-metric-meta">
                  <span>{{ item.unit || '단위 없음' }} · {{ metadataUnits(item) }}</span><button
                    class="land-map-button"
                    :disabled="item.visualization?.map === false || item.platformVisualization === false"
                    :aria-pressed="mapId === itemKey(item.id)"
                    :aria-label="`${item.label} 지도 표시`"
                    @click="chooseMap(itemKey(item.id))"
                  >
                    <span
                      class="mdi mdi-map-outline"
                      aria-hidden="true"
                    />
                  </button>
                </div>
                <label
                  v-if="item.populationOptions?.length > 1"
                  class="land-item-select"
                >성별<select
                  :value="item.id"
                  :aria-label="`${item.label} 성별`"
                  @change="changePopulation(item.id,$event.target.value)"
                ><option
                  v-for="option in item.populationOptions"
                  :key="option.id"
                  :value="option.id"
                >{{ option.item }}</option></select></label>
                <label
                  v-if="itemOptions(item.id).length && picked.some(id => baseId(id) === item.id)"
                  class="land-item-select"
                >세부 항목<select
                  :value="selectedItems[item.id] || itemOptions(item.id)[0].id"
                  @change="changeItem(item.id,$event.target.value)"
                ><option
                  v-for="option in itemOptions(item.id)"
                  :key="option.id"
                  :value="option.id"
                >{{ option.label }}</option></select></label>
                <small
                  v-if="item.platformVisualization === false || item.visualization?.map === false"
                  class="land-unavailable"
                >정의 보기</small>
              </div>
            </details><p
              v-if="!filteredCatalog.length && category !== '국토모니터링'"
              class="land-empty small"
            >
              일치하는 항목이 없습니다.
            </p>
          </div>
        </section>
        <details
          class="land-card land-map-settings"
          open
        >
          <summary>지도 표현</summary><div class="land-setting-row">
            <span class="land-setting-label">색 구분</span><div
              class="land-toggle"
              role="group"
              aria-label="지도 색 구분"
            >
              <button
                v-for="option in [{id:'log',label:'로그 간격'}, {id:'quantile',label:'분위'}, {id:'equal',label:'등간격'}]"
                :key="option.id"
                :aria-pressed="classification === option.id"
                @click="classification = option.id"
              >
                {{ option.label }}
              </button>
            </div>
          </div><div class="land-setting-row">
            <label for="land-opacity">투명도</label><input
              id="land-opacity"
              v-model.number="opacity"
              type="range"
              min="20"
              max="100"
              :aria-valuetext="`${opacity}%`"
            >
          </div><div class="land-setting-row">
            <span class="land-setting-label">표시</span><div>
              <label class="land-check"><input
                v-model="dimOutside"
                type="checkbox"
              >선택 범위 밖 흐리게</label><label class="land-check"><input
                v-model="gridLines"
                type="checkbox"
              >격자 경계선 표시</label>
            </div>
          </div>
        </details>
      </aside>

      <section
        class="land-card land-map-card"
        aria-label="국토 통계 지도와 순위"
      >
        <header class="land-section-heading land-map-heading">
          <div class="land-map-heading-title">
            <h2>{{ selectedMetric.label }} · {{ period || '—' }}</h2><span class="land-scope-chip">📍 {{ scopeName }}</span>
          </div><span class="land-map-unit">{{ unitName(currentUnit) }} · {{ selectedMetric.unit }} · {{ sourceLabel(selectedMetric) }}</span><button
            class="land-btn"
            :aria-expanded="filterOpen"
            @click="filterOpen = !filterOpen"
          >
            관심지역 찾기
          </button>
        </header>
        <p class="land-map-hint">
          {{ view === 'change' ? '두 시점 사이 값이 늘어난 곳은 붉게, 줄어든 곳은 푸르게 표시합니다.' : '지역을 누르면 오른쪽 상세에 담은 항목 값이 나옵니다. 범례 구간을 누르면 그 구간을 숨깁니다.' }}
        </p>
        <div
          v-if="filterOpen"
          class="land-interest"
        >
          <header>
            <strong>관심지역 조건 <small>{{ conditions.length }}/3</small></strong><button
              class="land-link"
              @click="conditions = []"
            >
              조건 해제
            </button>
          </header><p>같은 공간단위에서 모든 조건을 만족하는 지역을 강조합니다. 보안·누락 값은 제외합니다.</p><div
            v-for="(condition,index) in conditions"
            :key="condition.id"
            class="land-condition"
          >
            <select
              v-model="condition.metricId"
              :aria-label="`조건 ${index+1} 항목`"
            >
              <option
                v-for="id in conditionMetrics"
                :key="id"
                :value="id"
              >
                {{ metric(id).label }}
              </option>
            </select><select
              v-model="condition.operator"
              :aria-label="`조건 ${index+1} 비교`"
            >
              <option value="gte">
                이상
              </option><option value="lte">
                이하
              </option>
            </select><input
              v-model.number="condition.value"
              type="number"
              step="any"
              :aria-label="`조건 ${index+1} 기준값`"
            ><button
              :aria-label="`조건 ${index+1} 삭제`"
              @click="conditions.splice(index,1)"
            >
              ×
            </button>
          </div><button
            class="land-btn"
            :disabled="conditions.length >= 3 || !conditionMetrics.length || !period"
            @click="addCondition"
          >
            ＋ 조건 추가
          </button><strong
            v-if="conditions.length"
            class="land-filter-result"
          >{{ matchingIds.size }} / {{ currentAreas.length }}곳 만족</strong><div
            v-if="conditions.length && !conditionMismatch"
            class="land-condition-results"
            aria-label="조건 만족 지역"
          >
            <button
              v-for="id in [...matchingIds].slice(0,100)"
              :key="id"
              class="land-link"
              @click="selectArea(id)"
            >
              {{ areaName(id) }}
            </button>
            <p
              v-if="matchingIds.size > 100"
              class="land-muted"
            >
              처음 100곳을 표시합니다. 전체 결과는 조건 적용 CSV로 내려받을 수 있습니다.
            </p>
          </div><p
            v-if="conditionMismatch"
            class="land-unavailable"
          >
            현재 공간단위와 다른 조건이 있어 결과를 표시하지 않습니다. 조건을 해제하거나 다시 설정해주세요.
          </p>
        </div>
        <div
          v-if="view === 'change'"
          class="land-change-control"
        >
          <label>비교 기준 <select v-model="basePeriod"><option
            v-for="p in periods.filter(p => p !== period)"
            :key="p"
            :value="p"
          >{{ p }}</option></select></label><span>파랑 감소 · 빨강 증가 · {{ period }} − {{ basePeriod }}</span>
        </div>
        <div
          class="land-map-visualization"
          :class="{ranking:view === 'rank'}"
        >
          <div class="land-map-tools">
            <div class="land-toggle">
              <button
                :aria-pressed="baseMap === 'analysis'"
                @click="setBaseMap('analysis')"
              >
                분석 지도
              </button><button
                :aria-pressed="baseMap === 'plain'"
                :disabled="unit === 'grid'"
                @click="setBaseMap('plain')"
              >
                일반 지도
              </button>
            </div><div class="land-toggle">
              <button
                :aria-pressed="view === 'map'"
                @click="view = 'map'"
              >
                지도
              </button><button
                :aria-pressed="view === 'change'"
                :disabled="periods.length < 2"
                @click="view = 'change'"
              >
                변화
              </button><button
                :aria-pressed="view === 'rank'"
                :disabled="unit === 'grid' || !currentRows.length"
                @click="view = 'rank'"
              >
                순위
              </button>
            </div>
          </div>
          <div
            v-if="view === 'rank'"
            class="land-rank"
          >
            <p class="land-muted">
              {{ ascending ? '작은 값' : '큰 값' }} 우선 · 동순위 허용 · 보안·미적재 제외
            </p><button
              v-for="row in rankings"
              :key="row.id"
              :class="{matched:conditions.length && matchingIds.has(row.id)}"
              @click="selectedArea = row.id"
            >
              <b>{{ row.rank }}</b><span>{{ row.name }}</span><i :style="{width:rankWidth(row.value)}" /><strong>{{ formatNumber(row.value) }} {{ selectedMetric.unit }}</strong>
            </button><p
              v-if="!rankings.length"
              class="land-empty"
            >
              순위를 표시할 관측값이 없습니다.
            </p>
          </div>
          <div
            v-else
            class="land-map-stage"
          >
            <RegionPolygonMap
              v-if="baseMap === 'plain' && mapFeatures.length && unit !== 'grid'"
              :key="`plain-${mapScopeKey}`"
              ref="plainMapRef"
              :features="plainFeatures"
              :style-by-code="styleByCode"
              :tip-by-code="plainTips"
              :overlays="mapLabels"
              :declutter-overlays="true"
              :selected-code="selectedArea || null"
              :synchronized-view="true"
              :preserve-viewport-on-features-change="true"
              :viewport="mapViewport"
              height="var(--land-map-height, 812px)"
              @select="selectArea"
            />
            <LandStatisticsMap
              v-else
              :key="`analysis-${mapScopeKey}`"
              ref="mapRef"
              :features="mapFeatures"
              :style-by-code="styleByCode"
              :tip-by-code="tips"
              :overlays="mapLabels"
              :selected-code="selectedArea"
              :synchronized-view="unit !== 'grid'"
              :viewport="mapViewport"
              :grid-lines="unit !== 'grid' || gridLines"
              height="var(--land-map-height, 812px)"
              @select="selectArea"
              @reset="selectedArea = ''"
            />
            <div
              v-if="!currentRows.length"
              class="land-map-message"
            >
              <strong>{{ !metadataAvailable(mapId) ? '현재 공간단위에서 제공되지 않는 항목입니다' : loading ? '통계 자료를 불러오고 있습니다' : '선택한 조건의 통계가 없습니다' }}</strong><div v-if="alternatives.length">
                <button
                  v-for="id in alternatives"
                  :key="id"
                  class="land-btn"
                  @click="chooseMap(id)"
                >
                  {{ metric(id).label }} 보기
                </button>
              </div>
            </div>
            <div
              v-if="breaks.length"
              class="land-legend"
            >
              <strong>{{ selectedMetric.unit }} · {{ view === 'change' ? '시점 간 변화' : '전 제공 시점 고정 구간' }}</strong><button
                v-for="bin in legend"
                :key="bin.index"
                :aria-pressed="!hiddenBins.includes(bin.index)"
                @click="toggleBin(bin.index)"
              >
                <i :style="{background:palette[bin.index]}" /><span>{{ bin.label }}</span><b>{{ bin.count }}</b>
              </button><small>0은 실제 값 · 회색은 보안/미적재</small>
            </div>
          </div>
        </div>
        <footer class="land-map-footer">
          <label v-if="currentAreas.length > 100">지역 찾기<input
            v-model="areaSearch"
            type="search"
            placeholder="지역명 또는 원천 ID"
            aria-label="지도 지역 검색"
          ></label>
          <label>지역 선택<select
            v-model="selectedArea"
            aria-label="상세 지역 선택"
          ><option value="">지역 범위 전체</option><option
            v-for="a in selectableAreas"
            :key="a.id"
            :value="a.id"
          >{{ a.name }}</option></select></label><button
            class="land-link"
            @click="fitMap"
          >
            범위 전체 보기
          </button><span>{{ currentAreas.length }}개 지역 · {{ mode === 'example' ? '시안 예시' : '원천값' }}</span>
        </footer>
        <p
          v-if="dataset.status === 'ready' && currentRows.length && !mapFeatures.length && view !== 'rank'"
          class="land-unavailable"
        >
          이 지역의 통계는 상세·순위에서 확인할 수 있습니다.
        </p>
      </section>

      <aside
        class="land-card land-detail"
        aria-label="선택 지역 분석"
      >
        <div
          class="land-detail-tabs"
          role="tablist"
          aria-label="분석 보기"
        >
          <button
            v-for="t in detailTabs"
            :id="`land-tab-${t.id}`"
            :key="t.id"
            role="tab"
            :aria-selected="detailTab === t.id"
            :aria-controls="`land-panel-${t.id}`"
            @click="detailTab = t.id"
          >
            {{ t.label }}<small v-if="t.id === 'compare'"> {{ pins.length }}/3</small>
          </button>
        </div>
        <div
          v-show="detailTab === 'detail'"
          id="land-panel-detail"
          role="tabpanel"
          aria-labelledby="land-tab-detail"
        >
          <div class="land-detail-title">
            <div><span>선택 지역</span><h2>{{ detailName }}</h2><p>{{ unitName(detailUnit) }} 원천값 · {{ period || '—' }} 기준</p></div><button
              class="land-btn"
              :disabled="!selectedArea || pins.includes(selectedArea) || pins.length >= 3"
              @click="pins.push(selectedArea)"
            >
              {{ pins.includes(selectedArea) ? '비교 중' : '＋ 비교' }}
            </button>
          </div>
          <p
            v-if="missingPicked"
            class="land-unavailable"
          >
            담은 항목 {{ missingPicked }}개는 현재 단위에 관측값이 없습니다.
          </p>
          <div class="land-detail-table">
            <table>
              <thead><tr><th>항목 · 실제 시점</th><th>값</th><th>직전 대비</th></tr></thead><tbody>
                <template
                  v-for="group in detailGroups"
                  :key="group.name"
                >
                  <tr
                    class="land-group-row"
                    :class="{indicator:group.name === '국토지표'}"
                  >
                    <th colspan="3">
                      <div><strong>{{ group.name }}</strong><span>{{ group.name === '국토지표' ? '국토지표' : '국토통계지도' }} · {{ group.rows.length }}개</span></div>
                    </th>
                  </tr><tr
                    v-for="row in group.rows"
                    :key="row.id"
                  >
                    <th>{{ row.label }}<small>{{ row.obs.period || '—' }} <span v-if="row.province.status === 'ok' && detailUnit !== 'C'">· {{ areaProfile.shortName }} {{ formatValue(row.province, row, 'C') }} {{ row.unit }}</span></small></th><td>{{ formatValue(row.obs, row, detailUnit) }}<small v-if="row.obs.status === 'ok'">{{ row.unit }}</small></td><td :class="row.delta > 0 ? 'land-up' : 'land-down'">
                      {{ deltaText(row.delta, row, detailUnit) }}
                    </td>
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
          <LandComposition
            :dataset="dataset"
            :area-id="detailAreaId"
            :unit-code="detailUnit"
            :period="period"
          />
        </div>
        <div
          v-show="detailTab === 'trend'"
          id="land-panel-trend"
          role="tabpanel"
          aria-labelledby="land-tab-trend"
        >
          <h2>담은 항목 추이</h2><label class="land-wide-label">분석 항목<select v-model="trendId"><option
            v-for="id in picked"
            :key="id"
            :value="id"
          >{{ metric(id).label }}</option></select></label><div class="land-trend-range">
            <label>시작<select v-model="trendStart"><option
              v-for="p in trendPeriods"
              :key="p"
            >{{ p }}</option></select></label><label>끝<select v-model="trendEnd"><option
              v-for="p in trendPeriods"
              :key="p"
            >{{ p }}</option></select></label>
          </div><label class="land-check"><input
            v-model="indexed"
            type="checkbox"
          >시작=100으로 비교</label><p
            v-if="trendPeriods.length < 2"
            class="land-muted"
          >
            단일 시점은 점으로 표시합니다. 없는 과거 값을 만들지 않습니다.
          </p><LandTrendChart
            :series="trendSeries"
            :periods="visibleTrendPeriods"
            :unit="indexed ? '시작=100' : metricDisplayUnit(metric(trendId), detailUnit)"
            :indexed="indexed"
            :average="metric(trendId).aggregation === '평균'"
          /><p
            v-if="indexed"
            class="land-muted"
          >
            시작값이 0·보안·누락이면 지수를 계산하지 않습니다.
          </p>
        </div>
        <div
          v-show="detailTab === 'compare'"
          id="land-panel-compare"
          role="tabpanel"
          aria-labelledby="land-tab-compare"
        >
          <h2>지역 비교 <small>{{ pins.length }}/3</small></h2><p class="land-muted">
            지도에서 지역을 선택하고 ‘＋ 비교’로 담으세요.
          </p><article
            v-for="id in pins"
            :key="id"
            class="land-compare-region"
            :style="{ '--comparison-color': comparisonColor(id) }"
          >
            <header>
              <button
                class="land-link"
                @click="selectedArea = id; detailTab = 'detail'"
              >
                {{ pins.indexOf(id) + 1 }}. {{ areaName(id) }}
              </button><button
                class="land-link"
                :aria-label="`${areaName(id)} 비교 해제`"
                @click="pins = pins.filter(p => p !== id)"
              >
                ×
              </button>
            </header><dl>
              <template
                v-for="key in picked"
                :key="key"
              >
                <dt>{{ metric(key).label }}</dt><dd>{{ formatValue(getObservation(key,id,currentUnit), metric(key)) }} <small>{{ getObservation(key,id,currentUnit).period || '—' }}</small></dd>
              </template>
            </dl>
          </article><div
            v-if="!pins.length"
            class="land-empty small"
          >
            최대 3개 지역의 원천값과 추이를 비교할 수 있습니다.
          </div>
        </div>
      </aside>
    </div>
    <footer class="land-card land-source">
      <p>
        <strong>{{ mode === 'example' ? '예시 데이터' : '자료 출처' }}</strong> {{ dataset.source || '국토정보맵 · 국토지리정보원' }} <button
          class="land-link"
          @click="copySource"
        >
          출처 문구 복사
        </button>
      </p><p v-if="period">
        {{ selectedMetric.label }} · {{ unitName(currentUnit) }} · {{ period }}
      </p>
    </footer>
    <p
      class="land-announcement"
      role="status"
    >
      {{ announcement }}
    </p>

    <dialog
      ref="dialogRef"
      class="land-dialog"
      @close="dialogMode = ''"
      @click="closeBackdrop"
    >
      <div v-if="dialogMode === 'definition' && definition">
        <header>
          <h2>{{ definition.label }}</h2><button
            class="land-btn"
            aria-label="정의 닫기"
            @click="dialogRef.close()"
          >
            닫기
          </button>
        </header><dl><dt>분류</dt><dd>{{ sourceLabel(definition) }} · {{ definition.category }} · {{ definition.group }}</dd><dt>정의</dt><dd>{{ definition.definition || definition.valueDescription || '—' }}</dd><dt>산식</dt><dd>{{ definition.formula || '—' }}</dd><dt>단위</dt><dd>{{ definition.unit || '—' }}</dd><dt>공간단위</dt><dd>{{ metadataUnits(definition) }}</dd></dl>
      </div>
      <div v-else-if="dialogMode === 'download'">
        <header>
          <h2>데이터 내려받기</h2><button
            class="land-btn"
            @click="dialogRef.close()"
          >
            닫기
          </button>
        </header><p>{{ scopeName }} · {{ unitName(currentUnit) }} · {{ mode === 'example' ? '예시 데이터' : '원천 통계' }}</p><label
          v-if="conditions.length"
          class="land-check"
        ><input
          v-model="exportFiltered"
          type="checkbox"
        >조건을 만족하는 지역만</label><button
          class="land-download-choice"
          @click="downloadCsv('periods')"
        >
          <strong>지도 항목 · 모든 적재 시점</strong><span>{{ exportRowCount }}개 지역 행 × {{ periods.length + 4 }}개 열 · 지역정보 4열 포함</span>
        </button><button
          class="land-download-choice"
          @click="downloadCsv('picked')"
        >
          <strong>담은 항목 · 기준 시점</strong><span>{{ exportRowCount }}개 지역 행 × {{ exportKeys.length * 2 + 4 }}개 열 · 값/실제시점 · {{ picked.length - exportKeys.length }}개 미제공 제외</span>
        </button><p class="land-muted">
          값과 실제 시점, 보안/미적재 상태, 출처를 함께 기록합니다. 전체 조회 범위를 내보내며 지도 확대 범위에 한정하지 않습니다.
        </p>
      </div>
    </dialog>
  </DashboardLayout>
</template>

<script setup>
import { region as areaProfile } from '@/utils/region.mjs'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { reportDashboardReady } from '@/utils/dashboardEvents.mjs'
import { useAssistantContext } from '@/assistant/context'
import DashboardLayout from '@/components/layout/DashboardLayout.vue'
import DataFreshness from '@/components/visual/DataFreshness.vue'
import DashboardHelp from '@/components/visual/DashboardHelp.vue'
import RegionPolygonMap from '@/components/map/RegionPolygonMap.vue'
import LandStatisticsMap from './components/LandStatisticsMap.vue'
import LandTrendChart from './components/LandTrendChart.vue'
import LandComposition from './components/LandComposition.vue'
import catalog from '@/assets/data/land-statistics/catalog.json'
import { loadLandStatistics, loadLandBoundaries } from '@/api/modules/visual/land-statistics/index.mjs'
import { periodsFor, observationsFor, unitsFor, observationAt, fixedBreaks, binIndex, rankedRows, matchesConditions, indexedSeries } from '@/utils/landStatistics.mjs'
import { buildLandExport } from '@/utils/landStatisticsExport.mjs'
import { landUnitName } from '@/utils/landStatisticsUnits.mjs'
import { LAND_COMPARISON_COLORS, landMapLabels } from '@/utils/landMapPresentation.mjs'
import { formatMetricNumber } from '@/utils/displayNumber.mjs'

const allCatalog = [...catalog.statistics, ...catalog.indicators]
const descriptions = shallowRef({})
const byId = Object.fromEntries(allCatalog.map(m => [m.id,m]))
const defaults = ['map-001','map-052','indicator-008','indicator-013','indicator-095','indicator-134']
const summaryIds = ['map-001','indicator-008','indicator-011','indicator-095','map-074','indicator-134','indicator-114#0','indicator-013']
const summaryLabel = id => ({'map-001':'총인구','indicator-008':'고령인구비율','indicator-011':'노령화지수','map-074':'개별공시지가 평균','indicator-134':'응급의료시설 접근성','indicator-114#0':'보건기관 5km 밖 의료취약인구비율','indicator-013':'어린이집 접근성'})[id] || metric(id).label
const tabs = ['인구','건물','토지','국토지표','국토모니터링']
const detailTabs = [{id:'detail',label:'상세'},{id:'trend',label:'추이'},{id:'compare',label:'비교'}]
const mode = ref('live'), dataset = shallowRef({areas:[], observations:[], metricItems:[],status:'not-configured'}), boundaries = shallowRef({features:[]})
const loading = ref(false), loadError = ref(''), scope = ref(''), unit = ref('city'), gridUnit = ref('G1'), mapId = ref('map-001'), period = ref(null), basePeriod = ref(null)
const picked = ref([...defaults]), category = ref('인구'), search = ref(''), selectedItems = reactive({}), chipsExpanded = ref(false), summaryFolded = ref(false)
const chipsRef = ref(null), chipsToggleRef = ref(null), visibleChipCount = ref(Infinity), hiddenChipCount = ref(0)
let chipsObserver, lastChipWidth = 0, chipMeasurement = 0
const selectedPopulation = reactive({}), areaSearch = ref('')
const view = ref('map'), baseMap = ref('analysis'), classification = ref('quantile'), opacity = ref(82), dimOutside = ref(true), gridLines = ref(false), hiddenBins = ref([])
const selectedArea = ref(''), detailTab = ref('detail'), pins = ref([]), conditions = ref([]), filterOpen = ref(false), announcement = ref(''), mapRef = ref(null), plainMapRef = ref(null)
const mapViewport = shallowRef(null)
const mapScopeKey = computed(() => `${currentUnit.value}:${scope.value}`)
const comparisonColor = id => LAND_COMPARISON_COLORS[pins.value.indexOf(id)] || '#415e84'
const trendId = ref('map-001'), trendStart = ref(null), trendEnd = ref(null), indexed = ref(false), playing = ref(false)
const dialogRef = ref(null), dialogMode = ref(''), definition = ref(null), exportFiltered = ref(false)
let controller, timer, sequence = 0
const baseId = id => id.split('#')[0]
const itemOptions = id => dataset.value.metricItems.filter(item => item.metricId === id)
const itemKey = id => itemOptions(id).length ? `${id}#${selectedItems[id] || itemOptions(id)[0].id}` : id
const sourceMetricId = id => id.includes('#') ? id : itemKey(id)
function metric(id) { const original=byId[baseId(id)] || byId['map-001'],option=itemOptions(original.id).find(i=>String(i.id) === id.split('#')[1]);const sex=original.family === 'statistics' && original.category === '인구' && original.item !== '전체' ? ` · ${original.item}` : '';return {...original,...(descriptions.value[original.id] || {}),id,label:original.label+sex+(option ? ` · ${option.label}` : id === 'indicator-114#0' ? ' · 서비스권역 5km' : ''),baseId:original.id} }
const selectedMetric = computed(() => metric(mapId.value))
const categoryOf = m => m.family === 'indicators' ? '국토지표' : m.category
const sourceLabel = m => m.family === 'indicators' ? '국토지표' : '국토통계지도'
const cities = computed(() => {const source=dataset.value.areas.filter(a=>a.unitCode === 'S');return (source.length ? [...source] : boundaries.value.features.map(f=>({id:f.properties.adm_cd,name:f.properties.adm_nm,parentId:areaProfile.provinceCode,unitCode:'S'}))).sort((a,b)=>a.name.localeCompare(b.name,'ko'))})
const mainUnits = computed(() => [{id:'city',label:areaProfile.municipalityLabel,note:`${areaProfile.shortName} ${cities.value.length}개`},{id:'town',label:'읍면동',note:'행정동·법정동'},{id:'grid',label:'격자',note:'1km · 500m'}])
function sourceUnitAvailable(code) {return dataset.value.status !== 'ready' || unitsFor(dataset.value,mapId.value).includes(code)}
function unitAvailable(id) {return (id === 'city' ? ['S'] : id === 'town' ? ['E','H'] : ['G1','G5']).some(sourceUnitAvailable)}
const provinceId = computed(() => dataset.value.areas.find(a=>a.unitCode === 'C')?.id || areaProfile.provinceCode)
const scopeName = computed(() => cities.value.find(a=>a.id === scope.value)?.name || `${areaProfile.name} 전체`)
const currentUnit = computed(() => {
  if(unit.value === 'city')return 'S'
  if(unit.value === 'grid')return gridUnit.value
  if(selectedMetric.value.spatial.boundaryType === 'legal')return 'E'
  const available=unitsFor(dataset.value,mapId.value).find(code=>['E','H'].includes(code) && dataset.value.boundaryDefinitions?.some(b=>b.unitCode === code && b.verified))
  return available || 'H'
})
const unitName = code => ({S:areaProfile.municipalityLabel,E:'법정 읍면동',H:dataset.value.boundaryDefinitions?.some(b=>b.unitCode === 'H' && b.verified) ? '행정 읍면동' : '읍면동 · 코드 체계 확인 필요',G1:'1km 격자',G5:'500m 격자',C:areaProfile.name})[code] || code
const currentAreas = computed(() => {
  const rows = dataset.value.areas.filter(a=>a.unitCode === currentUnit.value)
  const source = currentUnit.value === 'S' && !rows.length ? cities.value : rows
  return source.filter(a=>!scope.value || (currentUnit.value === 'S' ? a.id === scope.value : a.parentId === scope.value))
})
const selectableAreas = computed(() => {const query=areaSearch.value.trim().toLowerCase(),rows=currentAreas.value.filter(a=>!query || `${a.name} ${a.id}`.toLowerCase().includes(query)).slice(0,100),selected=currentAreas.value.find(a=>a.id === selectedArea.value);return selected && !rows.includes(selected) ? [selected,...rows] : rows})
const periods = computed(() => {const ids=new Set(currentAreas.value.map(a=>a.id));return periodsFor({observations:observationsFor(dataset.value,mapId.value,currentUnit.value).filter(r=>ids.has(r.areaId))},mapId.value,currentUnit.value)})
const getObservation = (id,areaId,code,at = period.value) => at ? observationAt(dataset.value,id,areaId,code,at) : {value:null,status:'missing',period:null}
const metricAvailable = id => periodsFor(dataset.value,id,currentUnit.value).length > 0
function metadataAvailable(id) {const sourceUnits=unitsFor(dataset.value,id);if(sourceUnits.length)return sourceUnits.includes(currentUnit.value);const m=metric(id);return currentUnit.value === 'S' ? m.spatial.administrative.includes('sigungu') : ['E','H'].includes(currentUnit.value) ? m.spatial.administrative.includes('town') : m.spatial.collectionGrid === (currentUnit.value === 'G1' ? 1000 : 500)}
function metadataUnits(m) {const sourceUnits=unitsFor(dataset.value,sourceMetricId(m.id));if(sourceUnits.length)return sourceUnits.map(unitName).join(' · ');return [m.spatial.administrative.includes('sigungu') ? areaProfile.municipalityLabel : '',m.spatial.administrative.includes('town') ? '읍면동' : '',m.spatial.collectionGrid ? `${m.spatial.collectionGrid === 1000 ? '1km' : '500m'} 격자` : ''].filter(Boolean).join(' · ') || '제공 단위 확인 필요'}
function delta(id,areaId,code,obs) {const ps=periodsFor(dataset.value,id,code),index=ps.indexOf(obs.period);if(index < 1 || obs.status !== 'ok') return null;const prev=observationAt(dataset.value,id,areaId,code,ps[index-1],{nearest:false});return prev.status === 'ok' ? obs.value-prev.value : null}
const summary = computed(() => summaryIds.map(sourceMetricId).map(id=>{
  const m=metric(id),code=scope.value?'S':'C',area=scope.value||provinceId.value
  const obs=observationAt(dataset.value,id,area,code)
  const ranks=scope.value && obs.period ? rankedRows(cities.value.map(a=>({id:a.id,...observationAt(dataset.value,id,a.id,'S',obs.period,{nearest:false})})),{ascending:/접근성/.test(m.label)}) : []
  return {...m,obs,delta:delta(id,area,code,obs),rank:ranks.find(a=>a.id === scope.value)?.rank,rankCount:ranks.length}
}))
const orderedPicked = computed(() => [mapId.value,...picked.value.filter(id=>id !== mapId.value)])
const pickedCount = tab => picked.value.filter(id=>categoryOf(metric(id)) === tab).length
const filteredCatalog = computed(() => allCatalog.filter(m=>search.value.trim() ? [m.label,m.category,m.group,m.item].join(' ').toLowerCase().includes(search.value.trim().toLowerCase()) : categoryOf(m) === category.value))
const catalogGroups = computed(() => {const groups=new Map(),seen=new Set();for(const original of filteredCatalog.value){let m=original;if(m.family === 'statistics' && m.category === '인구'){if(seen.has(m.label))continue;seen.add(m.label);const options=filteredCatalog.value.filter(row=>row.family === 'statistics' && row.category === '인구' && row.label === m.label);m={...(options.find(row=>row.id === selectedPopulation[m.label]) || options[0]),populationOptions:options}}const name=m.family === 'indicators' ? `${m.category} · ${m.label.split(' ')[0]}` : m.group;if(!groups.has(name)) groups.set(name,[]);groups.get(name).push(m)}return [...groups].map(([name,items])=>({name,items}))})
const currentRows = computed(() => period.value ? currentAreas.value.map(a=>({...a,...observationAt(dataset.value,mapId.value,a.id,currentUnit.value,period.value,{nearest:false})})).filter(r=>r.period !== null) : [])
const displayRows = computed(() => currentRows.value.map(row=>{if(view.value !== 'change') return row;const previous=basePeriod.value ? observationAt(dataset.value,mapId.value,row.id,currentUnit.value,basePeriod.value,{nearest:false}) : {status:'missing'};return {...row,value:row.status === 'ok' && previous.status === 'ok' ? row.value-previous.value : null,status:row.status === 'ok' && previous.status === 'ok' ? 'ok' : row.status === 'suppressed' || previous.status === 'suppressed' ? 'suppressed' : 'missing'}}))
const ascending = computed(() => /접근성/.test(selectedMetric.value.label))
const rankings = computed(() => rankedRows(displayRows.value,{ascending:ascending.value}))
const conditionMetrics = computed(() => picked.value.filter(metricAvailable))
const conditionMismatch = computed(() => conditions.value.some(c=>c.unitCode !== currentUnit.value || !picked.value.includes(c.metricId) || !metricAvailable(c.metricId)))
const matchingIds = computed(() => new Set(period.value && conditions.value.length && !conditionMismatch.value ? currentAreas.value.filter(a=>matchesConditions(dataset.value,a.id,currentUnit.value,period.value,conditions.value)).map(a=>a.id) : []))
const breaks = computed(() => {const rows=observationsFor(dataset.value,mapId.value,currentUnit.value).filter(r=>r.status === 'ok');if(view.value !== 'change') return fixedBreaks(rows.map(r=>r.value),classification.value);const changes=rows.map(r=>{const b=observationAt(dataset.value,mapId.value,r.areaId,currentUnit.value,basePeriod.value,{nearest:false});return b.status === 'ok' ? r.value-b.value : null}).filter(v=>v !== null);if(!changes.length)return [];const extent=changes.reduce((max,value)=>Math.max(max,Math.abs(value)),1);return [-extent*.6,-extent*.1,extent*.1,extent*.6]})
const palette = computed(() => view.value === 'change' ? ['#2563eb','#7ea6ee','#40536a','#f2a08f','#e2483c'] : ['#1c3d5e','#1d6e9a','#2ba6c6','#7fd8c3','#ecf59a'])
const legend = computed(() => [...Array(5)].map((_,index)=>({index,count:displayRows.value.filter(r=>r.status === 'ok' && binIndex(r.value,breaks.value) === index).length,label:index === 0 ? `${formatLegendBoundary(breaks.value[0])} 이하` : index === 4 ? `${formatLegendBoundary(breaks.value[3])} 초과` : `${formatLegendBoundary(breaks.value[index-1])} ~ ${formatLegendBoundary(breaks.value[index])}`})))
const mapFeatures = computed(() => {
  const areas = dataset.value.areas.filter(a => a.unitCode === currentUnit.value && (currentUnit.value === 'S' || !scope.value || a.parentId === scope.value))
  const shapes = areas.filter(a => a.geometry).map(a => ({ type: 'Feature', geometry: a.geometry, properties: { adm_cd: a.id, adm_nm: a.name } }))
  if (currentUnit.value !== 'S') return shapes
  const suppliedIds = new Set(shapes.map(f => f.properties.adm_cd))
  return [...shapes, ...boundaries.value.features.filter(f => !suppliedIds.has(f.properties.adm_cd))]
})
const styleByCode = computed(() => {
  const values = new Map(displayRows.value.map(r => [r.id, r]))
  return Object.fromEntries(mapFeatures.value.map(f => {
    const id = f.properties.adm_cd, row = values.get(id)
    const bin = row?.status === 'ok' ? binIndex(row.value, breaks.value) : -1
    const outside = scope.value && currentUnit.value === 'S' && id !== scope.value
    const compared = pins.value.includes(id), matched = conditions.value.length && matchingIds.value.has(id)
    return [id, {
      fillColor: bin < 0 ? '#263b4c' : palette.value[bin],
      fillOpacity: opacity.value / 100 * (outside && dimOutside.value ? .18 : conditions.value.length && !matchingIds.value.has(id) ? .23 : 1),
      strokeColor: compared ? comparisonColor(id) : matched ? '#ffdc65' : '#4a6a81',
      strokeWeight: compared ? 3 : matched ? 2.8 : .7,
      strokeOpacity: compared || matched ? 1 : .75,
      highlighted: compared || !!matched,
      zIndex: compared ? 30 : 3,
      hidden: hiddenBins.value.includes(bin),
    }]
  }))
})
const mapLabels = computed(() => landMapLabels(mapFeatures.value, styleByCode.value, { unit: currentUnit.value, selected: selectedArea.value, compared: pins.value }))
const tips = computed(() => {const rows=new Map(displayRows.value.map(r=>[r.id,r]));return Object.fromEntries(mapFeatures.value.map(f=>{const row=rows.get(f.properties.adm_cd);return [f.properties.adm_cd,`${f.properties.adm_nm} · ${formatValue(row)} ${row?.status === 'ok' ? selectedMetric.value.unit : ''}${row?.period ? ' · '+row.period : ''}${mode.value === 'example' ? ' · 예시' : ''}`]}))})
const plainFeatures = computed(() => mapFeatures.value.filter(f=>!styleByCode.value[f.properties.adm_cd]?.hidden))
const plainTips = computed(() => Object.fromEntries(Object.entries(tips.value).map(([id,text])=>[id,text.replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))])))
const alternatives = computed(() => picked.value.filter(id=>id !== mapId.value && metricAvailable(id)).slice(0,3))
const detailUnit = computed(() => selectedArea.value ? currentUnit.value : scope.value ? 'S' : 'C')
const detailAreaId = computed(() => selectedArea.value || scope.value || provinceId.value)
const areaName = id => dataset.value.areas.find(a=>a.id === id && a.unitCode === currentUnit.value)?.name || cities.value.find(a=>a.id === id)?.name || id
const detailName = computed(() => selectedArea.value ? areaName(selectedArea.value) : scopeName.value)
const detailGroups = computed(() => {const groups=new Map();for(const id of picked.value){const m=metric(id),name=categoryOf(m),obs=getObservation(id,detailAreaId.value,detailUnit.value);if(!groups.has(name))groups.set(name,[]);groups.get(name).push({...m,obs,province:getObservation(id,provinceId.value,'C',obs.period),delta:delta(id,detailAreaId.value,detailUnit.value,obs)})}return [...groups].map(([name,rows])=>({name,rows}))})
const missingPicked = computed(() => picked.value.filter(id=>!metricAvailable(id)).length)
const trendPeriods = computed(() => periodsFor(dataset.value,trendId.value,detailUnit.value))
const visibleTrendPeriods = computed(() => {const all=trendPeriods.value,a=all.indexOf(trendStart.value),b=all.indexOf(trendEnd.value);return a >= 0 && b >= a ? all.slice(a,b+1) : []})
const trendSeries = computed(() => {
  const selections=[{id:detailAreaId.value,code:detailUnit.value,label:detailName.value},...pins.value.filter(id=>id !== detailAreaId.value).map(id=>({id,code:currentUnit.value,label:areaName(id)}))]
  if(detailUnit.value !== 'C' && /%|지수/.test(metric(trendId.value).unit))selections.push({id:provinceId.value,code:'C',label:areaProfile.name})
  return selections.map((selection,i)=>{const points=visibleTrendPeriods.value.map(p=>({...observationAt(dataset.value,trendId.value,selection.id,selection.code,p,{nearest:false}),period:p}));return {id:`${selection.code}:${selection.id}`,label:selection.label,dashed:selection.code === 'C' && detailUnit.value !== 'C',color:['#38d6e6','#b69bff','#ffcf70','#74d7a0'][i%4],points:indexed.value ? indexedSeries(points) : points}})
})
const exportKeys = computed(() => picked.value.filter(metricAvailable))
const exportable = computed(() => !!period.value && currentRows.value.length > 0)
const effectiveFiltered = computed(() => exportFiltered.value && conditions.value.length > 0 && !conditionMismatch.value && !!period.value)
const exportAreas = computed(() => currentAreas.value.filter(a=>!effectiveFiltered.value || matchingIds.value.has(a.id)))
const exportRowCount = computed(() => exportAreas.value.length + (['S','E','H'].includes(currentUnit.value) && !effectiveFiltered.value && dataset.value.areas.some(a=>a.unitCode === 'C' && a.id === provinceId.value) ? 1 : 0))

function metricDisplayUnit(definition, code = currentUnit.value) {
  return definition.unit === `[격자] 개, [${areaProfile.municipalityLabel}] %` ? (code.startsWith('G') ? '개' : '%') : definition.unit
}
function formatNumber(value, definition = selectedMetric.value, code = currentUnit.value) {
  const unit = metricDisplayUnit(definition, code)
  return formatMetricNumber(value, unit, { average: definition.aggregation === '평균', ...(['코드', '(분류값)'].includes(unit) ? { digits: 0 } : {}) })
}
function formatLegendBoundary(value) {
  const wholeCount = selectedMetric.value.aggregation !== '평균' && ['명', '동', '개', '코드', '(분류값)'].includes(metricDisplayUnit(selectedMetric.value))
  return formatNumber(wholeCount && Number.isFinite(value) ? Math.floor(value) : value)
}
function formatValue(obs, definition = selectedMetric.value, code = currentUnit.value) {return obs?.status === 'suppressed' ? '보안처리' : obs?.status === 'ok' ? formatNumber(obs.value, definition, code) : '—'}
function deltaText(value, definition = selectedMetric.value, code = currentUnit.value) {return value === null || value === undefined ? '—' : `${value > 0 ? '▲' : value < 0 ? '▼' : ''} ${formatNumber(Math.abs(value), definition, code)}`}
function rankWidth(value) {const max=Math.max(...rankings.value.map(r=>Math.abs(r.value)),1);return `${Math.max(1,Math.abs(value)/max*100)}%`}
function togglePicked(id) {if(id === mapId.value)return;picked.value=picked.value.includes(id)?picked.value.filter(k=>k !== id):[...picked.value,id]}
function chooseMap(id) {
  const m=metric(id);if(m.visualization?.map === false || m.platformVisualization === false)return
  if(m.family === 'statistics' && m.category === '인구')selectedPopulation[byId[m.baseId].label]=m.baseId
  if(id.includes('#'))selectedItems[baseId(id)]=id.split('#')[1]
  stopPlay();mapId.value=id;if(!picked.value.includes(id))picked.value=[...picked.value,id]
  if(!metadataAvailable(id)){const sourceUnits=unitsFor(dataset.value,id),target=['S','E','H','G1','G5'].find(code=>sourceUnits.includes(code)) || (m.spatial.administrative.includes('sigungu')?'S':m.spatial.collectionGrid === 500?'G5':m.spatial.collectionGrid === 1000?'G1':m.spatial.boundaryType === 'legal'?'E':'H');unit.value=target === 'S'?'city':['E','H'].includes(target)?'town':'grid';if(target.startsWith('G'))gridUnit.value=target;announcement.value=`${m.label}의 제공 단위 ${unitName(target)}로 전환했습니다.`}
}
function changePopulation(previous,next) {selectedPopulation[byId[next].label]=next;picked.value=[...new Set(picked.value.map(id=>id === previous?next:id))];conditions.value=conditions.value.map(c=>c.metricId === previous?{...c,metricId:next}:c);if(mapId.value === previous)chooseMap(next);if(trendId.value === previous)trendId.value=next}
function changeItem(id,value) {const previous=itemKey(id);selectedItems[id]=value;const next=itemKey(id);picked.value=[...new Set(picked.value.map(key=>key === previous?next:key))];conditions.value=conditions.value.map(c=>c.metricId === previous?{...c,metricId:next}:c);if(mapId.value === previous)mapId.value=next;if(trendId.value === previous)trendId.value=next}
function selectArea(id) {if(currentAreas.value.some(a=>a.id === id))selectedArea.value=id;else announcement.value='선택한 지역 범위 밖입니다. 상단 지역 범위를 먼저 변경해주세요.'}
function setBaseMap(next) {
  if (baseMap.value === next) return
  mapViewport.value = (baseMap.value === 'plain' ? plainMapRef.value : mapRef.value)?.getViewport() || mapViewport.value
  baseMap.value = next
}
function fitMap() {mapViewport.value=null;selectedArea.value='';mapRef.value?.fitBounds();plainMapRef.value?.fitBounds()}
async function locateMetric(id) {category.value=categoryOf(metric(id));if(category.value === '인구')selectedPopulation[byId[baseId(id)].label]=baseId(id);search.value='';await nextTick();document.getElementById(`metric-${baseId(id)}`)?.scrollIntoView({behavior:'smooth',block:'nearest'})}
function addCondition() {if(conditions.value.length < 3 && conditionMetrics.value.length)conditions.value.push({id:++sequence,metricId:conditionMetrics.value[0],unitCode:currentUnit.value,operator:'gte',value:0})}
function toggleBin(index) {hiddenBins.value=hiddenBins.value.includes(index)?hiddenBins.value.filter(i=>i !== index):[...hiddenBins.value,index]}
function stopPlay() {clearInterval(timer);playing.value=false}
function togglePlay() {if(playing.value)return stopPlay();if(periods.value.length<2)return;playing.value=true;timer=setInterval(()=>{const ps=periods.value;if(ps.length<2)return stopPlay();period.value=ps[(ps.indexOf(period.value)+1)%ps.length]},1500)}
function reset() {mapViewport.value=null;nextTick(fitMap);stopPlay();areaSearch.value='';Object.keys(selectedPopulation).forEach(key=>delete selectedPopulation[key]);Object.keys(selectedItems).forEach(key=>delete selectedItems[key]);exportFiltered.value=false;scope.value='';unit.value='city';gridUnit.value='G1';mapId.value='map-001';picked.value=defaults.map(sourceMetricId);category.value='인구';search.value='';selectedArea.value='';pins.value=[];conditions.value=[];view.value='map';baseMap.value='analysis';classification.value='quantile';opacity.value=82;dimOutside.value=true;gridLines.value=false;hiddenBins.value=[];summaryFolded.value=false;chipsExpanded.value=false;detailTab.value='detail';trendId.value='map-001';indexed.value=false;filterOpen.value=false;period.value=periodsFor(dataset.value,'map-001','S').at(-1)||null;announcement.value='처음 조건으로 돌아왔습니다.'}
async function loadData() {
  controller?.abort();controller=new AbortController();const own=controller;loading.value=true;loadError.value='';dataset.value={areas:[],observations:[],metricItems:[],status:'not-configured'}
  boundaries.value={features:[]}
  try {
    const [data,geometry]=await Promise.allSettled([loadLandStatistics({mode:mode.value,signal:own.signal}),loadLandBoundaries(own.signal)])
    if(own.signal.aborted || controller !== own)return
    if(data.status === 'fulfilled')dataset.value=data.value
    if(geometry.status === 'fulfilled')boundaries.value=geometry.value
    picked.value=[...new Set(picked.value.map(sourceMetricId))]
    mapId.value=sourceMetricId(mapId.value)
    trendId.value=sourceMetricId(trendId.value)
    const errors=[]
    if(data.status === 'rejected')errors.push(data.reason?.message || '통계 자료를 불러오지 못했습니다.')
    if(geometry.status === 'rejected')errors.push('지도 경계를 불러오지 못했습니다.')
    loadError.value=errors.join(' ')
    period.value=periodsFor(dataset.value,mapId.value,currentUnit.value).at(-1)||null
  }
  finally {if(controller === own)loading.value=false}
  await nextTick()
  if(!own.signal.aborted && controller === own && mode.value === 'live' && dataset.value.status === 'ready' && dataset.value.observations.length && !loadError.value)reportDashboardReady('land')
}
async function measureChips() {
  const measurement=++chipMeasurement
  const focused=typeof document === 'undefined' ? null : document.activeElement
  const toggleFocused=focused && focused === chipsToggleRef.value
  visibleChipCount.value=Infinity
  await nextTick()
  if(measurement !== chipMeasurement)return
  const nodes=[...(chipsRef.value?.children || [])]
  const rows=[...new Set(nodes.map(node=>node.offsetTop))]
  const count=rows.length > 2 ? nodes.findIndex(node=>node.offsetTop === rows[2]) : nodes.length
  const focusedIndex=nodes.findIndex(node=>focused && node.contains(focused))
  visibleChipCount.value=count
  hiddenChipCount.value=Math.max(0,nodes.length-count)
  if((toggleFocused && hiddenChipCount.value === 0) || (!chipsExpanded.value && focusedIndex >= count)){
    await nextTick()
    if(measurement === chipMeasurement)(chipsToggleRef.value || chipsRef.value?.querySelector('button'))?.focus()
  }
}
async function showDialog(type) {dialogMode.value=type;await nextTick();dialogRef.value.showModal()}
function openDefinition(id) {definition.value=metric(id);showDialog('definition')}
function openDownload() {if(!conditions.value.length)exportFiltered.value=false;showDialog('download')}
function closeBackdrop(event) {if(event.target === dialogRef.value){const r=dialogRef.value.getBoundingClientRect();if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)dialogRef.value.close()}}
const sourceText = computed(() => `${mode.value === 'example'?'[화면 검증용 예시 · 실제 통계 아님] ':''}${dataset.value.source || '국토정보맵'} | ${scopeName.value} | ${unitName(currentUnit.value)} | ${selectedMetric.value.label} | ${period.value || '—'}`)
const assistantSnapshot = computed(() => {
  if (loading.value || dataset.value.status !== 'ready' || !dataset.value.observations.length) return null
  const at = period.value || '시점 없음'
  const valueOf = obs => obs?.status === 'ok' && Number.isFinite(obs.value) ? obs.value : obs?.status === 'suppressed' ? '보안처리' : '미제공'
  const observationItem = (id, obs, prefix = '') => ({
    label: `${prefix}${metric(id).label} · ${obs.period || '시점 없음'}`,
    value: valueOf(obs), unit: metric(id).unit,
  })
  const guideMetricIds = [...new Set([...orderedPicked.value.slice(0, 6), 'indicator-008', sourceMetricId('indicator-095')])]
  const sections = [{
    id: 'conditions', label: '현재 조회 조건', scope: scopeName.value, period: at,
    items: [
      { label: '공간 단위', value: unitName(currentUnit.value) },
      { label: '지도 지표', value: selectedMetric.value.label },
      { label: '지도 표시', value: view.value === 'change' ? '두 시점 간 변화량' : view.value === 'rank' ? '지역 순위' : '관측값' },
      { label: '비교 기준 시점', value: view.value === 'change' ? basePeriod.value || '시점 없음' : '해당 없음' },
      { label: '선택 지역', value: detailName.value },
      { label: '상세 탭', value: detailTabs.find(tab => tab.id === detailTab.value)?.label || '상세' },
      { label: '관심지역 조건', value: conditions.value.length ? conditions.value.map(c => `${metric(c.metricId).label} ${c.operator === 'gte' ? '이상' : '이하'} ${c.value}`).join(' · ') : '없음' },
    ],
  }, {
    id: 'summary', label: '국토 통계 요약', scope: scopeName.value, period: '지표별 최근 관측 시점',
    note: '상단 요약 카드는 지표별 최근 시점이며, 지도·상세의 선택 시점과 다를 수 있습니다.',
    items: summary.value.map(row => observationItem(row.id, row.obs)),
  }, {
    id: 'selected-region', label: '선택 지역의 지표', scope: detailName.value, period: at,
    note: '지도 지표와 담은 항목 중 앞 6개, 고령인구비율·노후 건물 비율. 원천 관측 시점과 노후 건물의 연한은 항목마다 표시합니다.',
    items: guideMetricIds.map(id => observationItem(id, getObservation(id, detailAreaId.value, detailUnit.value))),
  }, {
    id: 'ranking', label: `${selectedMetric.value.label} 지역 순위`, scope: scopeName.value, period: at,
    note: view.value === 'change' ? `${basePeriod.value || '시점 없음'} 대비 변화량 순위 상위 10개` : `${ascending.value ? '낮은 값' : '높은 값'} 순서 상위 10개`,
    items: rankings.value.slice(0, 10).map(row => ({ label: `${row.rank}위 ${row.name}`, value: row.value, unit: selectedMetric.value.unit })),
  }]
  if (view.value === 'change' && selectedArea.value) {
    const displayed = displayRows.value.find(row => row.id === selectedArea.value)
    sections.push({ id: 'selected-change', label: '선택 지역의 지도 변화량', scope: detailName.value, period: `${basePeriod.value || '시점 없음'} → ${at}`,
      items: [{ label: selectedMetric.value.label, value: valueOf(displayed), unit: selectedMetric.value.unit }] })
  }
  if (detailTab.value === 'compare' && pins.value.length) sections.push({
    id: 'comparison', label: '비교 지역의 원천값', scope: pins.value.map(areaName).join(' · '), period: at,
    note: '비교에 담은 최대 3개 지역, 지역별 담은 항목 앞 5개.',
    items: pins.value.slice(0, 3).flatMap(id => picked.value.slice(0, 5).map(key => observationItem(key, getObservation(key, id, currentUnit.value), `${areaName(id)} · `))),
  })
  if (detailTab.value === 'trend') sections.push({
    id: 'trend', label: `${metric(trendId.value).label} 추이`, scope: detailName.value, period: `${trendStart.value || '시점 없음'} ~ ${trendEnd.value || '시점 없음'}`,
    note: `${indexed.value ? '시작 시점=100 지수' : '원천 관측값'}. 현재 그래프의 최대 4개 지역, 지역별 마지막 4개 시점.`,
    items: trendSeries.value.slice(0, 4).flatMap(series => series.points.slice(-4).map(point => ({ label: `${series.label} · ${point.period}`, value: valueOf(point), unit: indexed.value ? '시작=100' : metric(trendId.value).unit }))),
  })
  return {
    service: 'land', route: '/visual/land-statistics', title: '국토 통계 현황',
    contextLabel: `${detailName.value} · ${selectedMetric.value.label} · ${at}`,
    dataMode: mode.value === 'example' ? 'demo' : 'datamart', dataNote: sourceText.value,
    suggestedQuestions: ['고령인구와 노후건물 비율을 알려주세요', '요약 카드와 지도 수치의 기준 시점은 어떻게 다른가요?', '선택한 지역의 지표를 비교해 주세요'], sections,
  }
})
useAssistantContext('land', () => assistantSnapshot.value, () => assistantSnapshot.value ? {
  selectedMenu: '국토 통계 현황', selectedAreaName: detailName.value, route: '/visual/land-statistics',
} : null)
async function copySource() {try{await navigator.clipboard.writeText(sourceText.value);announcement.value='출처 문구를 복사했습니다.'}catch{announcement.value='복사 권한이 없습니다. 하단 출처 문구를 선택해 복사해주세요.'}}
function downloadCsv(type) {
  const keys=type === 'periods'?[mapId.value]:exportKeys.value
  const result=buildLandExport({dataset:dataset.value,areas:exportAreas.value,unitCode:currentUnit.value,metricIds:keys,periods:periods.value,selectedPeriod:period.value,type,getMetric:metric,sourceText:sourceText.value,filtered:effectiveFiltered.value,excluded:type === 'picked'?picked.value.length-keys.length:0,conditionsText:conditions.value.map(c=>`${metric(c.metricId).label} ${c.operator==='gte'?'이상':'이하'} ${c.value} (${landUnitName(c.unitCode)})`).join(' AND ')||'없음'})
  const url=URL.createObjectURL(new Blob([result.csv],{type:'text/csv;charset=utf-8;'})),a=document.createElement('a');a.href=url;a.download=`국토통계_${mode.value === 'example'?'예시_':''}${type}_${landUnitName(currentUnit.value)}_${period.value}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);announcement.value=`${result.rowCount}개 지역 행 · ${result.columnCount}개 열을 내려받았습니다.`;dialogRef.value.close()
}
watch([mapId,currentUnit],()=>{stopPlay();period.value=periods.value.at(-1)||null;basePeriod.value=periods.value[0]||null;hiddenBins.value=[];if(view.value==='change'&&periods.value.length<2)view.value='map';if(unit.value==='grid')baseMap.value='analysis'})
watch([scope,currentUnit],()=>{mapViewport.value=null;selectedArea.value='';areaSearch.value='';pins.value=[];stopPlay();if(unit.value==='grid'&&view.value==='rank')view.value='map'})
watch(view,next=>{if(next==='rank')mapViewport.value=(baseMap.value==='plain'?plainMapRef.value:mapRef.value)?.getViewport()||mapViewport.value},{flush:'sync'})
watch(periods,ps=>{if(!ps.includes(period.value))period.value=ps.at(-1)||null;basePeriod.value=ps.find(p=>p!==period.value)||null})
watch(period,p=>{if(basePeriod.value===p)basePeriod.value=periods.value.find(x=>x!==p)||null})
watch(picked,keys=>{if(!keys.includes(trendId.value))trendId.value=mapId.value;conditions.value=conditions.value.filter(c=>keys.includes(c.metricId))})
watch(conditions,list=>{if(!list.length)exportFiltered.value=false})
watch(trendPeriods,ps=>{trendStart.value=ps[0]||null;trendEnd.value=ps.at(-1)||null})
watch([trendStart,trendEnd],()=>{if(trendPeriods.value.indexOf(trendEnd.value)<trendPeriods.value.indexOf(trendStart.value))trendEnd.value=trendStart.value})
watch(orderedPicked,measureChips,{flush:'post'})
async function loadDescriptions() {
  try {
    const response = await fetch('/data/land-metric-descriptions.json', { credentials: 'same-origin' })
    if (!response.ok) return
    const entries = Object.entries(await response.json()).filter(([id]) => Object.hasOwn(byId, id))
    const fields = ['definition', 'formula', 'valueDescription']
    descriptions.value = Object.fromEntries(entries.map(([id, item]) => [
      id, Object.fromEntries(fields.filter(key => typeof item?.[key] === 'string').map(key => [key, item[key]])),
    ]))
  } catch { /* Descriptions are independent of statistical observations. */ }
}
onMounted(()=>{
  loadDescriptions()
  loadData()
  measureChips()
  chipsObserver=new ResizeObserver(entries=>{
    const width=entries[0]?.contentRect.width
    if(width !== lastChipWidth){lastChipWidth=width;measureChips()}
  })
  if(chipsRef.value)chipsObserver.observe(chipsRef.value)
})
onBeforeUnmount(()=>{controller?.abort();stopPlay();chipsObserver?.disconnect()})
</script>

<style lang="scss" scoped src="./styles.scss"></style>
