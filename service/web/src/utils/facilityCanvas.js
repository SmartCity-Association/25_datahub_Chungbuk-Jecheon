// Canvas and hit testing share exactly the same visible facilities. No marker
// budget or aggregation is applied at individual-facility map scales.
export function buildFacilityPointIndex(points, { width, height, radius = 10, cellSize = 32 } = {}) {
	const result = { points: [], buckets: new Map(), byId: new Map(), radius, cellSize, width, height }
	if (!Array.isArray(points) || !Number.isFinite(width) || !Number.isFinite(height) || width <= 0 || height <= 0) return result
	for (const point of points) {
		if (!point || !Number.isFinite(point.x) || !Number.isFinite(point.y)) continue
		if (point.x < -radius || point.x > width + radius || point.y < -radius || point.y > height + radius) continue
		result.points.push(point)
		result.byId.set(point.id ?? point, point)
		const key = `${Math.floor(point.x / cellSize)}:${Math.floor(point.y / cellSize)}`
		if (!result.buckets.has(key)) result.buckets.set(key, [])
		result.buckets.get(key).push(point)
	}
	return result
}

export function hitTestFacilities(index, x, y) {
	if (!Number.isFinite(x) || !Number.isFinite(y)) return []
	const { radius, cellSize, buckets } = index
	const matches = []
	for (let col = Math.floor((x - radius) / cellSize); col <= Math.floor((x + radius) / cellSize); col++) {
		for (let row = Math.floor((y - radius) / cellSize); row <= Math.floor((y + radius) / cellSize); row++) {
			const points = buckets.get(`${col}:${row}`)
			if (!points) continue
			for (const point of points) {
				const squared = (point.x - x) ** 2 + (point.y - y) ** 2
				if (squared <= radius * radius) matches.push({ point, squared, order: matches.length })
			}
		}
	}
	// For coincident icons the last painted point remains the first selection.
	return matches.sort((a, b) => a.squared - b.squared || b.order - a.order).map(match => match.point)
}

export function hitTestFacility(index, x, y) {
	if (!Number.isFinite(x) || !Number.isFinite(y)) return null
	const { radius, cellSize, buckets } = index
	let nearest = null, distance = radius * radius
	// Hover runs every pointer frame: find one result without sorting dense stacks.
	for (let col = Math.floor((x - radius) / cellSize); col <= Math.floor((x + radius) / cellSize); col++) {
		for (let row = Math.floor((y - radius) / cellSize); row <= Math.floor((y + radius) / cellSize); row++) {
			for (const point of buckets.get(`${col}:${row}`) || []) {
				const squared = (point.x - x) ** 2 + (point.y - y) ** 2
				if (squared <= distance) { nearest = point; distance = squared }
			}
		}
	}
	return nearest
}

// Glyphs from the bundled @mdi/font 7.4 materialdesignicons.css. Keeping the
// nine established icons here avoids DOM probes for every facility category.
const GLYPHS = {
	'mdi-hospital-box-outline': 0xf0ff7, 'mdi-pine-tree': 0xf0405,
	'mdi-bus-stop': 0xf1012, 'mdi-dumbbell': 0xf01e6,
	'mdi-school-outline': 0xf1180, 'mdi-bus': 0xf00e7,
	'mdi-train': 0xf052c, 'mdi-parking': 0xf03e3, 'mdi-hand-heart': 0xf10f1,
}
export function facilityAppearance(point) {
	const color = /^#[0-9a-f]{6}$/i.test(point.color || '') ? point.color : '#66d7f0'
	const code = GLYPHS[point.icon]
	const glyph = String.fromCodePoint(Number.isInteger(code) ? code : 0xf034e)
	return { color, glyph, key: `${color}:${glyph}` }
}

export function paintFacilityPoints(context, points, spriteFor, { width, height, dpr = 1 }) {
	context.setTransform(dpr, 0, 0, dpr, 0, 0)
	context.clearRect(0, 0, width, height)
	for (const point of points) context.drawImage(spriteFor(point), point.x - 10, point.y - 10, 20, 20)
	return points.length
}
