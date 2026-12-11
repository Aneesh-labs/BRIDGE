export interface HealthStatus {
  status: string
  app_name: string
  environment: string
  api_version: string
  timestamp: string
}

export interface ReadinessStatus {
  status: string
  database: string
  detail: string
  timestamp: string
}

export interface TokenResponse {
  access_token: string
  token_type: string
  user_id: string
  email: string
  display_name: string
}

export interface UserProfile {
  user_id: string
  email: string
  display_name: string
  account_status: string
}

export interface MaterialUploadResponse {
  source_id: string
  artifact_id: string
  original_filename: string
  processing_status: string
  segment_count: number
  warnings: string[]
}

export interface MaterialStatusResponse {
  source_id: string
  original_filename: string
  media_type: string
  file_size: number
  processing_status: string
  created_at: string
}

export interface ValidationDetail {
  loc: Array<string | number>
  msg: string
  type: string
}

interface BackendErrorPayload {
  error_code?: string
  message?: string
  detail?: string
  details?: ValidationDetail[] | Record<string, unknown>
}

export class ApiError extends Error {
  status: number
  errorCode: string
  fieldErrors: Record<string, string>

  constructor(
    message: string,
    status: number,
    errorCode = 'API_ERROR',
    fieldErrors: Record<string, string> = {},
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.errorCode = errorCode
    this.fieldErrors = fieldErrors
  }
}

let unauthorizedHandler: (() => void) | null = null

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler
}

export function getApiBaseUrl(): string {
  return import.meta.env.VITE_API_BASE_URL || 'https://bridge-1-dsz5.onrender.com/api/v1'
}

function extractFieldErrors(details: BackendErrorPayload['details']): Record<string, string> {
  if (!Array.isArray(details)) return {}
  const map: Record<string, string> = {}
  for (const item of details) {
    const field = item.loc?.[item.loc.length - 1]
    if (field !== undefined) {
      map[String(field)] = item.msg
    }
  }
  return map
}

async function requestJson<T>(
  path: string,
  options: RequestInit & { timeoutMs?: number; token?: string | null; skipUnauthorizedHook?: boolean } = {},
): Promise<T> {
  const { timeoutMs = 30000, token, skipUnauthorizedHook = false, headers, ...rest } = options
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), timeoutMs)

  const mergedHeaders = new Headers(headers)
  if (token) {
    mergedHeaders.set('Authorization', `Bearer ${token}`)
  }

  let response: Response
  try {
    response = await fetch(`${getApiBaseUrl()}${path}`, {
      ...rest,
      headers: mergedHeaders,
      signal: controller.signal,
    })
  } catch (err) {
    window.clearTimeout(timer)
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError('Request timed out. Please try again.', 408, 'REQUEST_TIMEOUT')
    }
    throw new ApiError('Network error: unable to reach BRIDGE backend.', 0, 'NETWORK_ERROR')
  }
  window.clearTimeout(timer)

  let payload: unknown = null
  try {
    payload = await response.json()
  } catch {
    payload = null
  }

  if (!response.ok) {
    const errBody = (payload && typeof payload === 'object' ? payload : {}) as BackendErrorPayload
    const message =
      errBody.message || errBody.detail || `Request failed with HTTP ${response.status}`
    const errorCode = errBody.error_code || `HTTP_${response.status}`
    const fieldErrors = extractFieldErrors(errBody.details)

    if (response.status === 401 && !skipUnauthorizedHook && unauthorizedHandler) {
      unauthorizedHandler()
    }
    throw new ApiError(message, response.status, errorCode, fieldErrors)
  }

  return payload as T
}

export async function fetchHealth(): Promise<HealthStatus> {
  return requestJson<HealthStatus>('/health', { skipUnauthorizedHook: true })
}

export async function fetchReadiness(): Promise<ReadinessStatus> {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), 15000)
  try {
    const response = await fetch(`${getApiBaseUrl()}/health/ready`, { signal: controller.signal })
    return (await response.json()) as ReadinessStatus
  } finally {
    window.clearTimeout(timer)
  }
}

export async function registerUser(
  email: string,
  displayName: string,
  password: string,
): Promise<TokenResponse> {
  return requestJson<TokenResponse>('/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, display_name: displayName, password }),
    skipUnauthorizedHook: true,
  })
}

export async function loginUser(email: string, password: string): Promise<TokenResponse> {
  return requestJson<TokenResponse>('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
    skipUnauthorizedHook: true,
  })
}

export async function fetchCurrentUser(token: string): Promise<UserProfile> {
  return requestJson<UserProfile>('/auth/me', { token })
}

export async function fetchMaterials(token: string): Promise<MaterialStatusResponse[]> {
  return requestJson<MaterialStatusResponse[]>('/materials', { token })
}

export async function uploadMaterial(file: File, token: string): Promise<MaterialUploadResponse> {
  const formData = new FormData()
  formData.append('file', file)
  return requestJson<MaterialUploadResponse>('/materials/upload', {
    method: 'POST',
    token,
    body: formData,
    timeoutMs: 60000,
  })
}

export async function fetchMaterialStatus(
  sourceId: string,
  token: string,
): Promise<MaterialStatusResponse> {
  return requestJson<MaterialStatusResponse>(`/materials/${encodeURIComponent(sourceId)}`, {
    token,
  })
}
