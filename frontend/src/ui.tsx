import type { ReactNode } from 'react'

export type Section = 'today' | 'evolution' | 'history' | 'settings'

const BTN_BASE =
  'inline-flex min-h-11 items-center justify-center gap-2 rounded-[10px] px-4 py-2 text-sm font-medium transition-[background-color,color,border-color,filter,opacity] duration-150 disabled:pointer-events-none disabled:opacity-50'

export const btnPrimary = `${BTN_BASE} bg-primary text-on-primary hover:brightness-110 active:brightness-95`
export const btnGhost = `${BTN_BASE} border border-border bg-surface text-ink hover:bg-surface-muted active:bg-surface-muted`
export const btnSmall =
  'inline-flex min-h-11 items-center justify-center gap-1.5 rounded-[10px] border border-border bg-surface px-3 py-1.5 text-sm font-medium text-ink transition-[background-color,color,border-color,filter,opacity] duration-150 hover:bg-surface-muted active:bg-surface-muted disabled:pointer-events-none disabled:opacity-50'
export const btnDangerSmall =
  'inline-flex min-h-11 items-center justify-center gap-1.5 rounded-[10px] border border-danger/50 bg-surface px-3 py-1.5 text-sm font-medium text-danger transition-[background-color,color,border-color,filter,opacity] duration-150 hover:bg-danger/10 active:bg-danger/10 disabled:pointer-events-none disabled:opacity-50'

export const inputCls =
  'min-h-11 w-full rounded-[10px] border border-border bg-surface px-3 py-2 text-base text-ink outline-none transition-[border-color,background-color] duration-150 focus:border-primary focus:ring-2 focus:ring-primary/25'

export function Card({
  title,
  action,
  className = '',
  children,
}: {
  title?: string
  action?: ReactNode
  className?: string
  children: ReactNode
}) {
  return (
    <section
      className={`rounded-2xl border border-border bg-surface p-4 text-ink sm:p-5 ${className}`}
    >
      {(title || action) && (
        <div className="mb-3 flex items-center justify-between gap-3">
          {title ? <h2 className="text-lg font-semibold tracking-tight">{title}</h2> : <span />}
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

export function Loading({ label = 'Carregando…' }: { label?: string }) {
  return (
    <p role="status" className="flex items-center justify-center gap-2.5 py-10 text-sm text-muted">
      <span
        aria-hidden="true"
        className="inline-block h-2 w-2 animate-pulse rounded-full bg-primary"
      />
      {label}
    </p>
  )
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
      className="rounded-2xl border border-danger/40 bg-danger/10 p-4 text-sm text-ink"
    >
      <p>
        <span className="font-semibold text-danger">Algo não carregou. </span>
        {message}
      </p>
      {onRetry && (
        <button type="button" onClick={onRetry} className={`${btnSmall} mt-3`}>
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
    <div className="rounded-2xl border border-dashed border-border bg-surface p-6 text-center">
      <p className="font-medium text-ink">{title}</p>
      {text && <p className="mx-auto mt-1 max-w-md text-sm leading-relaxed text-muted">{text}</p>}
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
      <label htmlFor={htmlFor} className="mb-1 block text-sm font-medium text-ink">
        {label}
      </label>
      {children}
      {hint && <p className="mt-1 text-[13px] leading-relaxed text-muted">{hint}</p>}
    </div>
  )
}

// -- marca e ícones (SVG inline, traço 1.75–2px) -------------------------------

export function BrandMark({ className = 'h-10 w-10' }: { className?: string }) {
  return (
    <svg viewBox="0 0 48 48" className={className} aria-hidden="true" focusable="false">
      <rect width="48" height="48" rx="11" fill="var(--hero)" />
      <rect x="12" y="24" width="5.5" height="12" rx="2.75" fill="var(--accent)" />
      <rect x="21.25" y="18" width="5.5" height="18" rx="2.75" fill="var(--accent)" />
      <rect x="30.5" y="11" width="5.5" height="25" rx="2.75" fill="var(--accent)" />
      <rect x="9" y="38.5" width="30" height="3.5" rx="1.75" fill="var(--hero-ink)" />
    </svg>
  )
}

function NavStrokeIcon({ children }: { children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className="h-[22px] w-[22px] shrink-0"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {children}
    </svg>
  )
}

export function IconToday() {
  return (
    <NavStrokeIcon>
      <circle cx="12" cy="12" r="3.5" />
      <path d="M12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4" />
    </NavStrokeIcon>
  )
}

export function IconEvolution() {
  return (
    <NavStrokeIcon>
      <path d="M4 4v15.5h16" />
      <path d="M7.5 14.5l3.5-4 3 2.5 4.5-6" />
    </NavStrokeIcon>
  )
}

export function IconHistory() {
  return (
    <NavStrokeIcon>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7.5V12l3 2.5" />
    </NavStrokeIcon>
  )
}

export function IconSettings() {
  return (
    <NavStrokeIcon>
      <path d="M4 7.5h16M4 12h16M4 16.5h16" />
      <circle cx="9" cy="7.5" r="2" fill="var(--surface)" />
      <circle cx="15" cy="12" r="2" fill="var(--surface)" />
      <circle cx="7.5" cy="16.5" r="2" fill="var(--surface)" />
    </NavStrokeIcon>
  )
}

export function IconChevron({ className = '' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={`h-5 w-5 shrink-0 ${className}`}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M6 9.5l6 6 6-6" />
    </svg>
  )
}

export function IconArrowRight() {
  return (
    <svg
      viewBox="0 0 24 24"
      className="h-[18px] w-[18px] shrink-0"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M4 12h15M13.5 6l6 6-6 6" />
    </svg>
  )
}

export function CollectorDot({ state }: { state: string }) {
  return (
    <span
      aria-hidden="true"
      className={`inline-block h-2.5 w-2.5 shrink-0 rounded-full ${
        state === 'scanning'
          ? 'bg-primary'
          : state === 'retrying'
            ? 'bg-warning'
            : 'bg-muted/60'
      }`}
    />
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

/** Leitura da balança: exata até a resolução do protocolo (0,005 kg), sem inventar zeros. */
export function formatReadingNumber(value: number): string {
  return new Intl.NumberFormat('pt-BR', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 3,
  }).format(value)
}

export function formatReadingKg(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return `${formatReadingNumber(value)} kg`
}

export function formatDelta(value: number): string {
  const sign = value > 0 ? '+' : value < 0 ? '−' : ''
  const abs = new Intl.NumberFormat('pt-BR', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 3,
  }).format(Math.abs(value))
  return `${sign}${abs} kg`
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

export function collectorHint(state: string): string {
  switch (state) {
    case 'scanning':
      return 'Procurando a balança — a captura acontece durante a pesagem.'
    case 'retrying':
      return 'Tentando retomar a procura pela balança. O histórico continua consultável.'
    case 'stopped':
      return 'A procura pela balança está parada no servidor.'
    case 'not_configured':
      return 'Configure o endereço da balança em Ajustes para capturar automaticamente.'
    default:
      return ''
  }
}

export function sourceLabel(source: string): string {
  return source === 'ble' ? 'Automática' : 'Manual'
}

export function classificationLabel(classification: string): string {
  return classification === 'official' ? 'Oficial' : 'Avulsa'
}
