import { useCallback, useEffect, useState } from 'react'
import { api, type Dashboard, type Estimate } from './api'
import {
  Card,
  CollectorDot,
  EmptyState,
  ErrorBox,
  IconArrowRight,
  Loading,
  btnGhost,
  btnPrimary,
  classificationLabel,
  collectorHint,
  collectorLabel,
  formatDateTimeTz,
  formatDelta,
  formatEstimateValue,
  formatKg,
  metricLabel,
  reasonLabel,
  sourceLabel,
  type Section,
} from './ui'

function estimateByKey(estimates: Estimate[], key: string): Estimate | undefined {
  return estimates.find((e) => e.metric_key === key)
}

function formatWeightNumber(value: number): string {
  return new Intl.NumberFormat('pt-BR', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(value)
}

/** Dia local (YYYY-MM-DD) de `date` no fuso informado, via Intl. */
function localDayInTz(date: Date, timeZone: string): string {
  try {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).formatToParts(date)
    const get = (t: string) => parts.find((p) => p.type === t)?.value ?? ''
    return `${get('year')}-${get('month')}-${get('day')}`
  } catch {
    return localDayInTz(date, Intl.DateTimeFormat().resolvedOptions().timeZone)
  }
}

function weekdayLabel(timeZone: string): string {
  try {
    const s = new Intl.DateTimeFormat('pt-BR', {
      weekday: 'long',
      day: '2-digit',
      month: 'long',
      timeZone,
    }).format(new Date())
    return s.charAt(0).toUpperCase() + s.slice(1)
  } catch {
    return weekdayLabel(Intl.DateTimeFormat().resolvedOptions().timeZone)
  }
}

function EstimateRow({ estimate, experimental = false }: { estimate?: Estimate; experimental?: boolean }) {
  if (!estimate) return null
  return (
    <div className="flex flex-col gap-0.5 border-b border-border py-2.5 last:border-b-0 sm:flex-row sm:items-baseline sm:justify-between sm:gap-4">
      <span className="min-w-0 text-[15px] text-muted">
        {metricLabel(estimate.metric_key)}
        {experimental && (
          <span className="ml-2 inline-block rounded-md bg-warning/15 px-1.5 py-0.5 align-middle text-xs font-medium text-warning">
            Experimental
          </span>
        )}
      </span>
      {estimate.value !== null ? (
        <span className="shrink-0 text-[15px] font-semibold tabular-nums text-ink">
          {formatEstimateValue(estimate.value, estimate.unit)}
        </span>
      ) : (
        <span className="text-sm text-muted sm:shrink-0 sm:text-right">
          Indisponível
          <span className="block text-[13px] font-normal">{reasonLabel(estimate.reason)}</span>
        </span>
      )}
    </div>
  )
}

