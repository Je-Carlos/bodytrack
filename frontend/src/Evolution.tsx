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

function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

export default function Evolution() {
  const [range, setRange] = useState<Range>('30')
  const [data, setData] = useState<Trends | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [dark, setDark] = useState(
    () => window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false,
  )
  const [reduceMotion, setReduceMotion] = useState(
    () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false,
  )

  useEffect(() => {
    const darkMq = window.matchMedia('(prefers-color-scheme: dark)')
    const motionMq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const onDark = () => setDark(darkMq.matches)
    const onMotion = () => setReduceMotion(motionMq.matches)
    darkMq.addEventListener('change', onDark)
    motionMq.addEventListener('change', onMotion)
    return () => {
      darkMq.removeEventListener('change', onDark)
      motionMq.removeEventListener('change', onMotion)
    }
  }, [])

  // Cores do gráfico lidas dos tokens (reagem à troca claro/escuro do sistema).
  const chartColors = useMemo(() => {
    void dark
    return {
      weight: cssVar('--chart-weight') || '#17644d',
      avg: cssVar('--chart-average') || '#78604c',
      grid: cssVar('--border') || '#d9e2da',
      tick: cssVar('--muted') || '#53665c',
      surface: cssVar('--surface') || '#ffffff',
      ink: cssVar('--ink') || '#172b24',
    }
  }, [dark])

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

  const dataRows = chartData.filter((p) => p.weight !== null)

  const first = data?.days[0]
  const last = data?.days[data.days.length - 1]

  return (
    <div className="space-y-4 sm:space-y-6">
      <header>
        <h1 className="text-[26px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
          Evolução
        </h1>
        <p className="mt-1 text-sm text-muted">
          Pesos oficiais e média de 7 dias, com os dias sem medição em branco.
        </p>
      </header>

      <div
        role="group"
        aria-label="Período"
        className="flex flex-wrap gap-2"
      >
        {RANGES.map((r) => (
          <button
            key={r.id}
            type="button"
            aria-pressed={range === r.id}
            onClick={() => setRange(r.id)}
            className={`min-h-11 shrink-0 rounded-full px-4 text-sm font-medium transition-[background-color,color,border-color] duration-150 ${
              range === r.id
                ? 'bg-primary text-on-primary hover:brightness-110'
                : 'border border-border bg-surface text-ink hover:bg-surface-muted'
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
            <div className="h-72 w-full sm:h-80" role="img" aria-label="Gráfico de peso oficial ao longo do período, com quebras nos dias sem medição. A tabela de dados abaixo traz os mesmos valores em texto.">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={chartColors.grid} />
                  <XAxis
                    dataKey="label"
                    minTickGap={24}
                    tick={{ fontSize: 12, fill: chartColors.tick }}
                    axisLine={{ stroke: chartColors.grid }}
                  />
                  <YAxis
                    domain={['dataMin - 1', 'dataMax + 1']}
                    width={44}
                    tickFormatter={(v: number) => v.toFixed(1)}
                    tick={{ fontSize: 12, fill: chartColors.tick }}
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
                      borderRadius: 10,
                      borderColor: chartColors.grid,
                      backgroundColor: chartColors.surface,
                      color: chartColors.ink,
                      fontSize: 13,
                    }}
                  />
                  <Line
                    type="linear"
                    dataKey="weight"
                    name="Peso"
                    stroke={chartColors.weight}
                    strokeWidth={2}
                    dot={{ r: 3 }}
                    connectNulls={false}
                    isAnimationActive={!reduceMotion}
                  />
                  <Line
                    type="linear"
                    dataKey="avg"
                    name="Média de 7 dias"
                    stroke={chartColors.avg}
                    strokeWidth={2}
                    strokeDasharray="5 4"
                    dot={false}
                    connectNulls={false}
                    isAnimationActive={!reduceMotion}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1.5 text-[13px] text-muted">
              <span className="flex items-center gap-1.5">
                <span
                  aria-hidden="true"
                  className="inline-block h-0.5 w-5 rounded-full"
                  style={{ backgroundColor: 'var(--chart-weight)' }}
                />
                Peso (oficial)
              </span>
              <span className="flex items-center gap-1.5">
                <span
                  aria-hidden="true"
                  className="inline-block h-0 w-5 border-t-2 border-dashed"
                  style={{ borderColor: 'var(--chart-average)' }}
                />
                Média de 7 dias
              </span>
              <span>Quebras = dias sem medição oficial</span>
            </div>

            <details className="mt-4 border-t border-border pt-3">
              <summary className="flex min-h-11 cursor-pointer items-center text-sm font-medium text-ink">
                Dados do gráfico em texto
              </summary>
              <div className="mt-2 overflow-x-auto">
                <table className="w-full min-w-[420px] text-left text-sm">
                  <thead>
                    <tr className="border-b border-border text-[13px] text-muted">
                      <th scope="col" className="py-2 pr-4 font-medium">Dia</th>
                      <th scope="col" className="py-2 pr-4 text-right font-medium">Peso oficial</th>
                      <th scope="col" className="py-2 text-right font-medium">Média de 7 dias</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dataRows.map((p) => (
                      <tr key={p.day} className="border-b border-border/60 last:border-b-0">
                        <th scope="row" className="py-2 pr-4 font-normal text-ink">
                          {formatDay(p.day)}
                        </th>
                        <td className="py-2 pr-4 text-right tabular-nums text-ink">
                          {formatKg(p.weight)}
                        </td>
                        <td className="py-2 text-right tabular-nums text-muted">
                          {p.avg !== null ? formatKg(p.avg) : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          </Card>

          <div className="grid gap-4 sm:grid-cols-3 sm:gap-6">
            <Card title="Variação">
              <p className="text-xl font-semibold tabular-nums text-ink">
                {formatDelta(last!.weight_kg - first!.weight_kg)}
              </p>
              <p className="mt-1 text-[13px] text-muted">no período</p>
            </Card>
            <Card title="Média atual">
              <p className="text-xl font-semibold tabular-nums text-ink">
                {formatKg(last!.trailing_7d_average_kg)}
              </p>
              <p className="mt-1 text-[13px] text-muted">
                {last!.trailing_7d_days} dia(s) com dados
              </p>
            </Card>
            <Card title="Dias com dados">
              <p className="text-xl font-semibold tabular-nums text-ink">{data.days.length}</p>
              <p className="mt-1 text-[13px] text-muted">medições oficiais</p>
            </Card>
          </div>
        </>
      )}
    </div>
  )
}
