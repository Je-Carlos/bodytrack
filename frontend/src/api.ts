export interface CollectorStatus {
  state: string
  last_capture_at: string | null
  error: string | null
}

export interface StatusResponse {
  status: string
  version: string
  test_mode: boolean
  collector: CollectorStatus
  server_time_utc: string
}

export interface AppUser {
  id: number
  username: string
  display_name: string | null
  role: string
  enabled: boolean
  created_at: string
  updated_at: string
}

export interface AuthStatus {
  initialized: boolean
  authenticated: boolean
  user: AppUser | null
}

export interface Estimate {
  metric_key: string
  model_id: string
  model_version: string
  value: number | null
  unit: string
  status: string
  reason: string | null
  inputs: Record<string, unknown>
}

export interface Measurement {
  id: string
  device_id: number | null
  session_id: string | null
  measured_at: string
  local_day: string
  timezone_at_capture: string
  weight_kg: number
  impedance_ohm: number | null
  source: string
  classification: string
  created_at: string
  updated_at: string
  estimates: Estimate[]
  raw_payload_hex?: string | null
  rssi_dbm?: number | null
}

export interface Dashboard {
  latest_official: Measurement | null
  previous_official: Measurement | null
  weight_change_kg: number | null
  trailing_7d_average_kg: number | null
  trailing_7d_days: number
  collector: CollectorStatus
}

export interface TrendDay {
  local_day: string
  weight_kg: number
  impedance_ohm: number | null
  trailing_7d_average_kg: number | null
  trailing_7d_days: number
}

export interface Trends {
  from: string
  to: string
  days: TrendDay[]
}

export interface Profile {
  id: number | null
  height_cm: number | null
  birth_date: string | null
  sex_parameter: string | null
  timezone: string
  created_at: string | null
  updated_at: string | null
}

export interface Device {
  id: number
  profile_id: number
  ble_address: string
  label: string | null
  service_uuid: string
  protocol: string
  enabled: boolean
  owner_username?: string | null
  owner_display_name?: string | null
  created_at: string
  updated_at: string
}

export interface DiscoveryCandidate {
  address: string
  name: string | null
  rssi_dbm: number | null
  last_seen_at: string
  stable_seen: boolean
}

export interface Discovery {
  active: boolean
  expires_at: string | null
  candidates: DiscoveryCandidate[]
}

export interface WuSetting {
  enabled: boolean
  source: 'saved' | 'environment'
  model: string
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

let unauthorizedHandler: (() => void) | null = null

export function setUnauthorizedHandler(fn: (() => void) | null): void {
  unauthorizedHandler = fn
}

async function errorMessage(res: Response): Promise<string> {
  try {
    const body = await res.json()
    const detail = body?.detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      return detail.map((d) => String(d?.msg ?? 'Dados inválidos')).join('; ')
    }
  } catch {
    // corpo não-JSON: cai para a mensagem genérica abaixo
  }
  return `Erro ${res.status} no servidor`
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  })
  if (res.status === 401 && !path.startsWith('/api/v1/auth')) {
    unauthorizedHandler?.()
  }
  if (!res.ok) {
    throw new ApiError(res.status, await errorMessage(res))
  }
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

function jsonInit(method: string, data: unknown): RequestInit {
  return { method, body: JSON.stringify(data) }
}

async function download(path: string, filename: string): Promise<void> {
  const res = await fetch(path, { credentials: 'same-origin' })
  if (res.status === 401) unauthorizedHandler?.()
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res))
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

export const api = {
  authStatus: () => request<AuthStatus>('/api/v1/auth/status'),
  setup: (username: string, displayName: string, password: string) =>
    request<AuthStatus>(
      '/api/v1/auth/setup',
      jsonInit('POST', { username, display_name: displayName || null, password }),
    ),
  login: (username: string, password: string) =>
    request<AuthStatus>(
      '/api/v1/auth/login',
      jsonInit('POST', { username, password }),
    ),
  logout: () => request<void>('/api/v1/auth/logout', { method: 'POST' }),
  changePassword: (currentPassword: string, newPassword: string) =>
    request<AuthStatus>(
      '/api/v1/auth/password',
      jsonInit('PUT', { current_password: currentPassword, new_password: newPassword }),
    ),

  status: () => request<StatusResponse>('/api/v1/status'),
  dashboard: () => request<Dashboard>('/api/v1/dashboard'),

  trends: (from: string, to: string) =>
    request<Trends>(`/api/v1/trends?from=${from}&to=${to}`),

  listMeasurements: (params: {
    limit?: number
    offset?: number
    classification?: string
    source?: string
  }) => {
    const qs = new URLSearchParams()
    if (params.limit) qs.set('limit', String(params.limit))
    if (params.offset) qs.set('offset', String(params.offset))
    if (params.classification) qs.set('classification', params.classification)
    if (params.source) qs.set('source', params.source)
    const suffix = qs.toString() ? `?${qs}` : ''
    return request<Measurement[]>(`/api/v1/measurements${suffix}`)
  },
  createManual: (data: {
    weight_kg: number
    impedance_ohm?: number | null
    measured_at?: string
    timezone?: string
    classification?: string
  }) => request<Measurement>('/api/v1/measurements', jsonInit('POST', data)),
  patchMeasurement: (id: string, data: Record<string, unknown>) =>
    request<Measurement>(`/api/v1/measurements/${id}`, jsonInit('PATCH', data)),
  deleteMeasurement: (id: string) =>
    request<void>(`/api/v1/measurements/${id}`, { method: 'DELETE' }),

  profile: () => request<Profile>('/api/v1/profile'),
  putProfile: (data: Partial<Profile>) =>
    request<Profile>('/api/v1/profile', jsonInit('PUT', data)),
  devices: () => request<Device[]>('/api/v1/devices'),
  createDevice: (data: {
    ble_address: string
    label?: string | null
    enabled?: boolean
    profile_id?: number
  }) => request<Device>('/api/v1/devices', jsonInit('POST', data)),
  updateDevice: (id: number, data: Partial<Device>) =>
    request<Device>(`/api/v1/devices/${id}`, jsonInit('PUT', data)),
  deleteDevice: (id: number) =>
    request<void>(`/api/v1/devices/${id}`, { method: 'DELETE' }),
  startDiscovery: () =>
    request<Discovery>('/api/v1/devices/discovery', { method: 'POST' }),
  getDiscovery: () => request<Discovery>('/api/v1/devices/discovery'),

  listUsers: () => request<AppUser[]>('/api/v1/users'),
  createUser: (data: {
    username: string
    display_name?: string | null
    password: string
  }) => request<AppUser>('/api/v1/users', jsonInit('POST', data)),
  updateUser: (id: number, data: { display_name?: string | null; enabled?: boolean }) =>
    request<AppUser>(`/api/v1/users/${id}`, jsonInit('PUT', data)),
  resetUserPassword: (id: number, newPassword: string) =>
    request<AppUser>(
      `/api/v1/users/${id}/password`,
      jsonInit('PUT', { new_password: newPassword }),
    ),

  wuSetting: () => request<WuSetting>('/api/v1/settings/wu'),
  putWuSetting: (enabled: boolean) =>
    request<WuSetting>('/api/v1/settings/wu', jsonInit('PUT', { enabled })),

  downloadExport: (format: 'csv' | 'json') =>
    download(`/api/v1/export?format=${format}`, `bodytrack-export.${format}`),
  downloadBackup: () => download('/api/v1/backup', 'bodytrack-backup.db'),
}
