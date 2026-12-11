// Place the tooltip beside the pointer, flipping at the map edges.
export function mapTooltipPosition(point, viewport, tooltip) {
	const inset = 8, gap = 16
	const width = Math.max(0, viewport.width), height = Math.max(0, viewport.height)
	const maxLeft = Math.max(inset, width - tooltip.width - inset)
	const maxTop = Math.max(inset, height - tooltip.height - inset)
	const left = point.x + gap + tooltip.width + inset <= width
		? point.x + gap : point.x - tooltip.width - gap
	const top = point.y + gap + tooltip.height + inset <= height
		? point.y + gap : point.y - tooltip.height - gap
	return { left: Math.max(inset, Math.min(maxLeft, left)), top: Math.max(inset, Math.min(maxTop, top)) }
}
