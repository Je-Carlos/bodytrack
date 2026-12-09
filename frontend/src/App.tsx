import { lazy, Suspense, useCallback, useEffect, useState, type FormEvent } from 'react'
import { api, setUnauthorizedHandler, type CollectorStatus } from './api'
import Today from './Today'
import History from './History'
import Settings from './Settings'
import {
  Card,
  ErrorBox,
  Field,
  Loading,
  btnPrimary,
  collectorLabel,
  inputCls,
  type Section,
} from './ui'

// Recharts só baixa quando a aba Evolução abre.
const Evolution = lazy(() => import('./Evolution'))

type Phase = 'loading' | 'setup' | 'login' | 'app'

const SECTIONS: { id: Section; label: string }[] = [
  { id: 'today', label: 'Hoje' },
  { id: 'evolution', label: 'Evolução' },
  { id: 'history', label: 'Histórico' },
  { id: 'settings', label: 'Ajustes' },
]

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
    <main className="flex min-h-screen items-center bg-neutral-100 px-4 py-10">
      <div className="mx-auto w-full max-w-sm">
        <h1 className="mb-1 text-center text-2xl font-semibold tracking-tight">BodyTrack</h1>
        <p className="mb-6 text-center text-sm text-neutral-500">{subtitle}</p>
        <Card title={title}>
          <form onSubmit={onSubmit} className="space-y-4">
            {children}
            {error && <ErrorBox message={error} />}
            <button type="submit" disabled={busy} className={`${btnPrimary} w-full`}>
              {busy ? 'Aguarde…' : submitLabel}
            </button>
          </form>
        </Card>
      </div>
    </main>
  )
}

export default function App() {
  const [phase, setPhase] = useState<Phase>('loading')
  const [bootError, setBootError] = useState<string | null>(null)
  const [section, setSection] = useState<Section>('today')
  const [collector, setCollector] = useState<CollectorStatus | null>(null)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [authError, setAuthError] = useState<string | null>(null)

  // Qualquer 401 fora do fluxo de auth derruba para o login.
  useEffect(() => {
    setUnauthorizedHandler(() => {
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
        await api.setup(password)
        setPassword('')
        setConfirm('')
        setPhase('app')
      } catch (err) {
        setAuthError(err instanceof Error ? err.message : 'Erro ao definir a senha')
      } finally {
        setBusy(false)
      }
    },
    [password, confirm],
  )

  const handleLogin = useCallback(
    async (e: FormEvent) => {
      e.preventDefault()
      setAuthError(null)
      setBusy(true)
      try {
        await api.login(password)
        setPassword('')
        setPhase('app')
      } catch (err) {
        setAuthError(err instanceof Error ? err.message : 'Erro ao entrar')
      } finally {
        setBusy(false)
      }
    },
    [password],
  )

  if (phase === 'loading') {
    return (
      <main className="flex min-h-screen items-center justify-center bg-neutral-100">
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
        <Field label="Senha (mínimo 8 caracteres)" htmlFor="setup-password">
          <input
            id="setup-password"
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
        <Field label="Senha" htmlFor="login-password">
          <input
            id="login-password"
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
    <div className="min-h-screen bg-neutral-100 text-neutral-900">
      <header className="sticky top-0 z-10 border-b border-neutral-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex w-full max-w-3xl items-center justify-between gap-3 px-4 pb-2 pt-3">
          <h1 className="text-lg font-semibold tracking-tight">BodyTrack</h1>
          {collector && (
            <span className="flex items-center gap-2 text-xs text-neutral-600">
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
          )}
        </div>
        <nav aria-label="Seções" className="mx-auto flex w-full max-w-3xl px-2">
          {SECTIONS.map((s) => (
            <button
              key={s.id}
              type="button"
              aria-current={section === s.id ? 'page' : undefined}
              onClick={() => setSection(s.id)}
              className={`min-h-11 flex-1 border-b-2 px-2 text-sm font-medium transition ${
                section === s.id
                  ? 'border-neutral-900 text-neutral-900'
                  : 'border-transparent text-neutral-500 hover:text-neutral-800'
              }`}
            >
              {s.label}
            </button>
          ))}
        </nav>
      </header>

      <main className="mx-auto w-full max-w-3xl px-4 py-5">
        {section === 'today' && <Today onNavigate={setSection} />}
        {section === 'evolution' && (
          <Suspense fallback={<Loading label="Carregando a evolução…" />}>
            <Evolution />
          </Suspense>
        )}
        {section === 'history' && <History />}
        {section === 'settings' && (
          <Settings onLoggedOut={() => setPhase('login')} />
        )}
      </main>
    </div>
  )
}
