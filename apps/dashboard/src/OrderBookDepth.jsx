import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Line } from 'react-chartjs-2'
import { Chart, LineElement, PointElement, LinearScale, Tooltip, Filler } from 'chart.js'
import { api } from './api'
import Panel from './Panel'
import { usePolledData } from './usePolledData'
import { curves, reach } from './bookDepth'
import { useThemeColors } from './chartTheme'

Chart.register(LineElement, PointElement, LinearScale, Tooltip, Filler)

const BID = '#38bdf8'
const ASK = '#f59e0b'
const pct = (v) => v == null ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(2)}%`
const age = (s) => s == null ? null : (s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)}m` : `${Math.floor(s / 3600)}h`)
const xmr = (v) => v == null ? '—' : `${v.toFixed(2)} XMR`
const usd = (v) => v == null ? '—' : `$${v.toLocaleString('en-US', { maximumFractionDigits: 2, minimumFractionDigits: 2 })}`

// Greffons locaux, passes au graphique plutot qu'enregistres globalement :
// `Chart.register` les appliquait a tous les graphiques de la page, et le
// repere « spot » se dessinait jusque sur la courbe de hashrate.
const spotLine = {
  id: 'spotLine',
  afterDatasetsDraw(chart) {
    const { ctx, chartArea, scales } = chart
    if (!chartArea || !scales?.x) return
    const x = scales.x.getPixelForValue(0)
    if (x < chartArea.left || x > chartArea.right) return
    ctx.save()
    ctx.strokeStyle = 'rgba(139,144,153,0.7)'
    ctx.lineWidth = 1
    ctx.setLineDash([4, 3])
    ctx.beginPath()
    ctx.moveTo(x, chartArea.top)
    ctx.lineTo(x, chartArea.bottom)
    ctx.stroke()
    ctx.setLineDash([])
    ctx.fillStyle = 'rgba(139,144,153,0.9)'
    ctx.font = '10px ui-monospace, monospace'
    ctx.textAlign = 'center'
    ctx.fillText('spot', x, chartArea.top + 10)
    ctx.restore()
  },
}

// Le survol est lu au pixel, pas au point le plus proche : la courbe est une
// marche a paliers rares, et se caler sur ses points fait sauter la lecture
// d'un palier a l'autre au lieu de suivre le curseur.
const crosshair = {
  id: 'obCrosshair',
  afterDatasetsDraw(chart) {
    const { ctx, chartArea } = chart
    const x = chart.$obHoverX
    if (!chartArea || x == null || x < chartArea.left || x > chartArea.right) return
    ctx.save()
    ctx.strokeStyle = 'rgba(139,144,153,0.45)'
    ctx.lineWidth = 1
    ctx.beginPath()
    ctx.moveTo(x, chartArea.top)
    ctx.lineTo(x, chartArea.bottom)
    ctx.stroke()
    for (const dot of chart.$obHoverDots || []) {
      ctx.beginPath()
      ctx.arc(x, dot.y, 3.5, 0, Math.PI * 2)
      ctx.fillStyle = dot.color
      ctx.fill()
    }
    ctx.restore()
  },
}

