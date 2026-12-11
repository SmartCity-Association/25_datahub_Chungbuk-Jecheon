import { projectLandPoint } from './landMapViewport.mjs'

import { isRegionalDong } from './region.mjs'

// The welfare index and comparative grid are delivered as a single snapshot pair.
export const welfareIndexYear = 2025
export const welfareGridYears = [2024, welfareIndexYear]
export function hasWelfareGrid(year) {
  return welfareGridYears.includes(Number(year))
}

export const welfareBands = [
  ['1등급 (상위 20%)', '#9E1B17'], ['2등급 (20~40%)', '#DC4B28'],
  ['3등급 (40~60%)', '#F7923A'], ['4등급 (60~80%)', '#FDC96B'], ['5등급 (80~100%)', '#FFF1C1'],
]
export const gridBands = [
  [0.05, '0.05~0.5명 미만', '#FFF6D6'], [0.5, '0.5~1명 미만', '#FEE39B'],
  [1, '1~2명 미만', '#FDBB5D'], [2, '2~5명 미만', '#F68B3B'],
  [5, '5~10명 미만', '#D9482A'], [10, '10명 이상', '#9E1B17'],
]
export function gridBand(value) {
  if (value == null || !Number.isFinite(Number(value))) return -1
  for (let i = gridBands.length - 1; i >= 0; i--) if (Number(value) >= gridBands[i][0]) return i
  return -1
}
function unproject(x, y) {
  return [x / 6378137 * 180 / Math.PI, (2 * Math.atan(Math.exp(-y / 6378137)) - Math.PI / 2) * 180 / Math.PI]
}
export function featureExtent(features) {
  const bounds = { west: Infinity, south: Infinity, east: -Infinity, north: -Infinity }
  for (const feature of features) {
    const geom = feature.geometry
    const rings = geom?.type === 'Polygon' ? geom.coordinates : geom?.type === 'MultiPolygon' ? geom.coordinates.flat() : []
    for (const ring of rings) for (const [lng, lat] of ring) {
      bounds.west = Math.min(bounds.west, lng); bounds.east = Math.max(bounds.east, lng)
      bounds.south = Math.min(bounds.south, lat); bounds.north = Math.max(bounds.north, lat)
    }
  }
  return Number.isFinite(bounds.west) ? bounds : null
}
const groundToMercator = lat => 6378137 / 6371008.8 / Math.cos(lat * Math.PI / 180)
export function scopeViewport(bounds, width, height) {
  if (!bounds || width < 1 || height < 1) return null
  const [left, top] = projectLandPoint([bounds.west, bounds.north])
  const [right, bottom] = projectLandPoint([bounds.east, bounds.south])
  const [lng, lat] = unproject((left + right) / 2, (top + bottom) / 2)
  const metersPerPixel = Math.max((right - left) / Math.max(1, width - 80), (bottom - top) / Math.max(1, height - 100)) / groundToMercator(lat)
  return { lng, lat, metersPerPixel, level: Math.max(1, Math.min(14, Math.ceil(Math.log2(metersPerPixel) + 3))) }
}
export function gridFrame(view, width, height) {
  if (!view || !width || !height || !(view.metersPerPixel > 0)) return null
  const scale = 1 / (view.metersPerPixel * groundToMercator(view.lat))
  const [centerX, centerY] = projectLandPoint([view.lng, view.lat])
  const left = centerX - width / (2 * scale), top = centerY - height / (2 * scale)
  const right = centerX + width / (2 * scale), bottom = centerY + height / (2 * scale)
  const [west, north] = unproject(left, top), [east, south] = unproject(right, bottom)
  return { left, top, right, bottom, scale, west, south, east, north }
}
export function gridQueryBounds(frame, province, padding = 0.12) {
  if (!frame || !province) return null
  const dx = (frame.east - frame.west) * padding, dy = (frame.north - frame.south) * padding
  const bounds = {
    west: Math.max(frame.west - dx, province.west - 0.01),
    south: Math.max(frame.south - dy, province.south - 0.01),
    east: Math.min(frame.east + dx, province.east + 0.01),
    north: Math.min(frame.north + dy, province.north + 0.01),
  }
  return bounds.west < bounds.east && bounds.south < bounds.north ? bounds : null
}
export function coversBounds(outer, inner) {
  return outer && inner && outer.west <= inner.west && outer.east >= inner.east && outer.south <= inner.south && outer.north >= inner.north
}

