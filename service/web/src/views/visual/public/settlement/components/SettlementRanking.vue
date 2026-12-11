<template>
  <section
    class="settlement-ranking sk-card"
    aria-label="지역 적합도 랭킹"
  >
    <div class="card-hd">
      <div class="hd-left">
        <span class="badge-ai">{{ reference ? '참고' : '분석' }}</span><h3>지역 적합도 랭킹</h3>
        <button
          type="button"
          class="help-btn"
          :aria-label="tooltip"
        >
          ?<span
            class="help-pop"
            role="tooltip"
          >{{ tooltip }}</span>
        </button>
      </div>
      <span class="top-badge">{{ unit === 'sigun' ? `${areaProfile.districtLabel} 순위` : '상위 10개' }}</span>
    </div>
    <div
      v-if="showUnitToggle"
      class="ranking-unit"
      aria-label="추천 지역 단위"
    >
      <button
        type="button"
        :class="{ active: unit === 'sigun' }"
        :aria-pressed="unit === 'sigun'"
        @click="$emit('update:unit', 'sigun')"
      >
        {{ areaProfile.districtLabel }}
      </button>
      <button
        type="button"
        :class="{ active: unit === 'dong' }"
        :aria-pressed="unit === 'dong'"
        @click="$emit('update:unit', 'dong')"
      >
        읍면동 상위 10개
      </button>
    </div>
    <div class="ranks">
      <article
        v-for="(item, idx) in ranking"
        :key="item.code"
        class="rank-card"
        :class="{ active: item.code === expandedCode }"
      >
        <button
          type="button"
          class="rank-top rank-select"
          :aria-expanded="item.code === expandedCode"
          :aria-label="`${item.rank == null ? '순위 없음' : item.rank + '위'} ${fullName(item)}, 지수 ${formatScore(item.score)}`"
          @click="$emit('select', item.code)"
        >
          <span
            class="rk-no"
            :class="'medal-' + idx"
          >{{ item.rank ?? '—' }}</span>
          <div class="rk-mid">
            <div class="rk-name">
              {{ fullName(item) }}
            </div><span class="rk-caption">{{ reference ? '가중평균 참고 지수' : '정주환경 종합지수' }}</span>
          </div>
          <div class="rk-score">
            {{ formatScore(item.score) }}
          </div>
        </button>
        <template v-if="item.code === expandedCode">
          <p
            class="rank-reason"
            :class="{ brief: item.code !== expandedCode }"
          >
            {{ item.xaiReason }}
          </p>
          <div class="rank-facts">
            <span
              v-for="fact in item.evidence"
              :key="fact.label"
            >{{ fact.label }} <b>{{ formatMetricNumber(fact.value, fact.unit, { average: fact.label === '생활인구' }) }}{{ fact.unit }}</b></span>
          </div>
          <div class="pf-rows">
            <div
              v-for="ind in indicators"
              :key="ind.key"
              class="pf-row"
            >
              <span class="pf-name">{{ ind.label }}</span>
              <div class="pf-track">
                <span
                  class="pf-fill"
                  :style="{ width: barWidth(item.scores[ind.key]) }"
                />
              </div>
              <span
                v-if="item.scores[ind.key] == null"
                class="pf-missing-wrap"
                @mouseenter="activeScoreHelp = scoreHelpId(item, ind)"
                @mouseleave="closeScoreHover"
              >
                <button
                  type="button"
                  class="pf-val pf-missing"
                  :aria-label="`${ind.label} 점수 미제공 사유`"
                  :aria-describedby="activeScoreHelp === scoreHelpId(item, ind) ? scoreHelpId(item, ind) : undefined"
                  @focus="activeScoreHelp = scoreHelpId(item, ind)"
                  @blur="activeScoreHelp = null"
                  @click="activeScoreHelp = scoreHelpId(item, ind)"
                  @keydown.esc.stop="activeScoreHelp = null"
                >
                  —
                </button>
                <span
                  v-if="activeScoreHelp === scoreHelpId(item, ind)"
                  :id="scoreHelpId(item, ind)"
                  class="score-missing-help"
                  role="tooltip"
                >{{ missingScoreReason(item, ind.key) }}</span>
              </span>
              <span
                v-else
                class="pf-val"
              >{{ formatScore(item.scores[ind.key]) }}</span>
            </div>
          </div>
          <p
            v-if="item.calculation && item.calculation.total > 0"
            class="rank-calculation"
          >
            가중합 {{ formatScore(item.calculation.sum) }} ÷ 적용 가중치 합 {{ item.calculation.total }} = {{ formatScore(item.score) }}
            <span v-if="item.calculation.excluded.length">계산 제외: {{ item.calculation.excluded.join(', ') }}</span>
          </p>
          <button
            v-if="unit === 'sigun'"
            type="button"
            class="rank-drill"
            @click="$emit('drill', item.sigun)"
          >
            읍면동 단위로 보기 <span
              class="mdi mdi-chevron-right"
              aria-hidden="true"
            />
          </button>
        </template>
        <div
          v-else
          class="rk-track"
        >
          <span
            class="rk-fill"
            :style="{ width: barWidth(item.score) }"
          />
        </div>
      </article>
      <p
        v-if="!ranking.length"
        class="empty"
      >
        표시할 추천 지역이 없습니다.
      </p>
    </div>
  </section>
