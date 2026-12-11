<template>
  <div
    class="data-freshness"
    :aria-label="`${label} 수집 및 갱신 정보`"
  >
    <span class="data-freshness-label">{{ label }}<template v-if="sourceName"> · {{ sourceName }}</template></span>
    <dl>
      <div v-if="displayPeriod">
        <dt>기준시점</dt><dd>{{ displayPeriod }}</dd>
      </div>
      <div
        v-for="item in items"
        :key="item.label"
      >
        <dt>{{ item.label }}</dt><dd>{{ item.value }}</dd>
      </div>
    </dl>
    <slot name="actions" />
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { freshnessItems, observationPeriod } from '@/utils/dataFreshness.mjs'
const props = defineProps({
  meta: { type: Object, default: null },
  label: { type: String, default: '데이터 정보' },
  sourceName: { type: String, default: '' },
  period: { type: String, default: '' },
  updateCycle: { type: String, default: undefined },
})
const items = computed(() => freshnessItems(props.meta, props.updateCycle))
const displayPeriod = computed(() => observationPeriod(props.meta, props.period))
</script>

<style scoped>
.data-freshness { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 18px; margin-bottom: 12px; padding: 0 0 10px; border-bottom: 1px solid var(--dash-line, #283952); color: var(--dash-muted, #9db2c7); font-size: 13px; line-height: 1.6; }
.data-freshness-label { font-weight: 600; color: var(--dash-text, #e7eef6); overflow-wrap: anywhere; }
dl { display: flex; flex-wrap: wrap; gap: 3px 18px; margin: 0; }
dl > div { display: flex; gap: 6px; }
dt { font-weight: 400; }
dd { margin: 0; font-variant-numeric: tabular-nums; }
</style>
