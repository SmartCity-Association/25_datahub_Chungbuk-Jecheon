<template>
  <section v-if="districts.length" class="boundary-overview" aria-label="행정구역 지도">
    <header>
      <h2>{{ region.name }} 행정구역</h2>
      <label>
        {{ region.districtLabel }}
        <select v-model="district" @change="selected = ''">
          <option value="">전체</option>
          <option v-for="feature in districts" :key="feature.properties.sigun_cd" :value="feature.properties.sggnm">{{ feature.properties.sggnm }}</option>
        </select>
      </label>
      <span v-if="selectedName">{{ selectedName }}</span>
    </header>
    <DarkBoundaryMap :key="district" :features="features" code-property="adm_cd2" :overlays="labels"
      :selected-code="selected" height="440px" @select="selectArea" />
  </section>
</template>

<script setup>
import { computed, onMounted, ref, shallowRef } from 'vue'
import { region, districtName } from '@/utils/region.mjs'
import { loadSigunBoundaries, loadBoundaries, dongName, featureCentroid } from '@/utils/boundaries'
import { escapeHtml } from '@/utils/commerceDatamart.mjs'
import DarkBoundaryMap from './DarkBoundaryMap.vue'

const districts = shallowRef([]), towns = shallowRef([])
const district = ref(''), selected = ref('')
const features = computed(() => district.value
  ? towns.value.filter(f => districtName(f.properties.sggnm) === district.value)
  : districts.value)
const labels = computed(() => features.value.flatMap(feature => {
  const point = featureCentroid(feature)
  const name = district.value ? dongName(feature) : feature.properties.sggnm
  return point ? [{ ...point, html: escapeHtml(name) }] : []
}))
const selectedName = computed(() => features.value.find(f => f.properties.adm_cd2 === selected.value)?.properties.adm_nm)
function selectArea(code) {
  if (district.value) selected.value = code
  else district.value = districts.value.find(f => f.properties.adm_cd2 === code)?.properties.sggnm || ''
}

onMounted(async () => {
  const [districtData, townData] = await Promise.allSettled([loadSigunBoundaries(), loadBoundaries()])
  if (districtData.status === 'fulfilled') districts.value = districtData.value.features
  if (townData.status === 'fulfilled') towns.value = townData.value.features
})
</script>

<style scoped>
.boundary-overview { margin-block: 16px; }
.boundary-overview header { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 8px; }
.boundary-overview h2 { font-size: 1.05rem; }
.boundary-overview select { margin-left: 6px; color: inherit; background: var(--dash-panel); border: 1px solid var(--dash-line); border-radius: 4px; padding: 4px 8px; }
</style>
