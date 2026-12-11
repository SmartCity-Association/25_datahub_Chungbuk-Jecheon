import { region as areaProfile } from '../utils/region.mjs'
import { runtimeSetting } from '../utils/runtimeConfig.mjs'
export const PORTAL_LINKS = [
  { label: '정주 환경 추천', path: '/visual/settlement', words: /정주|살기|거주|이사|주거|가중치|교육|인프라/ },
  { label: '상권 활력 분석', path: '/visual/commerce', words: /상권|매출|관광|창업|업종|방문|페르소나/ },
  { label: '국토 통계 현황', path: '/visual/land-statistics', words: /국토|통계|인구|토지|건물/ },
]

export const PORTAL_QUESTIONS = ['어떤 서비스를 이용할 수 있어?', '살기 좋은 지역은 어디에서 찾아?', '상권과 관광지 정보를 보고 싶어']
export const DATA_QUERY_QUESTIONS = Object.freeze(Object.fromEntries(Object.entries({
  portal: ['정주환경 종합지수는 무엇인가요?', '국토 통계는 어떤 기준으로 제공되나요?', `${areaProfile.shortName} ${areaProfile.districtLabel}별 상권활력 지수를 비교해 주세요.`],
  settlement: [`아이 키우기 좋은 ${areaProfile.exampleCity} 동네 3곳 추천해줘.`, `${areaProfile.exampleCity}에서 의료시설이 가장 좋은 동네는 어디야?`, `${areaProfile.exampleTown}에는 교육시설이 얼마나 있어?`],
  commerce: [`${areaProfile.exampleCity}에선 어느 요일에 카드 소비가 제일 많아?`, `${areaProfile.exampleCity}에서 매출이 큰 연령대도 알려줘.`, `${areaProfile.exampleDong}의 개업 점포수와 폐업 점포수를 비교해줘`],
  land: ['노령화지수의 뜻이 뭐야?', `${areaProfile.name}의 전체 인구수는?`, `${areaProfile.exampleCounty}의 고령인구비율 추이 알려줘`],
  population: ['소멸위험 원인진단의 목적은 뭐야?', `2025년 소멸위험점수가 높은 ${areaProfile.districtLabel} 5곳을 점수·등급과 함께 보여줘.`, `${areaProfile.exampleCity}의 연도별 소멸위험점수 추이를 알려줘`],
}).map(([service, questions]) => [service, Object.freeze(questions)])))

const SCREEN_GUIDE_REVISIONS = {
  land: ['고령인구와 노후건물 비율의 의미를 알려주세요', '고령인구와 노후건물 비율을 알려주세요'],
  population: ['소멸위험지수의 의미가 무엇인가요?', `${areaProfile.shortName} ${areaProfile.districtLabel}의 평균 소멸위험지수는 몇인가요?`],
}

// Keep the approved first question even after AI suggestions arrive. Apply the
// same wording correction to follow-ups without inserting unrelated questions.
export function screenGuideQuestions(service, questions = [], pinPrimary = false) {
  const revision = SCREEN_GUIDE_REVISIONS[service]
  if (!revision) return questions
  const key = value => value.replace(/[\s?.。？]/g, '')
  const corrected = questions.map(question => key(question) === key(revision[0]) ? revision[1] : question)
  const candidates = pinPrimary ? [revision[1], ...corrected] : corrected
  const seen = new Set()
  return candidates.filter(question => {
    const normalized = key(question)
    if (seen.has(normalized)) return false
    seen.add(normalized)
    return true
  }).slice(0, 3)
}

