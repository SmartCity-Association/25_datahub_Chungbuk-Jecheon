export const LAND_COMPARISON_COLORS = ['#f5af68', '#c6a3ff', '#73e3c5']

const anchors = new WeakMap()
const signedArea = ring => ring.reduce((sum, p, i) => {
  const q = ring[(i + 1) % ring.length]
  return sum + p[0] * q[1] - q[0] * p[1]
}, 0) / 2

// Choose the midpoint of an interior scanline, including holes, on the largest island.
export function landLabelAnchor(geometry) {
  if (!geometry) return null
  if (anchors.has(geometry)) return anchors.get(geometry)
  const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.type === 'MultiPolygon' ? geometry.coordinates : []
  const polygon = polygons.filter(p => p[0]?.length >= 3).sort((a, b) => Math.abs(signedArea(b[0])) - Math.abs(signedArea(a[0])))[0]
  if (!polygon) return null
  let low = Infinity, high = -Infinity
  for (const [, lat] of polygon[0]) { low = Math.min(low, lat); high = Math.max(high, lat) }
  let best = null, bestWidth = -1
  for (let row = 1; row < 10; row++) {
    const lat = low + (high - low) * row / 10, intersections = []
    for (const ring of polygon) for (let i = 0; i < ring.length; i++) {
      const a = ring[i], b = ring[(i + 1) % ring.length]
      if ((a[1] > lat) !== (b[1] > lat)) intersections.push(a[0] + (lat - a[1]) * (b[0] - a[0]) / (b[1] - a[1]))
    }
    intersections.sort((a, b) => a - b)
    for (let i = 0; i + 1 < intersections.length; i += 2) {
      const width = intersections[i + 1] - intersections[i]
      // Prefer central rows when two interior sections have the same width.
      const score = width * (1 - Math.abs(row - 5) * .08)
      if (score > bestWidth) { bestWidth = score; best = { lat, lng: (intersections[i] + intersections[i + 1]) / 2 } }
    }
  }
  anchors.set(geometry, best)
  return best
}

const escapeHtml = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]))

export function landMapLabels(features, styles, { unit, selected = '', compared = [] } = {}) {
  if (!['S', 'E', 'H'].includes(unit)) return []
  return features.flatMap(feature => {
    const code = String(feature.properties.adm_cd)
    if (styles[code]?.hidden) return []
    const anchor = landLabelAnchor(feature.geometry)
    if (!anchor) return []
    const index = compared.indexOf(code)
    const text = `${index >= 0 ? `${index + 1}. ` : ''}${feature.properties.adm_nm}`
    const color = index >= 0 ? LAND_COMPARISON_COLORS[index] : '#eaf6ff'
    return [{ ...anchor, code, text, color, html: `<span style="color:${color}">${escapeHtml(text)}</span>`, priority: code === selected ? 100 : index >= 0 ? 90 : 0, zIndex: code === selected ? 70 : index >= 0 ? 65 : 40 }]
  })
}
