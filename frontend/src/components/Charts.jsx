/**
 * Chart.js wrappers.
 *
 * The palette is restricted to crimson tones on white and every effect
 * Chart.js can draw (animation, shadows, curved fills) is switched off so the
 * charts match the flat design of the rest of the interface.
 */
import {
  ArcElement, BarElement, CategoryScale, Chart as ChartJS, Legend,
  LineElement, LinearScale, PointElement, Tooltip,
} from 'chart.js'
import { Bar, Doughnut, Line } from 'react-chartjs-2'

import { BRAND, CATEGORICAL, seriesColour, sliceColours } from '../utils/palette'

ChartJS.register(
  CategoryScale, LinearScale, BarElement, ArcElement,
  PointElement, LineElement, Tooltip, Legend,
)

const CRIMSON = BRAND.crimson
const CRIMSON_DARK = BRAND.crimsonDark
// Was six shades of crimson plus grey, which made six subjects nearly
// indistinguishable. Now a proper categorical scale — see utils/palette.js for
// how the hues were chosen and verified.
const SERIES = CATEGORICAL

const BASE_OPTIONS = {
  responsive: true,
  maintainAspectRatio: false,
  animation: false,           // flat, no motion
  plugins: {
    legend: { display: false, labels: { font: { size: 11 } } },
    tooltip: { backgroundColor: CRIMSON, cornerRadius: 2, displayColors: false, padding: 8 },
  },
  scales: {
    x: { grid: { display: false }, ticks: { font: { size: 10.5 }, color: '#6B6B6B' } },
    y: {
      beginAtZero: true,
      grid: { color: '#E2E2E2', drawBorder: false },
      ticks: { font: { size: 10.5 }, color: '#6B6B6B' },
    },
  },
}

function toChartData(points) {
  return {
    labels: (points || []).map((p) => p.label),
    values: (points || []).map((p) => p.value),
  }
}

export function BarChart({ points, label = 'Value', max, categorical = false }) {
  const { labels, values } = toChartData(points)
  if (!labels.length) return <div className="empty">No data to chart.</div>
  return (
    <div className="chart-box">
      <Bar
        data={{
          labels,
          datasets: [{
            label,
            data: values,
            // `categorical` when each bar is a different *thing* (subjects,
            // categories); a single colour when they are the same measure
            // across a range, where varying the hue would imply a distinction
            // that is not there.
            backgroundColor: categorical
              ? values.map((_, index) => seriesColour(index))
              : CRIMSON,
            hoverBackgroundColor: categorical
              ? values.map((_, index) => seriesColour(index))
              : CRIMSON_DARK,
            borderWidth: 0,
            barPercentage: 0.65,
            categoryPercentage: 0.75,
          }],
        }}
        options={{
          ...BASE_OPTIONS,
          scales: { ...BASE_OPTIONS.scales, y: { ...BASE_OPTIONS.scales.y, max } },
        }}
      />
    </div>
  )
}

export function DoughnutChart({ points }) {
  const { labels, values } = toChartData(points)
  if (!labels.length) return <div className="empty">No data to chart.</div>
  return (
    <div className="chart-box">
      <Doughnut
        data={{
          labels,
          datasets: [{
            data: values,
            backgroundColor: sliceColours(values.length),
            borderColor: BRAND.white,
            borderWidth: 2,
          }],
        }}
        options={{
          ...BASE_OPTIONS,
          cutout: '58%',
          scales: {},
          plugins: {
            ...BASE_OPTIONS.plugins,
            legend: { display: true, position: 'right', labels: { font: { size: 11 }, boxWidth: 11 } },
          },
        }}
      />
    </div>
  )
}

export function LineChart({ points, label = 'Value' }) {
  const { labels, values } = toChartData(points)
  if (!labels.length) return <div className="empty">No data to chart.</div>
  return (
    <div className="chart-box">
      <Line
        data={{
          labels,
          datasets: [{
            label,
            data: values,
            borderColor: CRIMSON,
            backgroundColor: CRIMSON,
            pointBackgroundColor: CRIMSON,
            pointRadius: 3,
            borderWidth: 2,
            tension: 0,       // straight segments, no curve
            fill: false,
          }],
        }}
        options={BASE_OPTIONS}
      />
    </div>
  )
}
