import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  api,
  type AppUser,
  type CollectorStatus,
  type Device,
  type DiscoveryCandidate,
} from './api'
import {
  Card,
  CollectorDot,
  ErrorBox,
  Field,
  Loading,
  btnDangerSmall,
  btnGhost,
  btnPrimary,
  btnSmall,
  collectorLabel,
  formatDateTimeTz,
  inputCls,
} from './ui'

const TIMEZONES = [
  'America/Sao_Paulo',
  'America/Manaus',
  'America/Recife',
  'America/New_York',
  'America/Los_Angeles',
  'Europe/Lisbon',
  'Europe/London',
  'UTC',
]

function ToggleSwitch({
  checked,
  onToggle,
  disabled,
  label,
}: {
  checked: boolean
  onToggle: () => void
  disabled?: boolean
  label: string
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={onToggle}
      className="flex min-h-11 min-w-11 shrink-0 items-center justify-center disabled:opacity-50"
    >
      <span
        aria-hidden="true"
        className={`relative block h-8 w-14 rounded-full transition ${
          checked ? 'bg-primary' : 'bg-neutral-300'
        }`}
      >
        <span
          className={`absolute left-1 top-1 h-6 w-6 rounded-full bg-white shadow transition-transform ${
            checked ? 'translate-x-6' : 'translate-x-0'
          }`}
        />
      </span>
    </button>
  )
}

function SuccessMsg({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <p
      role="status"
      className="rounded-[10px] border border-primary/35 bg-primary/10 px-3 py-2 text-sm leading-relaxed text-ink"
    >
      {message}
    </p>
  )
}

