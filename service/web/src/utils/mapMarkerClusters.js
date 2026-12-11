import { region } from './region.mjs'
// Grid clusters contain aggregates only, never a copy of their member arrays.
// The padded viewport's upper-left corner is the grid origin, so even points in
// the negative-coordinate overscan can eventually share one cell if necessary.

function groupToken(value) {
  if (value !== null && !['undefined', 'string', 'number', 'boolean', 'bigint'].includes(typeof value)) {
    throw new TypeError('Marker group values must be primitive category identifiers')
  }
  return `${typeof value}:${encodeURIComponent(String(value))}`
}

// Preserve supplied administrative identities; never infer a dong from coordinates.
// Cheongju's four district prefixes belong to the same city at province scale.
export function markerRegionKey(point, regionBy) {
  const dong = String(point.admCode || point.dongCode || '')
  if (regionBy === 'admCode') return dong
  if (regionBy === 'sigunCode') {
    const code = String(point.sigunCode || dong.slice(0, 5))
    return /^4311[0-4]$/.test(code) ? '43110' : code
  }
  return ''
}

function groupVisible(points, visible, cellSize, padding, maxMarkers, groupKeys) {
  const cells = new Map()
  for (let i = 0; i < visible.length; i += 3) {
    const index = visible[i]
    const x = visible[i + 1]
    const y = visible[i + 2]
    const col = Math.floor((x + padding) / cellSize)
    const row = Math.floor((y + padding) / cellSize)
    const point = points[index]
    const group = groupKeys ? groupKeys[index] : null
    const key = groupKeys ? `${group}:${col}:${row}` : `${col}:${row}`
    let cell = cells.get(key)
    if (!cell) {
      // Stop this attempt as soon as it cannot meet the DOM budget. The next
      // attempt scans the original visible points again, without losing any.
      if (cells.size === maxMarkers) return null
      cell = {
        col, row, group, firstIndex: index, count: 0, x: 0, y: 0,
        lng: 0, lat: 0, lngCount: 0, latCount: 0,
        minX: x, maxX: x, minY: y, maxY: y,
      }
      cells.set(key, cell)
    }
    cell.count++
    cell.x += (x - cell.x) / cell.count
    cell.y += (y - cell.y) / cell.count
    cell.minX = Math.min(cell.minX, x)
    cell.maxX = Math.max(cell.maxX, x)
    cell.minY = Math.min(cell.minY, y)
    cell.maxY = Math.max(cell.maxY, y)
    if (Number.isFinite(point.lng)) {
      cell.lngCount++
      cell.lng += (point.lng - cell.lng) / cell.lngCount
    }
    if (Number.isFinite(point.lat)) {
      cell.latCount++
      cell.lat += (point.lat - cell.lat) / cell.latCount
    }
  }
  return cells
}

function singleton(point, x, y) {
  return { ...point, x, y, cluster: false, count: 1 }
}

const CATEGORY_FIELDS = ['category', 'categoryLabel', 'color', 'icon']

function materialize(points, cells, cellSize, groupBy, regionBy) {
  const result = []
  for (const cell of cells.values()) {
    if (cell.count === 1) {
      const marker = singleton(points[cell.firstIndex], cell.x, cell.y)
      if (regionBy) {
        marker.regionBy = regionBy
        marker.regionKey = markerRegionKey(points[cell.firstIndex], regionBy)
      }
      result.push(marker)
      continue
    }
    const marker = {
      id: `cluster:${cellSize}:${cell.col}:${cell.row}${groupBy ? `:${encodeURIComponent(groupBy)}:${cell.group}` : ''}`,
      cluster: true, count: cell.count, x: cell.x, y: cell.y,
      minX: cell.minX, maxX: cell.maxX, minY: cell.minY, maxY: cell.maxY,
    }
    if (groupBy) {
      const first = points[cell.firstIndex]
      // Category appearance belongs to the first member of this homogeneous
      // group, never to a neighbouring facility type sharing the same cell.
      for (const field of CATEGORY_FIELDS) {
        if (field in first) marker[field] = first[field]
      }
      if (regionBy) {
        marker.regionBy = regionBy
        marker.regionKey = markerRegionKey(first, regionBy)
      }
    }
    if (cell.lngCount) marker.lng = cell.lng
    if (cell.latCount) marker.lat = cell.lat
    result.push(marker)
  }
  return result
}

