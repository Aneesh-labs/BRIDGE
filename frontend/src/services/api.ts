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

export interface ULRSummary {
  concept_count: number
  definition_count: number
  explanation_count: number
  equation_count: number
  example_count: number
  question_count: number
  relationship_count: number
  segment_count: number
}

export interface MaterialUploadResponse {
  source_id: string
  artifact_id: string
  original_filename: string
  processing_status: string
  segment_count: number
  warnings: string[]
  ulr_summary?: ULRSummary | null
}

export interface MaterialStatusResponse {
  source_id: string
  original_filename: string
  media_type: string
  file_size: number
  processing_status: string
  created_at: string
  ulr_summary?: ULRSummary | null
  analyzed?: boolean
  question_bank_count?: number
  formula_count?: number
  concept_count?: number
  bank_version?: number
  engine_version?: string | null
  difficulty_distribution?: Record<string, number>
  insufficient_valid_count?: boolean
  shortfall_reason?: string
}

export interface ULRKnowledgeOverview {
  source_count: number
  total_concepts: number
  total_definitions: number
  total_equations: number
  total_examples: number
  total_questions: number
  concepts: Array<{
    id: string
    title: string
    summary: string
    prerequisites?: string[]
    related_to?: string[]
    source_ref?: { filename?: string; page_number?: number }
  }>
  definitions: Array<{ id: string; term: string; statement: string; source_ref?: { filename?: string } }>
  equations: Array<{
    id: string
    name?: string
    expression: string
    variables?: string[]
    context: string
    source_ref?: { filename?: string }
  }>
  summaries?: Array<{
    source_id: string
    filename: string
    title: string
    central_idea: string
    chapter_overview: string
    key_takeaways: string[]
    exam_highlights: string[]
  }>
  explanations: Array<{ id: string; topic: string; body: string }>
  examples: Array<{ id: string; title: string; body: string }>
  relationships: Array<{ id: string; relationship_type: string; source_object_id: string; target_object_id: string }>
}

export interface LearningArtifactPayload {
  artifact_id: string
  artifact_type: string
  content: Record<string, unknown>
}

export interface QuizSubmitResponse {
  evaluation_id: string
  quiz_artifact_id: string
  total_score: number
  max_score: number
  accuracy_pct: number
  evaluated_at: string
  evaluations: Array<{
    question_id: string
    question_type: string
    is_correct: boolean
    score: number
    max_score: number
    grading_method: string
    feedback: string
  }>
}

export interface LearningHistoryResponse {
  total_artifacts: number
  practice_attempts: number
  average_accuracy_pct: number | null
  items: Array<{
    artifact_id: string
    artifact_type: string
    created_at: string
    content: Record<string, unknown>
  }>
}

export interface RevisionPlanResponse {
  plan_id: string
  exam_date: string
  hours_per_day: number
  rationale: string
  created_at: string
  tasks: Array<{
    scheduled_date: string
    concept: string
    estimated_minutes: number
    rationale: string
  }>
}

