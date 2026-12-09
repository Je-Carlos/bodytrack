import { useCallback, useEffect, useState } from 'react'
import { api, type Dashboard, type Estimate } from './api'
import {
  Card,
  EmptyState,
  ErrorBox,
  Loading,
  btnGhost,
  btnPrimary,
  classificationLabel,
  collectorLabel,
  formatDateTimeTz,
  formatDay,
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

function EstimateRow({ estimate }: { estimate?: Estimate }) {
  if (!estimate) return null
  return (
    <div className="flex items-baseline justify-between gap-4 py-1">
      <span className="text-sm text-neutral-500">{metricLabel(estimate.metric_key)}</span>
      {estimate.value !== null ? (
        <span className="text-sm font-semibold">
          {formatEstimateValue(estimate.value, estimate.unit)}
        </span>
      ) : (
        <span className="text-right text-sm text-neutral-500">
          Indisponível
          <span className="block text-xs font-normal text-neutral-400">
            {reasonLabel(estimate.reason)}
          </span>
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

  return (
    <div className="space-y-4">
      {latest ? (
        <>
          <Card>
            <p className="text-sm text-neutral-500">
              Peso oficial · {formatDay(latest.local_day)}
            </p>
            <p className="mt-1 text-4xl font-semibold tracking-tight">
              {formatKg(latest.weight_kg)}
            </p>
            <div className="mt-2 flex flex-wrap gap-2 text-xs">
              <span className="rounded-full bg-neutral-100 px-2.5 py-1 font-medium text-neutral-700">
                {sourceLabel(latest.source)}
              </span>
              <span className="rounded-full bg-neutral-100 px-2.5 py-1 font-medium text-neutral-700">
                {classificationLabel(latest.classification)}
              </span>
              <span className="rounded-full bg-neutral-100 px-2.5 py-1 font-medium text-neutral-700">
                {latest.impedance_ohm !== null
                  ? `Impedância ${latest.impedance_ohm} Ω`
                  : 'Impedância não medida'}
              </span>
            </div>
          </Card>

          <div className="grid grid-cols-2 gap-4">
            <Card title="Variação">
              {data?.weight_change_kg !== null && data?.weight_change_kg !== undefined ? (
                <>
                  <p className="text-xl font-semibold">{formatDelta(data.weight_change_kg)}</p>
                  <p className="mt-1 text-xs text-neutral-500">desde a oficial anterior</p>
                </>
              ) : (
                <p className="text-sm text-neutral-500">Só há uma oficial por enquanto.</p>
              )}
            </Card>
            <Card title="Média de 7 dias">
              {data && data.trailing_7d_average_kg !== null ? (
                <>
                  <p className="text-xl font-semibold">
                    {formatKg(data.trailing_7d_average_kg)}
                  </p>
                  <p className="mt-1 text-xs text-neutral-500">
                    baseada em {data.trailing_7d_days}{' '}
                    {data.trailing_7d_days === 1 ? 'dia' : 'dias'} com dados
                  </p>
                </>
              ) : (
                <p className="text-sm text-neutral-500">Sem dias suficientes.</p>
              )}
            </Card>
          </div>

          <Card title="Estimativas desta pesagem">
            <EstimateRow estimate={estimateByKey(latest.estimates, 'bmi')} />
            <EstimateRow estimate={estimateByKey(latest.estimates, 'ree')} />
            {experimental.map((e) => (
              <div key={e.metric_key}>
                <EstimateRow estimate={e} />
                <p className="text-right text-[11px] font-medium uppercase tracking-wide text-amber-700">
                  Experimental
                </p>
              </div>
            ))}
            <p className="mt-3 text-xs leading-relaxed text-neutral-400">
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
          <div className="flex items-center justify-between gap-4 text-sm">
            <span className="text-neutral-500">Coletor</span>
            <span className="flex items-center gap-2 font-medium">
              <span
                aria-hidden="true"
                className={`inline-block h-2.5 w-2.5 rounded-full ${
                  collector.state === 'scanning'
                    ? 'bg-emerald-500'
                    : collector.state === 'retrying'
                      ? 'bg-amber-500'
                      : 'bg-neutral-300'
                }`}
              />
              {collectorLabel(collector.state)}
            </span>
          </div>
          <div className="mt-2 flex items-center justify-between gap-4 text-sm">
            <span className="text-neutral-500">Última captura</span>
            <span className="font-medium">
              {collector.last_capture_at
                ? formatDateTimeTz(collector.last_capture_at)
                : '—'}
            </span>
          </div>
          {collector.error && (
            <p className="mt-2 text-xs text-amber-700">{collector.error}</p>
          )}
          <p className="mt-3 text-xs text-neutral-400">
            A balança não fica conectada continuamente: o coletor captura apenas
            durante uma pesagem.
          </p>
        </Card>
      )}
    </div>
  )
}
