import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { api, type Estimate, type Measurement } from './api'
import {
  Card,
  EmptyState,
  ErrorBox,
  Field,
  IconChevron,
  Loading,
  btnDangerSmall,
  btnGhost,
  btnPrimary,
  btnSmall,
  classificationLabel,
  formatDateTimeTz,
  formatEstimateValue,
  formatReadingKg,
  inputCls,
  metricLabel,
  reasonLabel,
  sourceLabel,
} from './ui'

const PAGE_SIZE = 50

type ClassFilter = '' | 'official' | 'extra'
type SourceFilter = '' | 'ble' | 'manual'

function pad(n: number): string {
  return String(n).padStart(2, '0')
}

function toLocalInput(iso: string): string {
  const d = new Date(iso)
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function nowLocalInput(): string {
  return toLocalInput(new Date().toISOString())
}

function Badge({ children, dark = false }: { children: ReactNode; dark?: boolean }) {
  return (
    <span
      className={`inline-block rounded-full px-2.5 py-1 text-xs font-medium ${
        dark
          ? 'bg-primary text-on-primary'
          : 'border border-border bg-surface-muted text-ink'
      }`}
    >
      {children}
    </span>
  )
}

function EstimateDetail({ estimate }: { estimate: Estimate }) {
  return (
    <div className="border-t border-border py-2.5 first:border-t-0">
      <div className="flex flex-col gap-0.5 sm:flex-row sm:items-baseline sm:justify-between sm:gap-3">
        <span className="min-w-0 text-sm text-ink">
          {metricLabel(estimate.metric_key)}{' '}
          <span className="text-[13px] text-muted">
            {estimate.model_id} {estimate.model_version}
          </span>
          {estimate.status === 'experimental' && (
            <span className="ml-1.5 inline-block rounded-md bg-warning/15 px-1.5 py-0.5 align-middle text-xs font-medium text-warning">
              Experimental
            </span>
          )}
        </span>
        {estimate.value !== null ? (
          <span className="shrink-0 text-sm font-semibold tabular-nums text-ink">
            {formatEstimateValue(estimate.value, estimate.unit)}
          </span>
        ) : (
          <span className="text-sm text-muted sm:shrink-0 sm:text-right">
            Indisponível
            <span className="block text-[13px] font-normal">
              {reasonLabel(estimate.reason)}
            </span>
          </span>
        )}
      </div>
      <details className="mt-1">
        <summary className="flex min-h-9 cursor-pointer items-center text-[13px] text-muted">
          Entradas usadas no cálculo
        </summary>
        <pre className="mt-1 overflow-x-auto rounded-[10px] border border-border bg-surface p-2.5 text-[11px] leading-relaxed text-muted">
          {JSON.stringify(estimate.inputs, null, 2)}
        </pre>
      </details>
    </div>
  )
}

function ManualEditForm({
  measurement,
  onDone,
  onCancel,
  setBusyAction,
}: {
  measurement: Measurement
  onDone: () => void
  onCancel: () => void
  setBusyAction: (busy: boolean) => void
}) {
  const [weight, setWeight] = useState(String(measurement.weight_kg))
  const [impedance, setImpedance] = useState(
    measurement.impedance_ohm !== null ? String(measurement.impedance_ohm) : '',
  )
  const [when, setWhen] = useState(toLocalInput(measurement.measured_at))
  const [error, setError] = useState<string | null>(null)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    const parsedWeight = Number(weight.replace(',', '.'))
    if (!Number.isFinite(parsedWeight) || parsedWeight <= 0) {
      setError('Informe um peso válido maior que zero.')
      return
    }
    setBusyAction(true)
    try {
      await api.patchMeasurement(measurement.id, {
        weight_kg: parsedWeight,
        impedance_ohm: impedance.trim() === '' ? null : Number(impedance),
        measured_at: when ? new Date(when).toISOString() : undefined,
      })
      onDone()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao salvar')
    } finally {
      setBusyAction(false)
    }
  }

  return (
    <form
      onSubmit={submit}
      className="mt-3 space-y-3 rounded-[10px] border border-border bg-canvas p-3 sm:p-4"
    >
      <Field label="Peso (kg)" htmlFor={`edit-weight-${measurement.id}`}>
        <input
          id={`edit-weight-${measurement.id}`}
          name="weight_kg"
          autoComplete="off"
          className={inputCls}
          inputMode="decimal"
          required
          value={weight}
          onChange={(e) => setWeight(e.target.value)}
        />
      </Field>
      <Field label="Impedância (Ω, opcional)" htmlFor={`edit-imp-${measurement.id}`}>
        <input
          id={`edit-imp-${measurement.id}`}
          name="impedance_ohm"
          autoComplete="off"
          className={inputCls}
          inputMode="numeric"
          value={impedance}
          onChange={(e) => setImpedance(e.target.value)}
        />
      </Field>
      <Field label="Data e hora" htmlFor={`edit-when-${measurement.id}`}>
        <input
          id={`edit-when-${measurement.id}`}
          name="measured_at"
          autoComplete="off"
          type="datetime-local"
          className={inputCls}
          value={when}
          onChange={(e) => setWhen(e.target.value)}
        />
      </Field>
      {error && <ErrorBox message={error} />}
      <div className="flex flex-wrap gap-2">
        <button type="submit" className={btnPrimary}>
          Salvar edição
        </button>
        <button type="button" className={btnGhost} onClick={onCancel}>
          Cancelar
        </button>
      </div>
    </form>
  )
}