/**
 * Project points to screen space, discard offscreen points, then group by cell.
 *
 * padding extends the visible viewport in all directions. Cluster means and
 * min/max bounds are SCREEN coordinates; lng/lat average finite member values.
 * No points or nested source data are mutated. Cluster IDs identify screen cells.
 *
 * cellSize: 0 keeps individuals when they fit the budget, including coincident
 * points. If they exceed it, clustering resumes. Invalid/empty viewport sizes
 * return []; maxMarkers is a positive integer (values below one become one).
 * groupBy: 'category' keeps each primitive category identifier
 * separate and includes its identity and category appearance in clusters.
 * regionBy prefers separate admCode (or dongCode) / sigunCode groups when those
 * groups fit the budget. Otherwise the spatial grid retains category and count
 * conservation without forcing hundreds of overlapping administrative bubbles.
 * The marker budget applies to ALL groups together. If the visible category
 * count alone exceeds that budget, RangeError is thrown: neither dropping
 * facilities nor combining different groups can satisfy that request.
 * Coordinates are projected once. Grid sizes are tested against actual occupied
 * cells, rather than assuming every category fills every cell in the viewport.
 */
export function clusterMapPoints(points, options = {}) {
  if (!Array.isArray(points) || !points.length) return []
  const {
    width, height, scale = 1, offsetX = 0, offsetY = 0,
    cellSize: requestedCellSize = 72, maxMarkers: requestedMaximum = 120,
    padding: requestedPadding = 20, groupBy,
  } = options
  let regionBy = options.regionBy
  if (groupBy != null && groupBy !== 'category') {
    throw new TypeError("groupBy must be 'category' when provided")
  }
  if (regionBy != null && (!groupBy || !['admCode', 'sigunCode'].includes(regionBy))) {
    throw new TypeError("regionBy requires category grouping and must be 'admCode' or 'sigunCode'")
  }
  if (![width, height, scale, offsetX, offsetY].every(Number.isFinite) || width <= 0 || height <= 0) return []
  const padding = Number.isFinite(requestedPadding) ? Math.max(0, requestedPadding) : 20
  const maxMarkers = Number.isFinite(requestedMaximum) ? Math.max(1, Math.floor(requestedMaximum)) : 120
  const baseSize = Number.isFinite(requestedCellSize) ? Math.max(0, requestedCellSize) : 72
  const gridWidth = width + padding * 2
  const gridHeight = height + padding * 2
  if (!Number.isFinite(gridWidth) || !Number.isFinite(gridHeight)) return []

  // Flat numeric triples avoid a transformed object or member array per point.
  const visible = []
  const groups = groupBy ? new Map() : null
  const groupKeys = groupBy ? new Array(points.length) : null
  for (let index = 0; index < points.length; index++) {
    const point = points[index]
    if (!point) continue
    const originalX = point.x
    const originalY = point.y
    if (!Number.isFinite(originalX) || !Number.isFinite(originalY)) continue
    const x = originalX * scale + offsetX
    const y = originalY * scale + offsetY
    if (!Number.isFinite(x) || !Number.isFinite(y)) continue
    if (x < -padding || y < -padding || x > width + padding || y > height + padding) continue
    if (groups) {
      const token = groupToken(point[groupBy]) + (regionBy ? `:${regionBy}:${groupToken(markerRegionKey(point, regionBy))}` : '')
      groupKeys[index] = token
      if (!groups.has(token)) {
        groups.set(token, true)
        if (!regionBy && groups.size > maxMarkers) throw new RangeError(`Visible marker groups exceed maxMarkers (${maxMarkers})`)
      }
    }
    visible.push(index, x, y)
  }
  if (!visible.length) return []
  if (regionBy && groups.size > maxMarkers) {
    regionBy = undefined
    groups.clear()
    for (let i = 0; i < visible.length; i += 3) {
      const index = visible[i]
      const token = groupToken(points[index][groupBy])
      groupKeys[index] = token
      groups.set(token, true)
    }
    if (groups.size > maxMarkers) throw new RangeError(`Visible marker groups exceed maxMarkers (${maxMarkers})`)
  }

  if (baseSize === 0 && visible.length / 3 <= maxMarkers) {
    const individuals = []
    for (let i = 0; i < visible.length; i += 3) {
      individuals.push(singleton(points[visible[i]], visible[i + 1], visible[i + 2]))
    }
    return individuals
  }

  // Extremely small positive cells would yield infinite cell indices. They
  // cannot distinguish any more practical screen positions than this floor.
  let cellSize = Math.max(baseSize || 72, 1e-6)
  let cells = groupVisible(points, visible, cellSize, padding, maxMarkers, groupKeys)
  if (!cells) {
    // Keep peripheral occupied cells when they fit. Multiplying all viewport
    // cells by every category overestimated density and collapsed sparse outer
    // towns into a few central aggregates.
    const singleCellSize = Math.max(gridWidth, gridHeight) * 2
    let previousSize = cellSize
    do {
      previousSize = cellSize
      const next = Math.max(cellSize * 2, 1)
      cellSize = Math.min(next, singleCellSize)
      cells = groupVisible(points, visible, cellSize, padding, maxMarkers, groupKeys)
    } while (!cells && cellSize < singleCellSize)
    const upperSize = cellSize
    for (let step = 1; step < 8; step++) {
      const candidateSize = previousSize + (upperSize - previousSize) * step / 8
      const candidate = groupVisible(points, visible, candidateSize, padding, maxMarkers, groupKeys)
      if (candidate) { cellSize = candidateSize; cells = candidate; break }
    }
  }
  return materialize(points, cells, cellSize, groupBy, regionBy)
}