// Group by projected location so zoomed views and hover inspect only nearby cells.
const tileSize = 4096
export function addGridPage(tiles, rows, year) {
  let count = 0
  if (!hasWelfareGrid(year)) return count
  for (const [lng, lat, dong, prev, current] of rows) {
    if (!isRegionalDong(dong)) continue
    const band = gridBand(Number(year) === welfareIndexYear ? current : prev)
    if (band < 0 || !Number.isFinite(lng) || !Number.isFinite(lat)) continue
    const projected = projectLandPoint([lng, lat])
    if (!projected) continue
    const [x, y] = projected, col = Math.floor(x / tileSize), row = Math.floor(y / tileSize)
    const key = col + ',' + row
    let tile = tiles.get(key)
    if (!tile) {
      tile = { left: col * tileSize, top: row * tileSize, cells: [] }
      tiles.set(key, tile)
    }
    tile.cells.push({ x, y, code: String(dong), prev, current, band, size: 50 * groundToMercator(lat) })
    tile.bitmap = null
    count++
  }
  return count
}
function visibleTiles(tiles, left, top, right, bottom, each) {
  // A keyboard pan can move entirely outside the province; never iterate unbounded coordinates.
  if ((right - left) * (bottom - top) / (tileSize * tileSize) > tiles.size) {
    for (const tile of tiles.values()) if (tile.left <= right && tile.top <= bottom && tile.left + tileSize >= left && tile.top + tileSize >= top) each(tile)
    return
  }
  for (let col = Math.floor(left / tileSize); col <= Math.floor(right / tileSize); col++) {
    for (let row = Math.floor(top / tileSize); row <= Math.floor(bottom / tileSize); row++) {
      const tile = tiles.get(col + ',' + row)
      if (tile) each(tile)
    }
  }
}
function paintCell(ctx, cell, x, y, side, inScope) {
  ctx.globalAlpha = !inScope || inScope.has(cell.code) ? 1 : 0.24
  ctx.fillStyle = gridBands[cell.band][2]
  ctx.fillRect(x - side / 2, y - side / 2, side, side)
}
export function drawGrid(ctx, tiles, frame, inScope) {
  const { left, top, right, bottom, scale } = frame
  visibleTiles(tiles, left - 50, top - 50, right + 50, bottom + 50, tile => {
    const side = tileSize * scale
    const originX = (tile.left - left) * scale, originY = (tile.top - top) * scale
    if (side > 128) {
      for (const cell of tile.cells) paintCell(ctx, cell, (cell.x - left) * scale, (cell.y - top) * scale, Math.max(1, cell.size * scale), inScope)
      return
    }
    // Province-wide views reuse a small raster for each tile while panning.
    const pixels = Math.max(1, Math.ceil(side))
    if (!tile.bitmap || tile.pixels !== pixels || tile.scope !== inScope) {
      const bitmap = document.createElement('canvas')
      bitmap.width = bitmap.height = pixels + 2
      const tileCtx = bitmap.getContext('2d')
      const factor = pixels / tileSize
      for (const cell of tile.cells) paintCell(tileCtx, cell, 1 + (cell.x - tile.left) * factor, 1 + (cell.y - tile.top) * factor, Math.max(1, cell.size * factor), inScope)
      tile.bitmap = bitmap; tile.pixels = pixels; tile.scope = inScope
    }
    const pad = side / pixels
    ctx.globalAlpha = 1
    ctx.drawImage(tile.bitmap, originX - pad, originY - pad, side + pad * 2, side + pad * 2)
  })
  ctx.globalAlpha = 1
}
export function pickGridCell(tiles, frame, px, py) {
  const x = frame.left + px / frame.scale, y = frame.top + py / frame.scale
  const visibleRadius = 1.8 / frame.scale, search = Math.max(45, visibleRadius)
  let nearest = null, distance = Infinity
  visibleTiles(tiles, x - search, y - search, x + search, y + search, tile => {
    for (const cell of tile.cells) {
      const dx = Math.abs(x - cell.x), dy = Math.abs(y - cell.y), radius = Math.max(cell.size / 2, visibleRadius)
      const d = dx * dx + dy * dy
      if (dx <= radius && dy <= radius && d < distance) { nearest = cell; distance = d }
    }
  })
  return nearest
}