export default function History() {
  const [items, setItems] = useState<Measurement[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [classFilter, setClassFilter] = useState<ClassFilter>('')
  const [sourceFilter, setSourceFilter] = useState<SourceFilter>('')
  const [hasMore, setHasMore] = useState(false)
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null)
  const [busyAction, setBusyAction] = useState(false)

  const [showForm, setShowForm] = useState(false)
  const [newWeight, setNewWeight] = useState('')
  const [newImpedance, setNewImpedance] = useState('')
  const [newWhen, setNewWhen] = useState(nowLocalInput)
  const [newClassification, setNewClassification] = useState('')
  const [formError, setFormError] = useState<string | null>(null)

  const fetchPage = useCallback(
    async (offset: number, append: boolean) => {
      const page = await api.listMeasurements({
        limit: PAGE_SIZE,
        offset,
        classification: classFilter || undefined,
        source: sourceFilter || undefined,
      })
      setItems((prev) => (append ? [...prev, ...page] : page))
      setHasMore(page.length === PAGE_SIZE)
      return page
    },
    [classFilter, sourceFilter],
  )

  const loadReset = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      await fetchPage(0, false)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao carregar o histórico')
    } finally {
      setLoading(false)
    }
  }, [fetchPage])

  useEffect(() => {
    void loadReset()
  }, [loadReset])

  async function runAction(fn: () => Promise<void>) {
    setActionError(null)
    setBusyAction(true)
    try {
      await fn()
      await loadReset()
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Erro na ação')
    } finally {
      setBusyAction(false)
    }
  }

  async function submitNew(e: FormEvent) {
    e.preventDefault()
    setFormError(null)
    const parsedWeight = Number(newWeight.replace(',', '.'))
    if (!Number.isFinite(parsedWeight) || parsedWeight <= 0) {
      setFormError('Informe um peso válido maior que zero.')
      return
    }
    setBusyAction(true)
    try {
      await api.createManual({
        weight_kg: parsedWeight,
        impedance_ohm: newImpedance.trim() === '' ? null : Number(newImpedance),
        measured_at: newWhen ? new Date(newWhen).toISOString() : undefined,
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
        classification: newClassification || undefined,
      })
      setShowForm(false)
      setNewWeight('')
      setNewImpedance('')
      setNewWhen(nowLocalInput())
      setNewClassification('')
      await loadReset()
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Erro ao registrar')
    } finally {
      setBusyAction(false)
    }
  }

  const classOptions: { id: ClassFilter; label: string }[] = [
    { id: '', label: 'Todas' },
    { id: 'official', label: 'Oficiais' },
    { id: 'extra', label: 'Avulsas' },
  ]

  return (
    <div className="space-y-4 sm:space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-[26px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
          Histórico
        </h1>
        <button
          type="button"
          className={btnPrimary}
          onClick={() => {
            setShowForm((v) => !v)
            setFormError(null)
          }}
        >
          {showForm ? 'Fechar formulário' : 'Novo registro'}
        </button>
      </div>

      {showForm && (
        <Card title="Registro manual">
          <form onSubmit={submitNew} className="space-y-3">
            <Field label="Peso (kg)" htmlFor="new-weight">
              <input
                id="new-weight"
                name="weight_kg"
                autoComplete="off"
                className={inputCls}
                inputMode="decimal"
                required
                placeholder="Ex.: 80,5…"
                value={newWeight}
                onChange={(e) => setNewWeight(e.target.value)}
              />
            </Field>
            <Field label="Impedância (Ω, opcional)" htmlFor="new-impedance">
              <input
                id="new-impedance"
                name="impedance_ohm"
                autoComplete="off"
                className={inputCls}
                inputMode="numeric"
                placeholder="Ex.: 410…"
                value={newImpedance}
                onChange={(e) => setNewImpedance(e.target.value)}
              />
            </Field>
            <Field label="Data e hora" htmlFor="new-when">
              <input
                id="new-when"
                name="measured_at"
                autoComplete="off"
                type="datetime-local"
                className={inputCls}
                value={newWhen}
                onChange={(e) => setNewWhen(e.target.value)}
              />
            </Field>
            <Field label="Classificação" htmlFor="new-classification">
              <select
                id="new-classification"
                name="classification"
                className={inputCls}
                value={newClassification}
                onChange={(e) => setNewClassification(e.target.value)}
              >
                <option value="">Automática (1ª do dia vira oficial)</option>
                <option value="official">Oficial</option>
                <option value="extra">Avulsa</option>
              </select>
            </Field>
            {formError && <ErrorBox message={formError} />}
            <button type="submit" disabled={busyAction} className={`${btnPrimary} w-full`}>
              {busyAction ? 'Salvando…' : 'Salvar registro'}
            </button>
          </form>
        </Card>
      )}

      <div className="flex flex-wrap items-end gap-3">
        <div role="group" aria-label="Classificação" className="flex flex-wrap gap-2">
          {classOptions.map((o) => (
            <button
              key={o.label}
              type="button"
              aria-pressed={classFilter === o.id}
              onClick={() => setClassFilter(o.id)}
              className={`min-h-11 rounded-full px-4 text-sm font-medium transition-[background-color,color,border-color,filter] duration-150 ${
                classFilter === o.id
                  ? 'bg-primary text-on-primary hover:brightness-110'
                  : 'border border-border bg-surface text-ink hover:bg-surface-muted'
              }`}
            >
              {o.label}
            </button>
          ))}
        </div>
        <div className="min-w-40 flex-1 sm:flex-none">
          <label htmlFor="source-filter" className="mb-1 block text-[13px] font-medium text-muted">
            Origem
          </label>
          <select
            id="source-filter"
            name="source"
            className={inputCls}
            value={sourceFilter}
            onChange={(e) => setSourceFilter(e.target.value as SourceFilter)}
          >
            <option value="">Todas</option>
            <option value="ble">Automáticas</option>
            <option value="manual">Manuais</option>
          </select>
        </div>
      </div>

      {actionError && <ErrorBox message={actionError} />}
      {loading && items.length === 0 && <Loading label="Carregando o histórico…" />}
      {error && items.length === 0 && (
        <ErrorBox message={error} onRetry={() => void loadReset()} />
      )}

      {!loading && !error && items.length === 0 && (
        <EmptyState
          title="Nada por aqui"
          text={
            classFilter || sourceFilter
              ? 'Nenhuma medição combina com os filtros.'
              : 'Suas pesagens aparecem aqui. Sem o coletor rodando, use “Novo registro”.'
          }
        />
      )}

      <div className="space-y-3">
        {items.map((m) => {
          const expanded = expandedId === m.id
          const bmi = m.estimates.find((e) => e.metric_key === 'bmi')
          return (
            <Card key={m.id}>
              <button
                type="button"
                aria-expanded={expanded}
                onClick={() => setExpandedId(expanded ? null : m.id)}
                className="w-full rounded-[10px] text-left"
              >
                <span className="grid items-center gap-x-4 gap-y-1.5 lg:grid-cols-[170px_230px_minmax(0,1fr)_28px]">
                  <span className="text-xl font-semibold tabular-nums text-ink">
                    {formatReadingKg(m.weight_kg)}
                  </span>
                  <span className="text-sm tabular-nums text-muted lg:text-[15px]">
                    {formatDateTimeTz(m.measured_at, m.timezone_at_capture)}
                  </span>
                  <span className="flex flex-wrap gap-1.5 lg:justify-self-end">
                    <Badge dark={m.classification === 'official'}>
                      {classificationLabel(m.classification)}
                    </Badge>
                    <Badge>{sourceLabel(m.source)}</Badge>
                    {m.impedance_ohm !== null && <Badge>{m.impedance_ohm} Ω</Badge>}
                    {bmi && bmi.value !== null && (
                      <Badge>IMC {formatEstimateValue(bmi.value, bmi.unit)}</Badge>
                    )}
                  </span>
                  <IconChevron
                    className={`hidden justify-self-end text-muted transition-transform duration-150 lg:block ${
                      expanded ? 'rotate-180' : ''
                    }`}
                  />
                </span>
              </button>

              {expanded && (
                <div className="mt-4">
                  <div className="rounded-[10px] border border-border bg-canvas p-3 sm:p-4">
                    <h3 className="mb-1 text-[15px] font-semibold text-ink">Estimativas</h3>
                    {m.estimates.length === 0 ? (
                      <p className="text-sm leading-relaxed text-muted">
                        Nenhuma estimativa gravada (medição anterior aos cálculos).
                      </p>
                    ) : (
                      m.estimates.map((e) => (
                        <EstimateDetail key={e.metric_key} estimate={e} />
                      ))
                    )}
                    <p className="mt-2 text-[13px] leading-relaxed text-muted">
                      Dia local {m.local_day} · fuso {m.timezone_at_capture}
                      {m.rssi_dbm != null ? ` · RSSI ${m.rssi_dbm} dBm` : ''}
                    </p>
                    {m.raw_payload_hex && (
                      <p className="mt-1 break-all font-mono text-[11px] leading-relaxed text-muted">
                        BLE {m.raw_payload_hex}
                      </p>
                    )}
                  </div>

                  {m.source === 'manual' && editingId === m.id ? (
                    <ManualEditForm
                      measurement={m}
                      setBusyAction={setBusyAction}
                      onCancel={() => setEditingId(null)}
                      onDone={() => {
                        setEditingId(null)
                        void loadReset()
                      }}
                    />
                  ) : (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {m.classification === 'extra' ? (
                        <button
                          type="button"
                          disabled={busyAction}
                          className={btnSmall}
                          onClick={() =>
                            void runAction(async () => {
                              await api.patchMeasurement(m.id, {
                                classification: 'official',
                              })
                            })
                          }
                        >
                          Tornar oficial
                        </button>
                      ) : (
                        <button
                          type="button"
                          disabled={busyAction}
                          className={btnSmall}
                          onClick={() =>
                            void runAction(async () => {
                              await api.patchMeasurement(m.id, {
                                classification: 'extra',
                              })
                            })
                          }
                        >
                          Tornar avulsa
                        </button>
                      )}
                      {m.source === 'manual' && (
                        <button
                          type="button"
                          disabled={busyAction}
                          className={btnSmall}
                          onClick={() => setEditingId(m.id)}
                        >
                          Editar
                        </button>
                      )}
                      {confirmDeleteId === m.id ? (
                        <>
                          <button
                            type="button"
                            disabled={busyAction}
                            className={`inline-flex min-h-11 items-center justify-center rounded-[10px] bg-danger px-3 py-1.5 text-sm font-medium text-on-danger transition-[filter,opacity] duration-150 hover:brightness-110 active:brightness-95 disabled:pointer-events-none disabled:opacity-50`}
                            onClick={() =>
                              void runAction(async () => {
                                await api.deleteMeasurement(m.id)
                                setConfirmDeleteId(null)
                                setExpandedId(null)
                              })
                            }
                          >
                            Confirmar exclusão
                          </button>
                          <button
                            type="button"
                            className={btnGhost}
                            onClick={() => setConfirmDeleteId(null)}
                          >
                            Cancelar
                          </button>
                        </>
                      ) : (
                        <button
                          type="button"
                          disabled={busyAction}
                          className={btnDangerSmall}
                          onClick={() => setConfirmDeleteId(m.id)}
                        >
                          Excluir
                        </button>
                      )}
                    </div>
                  )}

                  {m.source === 'ble' && (
                    <p className="mt-2 text-[13px] leading-relaxed text-muted">
                      Peso de medição automática é imutável; para corrigir, exclua e
                      registre manualmente.
                    </p>
                  )}
                </div>
              )}
            </Card>
          )
        })}
      </div>

      {hasMore && (
        <div className="text-center">
          <button
            type="button"
            disabled={busyAction || loading}
            className={btnGhost}
            onClick={() =>
              void runAction(async () => {
                await fetchPage(items.length, true)
              })
            }
          >
            Carregar mais
          </button>
        </div>
      )}
    </div>
  )
}
