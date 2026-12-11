/**
 * LLM이 화살표·부등호 같은 단순 기호를 LaTeX로 감싸 내보내는 경우($\rightarrow$)를 일반 텍스트로 바꾼다.
 * 대민 챗봇 `apps/chatbot/src/shared/ui/atom/remark-normalize-latex.ts`와 같은 변환이다.
 * KaTeX 대신 자주 쓰는 명령만 유니코드 기호로 치환하고 $ 구분자를 벗긴다.
 * admin은 unist-util-visit을 직접 의존하지 않으므로 트리 순회만 직접 한다.
 * 코드 블록/인라인 코드는 text 노드가 아니라 영향을 받지 않는다.
 */

type MdNode = {
  type: string
  value?: string
  children?: MdNode[]
}

// \\[a-zA-Z]+ 를 통째로 매칭한 뒤 표에서 찾으므로 \to 와 \times 처럼 접두어가 겹쳐도 섞이지 않는다.
const COMMAND_MAP: Record<string, string> = {
  rightarrow: '→',
  Rightarrow: '⇒',
  leftarrow: '←',
  Leftarrow: '⇐',
  leftrightarrow: '↔',
  to: '→',
  gets: '←',
  mapsto: '↦',
  times: '×',
  div: '÷',
  cdot: '·',
  pm: '±',
  mp: '∓',
  leq: '≤',
  le: '≤',
  geq: '≥',
  ge: '≥',
  neq: '≠',
  ne: '≠',
  approx: '≈',
  equiv: '≡',
  sim: '∼',
  propto: '∝',
  infty: '∞',
  sum: '∑',
  prod: '∏',
  int: '∫',
  partial: '∂',
  nabla: '∇',
  forall: '∀',
  exists: '∃',
  in: '∈',
  notin: '∉',
  subset: '⊂',
  supset: '⊃',
  subseteq: '⊆',
  supseteq: '⊇',
  cup: '∪',
  cap: '∩',
  emptyset: '∅',
  alpha: 'α',
  beta: 'β',
  gamma: 'γ',
  delta: 'δ',
  epsilon: 'ε',
  theta: 'θ',
  lambda: 'λ',
  mu: 'μ',
  pi: 'π',
  sigma: 'σ',
  phi: 'φ',
  omega: 'ω',
  Delta: 'Δ',
  Sigma: 'Σ',
  Omega: 'Ω',
  Pi: 'Π',
  ldots: '…',
  cdots: '⋯',
  quad: ' ',
  qquad: '  ',
}

// $$...$$와 $...$ 안쪽만 대상으로 한다. 통화($100)를 수식으로 오인하지 않도록
// 구분자 사이에 개행이 없고 LaTeX 명령(\cmd)이 하나 이상 있을 때만 치환한다.
const MATH_RE = /\$\$([^$\n]+?)\$\$|\$([^$\n]+?)\$/g

function normalizeCommands(inner: string): string {
  return inner
    .replace(/\\([a-zA-Z]+)/g, (whole, name: string) => COMMAND_MAP[name] ?? whole)
    .replace(/\\[,;:!\s]/g, ' ')
    .replace(/[{}]/g, '')
    .trim()
}

export function normalizeLatex(value: string): string {
  return value.replace(
    MATH_RE,
    (whole, display: string | undefined, inline: string | undefined) => {
      const inner = display ?? inline ?? ''
      if (!/\\[a-zA-Z]/.test(inner)) return whole
      return normalizeCommands(inner)
    }
  )
}

function transform(node: MdNode): void {
  if (node.type === 'text' && typeof node.value === 'string' && node.value.includes('$')) {
    node.value = normalizeLatex(node.value)
    return
  }
  node.children?.forEach(transform)
}

export function remarkNormalizeLatex() {
  return (tree: MdNode) => {
    transform(tree)
  }
}
