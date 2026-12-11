import { formatNumber } from '../../../../utils/commerceDatamart.mjs'

export function reportMetric(label, value, unit, digits = 2) {
	const display = formatNumber(value, digits)
	return { label, value: display === '—' ? display : display + unit }
}

// Project Chart.js data into the printable chart without its DOM callbacks or styles.
export function commerceReportChart(title, data, unit, type = 'bar') {
	return {
		title, unit, type,
		labels: data.labels.map(String),
		series: data.datasets.map(dataset => ({
			name: dataset.label,
			values: dataset.data.map(value => Number.isFinite(value) ? value : null),
		})),
	}
}
