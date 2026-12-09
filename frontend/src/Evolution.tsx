import { useEffect, useMemo, useState } from 'react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, type Trends } from './api'
import {
  Card,
  EmptyState,
  ErrorBox,
  Loading,
  btnGhost,
  formatDay,
  formatDelta,
  formatKg,
  formatShortDay,
} from './ui'

type Range = '7' | '30' | '90' | 'all'

const RANGES: { id: Range; label: string }[] = [
  { id: '7', label: '7 dias' },
  { id: '30', label: '30 dias' },
  { id: '90', label: '90 dias' },
  { id: 'all', label: 'Tudo' },
]

function todayLocalISO(): string {
  const d = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

function addDays(iso: string, days: number): string {
  const [y, m, d] = iso.split('-').map(Number)
  const date = new Date(Date.UTC(y, m - 1, d + days))
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}`
}

function rangeFor(range: Range): { from: string; to: string } {
  const to = todayLocalISO()
  if (range === 'all') return { from: '1970-01-01', to }
  return { from: addDays(to, -(Number(range) - 1)), to }
}

interface ChartPoint {
  day: string
  label: string
  weight: number | null
  avg: number | null
}

export default function Evolution() {
  const [range, setRange] = useState<Range>('30')
  const [data, setData] = useState<Trends | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    const { from, to } = rangeFor(range)
    api
      .trends(from, to)
      .then((trends) => {
        if (cancelled) return
        setData(trends)
        setError(null)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setError(err instanceof Error ? err.message : 'Erro ao carregar a evolução')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [range])

  const chartData = useMemo<ChartPoint[]>(() => {
    if (!data || data.days.length === 0) return []
    const byDay = new Map(data.days.map((d) => [d.local_day, d]))
    const start =
      range === 'all' ? data.days[0].local_day : data.from
    const end = range === 'all' ? data.days[data.days.length - 1].local_day : data.to
    const points: ChartPoint[] = []
    let day = start
    let guard = 0
    while (day <= end && guard < 5000) {
      const found = byDay.get(day)
      points.push({
        day,
        label: formatShortDay(day),
        weight: found ? found.weight_kg : null,
        avg: found ? found.trailing_7d_average_kg : null,
      })
      day = addDays(day, 1)
      guard += 1
    }
    return points
  }, [data, range])

  const first = data?.days[0]
  const last = data?.days[data.days.length - 1]

  return (
    <div className="space-y-4">
      <div
        role="group"
        aria-label="Período"
        className="flex gap-2 overflow-x-auto pb-1"
      >
        {RANGES.map((r) => (
          <button
            key={r.id}
            type="button"
            aria-pressed={range === r.id}
            onClick={() => setRange(r.id)}
            className={`min-h-11 shrink-0 rounded-full px-4 text-sm font-medium transition active:scale-[0.98] ${
              range === r.id
                ? 'bg-neutral-900 text-white'
                : 'border border-neutral-300 bg-white text-neutral-700 hover:bg-neutral-100'
            }`}
          >
            {r.label}
          </button>
        ))}
      </div>

      {loading && <Loading label="Carregando a evolução…" />}
      {error && (
        <ErrorBox
          message={error}
          onRetry={() => {
            setError(null)
            setLoading(true)
            const { from, to } = rangeFor(range)
            api
              .trends(from, to)
              .then(setData)
              .catch((err: unknown) =>
                setError(err instanceof Error ? err.message : 'Erro ao carregar'),
              )
              .finally(() => setLoading(false))
          }}
        />
      )}

      {!loading && !error && data && data.days.length === 0 && (
        <EmptyState
          title="Sem medições oficiais neste período"
          text="As oficiais aparecem aqui; avulsas ficam fora das tendências."
          action={
            <button
              type="button"
              className={btnGhost}
              onClick={() => setRange('all')}
            >
              Ver todo o histórico
            </button>
          }
        />
      )}

      {!loading && !error && data && data.days.length > 0 && (
        <>
          <Card
            title={`Peso · ${formatDay(first!.local_day)} a ${formatDay(last!.local_day)}`}
          >
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e5e5" />
                  <XAxis
                    dataKey="label"
                    minTickGap={24}
                    tick={{ fontSize: 12, fill: '#737373' }}
                    axisLine={{ stroke: '#d4d4d4' }}
                  />
                  <YAxis
                    domain={['dataMin - 1', 'dataMax + 1']}
                    width={44}
                    tickFormatter={(v: number) => v.toFixed(1)}
                    tick={{ fontSize: 12, fill: '#737373' }}
                    axisLine={false}
                  />
                  <Tooltip
                    formatter={(value, name) => [
                      typeof value === 'number'
                        ? `${new Intl.NumberFormat('pt-BR', {
                            minimumFractionDigits: 1,
                            maximumFractionDigits: 1,
                          }).format(value)} kg`
                        : '—',
                      name,
                    ]}
                    labelFormatter={(_label, payload) => {
                      const day = (payload?.[0]?.payload as ChartPoint | undefined)?.day
                      return day ? formatDay(day) : ''
                    }}
                    contentStyle={{
                      borderRadius: 12,
                      borderColor: '#e5e5e5',
                      fontSize: 13,
                    }}
                  />
                  <Line
                    type="monotone"
                    dataKey="weight"
                    name="Peso"
                    stroke="#262626"
                    strokeWidth={2}
                    dot={{ r: 3 }}
                    connectNulls={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="avg"
                    name="Média de 7 dias"
                    stroke="#d97706"
                    strokeWidth={2}
                    strokeDasharray="5 4"
                    dot={false}
                    connectNulls={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <div className="mt-2 flex flex-wrap gap-4 text-xs text-neutral-600">
              <span className="flex items-center gap-1.5">
                <span aria-hidden="true" className="inline-block h-0.5 w-5 bg-neutral-800" />
                Peso (oficial)
              </span>
              <span className="flex items-center gap-1.5">
                <span aria-hidden="true" className="inline-block h-0.5 w-5 bg-amber-600" />
                Média de 7 dias
              </span>
              <span className="text-neutral-400">Quebras = dias sem medição oficial</span>
            </div>
          </Card>

          <div className="grid grid-cols-3 gap-4">
            <Card title="Variação">
              <p className="text-lg font-semibold">
                {formatDelta(last!.weight_kg - first!.weight_kg)}
              </p>
              <p className="mt-1 text-xs text-neutral-500">no período</p>
            </Card>
            <Card title="Média atual">
              <p className="text-lg font-semibold">
                {formatKg(last!.trailing_7d_average_kg)}
              </p>
              <p className="mt-1 text-xs text-neutral-500">
                {last!.trailing_7d_days} dia(s) com dados
              </p>
            </Card>
            <Card title="Dias com dados">
              <p className="text-lg font-semibold">{data.days.length}</p>
              <p className="mt-1 text-xs text-neutral-500">medições oficiais</p>
            </Card>
          </div>
        </>
      )}
    </div>
  )
}