export default function OrderBookDepth() {
  const { t } = useTranslation()
  const theme = useThemeColors()
  const chartRef = useRef(null)
  const [hover, setHover] = useState(null)
  const { data, status } = usePolledData(
    () => api.havenoBook(),
    d => d && (d.halt_notice || (d.asks && d.asks.length) || (d.bids && d.bids.length)),
    [],
    60000,
  )

  const wrap = (inner) => (
    <Panel
      title={t('haveno.book.title')}
      info={t('info.havenoBook')}
      subtitle={
        <>
          {t('haveno.book.lead')}
          {/* L'age courant est du bruit : le carnet se relit chaque minute. On
              ne parle que du cas ou le flux amont est coupe. */}
          {data?.halt_notice ? (
            <span className="block mt-2" style={{ color: 'var(--color-danger)' }}>
              {t('haveno.book.halted')} <span className="italic">“{data.halt_notice}”</span>
            </span>
          ) : data?.stale && data.age_seconds != null && (
            <span className="ml-2" style={{ color: 'var(--color-danger)' }}>
              · {t('haveno.book.stale', { age: age(data.age_seconds) })}
            </span>
          )}
        </>
      }
      status={status}
      emptyText={t('haveno.book.empty')}
      apiPath="/haveno/book"
    >{inner}</Panel>
  )

  if (status !== 'ok' || !(data.asks?.length || data.bids?.length)) return wrap(null)

  const { xMin, xMax, bids, asks } = curves(data.bids, data.asks)

  const chartData = {
    datasets: [
      {
        label: t('haveno.book.bids'),
        data: bids,
        borderColor: BID,
        backgroundColor: 'rgba(56,189,248,0.14)',
        borderWidth: 1.8,
        pointRadius: 0,
        pointHoverRadius: 0,
        fill: 'origin',
      },
      {
        label: t('haveno.book.asks'),
        data: asks,
        borderColor: ASK,
        backgroundColor: 'rgba(245,158,11,0.14)',
        borderWidth: 1.8,
        pointRadius: 0,
        pointHoverRadius: 0,
        fill: 'origin',
      },
    ],
  }

  const options = {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    events: [],
    plugins: {
      legend: { display: false },
      tooltip: { enabled: false },
    },
    scales: {
      x: {
        type: 'linear',
        min: xMin,
        max: xMax,
        title: { display: true, text: t('haveno.book.axisX'), color: theme.dim, font: { size: 10 } },
        ticks: { color: theme.dim, font: { size: 10 }, callback: (v) => `${v > 0 ? '+' : ''}${Math.round(v * 10) / 10}%` },
        grid: { color: 'rgba(139,144,153,0.10)' },
      },
      y: {
        beginAtZero: true,
        title: { display: true, text: t('haveno.book.axisY'), color: theme.dim, font: { size: 10 } },
        ticks: { color: theme.dim, font: { size: 10 } },
        grid: { color: 'rgba(139,144,153,0.10)' },
      },
    },
  }

  const track = (clientX, box) => {
    const chart = chartRef.current
    if (!chart?.chartArea) return
    const area = chart.chartArea
    const px = Math.min(Math.max(clientX - box.left, area.left), area.right)
    const p = chart.scales.x.getValueForPixel(px)
    const b = reach(data.bids, 'down', p)
    const a = reach(data.asks, 'up', p)
    const dots = []
    if (b) dots.push({ y: chart.scales.y.getPixelForValue(b.cumulative), color: BID })
    if (a) dots.push({ y: chart.scales.y.getPixelForValue(a.cumulative), color: ASK })
    chart.$obHoverX = px
    chart.$obHoverDots = dots
    chart.draw()
    setHover({
      px,
      tipLeft: Math.min(Math.max(px > box.width - 210 ? px - 206 : px + 10, 2), Math.max(box.width - 198, 2)),
      premium: p,
      price: data.official_usd != null ? data.official_usd * (1 + p / 100) : null,
      bid: b,
      ask: a,
    })
  }

  const clear = () => {
    const chart = chartRef.current
    if (chart) {
      chart.$obHoverX = null
      chart.$obHoverDots = []
      chart.draw()
    }
    setHover(null)
  }

  const row = (label, color, hit) => hit && (
    <div className="flex items-start gap-2">
      <span className="inline-block w-2 h-2 rounded-full shrink-0 mt-1" style={{ background: color }} />
      <span className="min-w-0">
        <span className="block leading-tight" style={{ color: 'var(--color-dim)' }}>{label}</span>
        <span className="block font-mono leading-tight" style={{ color: 'var(--color-text)' }}>
          {xmr(hit.cumulative)} · {t('haveno.book.tipOffers', { n: hit.offers })}
        </span>
      </span>
    </div>
  )

  const stat = (label, value, color) => (
    <div>
      <div className="text-xs uppercase tracking-wide" style={{ color: 'var(--color-dim)' }}>{label}</div>
      <div className="text-sm font-mono mt-0.5" style={{ color: color || 'var(--color-text)' }}>{value}</div>
    </div>
  )

  return wrap(
    <>
      <div
        className="h-56 sm:h-64 relative"
        onMouseMove={(e) => track(e.clientX, e.currentTarget.getBoundingClientRect())}
        onMouseLeave={clear}
        onTouchStart={(e) => track(e.touches[0].clientX, e.currentTarget.getBoundingClientRect())}
        onTouchMove={(e) => track(e.touches[0].clientX, e.currentTarget.getBoundingClientRect())}
        onTouchEnd={clear}
      >
        <Line ref={chartRef} data={chartData} options={options} plugins={[spotLine, crosshair]} />
        {hover && (hover.bid || hover.ask) && (
          <div
            className="absolute top-1 pointer-events-none rounded-md border px-2.5 py-2 text-xs shadow-lg"
            style={{
              left: `${Math.round(hover.tipLeft)}px`,
              background: 'var(--color-card)',
              borderColor: 'var(--color-border)',
              width: '196px',
            }}
          >
            <div className="font-mono mb-1.5" style={{ color: 'var(--color-text)' }}>
              {pct(hover.premium)}
              {hover.price != null && (
                <span className="ml-2" style={{ color: 'var(--color-dim)' }}>{usd(hover.price)}</span>
              )}
            </div>
            <div className="space-y-1">
              {row(t('haveno.book.bids'), BID, hover.bid)}
              {row(t('haveno.book.asks'), ASK, hover.ask)}
            </div>
          </div>
        )}
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-4 pt-4 border-t" style={{ borderColor: 'var(--color-border)' }}>
        {stat(t('haveno.book.sellSide'), `${xmr(data.bid_amount)} · ${data.bid_offers}`, BID)}
        {stat(t('haveno.book.buySide'), `${xmr(data.ask_amount)} · ${data.ask_offers}`, ASK)}
        {stat(t('haveno.book.avgBid'), pct(data.bid_avg_premium_pct), BID)}
        {stat(t('haveno.book.avgAsk'), pct(data.ask_avg_premium_pct), ASK)}
      </div>
      {data.round_trip_cost_pct != null && (
        <p className="text-xs mt-3" style={{ color: 'var(--color-dim)' }}>
          {t('haveno.book.roundTrip', { pct: pct(data.round_trip_cost_pct) })}
        </p>
      )}
    </>
  )
}
