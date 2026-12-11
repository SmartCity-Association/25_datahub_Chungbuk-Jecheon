export const region = {
  key: 'chungbuk', name: '충청북도', shortName: '충북', provinceCode: '43', districtLabel: '시군', municipalityLabel: '시군구',
  defaultCenter: [36.6424, 127.489], referenceLatitude: 36.5,
  districts: ['청주시', '충주시', '제천시', '보은군', '옥천군', '영동군', '증평군', '진천군', '괴산군', '음성군', '단양군'],
  initialScope: '청주시', exampleCity: '청주시', exampleTown: '오창읍', exampleDong: '가경동', exampleCounty: '보은군',
  infrastructureAverage: { DONG: 'CB_DONG_AVG', SGG: 'CB_SGG_AVG' },
}
export const provinceLabel = region.name + ' 전체'

export function districtName(name = '') {
  return name.startsWith('청주시') ? '청주시' : name
}

export function shortAreaName(name = '') {
  const local = name.startsWith(region.name) ? name.slice(region.name.length).trim() : name
  return local.replace(/(청주시)(상당구|서원구|흥덕구|청원구)/, '$1 $2')
}

export function isRegionalDong(code) {
  const value = String(code || '')
  return /^\d{10}$/.test(value) && value.startsWith(region.provinceCode)
}