const EARTH_RADIUS = 6371008.8
const REFERENCE_LATITUDE = region.referenceLatitude * Math.PI / 180
export const mapLevelResolution = level => 2 ** (level - 3)
export const mapResolutionLevel = resolution => Math.max(1, Math.min(14, Math.round(Math.log2(resolution) + 3)))

export function visibleMapPoint(point, width, height, padding = 10) {
  return Number.isFinite(point.x) && Number.isFinite(point.y) && point.x >= -padding && point.y >= -padding && point.x <= width + padding && point.y <= height + padding
}

export function mapDistanceScale(metersPerPixel) {
  if (!(metersPerPixel > 0) || !Number.isFinite(metersPerPixel)) return { width: 0, label: '' }
  const maximum = metersPerPixel * 90
  const magnitude = 10 ** Math.floor(Math.log10(maximum))
  const distance = [5, 2, 1].map(value => value * magnitude).find(value => value <= maximum) || magnitude / 2
  return { width: distance / metersPerPixel, label: distance >= 1000 ? `${distance / 1000} km` : `${Number(distance.toPrecision(3))} m` }
}

// Resolve bubble overlaps once in the shared world grid, not separately in each
// renderer's pixels. The layout has no viewport edge, legend or pan dependency.
const BUBBLE_OFFSETS = (() => {
  const offsets = []
  for (let y = -96; y <= 96; y += 8) {
    for (let x = -96; x <= 96; x += 8) {
      if (x * x + y * y <= 96 * 96) offsets.push({ x, y, distance: x * x + y * y })
    }
  }
  return offsets.sort((a, b) => a.distance - b.distance || a.y - b.y || a.x - b.x)
})()

function placeGeographicBubbles(groups) {
  // One geographic spacing scale for the whole dataset. Never multiply the
  // displacement by the current zoom: an unchanged group must stay in place.
  // Level 9 bounds the existing 96px search to about 6km on the ground.
  const resolution = mapLevelResolution(9) / Math.cos(REFERENCE_LATITUDE)
  const occupied = []
  for (const group of [...groups].sort((a, b) => b.count - a.count || a.signature.localeCompare(b.signature))) {
    const radius = group.count >= 100 ? 18 : 16
    const x = (group.lng + 180) * Math.PI / 180 * EARTH_RADIUS / resolution
    const y = (Math.PI - Math.log(Math.tan(Math.PI / 4 + group.lat * Math.PI / 360))) * EARTH_RADIUS / resolution
    const neighbours = occupied.filter(other => other.levels & group.levels)
    const offset = BUBBLE_OFFSETS.find(candidate => neighbours.every(other =>
      (x + candidate.x - other.x) ** 2 + (y + candidate.y - other.y) ** 2 >= (radius + other.radius + 6) ** 2)) || BUBBLE_OFFSETS[0]
    const displayX = x + offset.x, displayY = y + offset.y
    occupied.push({ x: displayX, y: displayY, radius, levels: group.levels })
    const anchor = {
      displayLng: offset.x ? displayX * resolution / EARTH_RADIUS * 180 / Math.PI - 180 : group.lng,
      displayLat: offset.y ? (2 * Math.atan(Math.exp(Math.PI - displayY * resolution / EARTH_RADIUS)) - Math.PI / 2) * 180 / Math.PI : group.lat,
    }
    group.variants.forEach(variant => Object.assign(variant, anchor))
  }
}