</template>

<script setup>
import { region as areaProfile } from '@/utils/region.mjs'
import { computed, ref, useId } from 'vue'
import { INDICATORS, formatFullName } from '@/utils/settlement'
import { formatDisplayNumber, formatMetricNumber } from '@/utils/displayNumber.mjs'
const props = defineProps({ ranking: { type: Array, default: () => [] }, selectedCode: { type: String, default: null }, reference: Boolean, unit: { type: String, default: 'dong' }, showUnitToggle: Boolean })
defineEmits(['select', 'drill', 'update:unit'])
const indicators = INDICATORS
const activeScoreHelp = ref(null)
const helpId = useId()
const tooltip = '선택한 유형과 중요도에 따른 추천 지역입니다. 지역을 선택하면 상세 지표를 확인할 수 있습니다.'
const expandedCode = computed(() => {
	if (props.selectedCode) return props.ranking.some(item => item.code === props.selectedCode) ? props.selectedCode : null
	return props.ranking[0]?.code || null
})
function fullName(item) { return formatFullName(item.admNm) }
function formatScore(value) { return formatDisplayNumber(value) }
function barWidth(value) { return `${value == null ? 0 : Math.max(0, Math.min(100, value))}%` }
function scoreHelpId(item, indicator) { return `settlement-score-${helpId}-${item.code}-${indicator.key}` }
function closeScoreHover(event) {
	if (!event.currentTarget.contains(event.currentTarget.ownerDocument.activeElement)) activeScoreHelp.value = null
}
function missingScoreReason(item, key) {
	if (key === 'house' && item.excluded?.includes('house') && item.raw?.hous_lcpmt_hstry_absn_yn === 'Y') {
		return '제공자료에 공동주택 인허가 이력이 없어 주거 부문 산출에서 제외되었습니다.'
	}
	return item.excluded?.includes(key) ? '부문지수 값이 없어 종합지수 계산에서 제외됩니다. 시설 수와 부문지수는 별도 항목입니다.' : '부문지수 값이 없습니다.'
}
</script>