export interface AIStatusResponse {
  provider: string
  configured: boolean
  default_model: string | null
  timeout_seconds: number
  max_retries: number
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

const FRIENDLY_ERROR_MESSAGES: Record<string, string> = {
  FILE_TOO_LARGE: 'This file exceeds the maximum upload size limit (20 MB).',
  STORAGE_QUOTA_EXCEEDED: 'Your storage quota is full. Delete unused materials to free up space.',
  UNSUPPORTED_MEDIA_TYPE: 'Unsupported file type. Please upload PDF, DOCX, TXT, Markdown, PNG, JPEG, or WEBP.',
  INVALID_MIME_TYPE: 'The file MIME type does not match its extension.',
  INVALID_FILE_SIGNATURE: 'The uploaded file appears corrupted or does not match its file type.',
  INVALID_FILE_ENCODING: 'Text and Markdown files must be valid UTF-8.',
  EMPTY_FILE: 'The uploaded file is empty.',
  POSTGRES_STORAGE_REQUIRED: 'File storage is temporarily unavailable. Please try again later.',
  STORAGE_SESSION_REQUIRED: 'File storage is temporarily unavailable. Please try again later.',
  STORAGE_OBJECT_NOT_FOUND: 'The original source file could not be found in storage.',
  CHECKSUM_MISMATCH: 'File integrity verification failed (checksum mismatch). Please re-upload the file.',
}

export async function requestJson<T>(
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
    const errorCode = errBody.error_code || `HTTP_${response.status}`
    const message =
      FRIENDLY_ERROR_MESSAGES[errorCode] ||
      errBody.message ||
      errBody.detail ||
      `Request failed with HTTP ${response.status}`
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

export interface StorageUsageResponse {
  used_bytes: number
  limit_bytes: number
  remaining_bytes: number
  max_upload_bytes: number
}

export async function fetchStorageUsage(token: string): Promise<StorageUsageResponse> {
  return requestJson<StorageUsageResponse>('/materials/storage-usage', { token })
}

export async function downloadMaterial(sourceId: string, token: string): Promise<Blob> {
  const response = await fetch(`${getApiBaseUrl()}/materials/${encodeURIComponent(sourceId)}/download`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  if (!response.ok) {
    throw new ApiError(
      FRIENDLY_ERROR_MESSAGES.STORAGE_OBJECT_NOT_FOUND,
      response.status,
      'STORAGE_OBJECT_NOT_FOUND',
    )
  }
  return response.blob()
}

export async function deleteMaterial(sourceId: string, token: string): Promise<void> {
  const response = await fetch(`${getApiBaseUrl()}/materials/${encodeURIComponent(sourceId)}`, {
    method: 'DELETE',
    headers: { Authorization: `Bearer ${token}` },
  })
  if (!response.ok) {
    throw new ApiError(`Delete failed (HTTP ${response.status})`, response.status)
  }
}

export async function fetchULRKnowledge(token: string, query = ''): Promise<ULRKnowledgeOverview> {
  const qs = query.trim() ? `?q=${encodeURIComponent(query.trim())}` : ''
  return requestJson<ULRKnowledgeOverview>(`/ulr/concepts${qs}`, { token })
}

export async function generateExplanation(
  token: string,
  payload: { topic: string; depth?: string; style?: string; include_derivation?: boolean },
): Promise<LearningArtifactPayload> {
  return requestJson<LearningArtifactPayload>('/learn/explain', {
    method: 'POST',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    timeoutMs: 60000,
  })
}

export async function generateDefinition(
  token: string,
  payload: { term: string; formal?: boolean },
): Promise<LearningArtifactPayload> {
  return requestJson<LearningArtifactPayload>('/learn/define', {
    method: 'POST',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    timeoutMs: 60000,
  })
}

export async function generateQuiz(
  token: string,
  payload: { topic: string; count?: number; difficulty?: string },
): Promise<LearningArtifactPayload> {
  return requestJson<LearningArtifactPayload>('/learn/quiz', {
    method: 'POST',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    timeoutMs: 60000,
  })
}

export async function submitQuizAnswers(
  token: string,
  quizArtifactId: string,
  answers: Record<string, string>,
): Promise<QuizSubmitResponse> {
  return requestJson<QuizSubmitResponse>(`/learn/quiz/${encodeURIComponent(quizArtifactId)}/submit`, {
    method: 'POST',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ answers }),
  })
}

export async function fetchLearningHistory(token: string): Promise<LearningHistoryResponse> {
  return requestJson<LearningHistoryResponse>('/learn/history', { token })
}

export async function createRevisionPlan(
  token: string,
  payload: { exam_date: string; hours_per_day: number; concepts?: string[] },
): Promise<RevisionPlanResponse> {
  return requestJson<RevisionPlanResponse>('/revision/plan', {
    method: 'POST',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export async function fetchRevisionPlans(token: string): Promise<RevisionPlanResponse[]> {
  return requestJson<RevisionPlanResponse[]>('/revision/plans', { token })
}

export async function fetchAIStatus(): Promise<AIStatusResponse> {
  return requestJson<AIStatusResponse>('/ai/status', { skipUnauthorizedHook: true })
}

export async function analyzeMaterialNotes(
  token: string,
  sourceId: string,
): Promise<LearningArtifactPayload> {
  return requestJson<LearningArtifactPayload>('/learn/analyze-notes', {
    method: 'POST',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ source_id: sourceId }),
    timeoutMs: 60000,
  })
}

export async function analyzeMaterialSections(
  token: string,
  sourceId: string,
  maxSections = 6,
): Promise<LearningArtifactPayload> {
  return requestJson<LearningArtifactPayload>('/learn/analyze-sections', {
    method: 'POST',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ source_id: sourceId, max_sections: maxSections }),
    timeoutMs: 60000,
  })
}

