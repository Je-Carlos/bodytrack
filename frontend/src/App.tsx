import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useState,
  type FormEvent,
  type ReactElement,
} from 'react'
import { api, setUnauthorizedHandler, type AppUser, type CollectorStatus } from './api'
import Today from './Today'
import History from './History'
import Settings from './Settings'
import {
  BrandMark,
  Card,
  CollectorDot,
  ErrorBox,
  Field,
  IconEvolution,
  IconHistory,
  IconSettings,
  IconToday,
  Loading,
  btnPrimary,
  collectorLabel,
  inputCls,
  type Section,
} from './ui'

// Recharts só baixa quando a aba Evolução abre.
const Evolution = lazy(() => import('./Evolution'))

type Phase = 'loading' | 'setup' | 'login' | 'app'

const SECTIONS: { id: Section; label: string; hash: string; Icon: () => ReactElement }[] = [
  { id: 'today', label: 'Hoje', hash: '#hoje', Icon: IconToday },
  { id: 'evolution', label: 'Evolução', hash: '#evolucao', Icon: IconEvolution },
  { id: 'history', label: 'Histórico', hash: '#historico', Icon: IconHistory },
  { id: 'settings', label: 'Ajustes', hash: '#ajustes', Icon: IconSettings },
]

function sectionFromHash(): Section {
  const raw = window.location.hash.replace(/^#\/?/, '')
  return SECTIONS.find((s) => s.hash === `#${raw}`)?.id ?? 'today'
}

function hashFor(section: Section): string {
  return SECTIONS.find((s) => s.id === section)?.hash ?? '#hoje'
}

function AuthCard({
  title,
  subtitle,
  submitLabel,
  children,
  onSubmit,
  busy,
  error,
}: {
  title: string
  subtitle: string
  submitLabel: string
  children: React.ReactNode
  onSubmit: (e: FormEvent) => void
  busy: boolean
  error: string | null
}) {
  return (
    <main className="flex min-h-dvh items-center bg-canvas px-4 py-10 pt-[max(2.5rem,env(safe-area-inset-top))] text-ink">
      <div className="mx-auto w-full max-w-sm">
        <div className="mb-4 flex justify-center">
          <BrandMark className="h-14 w-14" />
        </div>
        <h1 className="mb-1 text-center text-2xl font-semibold tracking-tight">BodyTrack</h1>
        <p className="mb-6 text-center text-sm leading-relaxed text-muted">{subtitle}</p>
        <Card title={title}>
          <form onSubmit={onSubmit} className="space-y-4">
            {children}
            {error && <ErrorBox message={error} />}
            <button type="submit" disabled={busy} className={`${btnPrimary} w-full`}>
              {busy ? 'Aguarde…' : submitLabel}
            </button>
          </form>
        </Card>
        <p className="mt-4 text-center text-[13px] text-muted">
          Seus dados ficam no seu servidor, na sua rede.
        </p>
      </div>
    </main>
  )
}

export default function App() {
  const [phase, setPhase] = useState<Phase>('loading')
  const [bootError, setBootError] = useState<string | null>(null)
  const [section, setSection] = useState<Section>(() => sectionFromHash())
  const [collector, setCollector] = useState<CollectorStatus | null>(null)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [username, setUsername] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [currentUser, setCurrentUser] = useState<AppUser | null>(null)
  const [busy, setBusy] = useState(false)
  const [authError, setAuthError] = useState<string | null>(null)

  // Qualquer 401 fora do fluxo de auth derruba para o login.
  useEffect(() => {
    setUnauthorizedHandler(() => {
      setCurrentUser(null)
      setPhase((p) => (p === 'app' ? 'login' : p))
    })
    return () => setUnauthorizedHandler(null)
  }, [])

  useEffect(() => {
    let cancelled = false
    api
      .authStatus()
      .then((s) => {
        if (cancelled) return
        setCurrentUser(s.user)
        setPhase(!s.initialized ? 'setup' : s.authenticated ? 'app' : 'login')
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setBootError(
          err instanceof Error ? err.message : 'Não foi possível contatar o servidor.',
        )
        setPhase('login')
      })
    return () => {
      cancelled = true
    }
  }, [])

  // Polling leve do estado do coletor para o cabeçalho (15 s, como o status).
  useEffect(() => {
    if (phase !== 'app') return
    let cancelled = false
    async function loadStatus() {
      try {
        const s = await api.status()
        if (!cancelled) setCollector(s.collector)
      } catch {
        // servidor fora do ar: mantém o último estado conhecido
      }
    }
    void loadStatus()
    const id = setInterval(() => {
      void loadStatus()
    }, 15000)
    return () => {
      cancelled = true
      clearInterval(id)
    }
  }, [phase])

  // A URL (hash) é a fonte da seção: back/forward e deep-link funcionam.
  useEffect(() => {
    const onHash = () => setSection(sectionFromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  useEffect(() => {
    if (phase === 'app') window.scrollTo({ top: 0 })
  }, [section, phase])

  const navigate = useCallback((next: Section) => {
    const target = hashFor(next)
    if (window.location.hash === target) {
      setSection(next)
    } else {
      window.location.hash = target
    }
  }, [])

  const handleSetup = useCallback(
    async (e: FormEvent) => {
      e.preventDefault()
      setAuthError(null)
      if (password !== confirm) {
        setAuthError('As senhas não coincidem.')
        return
      }
      setBusy(true)
      try {
        const res = await api.setup(username.trim(), displayName.trim(), password)
        setCurrentUser(res.user)
        setPassword('')
        setConfirm('')
        setPhase('app')
      } catch (err) {
        setAuthError(err instanceof Error ? err.message : 'Erro ao definir a senha')
      } finally {
        setBusy(false)
      }
    },
    [username, displayName, password, confirm],
  )

  const handleLogin = useCallback(
    async (e: FormEvent) => {
      e.preventDefault()
      setAuthError(null)
      setBusy(true)
      try {
        const res = await api.login(username.trim(), password)
        setCurrentUser(res.user)
        setPassword('')
        setPhase('app')
      } catch (err) {
        setAuthError(err instanceof Error ? err.message : 'Erro ao entrar')
      } finally {
        setBusy(false)
      }
    },
    [username, password],
  )

  if (phase === 'loading') {
    return (
      <main className="flex min-h-dvh items-center justify-center bg-canvas">
        <Loading label="Abrindo o BodyTrack…" />
      </main>
    )
  }

  if (phase === 'setup') {
    return (
      <AuthCard
        title="Definir senha"
        subtitle="Esta é a primeira vez: proteja seus dados com uma senha local."
        submitLabel="Criar senha e entrar"
        onSubmit={handleSetup}
        busy={busy}
        error={authError}
      >
        <Field
          label="Usuário (login)"
          htmlFor="setup-username"
          hint="Letras minúsculas, números e _ . -"
        >
          <input
            id="setup-username"
            name="username"
            required
            autoComplete="username"
            spellCheck={false}
            className={inputCls}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
        </Field>
        <Field label="Nome de exibição" htmlFor="setup-display">
          <input
            id="setup-display"
            name="display_name"
            required
            autoComplete="name"
            className={inputCls}
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
          />
        </Field>
        <Field label="Senha (mínimo 8 caracteres)" htmlFor="setup-password">
          <input
            id="setup-password"
            name="password"
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
            className={inputCls}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        <Field label="Confirmar senha" htmlFor="setup-confirm">
          <input
            id="setup-confirm"
            name="confirm-password"
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
            className={inputCls}
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
          />
        </Field>
      </AuthCard>
    )
  }

  if (phase === 'login') {
    return (
      <AuthCard
        title="Entrar"
        subtitle="BodyTrack local — seus dados não saem da sua rede."
        submitLabel="Entrar"
        onSubmit={handleLogin}
        busy={busy}
        error={bootError ?? authError}
      >
        <Field label="Usuário" htmlFor="login-username">
          <input
            id="login-username"
            name="username"
            required
            autoComplete="username"
            spellCheck={false}
            className={inputCls}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
        </Field>
        <Field label="Senha" htmlFor="login-password">
          <input
            id="login-password"
            name="password"
            type="password"
            required
            autoComplete="current-password"
            className={inputCls}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
      </AuthCard>
    )
  }

  return (
    <div className="min-h-dvh bg-canvas font-sans text-ink">
      <a
        href="#conteudo"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-[10px] focus:bg-surface focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-ink"
      >
        Ir para o conteúdo
      </a>

      <div className="lg:grid lg:min-h-dvh lg:grid-cols-[224px_minmax(0,1fr)]">
        {/* Sidebar (desktop) */}
        <aside className="sticky top-0 hidden h-dvh flex-col border-r border-border bg-surface px-4 py-6 lg:flex">
          <div className="flex items-center gap-3 px-2">
            <BrandMark className="h-9 w-9" />
            <span className="text-lg font-semibold tracking-tight">BodyTrack</span>
          </div>
          <nav aria-label="Seções" className="mt-8 flex flex-col gap-1">
            {SECTIONS.map(({ id, label, hash, Icon }) => (
              <a
                key={id}
                href={hash}
                aria-current={section === id ? 'page' : undefined}
                className={`flex min-h-11 items-center gap-3 rounded-[10px] px-3 py-2 text-[15px] transition-[background-color,color] duration-150 ${
                  section === id
                    ? 'bg-surface-muted font-semibold text-ink'
                    : 'text-muted hover:bg-surface-muted/60 hover:text-ink'
                }`}
              >
                <Icon />
                {label}
              </a>
            ))}
          </nav>
          {currentUser && (
            <div className="mt-auto border-t border-border px-2 pt-4">
              <p className="truncate text-sm font-medium text-ink">
                {currentUser.display_name || currentUser.username}
                {currentUser.role === 'admin' && (
                  <span className="ml-2 rounded-full bg-primary/10 px-2 py-0.5 text-[11px] font-semibold text-primary">
                    Admin
                  </span>
                )}
              </p>
              <p className="mt-0.5 truncate text-[13px] text-muted">
                @{currentUser.username}
              </p>
            </div>
          )}
          {collector && (
            <div className="border-t border-border px-2 pt-4">
              <p className="text-[13px] font-medium text-muted">Coletor</p>
              <p className="mt-1 flex items-center gap-2 text-sm text-ink">
                <CollectorDot state={collector.state} />
                {collectorLabel(collector.state)}
              </p>
              {collector.last_capture_at && (
                <p className="mt-1 text-[13px] text-muted">
                  Última captura{' '}
                  {new Intl.DateTimeFormat('pt-BR', {
                    day: '2-digit',
                    month: '2-digit',
                    hour: '2-digit',
                    minute: '2-digit',
                  }).format(new Date(collector.last_capture_at))}
                </p>
              )}
            </div>
          )}
        </aside>

        <div className="min-w-0">
          {/* Header (mobile/tablet) */}
          <header className="sticky top-0 z-40 border-b border-border bg-surface/95 backdrop-blur lg:hidden">
            <div className="flex items-center justify-between gap-3 px-4 pb-2.5 pt-[max(0.75rem,env(safe-area-inset-top))]">
              <span className="flex items-center gap-2.5">
                <BrandMark className="h-8 w-8" />
                <span className="text-lg font-semibold tracking-tight">BodyTrack</span>
              </span>
              {currentUser && (
                <span className="min-w-0 truncate text-[13px] text-muted">
                  {currentUser.display_name || currentUser.username}
                </span>
              )}
              {collector && (
                <span className="flex min-w-0 items-center gap-2 text-[13px] text-muted">
                  <CollectorDot state={collector.state} />
                  <span className="truncate">{collectorLabel(collector.state)}</span>
                </span>
              )}
            </div>
          </header>

          <main
            id="conteudo"
            tabIndex={-1}
            className="mx-auto w-full max-w-[1200px] scroll-mt-24 px-4 py-5 pb-[calc(5.75rem+env(safe-area-inset-bottom))] outline-none sm:px-6 sm:py-7 lg:px-8 lg:py-8 lg:pb-8"
          >
            {section === 'today' && <Today onNavigate={navigate} />}
            {section === 'evolution' && (
              <Suspense fallback={<Loading label="Carregando a evolução…" />}>
                <Evolution />
              </Suspense>
            )}
            {section === 'history' && <History />}
            {section === 'settings' && currentUser && (
              <Settings
                currentUser={currentUser}
                onLoggedOut={() => {
                  setCurrentUser(null)
                  setPhase('login')
                }}
              />
            )}
          </main>
        </div>
      </div>

      {/* Bottom navigation (mobile/tablet) */}
      <nav
        aria-label="Seções"
        className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-surface pb-[env(safe-area-inset-bottom)] lg:hidden"
      >
        <div className="grid grid-cols-4">
          {SECTIONS.map(({ id, label, hash, Icon }) => (
            <a
              key={id}
              href={hash}
              aria-current={section === id ? 'page' : undefined}
              className={`flex min-h-[60px] flex-col items-center justify-center gap-1 py-2 text-xs transition-[color,background-color] duration-150 ${
                section === id
                  ? 'bg-surface-muted font-semibold text-primary'
                  : 'text-muted hover:text-ink active:bg-surface-muted/60'
              }`}
            >
              <Icon />
              {label}
            </a>
          ))}
        </div>
      </nav>
    </div>
  )
}
