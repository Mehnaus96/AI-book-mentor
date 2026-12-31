const TOKEN_KEY = 'bookmentor_access_token'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
}

export class ApiError extends Error {
  status: number
  code?: string
  constructor(message: string, status: number, code?: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

export async function apiRequest<T = any>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = getToken()
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> || {}),
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }

  const res = await fetch(`/api/v1${path}`, { ...options, headers })
  if (res.status === 204) return undefined as T

  let payload: any = null
  const text = await res.text()
  try {
    payload = text ? JSON.parse(text) : null
  } catch {
    payload = { detail: text || 'Unexpected server response' }
  }

  if (!res.ok) {
    const detail = payload?.detail
    if (detail && typeof detail === 'object' && detail.message) {
      throw new ApiError(detail.message, res.status, detail.code)
    }
    const msg = typeof detail === 'string' ? detail : Array.isArray(detail) ? detail[0]?.msg || 'Validation error' : `Request failed (${res.status})`
    throw new ApiError(msg, res.status)
  }
  return payload as T
}

export async function downloadAuthenticatedFile(path: string, filename: string) {
  const token = getToken()
  const res = await fetch(`/api/v1${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  })
  if (!res.ok) {
    throw new ApiError('Failed to download file.', res.status)
  }
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