const guides = [
  { pattern: /생활인구|주민등록/, title: '인구 지표 읽기', text: '주민등록인구는 해당 지역에 주민등록된 인구이며, 생활인구는 화면에서 제공하는 생활인구 지표입니다. 두 값의 수집 방식과 기준기간이 다를 수 있으므로 단순히 같은 의미의 인구로 비교하지 마세요.' },
  { pattern: /가중치|선정|적합도|1위|순위|왜/, service: 'settlement', title: '적합도 계산', text: '유형 프리셋은 데이터마트에 적재된 종합지수와 순위를 사용합니다. 가중치를 직접 변경하면 선택한 부문 점수의 가중평균을 참고 지수로 표시합니다.' },
  { pattern: /위험|소멸|기준|연도|추이/, service: 'population', title: '위험지표의 기준', text: '위험점수와 등급은 선택한 기준연도와 지역의 분석 결과입니다. 위험·방어 요인 표에서 각 항목의 기여도와 방향을 확인할 수 있습니다.' },
  { pattern: /업종|창업|추천|수익|매출.*예측/, service: 'commerce', title: '업종 추천의 범위', text: `업종별 분석은 선택한 ${areaProfile.districtLabel}·행정동과 기준월의 집계값을 보여줍니다. 화면에 표시된 범위와 단위를 확인하세요.` },
  { pattern: /페르소나|생애주기|동향|범위/, service: 'commerce', title: '카드별 지역 범위', text: `선택 행정동의 KPI와 ${areaProfile.districtLabel}·광역 단위 생애주기·페르소나·동향은 집계 범위가 다릅니다. 아래 각 카드의 지역 범위를 기준으로 해석하세요.` },
  { pattern: /CCTV|차량|방문객/i, service: 'commerce', title: 'CCTV 지표', text: 'CCTV 방문 차량 수는 사람 수와 다릅니다. CCTV가 제공되지 않는 대상에는 차량 수를 추정하지 않습니다.' },
]

const topics = [
  { query: /가중치|중요|교육|의료|교통|선정|1위|순위|적합|비교|왜/, section: /가중|순위|랭킹|지표|기여|선택|적합|ranking/ },
  { query: /인프라|시설|병원|학교|공원|주민등록|생활인구/, section: /인프라|시설|인구|선택/ },
  { query: /위험|소멸|고령|연도|추이|요인/, section: /위험|인구|연도|요인|지표|선택/ },
  { query: /매출|종합|활력|점수/, section: /매출|종합|KPI|지표|주말/i },
  { query: /페르소나|방문자|유형/, section: /페르소나/ },
  { query: /생애주기|성장|안정|전환|활성/, section: /생애주기/ },
  { query: /주말|집중|관광|CCTV|차량/i, section: /주말|관광|대상|CCTV|차량/i },
  { query: /업종|창업/, section: /업종/ },
  { query: /선택.*지역|지역.*선택/, section: /선택|표시.*지역/ },
]