export async function fetchMaterialULR(
  token: string,
  sourceId: string,
): Promise<{ source_id: string; original_filename: string; processing_status: string; summary: ULRSummary; ulr: Record<string, unknown> }> {
  return requestJson(`/materials/${encodeURIComponent(sourceId)}/ulr`, { token })
}

export async function startPracticeSession(
  token: string,
  payload: { source_ids: string[]; count: number },
): Promise<LearningArtifactPayload> {
  return requestJson<LearningArtifactPayload>('/learn/practice/session', {
    method: 'POST',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export interface AnalysisJobItem {
  job_id: string
  source_id: string
  operation_type: string
  status: 'QUEUED' | 'DISPATCHING' | 'RUNNING' | 'PARTIAL' | 'RETRYING' | 'COMPLETED' | 'FAILED' | 'CANCELLED' | string
  current_stage: string
  progress_count: number
  total_units: number
  coverage_manifest: {
    total_sections?: number
    processed_sections?: number
    failed_sections?: number
    coverage_status?: string
  }
  result_artifacts: {
    summary_artifact_id?: string
    knowledge_artifact_id?: string
    quiz_bank_artifact_id?: string
    question_count?: number
    formula_count?: number
    concept_count?: number
  }
  error_category: string | null
  safe_error_message: string | null
  retry_count: number
  created_at: string
  updated_at: string
  completed_at: string | null
}

export async function startAnalysisJob(
  token: string,
  sourceId: string,
  forceRegenerate = false,
): Promise<AnalysisJobItem> {
  return requestJson<AnalysisJobItem>('/learn/analysis-jobs', {
    method: 'POST',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ source_id: sourceId, force_regenerate: forceRegenerate }),
  })
}

export async function listAnalysisJobs(
  token: string,
  sourceId?: string,
): Promise<AnalysisJobItem[]> {
  const q = sourceId ? `?source_id=${encodeURIComponent(sourceId)}` : ''
  return requestJson<AnalysisJobItem[]>(`/learn/analysis-jobs${q}`, { token })
}

export async function getAnalysisJob(token: string, jobId: string): Promise<AnalysisJobItem> {
  return requestJson<AnalysisJobItem>(`/learn/analysis-jobs/${encodeURIComponent(jobId)}`, { token })
}

export async function retryAnalysisJob(token: string, jobId: string): Promise<AnalysisJobItem> {
  return requestJson<AnalysisJobItem>(`/learn/analysis-jobs/${encodeURIComponent(jobId)}/retry`, {
    method: 'POST',
    token,
  })
}

export async function cancelAnalysisJob(token: string, jobId: string): Promise<AnalysisJobItem> {
  return requestJson<AnalysisJobItem>(`/learn/analysis-jobs/${encodeURIComponent(jobId)}/cancel`, {
    method: 'POST',
    token,
  })
}
