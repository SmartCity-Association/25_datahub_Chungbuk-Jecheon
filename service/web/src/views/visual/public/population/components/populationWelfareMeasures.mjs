export const welfareDomains = [
  { field: 'eldrly_ppltn_cnctr_scr', name: '고령인구 밀집', weight: '0.571', color: '#ec91b9' },
  { field: 'wlfar_mdlcr_acs_scr', name: '복지·의료 접근', weight: '0.286', color: '#ffab77' },
  { field: 'mvmn_acs_scr', name: '이동 접근', weight: '0.143', color: '#91c7ed' },
]

export const welfareIndicators = [
  { field: 'eldrly_ppltn_rt', name: '고령인구 비율', domain: 0, unit: '%', digits: 2, formula: '65세 이상 인구 ÷ 총인구 × 100', weight: '0.500' },
  { field: 'eldrly_ppltn_cnt', name: '고령인구수', domain: 0, unit: '명', digits: 0, formula: '65세 이상 주민등록인구', weight: '0.250' },
  { field: 'eldrly_ppltn_icdc_rt', name: '고령인구 증감률', domain: 0, unit: '%', digits: 2, formula: '(2025년 고령인구 ÷ 2020년 고령인구 − 1) × 100', weight: '0.250' },
  { field: 'eldrly_ppltn1kper_snwlfclt_cnt', name: '노인복지시설', domain: 1, unit: '개', digits: 2, formula: '노인복지시설 수 ÷ 65세 이상 인구 × 1,000', weight: '0.500' },
  { field: 'ppltn1kper_hsptl_clin_cnt', name: '병원·의원', domain: 1, unit: '개', digits: 2, formula: '병원·의원 수 ÷ 총인구 × 1,000', weight: '0.500' },
  { field: 'busstop_dnsty', name: '버스정류장 밀도', domain: 2, unit: '개/㎢', digits: 2, formula: '버스정류장 수 ÷ 자연지·수면을 제외한 생활권 면적(㎢)', weight: '1.000' },
]
