const palette = ['#285a83', '#b45364', '#36806e', '#bb853a', '#7969a2', '#3a8494', '#786842', '#536c44']
export function escapeHtml(value) {
  return String(value ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])
  )
}
const fmt = (value) => Intl.NumberFormat('ko-KR', { maximumFractionDigits: 2 }).format(value)
const point = (x, y) => x.toFixed(2) + ',' + y.toFixed(2)

function radar(labels, series, max) {
  const cx = 310,
    cy = 128,
    radius = 86
  const pos = (i, r) => {
    const a = (i * 2 * Math.PI) / labels.length - Math.PI / 2
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)]
  }
  const rings = [0.25, 0.5, 0.75, 1]
    .map(
      (r) =>
        '<polygon fill="none" stroke="#d0d9e3" points="' +
        labels.map((_, i) => point(...pos(i, radius * r))).join(' ') +
        '"/>'
    )
    .join('')
  const axes = labels
    .map((label, i) => {
      const [x, y] = pos(i, radius),
        [lx, ly] = pos(i, radius + 14)
      const anchor = Math.abs(lx - cx) < 1 ? 'middle' : lx > cx ? 'start' : 'end'
      return `<path d="M${cx},${cy} L${point(x, y)}" stroke="#d0d9e3"/><text x="${lx}" y="${
        ly + 4
      }" text-anchor="${anchor}">${escapeHtml(label)}</text>`
    })
    .join('')
  const shapes = series
    .map((s, j) => {
      const points = s.values.map((n, i) =>
        Number.isFinite(n) ? point(...pos(i, (Math.max(0, n) / max) * radius)) : null
      )
      const color = palette[j % palette.length]
      if (points.every(Boolean))
        return `<polygon points="${points.join(
          ' '
        )}" stroke="${color}" fill="${color}" fill-opacity=".09" stroke-width="2.2"/>`
      return points
        .map((p, i) => {
          if (!p) return ''
          const [x, y] = p.split(','),
            next = points[(i + 1) % points.length]
          return (
            (next ? `<path d="M${p} L${next}" stroke="${color}" stroke-width="2"/>` : '') +
            `<circle cx="${x}" cy="${y}" r="2.5" fill="${color}"/>`
          )
        })
        .join('')
    })
    .join('')
  return rings + axes + shapes
}

function cartesian(labels, series, min, max, line) {
  const left = 63,
    right = 601,
    top = 17,
    bottom = 173
  const x = (i) => left + ((i + 0.5) * (right - left)) / labels.length
  const y = (n) => bottom - ((n - min) / (max - min)) * (bottom - top)
  let svg = ''
  for (let i = 0; i <= 4; i++) {
    const v = min + ((max - min) * i) / 4
    svg += `<path d="M${left} ${y(v)} H${right}" stroke="#d7dfe7"/><text x="${left - 7}" y="${
      y(v) + 4
    }" text-anchor="end">${fmt(v)}</text>`
  }
  const labelStep = Math.max(1, Math.ceil(labels.length / 6))
  labels.forEach((v, i) => {
    if (i % labelStep === 0) {
      const label = String(v)
      svg += `<text x="${x(i)}" y="193" text-anchor="middle">${escapeHtml(
        label.length > 13 ? label.slice(0, 12) + '…' : label
      )}</text>`
    }
  })
  const groupWidth = ((right - left) / labels.length) * 0.78
  series.forEach((s, j) => {
    const color = palette[j % palette.length]
    let path = '',
      move = true
    s.values.forEach((v, i) => {
      if (!Number.isFinite(v)) {
        move = true
        return
      }
      if (line) {
        path += (move ? 'M' : 'L') + point(x(i), y(v)) + ' '
        move = false
        if (labels.length < 30) svg += `<circle cx="${x(i)}" cy="${y(v)}" r="2.7" fill="${color}"/>`
      } else {
        const width = groupWidth / series.length
        svg += `<rect x="${x(i) - groupWidth / 2 + j * width}" y="${Math.min(y(0), y(v))}" width="${Math.max(
          0.2,
          width * 0.91
        )}" height="${Math.abs(y(v) - y(0))}" fill="${color}"/>`
      }
    })
    if (path) svg += `<path d="${path}" fill="none" stroke="${color}" stroke-width="2.3"/>`
  })
  return svg
}

export function renderChart(chart) {
  const { labels, series } = chart
  const numbers = series.flatMap((s) => s.values).filter(Number.isFinite)
  if (!labels.length || !numbers.length) return ''
  const high = Math.max(0, ...numbers),
    low = Math.min(0, ...numbers)
  const isRadar = chart.type === 'radar' && labels.length >= 3
  const max = high === low ? low + 1 : high
  const graph = isRadar
    ? radar(labels, series, Math.max(1, Math.ceil(max / 10) * 10))
    : cartesian(labels, series, low, max, chart.type === 'line')
  const legends = series
    .map(
      (s, j) => `<span><i style="background:${palette[j % palette.length]}"></i>${escapeHtml(s.name)}</span>`
    )
    .join('')
  return `<figure class="chart"><figcaption>${escapeHtml(chart.title)}${
    chart.unit ? ' <small>(' + escapeHtml(chart.unit) + ')</small>' : ''
  }</figcaption><svg viewBox="0 0 620 ${isRadar ? 254 : 207}" role="img" aria-label="${escapeHtml(
    chart.title
  )}">${graph}</svg><div class="legend">${legends}</div></figure>`
}