// Build the complete selected dataset in a fixed world grid BEFORE clipping to
// the viewport. Neither pan, card width nor screen-edge entry changes membership.
// Both renderers use this same level and geographic centroid; screen coordinates
// are applied only after the groups have been built.
function geographicGroupsAtLevel(points, level, maxMarkers) {
  const resolution = mapLevelResolution(level) / Math.cos(REFERENCE_LATITUDE)
  const worldSize = 2 * Math.PI * EARTH_RADIUS / resolution
  if (!Number.isFinite(worldSize) || worldSize <= 0) return []
  const projected = points.map((point, sourceIndex) => {
    const { lat, lng } = point
    return { ...point, sourceIndex,
      x: (lng + 180) * Math.PI / 180 * EARTH_RADIUS / resolution,
      y: (Math.PI - Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360))) * EARTH_RADIUS / resolution,
    }
  })
  const groups = clusterMapPoints(projected, { width: worldSize, height: worldSize, padding: 0,
    cellSize: 96, maxMarkers, groupBy: 'category', regionBy: level <= 8 ? 'admCode' : undefined })
  return groups.map(group => {
    const members = group.cluster ? projected.filter(point => point.category === group.category &&
      (!group.regionBy || markerRegionKey(point, group.regionBy) === group.regionKey) &&
      point.x >= group.minX && point.x <= group.maxX && point.y >= group.minY && point.y <= group.maxY) : [group]
    const signature = members.map(point => point.sourceIndex).join(',')
    const record = { ...group }
    delete record.sourceIndex
    return { signature, record: { ...record, members: members.map(point => points[point.sourceIndex]), geographic: true } }
  })
}

// Build the bubble zoom groups from the same sorted input, then assign one
// anchor per exact membership. Split/merged neighbours can only constrain an
// anchor when they coexist at some zoom; they cannot move it during navigation.
// Levels 1..7 use individual canvas markers in both renderers. Their unused
// bubble groups must not consume placement candidates at levels 8..14.
// Renderers retain this deterministic plan while the selected data is unchanged.
export function buildGeographicClusterLayout(points, { maxMarkers = 36 } = {}) {
  const source = (Array.isArray(points) ? points : []).flatMap(point => {
    const lat = Number(point?.lat), lng = Number(point?.lng)
    if (point?.lat == null || point?.lng == null || !Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) >= 85 || Math.abs(lng) > 180) return []
    return [{ ...point, lat, lng }]
  }).sort((a, b) => groupToken(a.category).localeCompare(groupToken(b.category)) ||
    String(a.id ?? '').localeCompare(String(b.id ?? '')) || a.lng - b.lng || a.lat - b.lat ||
    markerRegionKey(a, 'admCode').localeCompare(markerRegionKey(b, 'admCode')))
  const layouts = new Map(), memberships = new Map()
  for (let level = 8; level <= 14; level++) {
    const groups = geographicGroupsAtLevel(source, level, maxMarkers)
    layouts.set(level, groups.map(({ record }) => record))
    for (const { signature, record } of groups) {
      if (!memberships.has(signature)) memberships.set(signature, { ...record, signature, levels: 0, variants: [] })
      const membership = memberships.get(signature)
      membership.levels |= 1 << level
      membership.variants.push(record)
    }
  }
  placeGeographicBubbles([...memberships.values()])
  return layouts
}

export function clusterGeographicPoints(points, { level, maxMarkers = 36 } = {}) {
  if (!Number.isInteger(level) || level < 8 || level > 14) return []
  return buildGeographicClusterLayout(points, { maxMarkers }).get(level)
}

// Parents replace the facility array when its selection/data changes. Sharing
// that immutable array lets either renderer reuse the same computed plan after
// a mode switch. Weak keys release plans when that selection is no longer used.
const geographicLayoutCache = new WeakMap()
// A weight change can recreate an otherwise identical facility array. Retain
// only two recent value-equivalent selections across those parent recomputations.
const recentGeographicLayouts = new Map()
export function cachedGeographicClusterLayout(points) {
  if (!Array.isArray(points)) return new Map()
  if (!geographicLayoutCache.has(points)) {
    const key = JSON.stringify(points)
    const layout = recentGeographicLayouts.get(key) || buildGeographicClusterLayout(points)
    recentGeographicLayouts.delete(key)
    recentGeographicLayouts.set(key, layout)
    while (recentGeographicLayouts.size > 2) recentGeographicLayouts.delete(recentGeographicLayouts.keys().next().value)
    geographicLayoutCache.set(points, layout)
  }
  return geographicLayoutCache.get(points)
}
