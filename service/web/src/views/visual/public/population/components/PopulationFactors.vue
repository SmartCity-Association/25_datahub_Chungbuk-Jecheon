<template>
  <div class="population-factors">
    <div class="card-hd">
      <div class="hd-left">
        <h3>핵심요인 분석</h3>
      </div><span class="hd-unit">{{ record ? '기여 비중 (%)' : `위험 1순위 요인 · ${region.districtLabel} 수` }}</span>
    </div>
    <p class="pf-sub">
      {{ scope }} · {{ record ? '모델 기여도 절댓값 비중 순' : `${region.districtLabel}별 주요 위험 요인 분포` }}
    </p>
    <div class="factor-list">
      <div
        v-for="f in factorList"
        :key="f.name"
        class="fa-row"
      >
        <span class="fa-name">{{ f.direction ? `${f.direction} · ` : '' }}{{ f.name }}</span>
        <div class="fa-track">
          <span
            class="fa-fill"
            :style="{ width: f.width + '%', background: f.direction === '위험' ? '#ff8590' : '#38bdf8' }"
          />
        </div>
        <span class="fa-val">{{ displayNumber(f.value) }}</span>
      </div>
      <p
        v-if="!factorList.length"
        class="pf-sub"
      >
        제공된 요인 분석이 없습니다.
      </p>
    </div>
  </div>
</template>
<script setup>
import { region, provinceLabel } from '@/utils/region.mjs'
import { computed } from 'vue'
import { factorsOf, numeric, displayNumber } from '@/utils/populationDatamart.mjs'
const props = defineProps({ record: { type: Object, default: null }, distribution: { type: Array, default: () => [] }, scope: { type: String, default: provinceLabel } })
const factorList = computed(() => {
  if (props.record) return factorsOf(props.record).map(f => ({ ...f, value: f.contribution, width: Math.min(100, f.contribution) }))
  const total = props.distribution.reduce((sum, r) => sum + (numeric(r.sigun_cnt) || 0), 0)
  return props.distribution.map(r => ({ name: r.risk_lead_rnk1_fctr_nm, value: numeric(r.sigun_cnt), width: total ? 100 * numeric(r.sigun_cnt) / total : 0 })).sort((a, b) => b.value - a.value)
})
</script>
<style lang="scss">
.population-page .population-factors {
	.pf-sub { font-size: 13px; color: #89a8bd; margin: 0; padding: 12px 15px 5px; }
	.factor-list { padding: 4px 15px 15px; }
	.fa-row { display: flex; align-items: center; gap: 10px; padding: 8px 0; .fa-name { flex: 0 0 128px; font-size: var(--dash-font-body, 14px); line-height: 1.5; overflow-wrap: anywhere; color: #c7e2ef; } .fa-track { flex: 1; height: 6px; background: #17384e; border-radius: 3px; overflow: hidden; } .fa-fill { display: block; height: 100%; border-radius: inherit; background: #38c4f0; } .fa-val { min-width: 42px; text-align: right; font-size: var(--dash-font-body, 14px); color: #7ceaff; font-weight: 700; } }
}
@media (max-width: 600px) { .population-page .population-factors .fa-row .fa-name { flex-basis: 115px; } }
</style>
