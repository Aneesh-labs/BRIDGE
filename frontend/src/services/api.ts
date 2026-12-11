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
  expires_in_minutes: number
}

export interface UserProfile {
  id: string
  email: string
  display_name: string
  status: string
}

export interface MaterialUploadResponse {
  source_id: string
  filename: string
  format: string
  size_bytes: number
  status: string
  ulr_concept_count: number
  ulr_chunk_count: number
}

export interface MaterialStatusResponse {
  source_id: string
  filename: string
  format: string
  status: string
  size_bytes: number
  sha256: string
}

export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export function getApiBaseUrl(): string {
  return import.meta.env.VITE_API_BASE_URL || 'https://bridge-1-dsz5.onrender.com/api/v1'
}

async function parseErrorMessage(response: Response, fallback: string): Promise<string> {
  try {
    const data = (await response.json()) as { detail?: string; message?: string }
    return data.detail || data.message || fallback
  } catch {
    return fallback
  }
}

export async function fetchHealth(): Promise<HealthStatus> {
  const response = await fetch(`${getApiBaseUrl()}/health`)
  if (!response.ok) {
    throw new ApiError(`Health check failed with HTTP ${response.status}`, response.status)
  }
  return (await response.json()) as HealthStatus
}

export async function fetchReadiness(): Promise<ReadinessStatus> {
  const response = await fetch(`${getApiBaseUrl()}/health/ready`)
  const data = (await response.json()) as ReadinessStatus
  return data
}

export async function registerUser(
  email: string,
  displayName: string,
  password: string,
): Promise<TokenResponse> {
  const response = await fetch(`${getApiBaseUrl()}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, display_name: displayName, password }),
  })
  if (!response.ok) {
    const msg = await parseErrorMessage(response, `Registration failed (HTTP ${response.status})`)
    throw new ApiError(msg, response.status)
  }
  return (await response.json()) as TokenResponse
}

export async function loginUser(email: string, password: string): Promise<TokenResponse> {
  const response = await fetch(`${getApiBaseUrl()}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  if (!response.ok) {
    const msg = await parseErrorMessage(response, `Sign in failed (HTTP ${response.status})`)
    throw new ApiError(msg, response.status)
  }
  return (await response.json()) as TokenResponse
}

export async function fetchCurrentUser(token: string): Promise<UserProfile> {
  const response = await fetch(`${getApiBaseUrl()}/auth/me`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  if (!response.ok) {
    const msg = await parseErrorMessage(response, `Unable to fetch profile (HTTP ${response.status})`)
    throw new ApiError(msg, response.status)
  }
  return (await response.json()) as UserProfile
}

export async function uploadMaterial(file: File, token: string): Promise<MaterialUploadResponse> {
  const formData = new FormData()
  formData.append('file', file)

  const response = await fetch(`${getApiBaseUrl()}/materials/upload`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: formData,
  })
  if (!response.ok) {
    const msg = await parseErrorMessage(response, `Upload failed (HTTP ${response.status})`)
    throw new ApiError(msg, response.status)
  }
  return (await response.json()) as MaterialUploadResponse
}

export async function fetchMaterialStatus(
  sourceId: string,
  token: string,
): Promise<MaterialStatusResponse> {
  const response = await fetch(`${getApiBaseUrl()}/materials/${encodeURIComponent(sourceId)}`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  if (!response.ok) {
    const msg = await parseErrorMessage(response, `Status check failed (HTTP ${response.status})`)
    throw new ApiError(msg, response.status)
  }
  return (await response.json()) as MaterialStatusResponse
}
