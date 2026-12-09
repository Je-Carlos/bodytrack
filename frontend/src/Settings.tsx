import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api, type CollectorStatus } from './api'
import {
  Card,
  ErrorBox,
  Field,
  Loading,
  btnDangerSmall,
  btnGhost,
  btnPrimary,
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

function SuccessMsg({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <p role="status" className="rounded-xl bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
      {message}
    </p>
  )
}

export default function Settings({
  onLoggedOut,
}: {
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

  // Balança
  const [address, setAddress] = useState('')
  const [label, setLabel] = useState('')
  const [serviceUuid, setServiceUuid] = useState('')
  const [enabled, setEnabled] = useState(true)
  const [deviceMsg, setDeviceMsg] = useState<string | null>(null)

  // Segurança
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [passwordMsg, setPasswordMsg] = useState<string | null>(null)
  const [passwordError, setPasswordError] = useState<string | null>(null)

  // Dados
  const [dataBusy, setDataBusy] = useState<string | null>(null)
  const [dataError, setDataError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [profile, device, status] = await Promise.all([
        api.profile(),
        api.device(),
        api.status(),
      ])
      setHeight(profile.height_cm !== null ? String(profile.height_cm) : '')
      setBirthDate(profile.birth_date ?? '')
      setSex(profile.sex_parameter ?? '')
      setTimezone(profile.timezone)
      setAddress(device.ble_address ?? '')
      setLabel(device.label ?? '')
      setServiceUuid(device.service_uuid)
      setEnabled(device.enabled)
      setCollector(status.collector)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao carregar os ajustes')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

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

  async function submitDevice(e: FormEvent) {
    e.preventDefault()
    setDeviceMsg(null)
    setError(null)
    try {
      await api.putDevice({
        ble_address: address.trim() || null,
        label: label.trim() || null,
        service_uuid: serviceUuid.trim() || undefined,
        enabled,
      })
      setDeviceMsg('Balança salva. Vale após reiniciar o backend.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao salvar a balança')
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
    <div className="space-y-4">
      {error && <ErrorBox message={error} onRetry={() => void load()} />}

      <Card title="Perfil">
        <form onSubmit={submitProfile} className="space-y-3">
          <Field label="Altura (cm)" htmlFor="profile-height">
            <input
              id="profile-height"
              className={inputCls}
              inputMode="decimal"
              placeholder="Ex.: 175"
              value={height}
              onChange={(e) => setHeight(e.target.value)}
            />
          </Field>
          <Field label="Data de nascimento" htmlFor="profile-birth">
            <input
              id="profile-birth"
              type="date"
              className={inputCls}
              value={birthDate}
              onChange={(e) => setBirthDate(e.target.value)}
            />
          </Field>
          <Field label="Parâmetro de sexo das equações" htmlFor="profile-sex">
            <select
              id="profile-sex"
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
        <form onSubmit={submitDevice} className="space-y-3">
          <Field
            label="Endereço Bluetooth (MAC)"
            htmlFor="device-address"
            hint="Ex.: AA:BB:CC:DD:EE:FF — sem endereço, nada é coletado."
          >
            <input
              id="device-address"
              className={`${inputCls} font-mono`}
              placeholder="AA:BB:CC:DD:EE:FF"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
            />
          </Field>
          <Field label="Rótulo" htmlFor="device-label">
            <input
              id="device-label"
              className={inputCls}
              placeholder="Ex.: Banheiro"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
            />
          </Field>
          <Field label="UUID do serviço" htmlFor="device-uuid">
            <input
              id="device-uuid"
              className={`${inputCls} font-mono text-xs`}
              value={serviceUuid}
              onChange={(e) => setServiceUuid(e.target.value)}
            />
          </Field>
          <label className="flex min-h-11 items-center gap-3 text-sm text-neutral-800">
            <input
              type="checkbox"
              className="h-5 w-5 accent-neutral-900"
              checked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
            />
            Coleta automática habilitada
          </label>
          <SuccessMsg message={deviceMsg} />
          <button type="submit" className={`${btnPrimary} w-full`}>
            Salvar balança
          </button>
        </form>
        {collector && (
          <p className="mt-3 text-xs text-neutral-500">
            Coletor agora: <strong>{collectorLabel(collector.state)}</strong>
            {collector.last_capture_at
              ? ` · última captura ${formatDateTimeTz(collector.last_capture_at)}`
              : ''}
          </p>
        )}
      </Card>

      <Card title="Segurança">
        <form onSubmit={submitPassword} className="space-y-3">
          <Field label="Senha atual" htmlFor="pw-current">
            <input
              id="pw-current"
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
          <button
            type="button"
            disabled={dataBusy !== null}
            className={`${btnGhost} w-full`}
            onClick={() => void runDownload('backup', () => api.downloadBackup())}
          >
            {dataBusy === 'backup' ? 'Preparando…' : 'Baixar backup do banco'}
          </button>
          {dataError && <ErrorBox message={dataError} />}
          <p className="text-xs leading-relaxed text-neutral-400">
            O backup inclui hash da senha e segredo de sessão: guarde-o como um
            documento sensível. Para restaurar: pare o backend, substitua o
            arquivo do banco e suba de novo.
          </p>
        </div>
      </Card>

      <Card title="Métricas experimentais">
        <p className="text-sm leading-relaxed text-neutral-600">
          A equação de Wu (gordura/massa livre de gordura) está desligada por
          padrão por não ter validação nesta balança. Ela só é calculada em
          registros novos quando o servidor é iniciado com{' '}
          <code className="font-mono text-xs">BODYTRACK_ENABLE_WU_EXPERIMENTAL=1</code> e,
          mesmo assim, aparece marcada como experimental.
        </p>
      </Card>
    </div>
  )
}
