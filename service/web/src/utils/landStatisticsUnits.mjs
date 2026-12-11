const unitLabels = {
  C: '시도',
  S: '시군구',
  E: '법정 읍면동',
  H: '행정 읍면동',
  G1: '1km 격자',
  G5: '500m 격자',
}

export function landUnitName(code) {
  return unitLabels[code] || '공간단위 미확인'
}