export default function Settings({
  currentUser,
  onLoggedOut,
}: {
  currentUser: AppUser
  onLoggedOut: () => void
}) {
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [collector, setCollector] = useState<CollectorStatus | null>(null)

  // Perfil
  const [height, setHeight] = useState('')
  const [birthDate, setBirthDate] = useState('')
  const [sex, setSex] = useState('')
  const [timezone, setTimezone] = useState('America/Sao_Paulo')
  const [profileMsg, setProfileMsg] = useState<string | null>(null)
  const [profileSaving, setProfileSaving] = useState(false)

  // Balanças (do usuário; admin vê todas)
  const [devices, setDevices] = useState<Device[]>([])
  const [newLabel, setNewLabel] = useState('')
  const [newAddress, setNewAddress] = useState('')
  const [deviceMsg, setDeviceMsg] = useState<string | null>(null)
  const [deviceError, setDeviceError] = useState<string | null>(null)
  const [deviceBusy, setDeviceBusy] = useState(false)
  const [confirmDeleteDeviceId, setConfirmDeleteDeviceId] = useState<number | null>(null)
  const [discoveryActive, setDiscoveryActive] = useState(false)
  const [candidates, setCandidates] = useState<DiscoveryCandidate[]>([])

  // Usuários (somente admin)
  const [users, setUsers] = useState<AppUser[]>([])
  const [newUsername, setNewUsername] = useState('')
  const [newDisplayName, setNewDisplayName] = useState('')
  const [newUserPassword, setNewUserPassword] = useState('')
  const [userMsg, setUserMsg] = useState<string | null>(null)
  const [userError, setUserError] = useState<string | null>(null)
  const [userBusy, setUserBusy] = useState(false)
  const [resetForId, setResetForId] = useState<number | null>(null)
  const [resetPassword, setResetPassword] = useState('')

  // Segurança
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [passwordMsg, setPasswordMsg] = useState<string | null>(null)
  const [passwordError, setPasswordError] = useState<string | null>(null)

  // Dados
  const [dataBusy, setDataBusy] = useState<string | null>(null)
  const [dataError, setDataError] = useState<string | null>(null)

  // Métrica experimental Wu
  const [wuEnabled, setWuEnabled] = useState(false)
  const [wuSource, setWuSource] = useState<'saved' | 'environment'>('environment')
  const [wuBusy, setWuBusy] = useState(false)
  const [wuMsg, setWuMsg] = useState<string | null>(null)
  const [wuError, setWuError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [profile, deviceList, status, wu] = await Promise.all([
        api.profile(),
        api.devices(),
        api.status(),
        api.wuSetting(),
      ])
      setDevices(deviceList)
      if (currentUser.role === 'admin') {
        setUsers(await api.listUsers())
      }
      setHeight(profile.height_cm !== null ? String(profile.height_cm) : '')
      setBirthDate(profile.birth_date ?? '')
      setSex(profile.sex_parameter ?? '')
      setTimezone(profile.timezone)
      setWuEnabled(wu.enabled)
      setWuSource(wu.source)
      setCollector(status.collector)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao carregar os ajustes')
    } finally {
      setLoading(false)
    }
  }, [currentUser.role])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (!discoveryActive) return
    let cancelled = false
    const id = setInterval(() => {
      api
        .getDiscovery()
        .then((snap) => {
          if (cancelled) return
          setCandidates(snap.candidates)
          setDiscoveryActive(snap.active)
        })
        .catch(() => undefined)
    }, 2000)
    return () => {
      cancelled = true
      clearInterval(id)
    }
  }, [discoveryActive])

  async function submitProfile(e: FormEvent) {
    e.preventDefault()
    setProfileMsg(null)
    setError(null)
    setProfileSaving(true)
    try {
      const parsedHeight = height.trim() === '' ? null : Number(height.replace(',', '.'))
      if (parsedHeight !== null && (!Number.isFinite(parsedHeight) || parsedHeight <= 0)) {
        setError('Informe uma altura válida maior que zero.')
        return
      }
      await api.putProfile({
        height_cm: parsedHeight,
        birth_date: birthDate || null,
        sex_parameter: sex || null,
        timezone: timezone.trim() || undefined,
      })
      setProfileMsg('Perfil salvo. Isso não recalcula medições já registradas.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao salvar o perfil')
    } finally {
      setProfileSaving(false)
    }
  }

  async function reloadDevices() {
    setDevices(await api.devices())
  }

  async function submitDevice(e: FormEvent) {
    e.preventDefault()
    setDeviceMsg(null)
    setDeviceError(null)
    setDeviceBusy(true)
    try {
      await api.createDevice({
        ble_address: newAddress.trim().toUpperCase(),
        label: newLabel.trim() || null,
        enabled: true,
      })
      setNewAddress('')
      setNewLabel('')
      setDiscoveryActive(false)
      await reloadDevices()
      setDeviceMsg('Balança cadastrada e já está escaneando — sem reiniciar.')
    } catch (err) {
      setDeviceError(err instanceof Error ? err.message : 'Erro ao cadastrar a balança')
    } finally {
      setDeviceBusy(false)
    }
  }

  async function toggleDevice(device: Device) {
    setDeviceMsg(null)
    setDeviceError(null)
    setDeviceBusy(true)
    try {
      await api.updateDevice(device.id, { enabled: !device.enabled })
      await reloadDevices()
    } catch (err) {
      setDeviceError(err instanceof Error ? err.message : 'Erro ao alternar a balança')
    } finally {
      setDeviceBusy(false)
    }
  }

  async function removeDevice(device: Device) {
    setDeviceMsg(null)
    setDeviceError(null)
    setDeviceBusy(true)
    try {
      await api.deleteDevice(device.id)
      setConfirmDeleteDeviceId(null)
      await reloadDevices()
      setDeviceMsg('Balança removida.')
    } catch (err) {
      setDeviceError(err instanceof Error ? err.message : 'Erro ao remover a balança')
    } finally {
      setDeviceBusy(false)
    }
  }

  async function startDiscovery() {
    setDeviceError(null)
    setDeviceMsg(null)
    setDeviceBusy(true)
    try {
      const snap = await api.startDiscovery()
      setDiscoveryActive(snap.active)
      setCandidates(snap.candidates)
    } catch (err) {
      setDeviceError(err instanceof Error ? err.message : 'Erro ao iniciar a busca')
    } finally {
      setDeviceBusy(false)
    }
  }

  function selectCandidate(candidate: DiscoveryCandidate) {
    setNewAddress(candidate.address)
    if (!newLabel.trim()) {
      setNewLabel(candidate.name || 'Balança')
    }
  }

  async function submitCreateUser(e: FormEvent) {
    e.preventDefault()
    setUserMsg(null)
    setUserError(null)
    setUserBusy(true)
    try {
      await api.createUser({
        username: newUsername.trim(),
        display_name: newDisplayName.trim() || null,
        password: newUserPassword,
      })
      const createdUsername = newUsername.trim()
      setNewUsername('')
      setNewDisplayName('')
      setNewUserPassword('')
      setUsers(await api.listUsers())
      setUserMsg(`Usuário ${createdUsername} criado.`)
    } catch (err) {
      setUserError(err instanceof Error ? err.message : 'Erro ao criar o usuário')
    } finally {
      setUserBusy(false)
    }
  }

  async function toggleUserEnabled(user: AppUser) {
    setUserMsg(null)
    setUserError(null)
    setUserBusy(true)
    try {
      await api.updateUser(user.id, { enabled: !user.enabled })
      setUsers(await api.listUsers())
    } catch (err) {
      setUserError(err instanceof Error ? err.message : 'Erro ao atualizar o usuário')
    } finally {
      setUserBusy(false)
    }
  }

  async function submitResetPassword(userId: number) {
    setUserMsg(null)
    setUserError(null)
    setUserBusy(true)
    try {
      await api.resetUserPassword(userId, resetPassword)
      setResetForId(null)
      setResetPassword('')
      setUserMsg('Senha redefinida — as sessões desse usuário foram encerradas.')
    } catch (err) {
      setUserError(err instanceof Error ? err.message : 'Erro ao redefinir a senha')
    } finally {
      setUserBusy(false)
    }
  }

  async function submitPassword(e: FormEvent) {
    e.preventDefault()
    setPasswordMsg(null)
    setPasswordError(null)
    if (newPassword !== confirmPassword) {
      setPasswordError('A nova senha e a confirmação não coincidem.')
      return
    }
    try {
      await api.changePassword(currentPassword, newPassword)
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      setPasswordMsg('Senha trocada. Outras sessões foram encerradas.')
    } catch (err) {
      setPasswordError(err instanceof Error ? err.message : 'Erro ao trocar a senha')
    }
  }

  async function toggleWu() {
    setWuError(null)
    setWuMsg(null)
    setWuBusy(true)
    try {
      const res = await api.putWuSetting(!wuEnabled)
      setWuEnabled(res.enabled)
      setWuSource(res.source)
      setWuMsg(
        res.enabled
          ? 'Wu ativado — vale para registros novos, sem reiniciar o servidor.'
          : 'Wu desativado — vale para registros novos, sem reiniciar o servidor.',
      )
    } catch (err) {
      setWuError(err instanceof Error ? err.message : 'Erro ao alternar a métrica')
    } finally {
      setWuBusy(false)
    }
  }

  async function runDownload(kind: string, fn: () => Promise<void>) {
    setDataError(null)
    setDataBusy(kind)
    try {
      await fn()
    } catch (err) {
      setDataError(err instanceof Error ? err.message : 'Erro no download')
    } finally {
      setDataBusy(null)
    }
  }

  if (loading) return <Loading label="Carregando os ajustes…" />

  return (
    <div className="space-y-4 sm:space-y-6">
      <header>
        <h1 className="text-[26px] font-semibold leading-tight tracking-tight text-ink sm:text-[32px]">
          Ajustes
        </h1>
        <p className="mt-1 text-sm text-muted">
          Perfil, balança, segurança e seus dados — tudo fica neste dispositivo.
        </p>
      </header>

      {error && <ErrorBox message={error} onRetry={() => void load()} />}

      <div className="grid items-start gap-4 sm:gap-6 lg:grid-cols-2">
      <Card title="Perfil">
        <form onSubmit={submitProfile} className="space-y-3">
          <Field label="Altura (cm)" htmlFor="profile-height">
            <input
              id="profile-height"
              name="height_cm"
              autoComplete="off"
              className={inputCls}
              inputMode="decimal"
              placeholder="Ex.: 175…"
              value={height}
              onChange={(e) => setHeight(e.target.value)}
            />
          </Field>
          <Field label="Data de nascimento" htmlFor="profile-birth">
            <input
              id="profile-birth"
              name="birth_date"
              autoComplete="off"
              type="date"
              className={inputCls}
              value={birthDate}
              onChange={(e) => setBirthDate(e.target.value)}
            />
          </Field>
          <Field label="Parâmetro de sexo das equações" htmlFor="profile-sex">
            <select
              id="profile-sex"
              name="sex_parameter"
              className={inputCls}
              value={sex}
              onChange={(e) => setSex(e.target.value)}
            >
              <option value="">Não informar</option>
              <option value="male">Masculino</option>
              <option value="female">Feminino</option>
            </select>
          </Field>
          <Field
            label="Fuso horário"
            htmlFor="profile-timezone"
            hint="Usado para definir o dia local de cada pesagem."
          >
            <input
              id="profile-timezone"
              name="timezone"
              autoComplete="off"
              spellCheck={false}
              className={inputCls}
              list="timezones"
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
            />
            <datalist id="timezones">
              {TIMEZONES.map((tz) => (
                <option key={tz} value={tz} />
              ))}
            </datalist>
          </Field>
          <SuccessMsg message={profileMsg} />
          <button type="submit" disabled={profileSaving} className={`${btnPrimary} w-full`}>
            {profileSaving ? 'Salvando…' : 'Salvar perfil'}
          </button>
        </form>
      </Card>

      <Card title="Balança">
        {devices.length === 0 ? (
          <p className="mb-4 text-sm leading-relaxed text-muted">
            Nenhuma balança cadastrada ainda. Encontre a sua na busca abaixo
            ou digite o endereço manualmente.
          </p>
        ) : (
          <ul className="mb-4 space-y-3">
            {devices.map((d) => (
              <li key={d.id} className="rounded-[10px] border border-border p-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-ink">
                      {d.label || 'Balança'}
                      {currentUser.role === 'admin' && d.owner_username && (
                        <span className="ml-1 font-normal text-muted">
                          · @{d.owner_display_name || d.owner_username}
                        </span>
                      )}
                    </p>
                    <p className="break-all font-mono text-xs text-muted">{d.ble_address}</p>
                    <p className="mt-0.5 text-xs text-muted">
                      {d.enabled ? 'Coleta ativa' : 'Desativada'} · {d.protocol}
                    </p>
                  </div>
                  <ToggleSwitch
                    checked={d.enabled}
                    disabled={deviceBusy}
                    label={`Ativar ou desativar ${d.label || 'balança'}`}
                    onToggle={() => void toggleDevice(d)}
                  />
                </div>
                {confirmDeleteDeviceId === d.id ? (
                  <div className="mt-2 flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={deviceBusy}
                      className="inline-flex min-h-11 items-center justify-center rounded-[10px] bg-red-700 px-3 py-1.5 text-xs font-medium text-white transition hover:bg-red-800 active:scale-[0.98] disabled:opacity-50"
                      onClick={() => void removeDevice(d)}
                    >
                      Confirmar remoção
                    </button>
                    <button
                      type="button"
                      className={btnGhost}
                      onClick={() => setConfirmDeleteDeviceId(null)}
                    >
                      Cancelar
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    disabled={deviceBusy}
                    className={`${btnDangerSmall} mt-2`}
                    onClick={() => setConfirmDeleteDeviceId(d.id)}
                  >
                    Remover
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}

        {deviceError && (
          <div className="mb-3">
            <ErrorBox message={deviceError} />
          </div>
        )}
        <SuccessMsg message={deviceMsg} />

        <div className="mb-4 mt-3 space-y-2 rounded-[10px] bg-surface-muted/60 p-3">
          <p className="text-sm font-medium text-ink">Não sabe o endereço?</p>
          <p className="text-[13px] leading-relaxed text-muted">
            Toque em procurar, suba descalço na balança e selecione ela abaixo.
          </p>
          <button
            type="button"
            disabled={deviceBusy}
            className={btnGhost}
            onClick={() => void startDiscovery()}
          >
            {discoveryActive ? 'Procurando… (suba na balança)' : 'Procurar balança'}
          </button>
          {discoveryActive && candidates.length === 0 && (
            <p className="text-[13px] text-muted">
              Nenhuma balança ouvida ainda — suba nela e aguarde alguns segundos.
            </p>
          )}
          {candidates.map((c) => (
            <button
              key={c.address}
              type="button"
              onClick={() => selectCandidate(c)}
              className="flex min-h-11 w-full flex-wrap items-center gap-2 rounded-[10px] border border-border bg-surface px-3 py-2 text-left text-sm text-ink transition hover:bg-surface-muted active:scale-[0.99]"
            >
              <span className="font-medium">{c.name || 'Balança'}</span>
              <span className="break-all font-mono text-xs text-muted">{c.address}</span>
              <span className="text-xs text-muted">RSSI {c.rssi_dbm ?? '—'} dBm</span>
              {c.stable_seen && (
                <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[11px] font-medium text-primary">
                  estável detectado
                </span>
              )}
            </button>
          ))}
        </div>

        <form onSubmit={submitDevice} className="space-y-3">
          <Field label="Rótulo" htmlFor="device-label">
            <input
              id="device-label"
              name="label"
              autoComplete="off"
              className={inputCls}
              placeholder="Ex.: Banheiro…"
              value={newLabel}
              onChange={(e) => setNewLabel(e.target.value)}
            />
          </Field>
          <Field
            label="Endereço Bluetooth (MAC)"
            htmlFor="device-address"
            hint="Ex.: AA:BB:CC:DD:EE:FF — cada balança fica vinculada ao seu usuário."
          >
            <input
              id="device-address"
              name="ble_address"
              required
              autoComplete="off"
              spellCheck={false}
              className={`${inputCls} font-mono`}
              placeholder="AA:BB:CC:DD:EE:FF…"
              value={newAddress}
              onChange={(e) => setNewAddress(e.target.value)}
            />
          </Field>
          <button type="submit" disabled={deviceBusy} className={`${btnPrimary} w-full`}>
            {deviceBusy ? 'Cadastrando…' : 'Cadastrar balança'}
          </button>
        </form>
        {collector && (
          <p className="mt-3 flex flex-wrap items-center gap-2 text-[13px] leading-relaxed text-muted">
            <CollectorDot state={collector.state} />
            <span>
              Coletor agora:{' '}
              <strong className="text-ink">{collectorLabel(collector.state)}</strong>
            </span>
            {collector.last_capture_at
              ? ` · última captura ${formatDateTimeTz(collector.last_capture_at)}`
              : ''}
          </p>
        )}
      </Card>

      {currentUser.role === 'admin' && (
        <Card title="Usuários">
          <p className="mb-3 text-sm leading-relaxed text-muted">
            Contas desta instalação. Você é administrador: pode criar
            usuários, redefinir senhas e ativar/desativar contas.
          </p>
          <ul className="mb-4 space-y-3">
            {users.map((u) => (
              <li key={u.id} className="rounded-[10px] border border-border p-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-ink">
                      {u.display_name || u.username}
                      <span className="ml-1 font-normal text-muted">@{u.username}</span>
                      {u.role === 'admin' && (
                        <span className="ml-2 rounded-full bg-primary/10 px-2 py-0.5 text-[11px] font-semibold text-primary">
                          Admin
                        </span>
                      )}
                    </p>
                    <p className="mt-0.5 text-xs text-muted">
                      {u.enabled ? 'Ativa' : 'Desativada'} · desde{' '}
                      {formatDateTimeTz(u.created_at)}
                    </p>
                  </div>
                  {u.id !== currentUser.id && (
                    <ToggleSwitch
                      checked={u.enabled}
                      disabled={userBusy}
                      label={`Ativar ou desativar ${u.username}`}
                      onToggle={() => void toggleUserEnabled(u)}
                    />
                  )}
                </div>
                {resetForId === u.id ? (
                  <form
                    className="mt-2 space-y-2"
                    onSubmit={(e) => {
                      e.preventDefault()
                      void submitResetPassword(u.id)
                    }}
                  >
                    <Field label="Nova senha temporária (mínimo 8)" htmlFor={`reset-${u.id}`}>
                      <input
                        id={`reset-${u.id}`}
                        type="password"
                        required
                        minLength={8}
                        autoComplete="new-password"
                        className={inputCls}
                        value={resetPassword}
                        onChange={(e) => setResetPassword(e.target.value)}
                      />
                    </Field>
                    <div className="flex gap-2">
                      <button type="submit" disabled={userBusy} className={btnPrimary}>
                        Redefinir senha
                      </button>
                      <button
                        type="button"
                        className={btnGhost}
                        onClick={() => {
                          setResetForId(null)
                          setResetPassword('')
                        }}
                      >
                        Cancelar
                      </button>
                    </div>
                  </form>
                ) : (
                  <button
                    type="button"
                    disabled={userBusy}
                    className={`${btnSmall} mt-2`}
                    onClick={() => setResetForId(u.id)}
                  >
                    Redefinir senha
                  </button>
                )}
              </li>
            ))}
          </ul>
          {userError && (
            <div className="mb-3">
              <ErrorBox message={userError} />
            </div>
          )}
          <SuccessMsg message={userMsg} />
          <form onSubmit={submitCreateUser} className="mt-3 space-y-3 border-t border-border pt-4">
            <p className="text-sm font-medium text-ink">Novo usuário</p>
            <Field label="Usuário (login)" htmlFor="new-username">
              <input
                id="new-username"
                name="username"
                required
                autoComplete="off"
                spellCheck={false}
                className={inputCls}
                value={newUsername}
                onChange={(e) => setNewUsername(e.target.value)}
              />
            </Field>
            <Field label="Nome de exibição" htmlFor="new-display">
              <input
                id="new-display"
                name="display_name"
                autoComplete="off"
                className={inputCls}
                value={newDisplayName}
                onChange={(e) => setNewDisplayName(e.target.value)}
              />
            </Field>
            <Field label="Senha temporária (mínimo 8)" htmlFor="new-user-password">
              <input
                id="new-user-password"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                className={inputCls}
                value={newUserPassword}
                onChange={(e) => setNewUserPassword(e.target.value)}
              />
            </Field>
            <button type="submit" disabled={userBusy} className={`${btnPrimary} w-full`}>
              {userBusy ? 'Criando…' : 'Criar usuário'}
            </button>
          </form>
        </Card>
      )}

      <Card title="Segurança">
        <form onSubmit={submitPassword} className="space-y-3">
          <Field label="Senha atual" htmlFor="pw-current">
            <input
              id="pw-current"
              name="current-password"
              type="password"
              required
              autoComplete="current-password"
              className={inputCls}
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
            />
          </Field>
          <Field label="Nova senha (mínimo 8)" htmlFor="pw-new">
            <input
              id="pw-new"
              name="new-password"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              className={inputCls}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
            />
          </Field>
          <Field label="Confirmar nova senha" htmlFor="pw-confirm">
            <input
              id="pw-confirm"
              name="confirm-new-password"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              className={inputCls}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
            />
          </Field>
          {passwordError && <ErrorBox message={passwordError} />}
          <SuccessMsg message={passwordMsg} />
          <button type="submit" className={`${btnGhost} w-full`}>
            Trocar senha
          </button>
        </form>
        <button
          type="button"
          className={`${btnDangerSmall} mt-3 w-full`}
          onClick={() => {
            void api
              .logout()
              .catch(() => undefined)
              .finally(() => onLoggedOut())
          }}
        >
          Sair deste dispositivo
        </button>
      </Card>

      <Card title="Seus dados">
        <div className="space-y-2">
          <button
            type="button"
            disabled={dataBusy !== null}
            className={`${btnGhost} w-full`}
            onClick={() => void runDownload('csv', () => api.downloadExport('csv'))}
          >
            {dataBusy === 'csv' ? 'Preparando…' : 'Exportar CSV'}
          </button>
          <button
            type="button"
            disabled={dataBusy !== null}
            className={`${btnGhost} w-full`}
            onClick={() => void runDownload('json', () => api.downloadExport('json'))}
          >
            {dataBusy === 'json' ? 'Preparando…' : 'Exportar JSON'}
          </button>
          {currentUser.role === 'admin' ? (
            <button
              type="button"
              disabled={dataBusy !== null}
              className={`${btnGhost} w-full`}
              onClick={() => void runDownload('backup', () => api.downloadBackup())}
            >
              {dataBusy === 'backup' ? 'Preparando…' : 'Baixar backup do banco'}
            </button>
          ) : (
            <p className="text-[13px] leading-relaxed text-muted">
              O backup completo do banco (todos os usuários) só pode ser
              baixado pelo administrador.
            </p>
          )}
          {dataError && <ErrorBox message={dataError} />}
          <p className="text-[13px] leading-relaxed text-muted">
            O backup inclui hash da senha e segredo de sessão: guarde-o como um
            documento sensível. Para restaurar: pare o backend, substitua o
            arquivo do banco e suba de novo.
          </p>
        </div>
      </Card>

      <Card title="Métricas experimentais" className="lg:col-span-2">
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="text-sm font-medium text-ink">
              Equação de Wu (experimental)
            </p>
            <p className="mt-0.5 text-[13px] leading-relaxed text-muted">
              {wuEnabled ? 'Ativada' : 'Desativada'} ·{' '}
              {wuSource === 'saved'
                ? 'preferência salva nesta tela'
                : 'veio da variável de ambiente do servidor'}
            </p>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={wuEnabled}
            aria-label="Ativar ou desativar a métrica experimental Wu"
            disabled={wuBusy}
            onClick={() => void toggleWu()}
            className="flex min-h-11 min-w-11 shrink-0 items-center justify-center disabled:opacity-50"
          >
            <span
              aria-hidden="true"
              className={`relative block h-8 w-14 rounded-full transition ${
                wuEnabled ? 'bg-primary' : 'bg-neutral-300'
              }`}
            >
              <span
                className={`absolute left-1 top-1 h-6 w-6 rounded-full bg-white shadow transition-transform ${
                  wuEnabled ? 'translate-x-6' : 'translate-x-0'
                }`}
              />
            </span>
          </button>
        </div>
        {wuError && (
          <div className="mt-3">
            <ErrorBox message={wuError} />
          </div>
        )}
        <div className="mt-3">
          <SuccessMsg message={wuMsg} />
        </div>
        <p className="mt-3 text-sm leading-relaxed text-muted">
          Gordura corporal e massa livre de gordura por bioimpedância — sem
          validação clínica nem compatibilidade elétrica comprovada nesta
          balança, e massa livre de gordura não é músculo. Alternar aqui
          vale na hora para registros novos (e edições de manuais), sem
          reiniciar o servidor; o que já foi gravado não é recalculado.
        </p>
      </Card>
      </div>
    </div>
  )
}
