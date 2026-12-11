import type { SourceInfo } from 'chat-sdk/types/rag'

// 각주 마커 토큰. 일반 본문의 [1] 표기와 충돌하지 않도록 희귀 유니코드 괄호를 쓴다.
// 이 토큰은 마크다운 렌더 단계(remark-footnote-refs)에서 배지로 치환된다.
export const footnoteToken = (index: number): string => {
  return `⟦fn:${index}⟧`
}

// 렌더 플러그인이 토큰을 파싱할 때 쓰는 정규식(캡처그룹 1 = 번호). 전역 매칭.
export const FOOTNOTE_TOKEN_RE = /⟦fn:(\d+)⟧/g

export interface Footnote {
  index: number // 본문 등장 순 1..n
  source: SourceInfo
  start: number // 본문 내 매칭 시작 위치
}

export interface FootnoteResult {
  markedText: string // [n] 마커가 삽입된 본문
  footnotes: Footnote[] // index 오름차순(본문 위치순)
}

// 문장 종결 문자: 마커를 어절/문장 중간이 아닌 문장 끝에 붙이기 위한 경계.
const SENTENCE_END_RE = /[.!?。？！\n]/g

// from 위치 이후의 첫 문장 종결(구두점 다음) 위치를 반환한다.
// 종결이 없으면 본문 끝. 각주 마커가 단어를 쪼개지 않도록 삽입점을 스냅한다.
function snapToSentenceEnd(content: string, from: number): number {
  SENTENCE_END_RE.lastIndex = from
  const m = SENTENCE_END_RE.exec(content)
  return m ? m.index + 1 : content.length
}

// highlighted_content(답변 근거 구간)를 본문에서 찾아 [n] 마커를 삽입하고,
// 본문 등장 위치순으로 번호를 매긴 매핑을 만든다. 부작용 없는 순수 함수.
export function buildFootnotes(content: string, sources: SourceInfo[]): FootnoteResult {
  if (!content || sources.length === 0) {
    return { markedText: content, footnotes: [] }
  }

  type Located = { source: SourceInfo; start: number; mark: number }
  const located: Located[] = []

  for (const s of sources) {
    const span = s.highlighted_content
    if (!span) continue
    const start = content.indexOf(span) // 과거 히스토리 등 미매칭이면 -1 → skip
    if (start < 0) continue
    // 마커는 span 끝이 아니라 그 지점이 속한 문장의 끝에 붙인다(어절 절단 방지).
    located.push({ source: s, start, mark: snapToSentenceEnd(content, start + span.length) })
  }

  if (located.length === 0) {
    return { markedText: content, footnotes: [] }
  }

  // 각주 관례: 본문 등장(마커) 위치순으로 번호 부여
  located.sort((a, b) => a.mark - b.mark || a.start - b.start)

  const footnotes: Footnote[] = located.map((l, i) => ({
    index: i + 1,
    source: l.source,
    start: l.start,
  }))

  // 뒤에서부터 삽입해야 앞쪽 인덱스가 밀리지 않는다.
  // 마커는 일반 본문의 [1] 같은 표기와 충돌하지 않도록 고유 토큰으로 심고,
  // 마크다운 렌더 단계(remark-footnote-refs)에서 배지 컴포넌트로 치환한다.
  let markedText = content
  for (let i = located.length - 1; i >= 0; i--) {
    const marker = footnoteToken(i + 1)
    markedText = `${markedText.slice(0, located[i].mark)}${marker}${markedText.slice(located[i].mark)}`
  }

  return { markedText, footnotes }
}
