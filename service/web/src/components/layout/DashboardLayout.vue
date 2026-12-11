<template>
  <div class="visual-dashboard">
    <a class="dashboard-skip" href="#dashboard-content">본문 바로가기</a>
    <nav class="dashboard-nav" aria-label="분석 서비스">
      <RouterLink class="dashboard-home" to="/">{{ areaProfile.shortName }} 데이터 대시보드</RouterLink>
      <div class="dashboard-links">
        <RouterLink to="/visual/settlement">정주 환경 추천</RouterLink>
        <RouterLink to="/visual/commerce">상권 활력 분석</RouterLink>
        <RouterLink to="/visual/land-statistics">국토 통계 현황</RouterLink>
        <RouterLink v-if="canReadPopulation" to="/visual/population">인구소멸 위험 진단</RouterLink>
        <button v-if="canLogout" class="dashboard-logout" type="button" :disabled="loggingOut" @click="logout">로그아웃</button>
        <span v-if="logoutError" role="alert">{{ logoutError }}</span>
      </div>
    </nav>
    <header class="dashboard-heading"><div class="dashboard-brand"><h1>{{ title }}</h1></div><div class="dashboard-actions"><slot name="actions" /></div></header>
    <main id="dashboard-content" class="dashboard-content" tabindex="-1"><slot /></main>
    <a class="map-attribution" href="/geojson/attribution.txt">지도 경계 · 통계청 SGIS / vuski</a>
  </div>
</template>
<script setup>
import { region as areaProfile } from '@/utils/region.mjs'
import { ref, watchEffect } from 'vue'
import { useRouter } from 'vue-router'
import { canReadPopulation, canLogout, endSession } from '@/session'
const router = useRouter()
const loggingOut = ref(false), logoutError = ref('')
async function logout() {
  loggingOut.value = true
  logoutError.value = ''
  try { await endSession(); await router.replace('/') }
  catch { logoutError.value = '로그아웃을 완료하지 못했습니다. 다시 시도해 주세요.' }
  finally { loggingOut.value = false }
}
const props = defineProps({ title: { type: String, required: true } })
watchEffect(() => { document.title = props.title + ` | ${areaProfile.shortName} 데이터 대시보드` })
</script>
<style lang="scss">
@use '@/assets/scss/dashboardPalette' as palette;

