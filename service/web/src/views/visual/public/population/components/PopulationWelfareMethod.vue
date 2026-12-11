<template>
  <dialog
    ref="dialog"
    class="welfare-method"
    aria-labelledby="population-welfare-method-title"
    @close="emit('update:modelValue', false)"
    @click.self="closeBackdrop"
  >
    <header>
      <h2 id="population-welfare-method-title">
        복지 취약성 지수 분석 방법
      </h2>
      <button
        type="button"
        autofocus
        @click="dialog.close()"
      >
        닫기
      </button>
    </header>
    <section>
      <h3>지표와 산식</h3>
      <p>{{ region.name }}의 읍면동을 3개 영역과 6개 지표로 비교합니다.</p>
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">
                영역 (가중치)
              </th><th scope="col">
                지표
              </th><th scope="col">
                산식
              </th><th scope="col">
                영역 내 가중치
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in welfareIndicators"
              :key="item.field"
            >
              <td>{{ welfareDomains[item.domain].name }} ({{ welfareDomains[item.domain].weight }})</td>
              <th scope="row">
                {{ item.name }}
              </th><td>{{ item.formula }}</td><td>{{ item.weight }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <h3>지수와 등급</h3>
      <p>각 지표를 Min-Max 방식으로 0~1 사이로 표준화합니다. 인구 지표는 값이 클수록, 시설 수와 정류장 밀도는 작을수록 취약합니다. 취약 방향을 맞춘 뒤 AHP 가중치를 적용해 100점 척도로 합산합니다. 1등급은 지수 상위 20%이며, 5등급까지 5분위로 구분합니다.</p>
      <p>AHP 쌍대비교의 일관성 비율(CR)은 0입니다. 영역 가중치를 각각 ±20% 조정한 분석에서 최우선 대응 9개 지역 중 8개 이상이 유지됐습니다.</p>
      <h3>핫스팟과 대응 구분</h3>
      <p>경계나 꼭짓점을 공유하는 읍면동을 이웃으로 두고(Queen 인접), Getis-Ord Gi*로 지수가 높은 지역이 모인 핫스팟과 낮은 지역이 모인 콜드스팟을 판정합니다. 신뢰수준은 90%·95%·99%입니다.</p>
      <dl>
        <dt>최우선 대응</dt><dd>1등급이고 95% 이상 핫스팟인 지역</dd>
        <dt>우선 대응</dt><dd>1등급 중 최우선 대응에 해당하지 않는 지역, 또는 2등급이고 95% 이상 핫스팟인 지역</dd>
        <dt>관찰</dt><dd>그 밖의 지역</dd>
      </dl>
      <h3>해석 시 유의사항</h3>
      <p>지수는 읍면동 사이의 상대적인 취약도를 나타냅니다. 시설 지표에는 이동시간·정원·이용 실적이 반영되지 않습니다. 노인복지시설은 재가·요양 등 돌봄 시설로, 경로당·노인교실과 좌표가 없는 시설은 집계에서 제외합니다. 자연지·수면이 85% 이상인 곳은 생활권 면적이 작아 정류장 밀도가 높게 나타날 수 있습니다.</p>
    </section>
  </dialog>
</template>

<script setup>
import { ref, watch } from 'vue'
import { region } from '@/utils/region.mjs'
import { welfareDomains, welfareIndicators } from './populationWelfareMeasures.mjs'

const props = defineProps({ modelValue: Boolean })
const emit = defineEmits(['update:modelValue'])
const dialog = ref(null)
watch([dialog, () => props.modelValue], ([element, open]) => {
  if (!element || element.open === open) return
  if (open) element.showModal()
  else element.close()
}, { flush: 'post' })
function closeBackdrop(event) {
  const bounds = dialog.value.getBoundingClientRect()
  if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.value.close()
}
</script>

<style scoped>
.welfare-method { width: min(750px, calc(100vw - 32px)); max-width: 100%; max-height: 85vh; margin: auto; padding: 0; color: #eaf1f8; background: #132337; border: 1px solid #52728c; border-radius: 10px; font: inherit; }
.welfare-method::backdrop { background: #071322b8; }
.welfare-method header { position: sticky; z-index: 1; top: 0; padding: 14px 20px; display: flex; align-items: center; gap: 16px; justify-content: space-between; background: #162a40; border-bottom: 1px solid #41536a; }
.welfare-method h2 { margin: 0; font-size: 19px; }
.welfare-method button { flex: none; border: 1px solid #647e94; border-radius: 5px; padding: 4px 10px; background: #20374d; color: inherit; cursor: pointer; }
.welfare-method section { padding: 4px 20px 20px; font-size: 14px; line-height: 1.65; }
.welfare-method h3 { margin: 17px 0 4px; font-size: 16px; color: #ffd2ac; }
.welfare-method p { margin: 4px 0; }
.table-scroll { overflow-x: auto; }
.welfare-method table { width: 100%; border-collapse: collapse; font-size: 13px; text-align: left; }
.welfare-method th, .welfare-method td { padding: 4px 6px; border-bottom: 1px solid #355065; }
.welfare-method dl { margin: 8px 0 0; display: grid; grid-template-columns: auto 1fr; gap: 3px 10px; }
.welfare-method dd { margin: 0; }
</style>