<style lang="scss">
.settlement-ranking {
	display: flex; flex-direction: column; min-height: 0;
	.badge-ai { padding: 3px 6px; border-radius: 5px; background: var(--dash-selected, #1b2942); color: var(--dash-cyan, #71c8f4); font-size: 13px; font-weight: 600; }
	.top-badge { color: var(--dash-cyan, #71c8f4); font-size: 13px; font-weight: 500; letter-spacing: normal; white-space: nowrap; }
	.ranks { flex: 1; min-height: 0; overflow-y: auto; padding-right: 4px; scrollbar-width: thin; scrollbar-color: var(--dash-control-line, #415e84) transparent; }
	.rank-card { padding: 13px; margin-bottom: 8px; border: 1px solid var(--dash-line, #283952); border-radius: 8px; background: var(--dash-panel-alt, #111a2a); cursor: pointer; }
	.rank-card:last-child { margin-bottom: 0; }
	.rank-card:hover { border-color: var(--dash-control-line, #415e84); }
	.rank-card.active { background: var(--dash-selected, #1b2942); border-color: var(--dash-cyan, #71c8f4); box-shadow: none; }
	.rank-card:focus-visible { outline: 2px solid var(--dash-cyan, #71c8f4); outline-offset: -2px; }
	.ranking-unit { display: inline-flex; align-self: flex-start; padding: 2px; margin-bottom: 10px; border-radius: 6px; background: var(--dash-panel-alt, #111a2a); }
	.ranking-unit button { padding: 5px 10px; border: 0; border-radius: 5px; background: none; color: var(--dash-muted, #9db2c7); font-size: var(--dash-font-body); font-weight: 500; cursor: pointer; }
	.ranking-unit button.active { background: var(--dash-blue, #5079c9); color: #fff; }
	.rank-select { width: 100%; border: 0; padding: 0; background: none; text-align: left; cursor: pointer; }
	.rank-select:focus-visible { outline: 2px solid var(--dash-cyan, #71c8f4); outline-offset: 4px; border-radius: 4px; }
	.rank-facts { display: flex; flex-wrap: wrap; gap: 5px; margin: 8px 0 2px; }
	.rank-facts span { padding: 2px 8px; border: 1px solid var(--dash-line, #283952); border-radius: 999px; background: var(--dash-selected, #1b2942); color: var(--dash-text, #e7eef6); font-size: 13px; line-height: 1.4; }
	.rank-facts b { color: var(--dash-text, #e7eef6); font-weight: 600; }
	.rank-calculation { margin: 10px 0 0; color: var(--dash-muted, #9db2c7); font-size: 12px; line-height: 1.6; }
	.rank-calculation span { display: block; }
	.rank-drill { display: flex; align-items: center; justify-content: space-between; width: 100%; margin-top: 8px; padding: 7px; border: 1px solid var(--dash-control-line, #415e84); border-radius: 8px; background: var(--dash-selected, #1b2942); color: var(--dash-control-text, #c8ddf2); font-size: 13px; cursor: pointer; }
	.rank-top { display: flex; align-items: center; gap: 10px; }
	.rk-no { display: grid; place-items: center; flex-shrink: 0; width: 26px; height: 26px; border-radius: 50%; background: var(--dash-selected, #1b2942); color: #fff; font-size: 13px; font-weight: 600; }
	.medal-0 { background: #237aad; color: #fff; }
	.medal-1 { background: #53677e; color: #fff; }
	.medal-2 { background: #926235; color: #fff; }
	.rk-mid { flex: 1; min-width: 0; }
	.rk-name { color: var(--dash-text, #e7eef6); font-size: var(--dash-font-body); font-weight: 600; line-height: 1.5; word-break: keep-all; overflow-wrap: anywhere; }
	.rk-caption { color: var(--dash-muted, #9db2c7); font-size: 13px; }
	.rk-score { flex-shrink: 0; color: var(--dash-cyan, #71c8f4); font-size: 24px; font-weight: 700; line-height: 1; }
	.rk-score small { margin-left: 2px; font-size: 13px; color: var(--dash-muted, #9db2c7); font-weight: 500; }
	.rank-reason { margin: 10px 0; color: var(--dash-muted, #9db2c7); font-size: var(--dash-font-body); line-height: 1.65; }
	.rank-reason.brief { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
	.pf-row { position: relative; display: flex; align-items: center; gap: 8px; margin-top: 6px; }
	.pf-name { width: 78px; flex-shrink: 0; color: var(--dash-muted, #9db2c7); font-size: 13px; white-space: nowrap; }
	.pf-track, .rk-track { flex: 1; height: 5px; background: var(--dash-line, #283952); border-radius: 999px; overflow: hidden; }
	.rk-track { height: 4px; margin-top: 9px; }
	.pf-fill, .rk-fill { display: block; height: 100%; border-radius: 999px; background: #38c4f0; }
	.pf-val { width: 38px; text-align: right; color: var(--dash-text, #e7eef6); font-size: var(--dash-font-body); font-weight: 600; }
	.pf-missing-wrap { display: inline-flex; width: 38px; flex-shrink: 0; }
	.pf-missing { padding: 0; border: 0; background: transparent; text-decoration: underline dotted; text-underline-offset: 4px; cursor: help; }
	.pf-missing:focus-visible { outline: 2px solid var(--dash-cyan, #71c8f4); outline-offset: 3px; border-radius: 3px; }
	.score-missing-help { position: absolute; right: 0; bottom: 100%; z-index: 5; width: 260px; max-width: 100%; padding: 9px 11px; border: 1px solid var(--dash-control-line, #415e84); border-radius: 7px; background: var(--dash-panel-alt, #111a2a); color: var(--dash-text, #e7eef6); font-size: 13px; line-height: 1.6; box-shadow: 0 6px 18px rgba(0,0,0,.3); }
	.xai { display: flex; align-items: center; gap: 5px; border-top: 1px solid var(--dash-line, #283952); margin-top: 12px; padding-top: 9px; color: var(--dash-cyan, #71c8f4); font-size: 13px; }
	.empty { padding: 40px 0; color: var(--dash-muted, #9db2c7); text-align: center; }
}
</style>