// Deterministic display of existing data, intentionally not an LLM substitute.
export function answerLocally(question, context = null) {
  const q = String(question).trim()
  const base = { sources: [], sections: [], links: [], followUps: [] }
  if (!context) {
    const links = PORTAL_LINKS.filter(item => item.words.test(q))
    const navigation = /어디|메뉴|서비스|이용|찾|보고|보여|소개|안내|도움|방법|싶어/.test(q)
    const serviceOverview = /서비스/.test(q) && /어떤|무슨|전체|모든|종류|목록|소개|뭐|무엇/.test(q)
      && !links.length
    const chosen = serviceOverview ? PORTAL_LINKS.slice(0, 3) : links.length ? links : navigation ? PORTAL_LINKS.slice(0, 3) : []
    return {
      ...base,
      content: chosen.length
        ? '필요한 정보를 아래 서비스에서 확인할 수 있습니다. 화면을 연 뒤 “현재 화면 설명”을 누르면 선택한 지역과 조건의 지표를 읽어드립니다.'
        : '현재는 포털 이용안내와 화면에 표시된 지표를 안내할 수 있습니다. 최신 정책·문서 검색과 AI 데이터 질의는 AI 연결이 필요합니다. 확인하려는 서비스 화면을 열어 주세요.',
      links: chosen.map(({ label, path }) => ({ label, path })),
      followUps: PORTAL_QUESTIONS,
    }
  }

  if (/정책.*(추천|효과)|내부.?문서|행정.?문서|비공개|실시간|내년|미래|예측|예상.*(매출|수익)/.test(q)) {
    return { ...base, content: '현재 화면의 자료만으로는 요청하신 자료나 예측을 제공할 수 없습니다. 공식 데이터·정책 문서·행정 권한은 별도 연동이 필요합니다.', followUps: context.suggestedQuestions || [] }
  }
  if (/바꿔|변경해|적용해|선택해|이동해/.test(q)) {
    return { ...base, content: '조건 변경은 대시보드의 필터·가중치·지도를 이용해 주세요. 변경한 다음 다시 질문하면 새 화면의 결과를 설명합니다. 이 대화창은 현재 읽기 전용입니다.', followUps: context.suggestedQuestions || [] }
  }

  const datamartGuides = {
    settlement: '기본 7개 시나리오의 종합 T점수와 순위는 데이터마트 원본입니다. 가중치를 직접 조정한 결과는 제공된 부문지수로 계산한 참고 지수이며 원본 모형의 재실행이 아닙니다. 결측 부문과 생성월 안내를 확인하세요.',
    population: `소멸위험점수는 확률이 아니며 고위험 기준은 80점 이상입니다. ${areaProfile.districtLabel}과 읍면동 모두 선택연도의 제공 결과를 표시합니다. ${areaProfile.districtLabel} 모델 점수와 읍면동 평균은 별도 값이며, SHAP는 인과가 아닌 모델 기여도입니다.`,
    commerce: `상권 종합·부문 점수는 평균 50 기준의 T점수이며 ${areaProfile.districtLabel} 점수는 읍면동 단순평균입니다. 잠재수요지수는 0~100 지수이고 확률이 아닙니다. 관광시설 자체의 CCTV·매출은 제공되지 않아 소재 행정동 자료와 구분합니다.`,
  }
  const matchingGuides = guides.filter(g => (!g.service || g.service === context.service) && g.pattern.test(q))
  const overview = /현재|화면|설명|요약|알려|보여/.test(q)
  const matchingTopics = topics.filter(t => t.query.test(q))
  const sections = (context.sections || []).filter(s => matchingTopics.some(t => t.section.test(`${s.id} ${s.label}`)))
  const selected = sections.length ? sections : overview ? (context.sections || []).slice(0, 4) : []
  if (/선택|이 지역/.test(q)) selected.sort((a, b) => Number(b.id === 'selected-region') - Number(a.id === 'selected-region'))
  const content = matchingGuides.length
    ? context.dataMode === 'datamart' && datamartGuides[context.service] ? datamartGuides[context.service] : matchingGuides.map(g => g.text).join('\n\n')
    : selected.length
      ? `${context.contextLabel}의 현재 화면 값입니다. 각 항목의 지역 범위와 기준시점을 함께 확인하세요.`
      : '현재 화면에서 이 질문에 해당하는 값을 특정하기 어렵습니다. 아래 추천 질문을 선택하거나 지역·지표 이름을 구체적으로 입력해 주세요.'
  return { ...base, content, sections: selected.slice(0, 8), followUps: context.suggestedQuestions || [] }
}

export function safeSourceUrl(value) {
  try {
    const url = new URL(value)
    return ['https:', 'http:'].includes(url.protocol) && !url.username && !url.password ? url.href : null
  } catch { return null }
}

export function sourceDocumentUrl(source, { origin = typeof window !== 'undefined' ? window.location?.origin || 'http://localhost' : 'http://localhost', apiBase = runtimeSetting('assistantApiBase', '/api/assistant') } = {}) {
  const direct = safeSourceUrl(source?.source_url)
  if (direct) return direct
  // Storage keys are not URLs. The BFF authorizes only documents cited in this session.
  const id = source?.document_id
  if (typeof id !== 'string' || !/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(id)) return null
  try {
    const base = new URL(apiBase, origin)
    if (!/^https?:$/.test(base.protocol) || base.origin !== new URL(origin).origin || base.username || base.password || base.search || base.hash || apiBase.includes('\\')) return null
    return `${base.origin}${base.pathname.replace(/\/+$/, '')}/documents/${id}/download`
  } catch { return null }
}

export function normalizeRichResponse(value) {
  if (!value || typeof value !== 'object') return { text: '', blocks: [] }
  if (typeof value.content === 'string') return { text: value.content, blocks: [] }
  const blocks = Array.isArray(value.content?.blocks) ? value.content.blocks : []
  return {
    text: blocks.length ? '' : String(value.fallback_text || ''),
    blocks: blocks.filter(b => ['button', 'card', 'list'].includes(b?.type)).slice(0, 20).map(b => ({
      type: b.type, text: String(b.text || ''), description: String(b.description || ''),
      items: (Array.isArray(b.items) ? b.items : []).filter(item => item && typeof item === 'object' && !Array.isArray(item)).slice(0, 20).map(item => ({ label: String(item.label ?? item.text ?? ''), value: String(item.value ?? '') })),
      actions: (Array.isArray(b.actions) ? b.actions : []).filter(a => typeof a?.text === 'string').slice(0, 10).map(a => a.text.slice(0, 200)),
    })),
  }
}
