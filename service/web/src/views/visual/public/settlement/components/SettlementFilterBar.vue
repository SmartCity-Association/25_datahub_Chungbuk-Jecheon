<template>
  <section
    class="settlement-filterbar"
    aria-label="정주환경 테마 선택"
  >
    <div class="theme-heading">
      <h2>정주환경 분석 시나리오</h2>
      <button
        v-if="equalType"
        type="button"
        class="equal-theme"
        :class="{ active: activeType === equalType.key }"
        :aria-pressed="activeType === equalType.key"
        :title="equalType.label"
        @click="$emit('selectType', equalType.key)"
      >
        <span
          class="mdi mdi-equal"
          aria-hidden="true"
        /> 동일가중
      </button>
    </div>
    <div class="theme-grid">
      <button
        v-for="t in mainTypes"
        :key="t.key"
        type="button"
        class="theme-card"
        :class="{ active: activeType === t.key }"
        :style="{ '--theme-color': t.color }"
        :aria-pressed="activeType === t.key"
        @click="$emit('selectType', t.key)"
      >
        <span
          class="theme-icon mdi"
          :class="t.icon"
          aria-hidden="true"
        />
        <span class="theme-copy"><strong>{{ t.label }}</strong></span>
        <span
          v-if="activeType === t.key"
          class="theme-check mdi mdi-check"
          aria-hidden="true"
        />
      </button>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({ activeType: { type: String, default: null }, presets: { type: Array, default: () => [] } })
defineEmits(['selectType'])
const visuals = [
	{ color: '#52dfff', icon: 'mdi-office-building-outline' },
	{ color: '#a49aff', icon: 'mdi-school-outline' },
	{ color: '#ff9ba5', icon: 'mdi-heart-pulse' },
	{ color: '#4fd7a6', icon: 'mdi-sprout-outline' },
	{ color: '#ffc76e', icon: 'mdi-account-group-outline' },
	{ color: '#6ca8ff', icon: 'mdi-scale-balance' },
	{ color: '#95c7d7', icon: 'mdi-equal' },
]
const types = computed(() => props.presets.map((preset, index) => ({ ...preset, ...visuals[index] })))
const mainTypes = computed(() => types.value.filter(preset => preset.key !== 'equal'))
const equalType = computed(() => types.value.find(preset => preset.key === 'equal'))
</script>

<style lang="scss">
.settlement-filterbar {
	.theme-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 10px; }
	.theme-heading h2 { margin: 0; color: var(--dash-text, #e7eef6); font-size: var(--dash-font-section); font-weight: 600; }
	.equal-theme { margin-left: auto; display: inline-flex; align-items: center; gap: 5px; padding: 3px 8px; border: 1px solid var(--dash-control-line, #415e84); border-radius: 6px; background: var(--dash-selected, #1b2942); color: var(--dash-control-text, #c8ddf2); font-size: 13px; white-space: nowrap; cursor: pointer; }
	.equal-theme.active { color: var(--dash-text, #e7eef6); border-color: var(--dash-control-line, #415e84); background: var(--dash-selected, #1b2942); }
	.theme-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 10px; }
	.theme-card {
		position: relative; display: flex; flex-wrap: nowrap; align-items: center; gap: 8px; padding: 10px 12px;
		text-align: left; background: var(--dash-panel, #172131);
		border: 1px solid var(--dash-line, #283952); border-radius: 8px;
		transition: border-color .15s, background .15s; cursor: pointer;
		&:hover { border-color: var(--theme-color); }
		&.active { background: var(--dash-selected, #1b2942); border-color: var(--theme-color); box-shadow: none; }
	}
	.theme-icon { width: 34px; height: 34px; display: grid; place-items: center; flex-shrink: 0; border-radius: 10px; color: var(--theme-color); background: var(--dash-selected, #1b2942); font-size: 17px; }
	.theme-copy { display: flex; flex-direction: column; gap: 2px; min-width: 0; padding-right: 14px; }
	.theme-copy strong { color: var(--dash-text, #e7eef6); font-size: var(--dash-font-body); font-weight: 600; line-height: 1.4; word-break: keep-all; overflow-wrap: anywhere; }
	.theme-check { position: absolute; right: 9px; top: 8px; width: 16px; height: 16px; border-radius: 50%; display: grid; place-items: center; background: var(--theme-color); color: var(--dash-bg, #0c121e); font-size: 13px; font-weight: 900; }
}
@media (max-width: 1280px) { .settlement-filterbar .theme-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 1000px) { .settlement-filterbar .theme-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
