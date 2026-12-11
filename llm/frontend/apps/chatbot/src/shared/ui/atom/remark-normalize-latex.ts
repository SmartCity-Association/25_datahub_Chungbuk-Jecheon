import type { Root, Text } from 'mdast'
import { visit } from 'unist-util-visit'

// LLM이 화살표·부등호 등 단순 기호를 LaTeX로 감싸 뱉는 경우가 있다($\rightarrow$).
// 정식 수식 렌더러(KaTeX) 대신, 자주 쓰이는 명령을 유니코드 기호로 치환하고
// $ 구분자를 벗겨 일반 텍스트로 자연스럽게 보이게 하는 경량 정규화.
// 코드 블록/인라인 코드는 text 노드가 아니므로 건드리지 않는다.

// LaTeX 명령 → 유니코드. 긴 명령이 짧은 명령의 접두어인 경우(\to vs \times 등)를
// 고려해 \\[a-zA-Z]+ 통째로 매칭 후 표에서 찾는다.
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

// $$...$$(display) 와 $...$(inline) 안쪽만 대상으로 삼는다.
// 달러가 통화 등 일반 텍스트로 쓰인 경우($100)를 오인 치환하지 않도록
// 짝이 맞는 구분자 사이에 개행이 없고, 내부에 최소 한 개의 LaTeX 명령(\cmd)이
// 있을 때만 수식으로 간주한다.
const MATH_RE = /\$\$([^$\n]+?)\$\$|\$([^$\n]+?)\$/g

function normalizeCommands(inner: string): string {
  return inner
    .replace(/\\([a-zA-Z]+)/g, (whole, name: string) =>
      name in COMMAND_MAP ? COMMAND_MAP[name] : whole
    )
    .replace(/\\[,;:!\s]/g, ' ') // LaTeX 간격 명령(\,, \;, \ )을 공백으로
    .replace(/[{}]/g, '') // 남은 그룹 중괄호 제거
    .trim()
}

function normalizeMath(value: string): string {
  return value.replace(MATH_RE, (whole, display: string | undefined, inline: string | undefined) => {
    const inner = display ?? inline ?? ''
    if (!/\\[a-zA-Z]/.test(inner)) return whole // LaTeX 명령이 없으면 통화 등으로 보고 보존
    return normalizeCommands(inner)
  })
}

export function remarkNormalizeLatex() {
  return (tree: Root) => {
    visit(tree, 'text', (node: Text) => {
      if (node.value.includes('$')) {
        node.value = normalizeMath(node.value)
      }
    })
  }
}
