import { runtimeSetting } from './runtimeConfig.mjs'
// 카카오맵 SDK 공용 로더 (모듈 스코프 단일 Promise)
// - kakao.maps.load()는 모듈 로드 완료 후엔 즉시, 로딩 중엔 큐잉 실행되므로
//   어느 시점에 호출해도 안전하게 resolve 된다.
// - 로드 실패 시 태그를 제거해 다음 시도가 재주입할 수 있게 한다.
const KAKAO_KEY = runtimeSetting('kakaoJavascriptKey')
const SCRIPT_ID = 'kakao-sdk-settlement'

let _pending = null

export function loadKakaoSdk() {
	/* global kakao */
	if (window.kakao && window.kakao.maps) {
		return new Promise(resolve => window.kakao.maps.load(resolve))
	}
	if (!KAKAO_KEY) return Promise.reject(new Error('배경지도 사용에는 Kakao 지도 키 설정이 필요합니다.'))
	if (_pending) return _pending
	_pending = new Promise((resolve, reject) => {
		const onload = () => window.kakao.maps.load(resolve)
		const onerror = () => {
			const el = document.getElementById(SCRIPT_ID)
			if (el) el.remove()
			_pending = null
			reject(new Error('카카오맵 SDK 로드 실패'))
		}
		const existing = document.getElementById(SCRIPT_ID)
		if (existing) {
			existing.addEventListener('load', onload)
			existing.addEventListener('error', onerror)
			return
		}
		const script = document.createElement('script')
		script.id = SCRIPT_ID
		script.type = 'text/javascript'
		script.src = `https://dapi.kakao.com/v2/maps/sdk.js?autoload=false&appkey=${encodeURIComponent(KAKAO_KEY)}&libraries=services,clusterer,drawing`
		script.onload = onload
		script.onerror = onerror
		document.head.appendChild(script)
	})
	return _pending
}
