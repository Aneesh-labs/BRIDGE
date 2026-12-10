export interface HealthStatus {
  status: string
  app_name: string
  environment: string
  api_version: string
  timestamp: string
}

export function getApiBaseUrl(): string {
  return import.meta.env.VITE_API_BASE_URL || 'https://bridge-1-dsz5.onrender.com/api/v1'
}

export async function fetchHealth(): Promise<HealthStatus> {
  const response = await fetch(`${getApiBaseUrl()}/health`)
  if (!response.ok) {
    throw new Error(`Health check failed with HTTP ${response.status}`)
  }
  return (await response.json()) as HealthStatus
}