.visual-dashboard {
	--dash-font-title: 24px;
	--dash-font-section: 16px;
	--dash-font-body: 14px;
	--dash-font-small: 13px;
	--dash-bg: #07121f;
	--dash-panel: #0c1c2e;
	--dash-panel-alt: #0d263d;
	--dash-line: rgba(104, 195, 255, .22);
	--dash-text: #eaf6ff;
	--dash-muted: #8ca8bd;
	--dash-cyan: #21d4fd;
	--dash-blue: #377dff;
	--dash-shadow: none;
	--active: #21d4fd;
	--active_light: rgba(33, 212, 253, .1);
	--active_sub: #123854;
	--font_main: #eaf6ff;
	--font_sub: #a1becf;
	--font_des: #c7e2ef;
	--font_placeholder: #89a8bd;
	--font_gray: #89a8bd;
	--black: #eaf6ff;
	--border1: rgba(104, 195, 255, .22);
	--bg: #0d263d;
	--bg-black: #061a2c;
	--error: #ff7883;
	color-scheme: dark;
	min-height: 100vh;
	background: var(--dash-bg);
	color: var(--dash-text);
	font-family: 'Pretendard', 'Malgun Gothic', 'Apple SD Gothic Neo', sans-serif;
	font-size: var(--dash-font-body);
	font-weight: 400;
	line-height: 1.5;
	small { font-size: var(--dash-font-small); }
	section { width: auto; margin: 0; }
	button, input, select { font: inherit; }
	button, a, select, input, [tabindex] { &:focus-visible { outline: 2px solid #72e7ff; outline-offset: 3px; } }
	button { cursor: pointer; }
	* { scrollbar-color: #28536d #071a2c; scrollbar-width: thin; }
	*::-webkit-scrollbar { width: 5px; height: 5px; background: #071a2c; }
	*::-webkit-scrollbar-thumb { background: #28536d; }
	.dashboard-skip { position: fixed; top: -60px; left: 16px; z-index: 100; padding: 10px 16px; background: #0b2942; color: #fff; &:focus { top: 8px; } }
	.dashboard-nav { min-height: 48px; padding: 0 24px; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; background: rgba(3, 14, 25, .75); border-bottom: 1px solid rgba(104,195,255,.12); font-size: var(--dash-font-body); }
	.dashboard-home { display: inline-flex; align-items: center; color: #eaf6ff; font-size: var(--dash-font-body); font-weight: 600; white-space: nowrap; padding: 5px 9px; border: 1px solid #42617c; border-radius: 5px; background: #142c42; .mdi { margin-right: 6px; } &:hover { color: #fff; border-color: #84b6dc; background: #213c56; } }
	.dashboard-links { display: flex; flex-wrap: wrap; min-width: 0; gap: 20px; align-items: center; > a { color: #a6bbce; padding: 12px 0 10px; white-space: nowrap; border-bottom: 2px solid transparent; &.router-link-active { color: #72e7ff; border-color: #21d4fd; } } }
	.dashboard-account { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 12px; padding-left: 15px; border-left: 1px solid #38506b; white-space: nowrap; }
	.dashboard-login { color: #e2edff; font-size: var(--dash-font-body); font-weight: 600; padding: 5px 0; &:hover { color: #fff; text-decoration: underline; } }
	.dashboard-logout { padding: 5px 0; background: none; border: 0; color: #e2edff; font: inherit; cursor: pointer; &:disabled { opacity: .6; cursor: wait; } }
	.dashboard-user { display: block; max-width: 145px; overflow: hidden; text-overflow: ellipsis; color: #dbe8fa; font-size: var(--dash-font-body); }
	.dashboard-auth-pending { color: #a4b6cf; font-size: 13px; }
	.dashboard-menu { position: relative; z-index: 40; summary { cursor: pointer; color: #aac7d9; list-style: none; } summary::-webkit-details-marker { display: none; } }
	.dashboard-menu-items { position: absolute; right: 0; top: 29px; width: 210px; padding: 8px; background: #0a2238; border: 1px solid var(--dash-line); border-radius: 12px; box-shadow: 0 16px 40px #0008; a { display: block; padding: 9px 10px; color: #d5e9f4; border-radius: 6px; &:hover, &:focus-visible { background: #123854; color: #72e7ff; } } }
	.dashboard-heading { min-height: 72px; padding: 16px 24px; display: flex; align-items: center; justify-content: space-between; gap: 20px; background: var(--dash-bg); border-bottom: 1px solid rgba(71,193,255,.3); box-shadow: none; }
	.dashboard-brand { min-width: 0; h1 { font-size: var(--dash-font-title); font-weight: 600; line-height: 1.35; letter-spacing: -.025em; } p { margin-top: 3px; color: #96b8cb; font-size: 13px; } }
	.dashboard-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; flex-shrink: 0; min-width: 0; max-width: 100%; }
	.dashboard-content { padding: 18px 24px; outline: none; }
}
.visual-dashboard.settlement-page, .visual-dashboard.commerce-page {
	@include palette.tokens;
	@include palette.chrome;
}
@media (max-width: 900px) {
	.visual-dashboard {
		.dashboard-nav { padding: 0 16px; flex-wrap: wrap; gap: 0; }
		.dashboard-home { padding-top: 8px; }
		.dashboard-links { gap: 14px; flex-wrap: wrap; }
		.dashboard-heading { padding: 15px 16px; flex-wrap: wrap; gap: 12px; }
		.dashboard-brand h1 { font-size: 22px; }
		.dashboard-content { padding: 14px 12px; }
	}
}
@media (max-width: 480px) {
	.visual-dashboard { .dashboard-links { gap: 12px; font-size: var(--dash-font-body); } .dashboard-brand p { font-size: var(--dash-font-body); } }
}
@media (min-width: 1280px) {
	#app-wrap.assistant-docked .visual-dashboard {
		min-width: 0;
		.dashboard-nav { padding-inline: 16px; flex-wrap: wrap; gap: 4px 14px; }
		.dashboard-links { min-width: 0; flex-wrap: wrap; gap: 14px; }
		.dashboard-heading { padding-inline: 16px; flex-wrap: wrap; gap: 12px; }
		.dashboard-brand { min-width: 0; }
		.dashboard-brand h1 { font-size: 22px; overflow-wrap: anywhere; }
		.dashboard-actions { min-width: 0; max-width: 100%; flex-shrink: 1; }
		.dashboard-content { padding: 16px; min-width: 0; }
		.commerce-tabs { flex-wrap: wrap; }
		.commerce-tabs-note { display: none; }
	}
}
</style>