export default function Today({
  onNavigate,
}: {
  onNavigate: (section: Section) => void
}) {
  const [data, setData] = useState<Dashboard | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const dashboard = await api.dashboard()
      setData(dashboard)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao carregar')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
    const id = setInterval(() => {
      void load()
    }, 15000)
    const onVisible = () => {
      if (document.visibilityState === 'visible') void load()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      clearInterval(id)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [load])

  if (loading && !data) return <Loading label="Carregando o hoje…" />
  if (error && !data) return <ErrorBox message={error} onRetry={() => void load()} />

  const latest = data?.latest_official ?? null
  const collector = data?.collector
  const experimental = (latest?.estimates ?? []).filter(
    (e) => e.status === 'experimental',
  )
  const missingHeight =
    estimateByKey(latest?.estimates ?? [], 'bmi')?.reason === 'missing_height'

  const tz = latest?.timezone_at_capture ?? Intl.DateTimeFormat().resolvedOptions().timeZone
  const isToday = latest !== null && latest.local_day === localDayInTz(new Date(), tz)

  return (
    <div className="space-y-4 sm:space-y-6">
      <header>
        <h1 className="text-[26px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
          Visão geral
        </h1>
        <p className="mt-1 text-sm text-muted">{weekdayLabel(tz)}</p>
      </header>

      {latest ? (
        <>
          <div className="grid gap-4 sm:gap-6 lg:grid-cols-12">
            <section
              aria-label={isToday ? 'Peso oficial de hoje' : 'Última pesagem oficial'}
              className="rounded-3xl bg-hero p-5 text-hero-ink sm:col-span-12 sm:p-7 lg:col-span-7"
            >
              <p className="text-sm font-medium text-hero-ink/80">
                {isToday ? 'Peso oficial de hoje' : 'Última pesagem oficial'}
              </p>
              <p className="mt-2 font-semibold leading-none tracking-tight">
                <span className="text-[44px] tabular-nums sm:text-6xl">
                  {formatWeightNumber(latest.weight_kg)}
                </span>{' '}
                <span className="text-xl font-medium text-hero-ink/85 sm:text-2xl">kg</span>
              </p>
              <p className="mt-3 text-sm text-hero-ink/85">
                {formatDateTimeTz(latest.measured_at, latest.timezone_at_capture)}
              </p>
              <div className="mt-4 flex flex-wrap gap-2 text-sm">
                <span className="rounded-full border border-hero-ink/30 px-3 py-1 font-medium">
                  {sourceLabel(latest.source)}
                </span>
                <span className="rounded-full border border-hero-ink/30 px-3 py-1 font-medium">
                  {classificationLabel(latest.classification)}
                </span>
                <span className="rounded-full border border-hero-ink/30 px-3 py-1 font-medium">
                  {latest.impedance_ohm !== null
                    ? `Impedância ${latest.impedance_ohm} Ω`
                    : 'Impedância não medida'}
                </span>
              </div>
              <a
                href="#evolucao"
                className="mt-6 inline-flex min-h-11 items-center gap-2 rounded-[10px] bg-accent px-4 py-2 text-sm font-semibold text-hero transition-[filter] duration-150 hover:brightness-105 active:brightness-95"
              >
                Ver evolução
                <IconArrowRight />
              </a>
            </section>

            <div className="grid grid-cols-2 gap-4 sm:col-span-12 sm:gap-6 lg:col-span-5 lg:grid-cols-1">
              <Card title="Variação">
                {data?.weight_change_kg !== null && data?.weight_change_kg !== undefined ? (
                  <>
                    <p className="text-xl font-semibold tabular-nums text-ink sm:text-2xl">
                      {formatDelta(data.weight_change_kg)}
                    </p>
                    <p className="mt-1 text-[13px] leading-relaxed text-muted">
                      desde a oficial anterior
                    </p>
                  </>
                ) : (
                  <p className="text-sm leading-relaxed text-muted">
                    Só há uma oficial por enquanto.
                  </p>
                )}
              </Card>
              <Card title="Média de 7 dias">
                {data && data.trailing_7d_average_kg !== null ? (
                  <>
                    <p className="text-xl font-semibold tabular-nums text-ink sm:text-2xl">
                      {formatKg(data.trailing_7d_average_kg)}
                    </p>
                    <p className="mt-1 text-[13px] leading-relaxed text-muted">
                      baseada em {data.trailing_7d_days}{' '}
                      {data.trailing_7d_days === 1 ? 'dia' : 'dias'} com dados
                    </p>
                  </>
                ) : (
                  <p className="text-sm leading-relaxed text-muted">Sem dias suficientes.</p>
                )}
              </Card>
            </div>
          </div>

          <Card title="Estimativas desta pesagem">
            <EstimateRow estimate={estimateByKey(latest.estimates, 'bmi')} />
            <EstimateRow estimate={estimateByKey(latest.estimates, 'ree')} />
            {experimental.map((e) => (
              <EstimateRow key={e.metric_key} estimate={e} experimental />
            ))}
            <p className="mt-3 text-[13px] leading-relaxed text-muted">
              Estimativas calculadas no registro, a partir do perfil da época.
              Não são medições diretas.
            </p>
            {missingHeight && (
              <button
                type="button"
                className={`${btnGhost} mt-3 w-full sm:w-auto`}
                onClick={() => onNavigate('settings')}
              >
                Completar o perfil
              </button>
            )}
          </Card>
        </>
      ) : (
        <EmptyState
          title="Nenhuma medição oficial ainda"
          text="Pese-se na balança com o coletor ativo ou registre manualmente no Histórico."
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <button
                type="button"
                className={btnPrimary}
                onClick={() => onNavigate('history')}
              >
                Registrar manualmente
              </button>
              <button
                type="button"
                className={btnGhost}
                onClick={() => onNavigate('settings')}
              >
                Configurar perfil
              </button>
            </div>
          }
        />
      )}

      {collector && (
        <Card title="Estado do coletor">
          <div className="flex items-center justify-between gap-4 text-[15px]">
            <span className="text-muted">Coletor</span>
            <span className="flex items-center gap-2 font-medium text-ink">
              <CollectorDot state={collector.state} />
              {collectorLabel(collector.state)}
            </span>
          </div>
          <div className="mt-2 flex items-center justify-between gap-4 text-[15px]">
            <span className="text-muted">Última captura</span>
            <span className="font-medium tabular-nums text-ink">
              {collector.last_capture_at
                ? formatDateTimeTz(collector.last_capture_at)
                : '—'}
            </span>
          </div>
          {collector.error && (
            <p className="mt-2 text-[13px] leading-relaxed text-warning">{collector.error}</p>
          )}
          {collectorHint(collector.state) && (
            <p className="mt-3 text-[13px] leading-relaxed text-muted">
              {collectorHint(collector.state)}
            </p>
          )}
          <p className="mt-1 text-[13px] leading-relaxed text-muted">
            A balança não fica conectada continuamente: o coletor captura apenas
            durante uma pesagem.
          </p>
        </Card>
      )}
    </div>
  )
}
