import type { ReactNode } from 'react'

export type Section = 'today' | 'evolution' | 'history' | 'settings'

export const btnPrimary =
  'inline-flex min-h-11 items-center justify-center rounded-xl bg-neutral-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-neutral-700 active:scale-[0.98] disabled:opacity-50'
export const btnGhost =
  'inline-flex min-h-11 items-center justify-center rounded-xl border border-neutral-300 bg-white px-4 py-2 text-sm font-medium text-neutral-800 transition hover:bg-neutral-100 active:scale-[0.98] disabled:opacity-50'
export const btnSmall =
  'inline-flex min-h-11 items-center justify-center rounded-lg border border-neutral-300 bg-white px-3 py-1.5 text-xs font-medium text-neutral-800 transition hover:bg-neutral-100 active:scale-[0.98] disabled:opacity-50'
export const btnDangerSmall =
  'inline-flex min-h-11 items-center justify-center rounded-lg border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-700 transition hover:bg-red-50 active:scale-[0.98] disabled:opacity-50'
export const inputCls =
  'min-h-11 w-full rounded-xl border border-neutral-300 bg-white px-3 py-2 text-sm text-neutral-900 outline-none focus:border-neutral-900 focus:ring-2 focus:ring-neutral-900/15'

export function Card({
  title,
  action,
  children,
}: {
  title?: string
  action?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="rounded-2xl border border-neutral-200 bg-white p-5 shadow-sm">
      {(title || action) && (
        <div className="mb-3 flex items-center justify-between gap-3">
          {title ? <h2 className="text-base font-semibold">{title}</h2> : <span />}
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

export function Loading({ label = 'Carregando…' }: { label?: string }) {
  return <p className="py-8 text-center text-sm text-neutral-500">{label}</p>
}

export function ErrorBox({
  message,
  onRetry,
}: {
  message: string
  onRetry?: () => void
}) {
  return (
    <div
      role="alert"
      className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"
    >
      <p>{message}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className={`${btnSmall} mt-3 bg-white`}>
          Tentar novamente
        </button>
      )}
    </div>
  )
}

export function EmptyState({
  title,
  text,
  action,
}: {
  title: string
  text?: string
  action?: ReactNode
}) {
  return (
    <div className="rounded-2xl border border-dashed border-neutral-300 bg-white p-6 text-center">
      <p className="font-medium text-neutral-800">{title}</p>
      {text && <p className="mt-1 text-sm text-neutral-500">{text}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function Field({
  label,
  htmlFor,
  children,
  hint,
}: {
  label: string
  htmlFor: string
  children: ReactNode
  hint?: string
}) {
  return (
    <div>
      <label htmlFor={htmlFor} className="mb-1 block text-sm font-medium text-neutral-700">
        {label}
      </label>
      {children}
      {hint && <p className="mt-1 text-xs text-neutral-500">{hint}</p>}
    </div>
  )
}

// -- formatação pt-BR ---------------------------------------------------------

const numberFmt = (digits: number) =>
  new Intl.NumberFormat('pt-BR', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })

export function formatKg(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return `${numberFmt(1).format(value)} kg`
}

export function formatDelta(value: number): string {
  const sign = value > 0 ? '+' : value < 0 ? '−' : ''
  return `${sign}${numberFmt(1).format(Math.abs(value))} kg`
}

export function formatEstimateValue(value: number | null, unit: string): string {
  if (value === null) return '—'
  if (unit === 'kcal/day') return `${numberFmt(0).format(value)} kcal/dia`
  if (unit === '%') return `${numberFmt(0).format(value)}%`
  if (unit === 'kg/m2') return `${numberFmt(1).format(value)} kg/m²`
  return `${numberFmt(1).format(value)} ${unit}`
}

export function formatDay(localDay: string): string {
  const [y, m, d] = localDay.split('-').map(Number)
  return new Intl.DateTimeFormat('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(Date.UTC(y, m - 1, d)))
}

export function formatShortDay(localDay: string): string {
  const [y, m, d] = localDay.split('-').map(Number)
  return new Intl.DateTimeFormat('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    timeZone: 'UTC',
  }).format(new Date(Date.UTC(y, m - 1, d)))
}

export function formatDateTimeTz(iso: string | null, timeZone?: string): string {
  if (!iso) return '—'
  try {
    return new Intl.DateTimeFormat('pt-BR', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      timeZone,
    }).format(new Date(iso))
  } catch {
    return formatDateTimeTz(iso)
  }
}

const REASON_LABELS: Record<string, string> = {
  missing_height: 'Altura não configurada no perfil',
  missing_birth_date: 'Data de nascimento não configurada no perfil',
  missing_sex_parameter: 'Parâmetro de sexo não configurado no perfil',
  missing_impedance: 'Impedância não medida nesta pesagem',
  out_of_domain: 'Fora da faixa de população da equação',
  invalid_result: 'Resultado fora do plausível para os dados',
  invalid_inputs: 'Dados de entrada inválidos',
  experimental_disabled: 'Métrica experimental desligada no servidor',
}

export function reasonLabel(reason: string | null): string {
  if (!reason) return ''
  return REASON_LABELS[reason] ?? reason
}

const METRIC_LABELS: Record<string, string> = {
  bmi: 'IMC',
  ree: 'Gasto energético de repouso',
  fat_free_mass_kg: 'Massa livre de gordura',
  fat_mass_kg: 'Massa gorda',
  body_fat_pct: 'Gordura corporal',
}

export function metricLabel(metricKey: string): string {
  return METRIC_LABELS[metricKey] ?? metricKey
}

export const COLLECTOR_LABELS: Record<string, string> = {
  not_configured: 'Não configurado',
  scanning: 'Procurando a balança',
  retrying: 'Reconectando',
  stopped: 'Parado',
}

export function collectorLabel(state: string): string {
  return COLLECTOR_LABELS[state] ?? state
}

export function sourceLabel(source: string): string {
  return source === 'ble' ? 'Automática' : 'Manual'
}

export function classificationLabel(classification: string): string {
  return classification === 'official' ? 'Oficial' : 'Avulsa'
}
