import { mapLevelResolution, mapResolutionLevel } from './mapMarkerClusters.js'

const PROJECTED_RADIUS = 6378137
const GROUND_RADIUS = 6371008.8
const DEGREES = Math.PI / 180

export function projectLandPoint(coordinate) {
  const lng = Number(coordinate?.[0]), lat = Number(coordinate?.[1])
  if (!Number.isFinite(lng) || !Number.isFinite(lat) || Math.abs(lng) > 180 || Math.abs(lat) > 90) return null
  const latitude = Math.max(-85.05112878, Math.min(85.05112878, lat)) * DEGREES
  return [PROJECTED_RADIUS * lng * DEGREES, -PROJECTED_RADIUS * Math.log(Math.tan(Math.PI / 4 + latitude / 2))]
}

// Canvas paths use Mercator metres. Shared viewport resolution is ground metres
// per CSS pixel, matching the SDK level contract rather than Mercator metres.
export function landViewport(world, scale, pan) {
  if (!(scale > 0) || !Number.isFinite(scale)) return null
  const x = world.minX + world.width / 2 - pan.x / scale
  const y = world.minY + world.height / 2 - pan.y / scale
  const lat = (2 * Math.atan(Math.exp(-y / PROJECTED_RADIUS)) - Math.PI / 2) / DEGREES
  const metersPerPixel = GROUND_RADIUS / PROJECTED_RADIUS * Math.cos(lat * DEGREES) / scale
  return { lng: x / PROJECTED_RADIUS / DEGREES, lat, metersPerPixel, level: mapResolutionLevel(metersPerPixel) }
}

export function landViewTransform(view, world, fitScale, synchronized = false) {
  if (!view || ![view.lng, view.lat, view.metersPerPixel].every(Number.isFinite) || view.metersPerPixel <= 0 || !(fitScale > 0)) return null
  const center = projectLandPoint([view.lng, view.lat])
  if (!center || Math.abs(view.lat) > 85.05112878) return null
  const level = Math.max(1, Math.min(14, Number.isFinite(view.level) ? Math.round(view.level) : mapResolutionLevel(view.metersPerPixel)))
  const resolution = synchronized ? mapLevelResolution(level) : view.metersPerPixel
  const scale = GROUND_RADIUS / PROJECTED_RADIUS * Math.cos(view.lat * DEGREES) / resolution
  return { zoom: scale / fitScale, x: (world.minX + world.width / 2 - center[0]) * scale, y: (world.minY + world.height / 2 - center[1]) * scale }
}

export function landFitLevel(resolution) {
  return Math.max(1, Math.min(14, Math.ceil(Math.log2(resolution) + 3 - 1e-9)))
}

export function landMapLabelText(overlay) {
  if (overlay.text != null) return String(overlay.text).trim()
  const entities = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' }
  return String(overlay.html || '').replace(/<br\s*\/?\s*>/gi, ' ').replace(/<[^>]*>/g, '')
    .replace(/&(#x[\da-f]+|#\d+|amp|lt|gt|quot|apos|nbsp);/gi, (match, entity) => {
      if (!entity.startsWith('#')) return entities[entity.toLowerCase()] || match
      const number = entity[1].toLowerCase() === 'x' ? parseInt(entity.slice(2), 16) : Number(entity.slice(1))
      return number > 0 && number <= 0x10ffff ? String.fromCodePoint(number) : ''
    }).replace(/\s+/g, ' ').trim()
}

export function placeLandLabels(candidates, width, height, reserved = []) {
  const accepted = [], occupied = [...reserved]
  for (const label of [...candidates].sort((a, b) => b.priority - a.priority || a.order - b.order)) {
    const box = { left: label.x - label.width / 2 - 4, right: label.x + label.width / 2 + 4, top: label.y - 12, bottom: label.y + 12 }
    if (box.left < 3 || box.right > width - 3 || box.top < 3 || box.bottom > height - 3) continue
    if (occupied.some(other => box.left < other.right && box.right > other.left && box.top < other.bottom && box.bottom > other.top)) continue
    accepted.push(label); occupied.push(box)
  }
  return accepted
}
