// Partner v11 target catalogue. Locations are not statistical observations.
export const JECHON_TARGETS = [
	{ id: 'oks', name: '옥순봉', type: 'tourism', dong: '4315033000', region: '제천시 수산면', color: '#a78bfa' },
	{ id: 'cph', name: '청풍호', type: 'tourism', dong: '4315032000', region: '제천시 청풍면', color: '#38bdf8' },
	{ id: 'ulj', name: '의림지', type: 'tourism', dong: '4315051800', region: '제천시 의림지동', color: '#f87171' },
	{ id: 'rsm', name: '리솜리조트', type: 'tourism', dong: '4315036000', region: '제천시 백운면', color: '#34d399' },
	{ id: 'sgg', name: '송계계곡', type: 'tourism', dong: '4315035000', region: '제천시 한수면', color: '#fbbf24' },
	{ id: 'brn', name: '배론성지', type: 'tourism', dong: '4315025000', region: '제천시 봉양읍', color: '#f472b6' },
	{ id: 'ntm', name: '내토동문시장', type: 'commerce', dong: '4315052800', region: '제천시 중앙동', color: '#60a5fa' },
	{ id: 'jrk', name: '장락동상권', sourceName: '장락동 상권', type: 'commerce', dong: '4315051000', region: '제천시 교동(장락동)', color: '#22d3ee' },
	{ id: 'cjd', name: '청전동상권', sourceName: '청전동 상권', type: 'commerce', dong: '4315059000', region: '제천시 청전동', color: '#a3e635' },
	{ id: 'hsd', name: '하소동상권', sourceName: '하소동 상권', type: 'commerce', dong: '4315056000', region: '제천시 용두동(하소동)', color: '#fb923c' },
]
export function tourismTargetSelection(id, targets = JECHON_TARGETS) {
  const target = targets.find(item => item.id === id)
  return target ? { selectedMenu: '상권 활력 분석', route: '/visual/commerce', selectedAreaName: target.region } : null
}
