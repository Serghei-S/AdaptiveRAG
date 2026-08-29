export type DependencyState = {
  status: 'up' | 'down'
  latency_ms: number
  detail?: string | null
}

export type ReadinessResponse = {
  status: 'ready' | 'degraded'
  timestamp: string
  dependencies: Record<string, DependencyState>
}

export type ResearchRequest = {
  question: string
  max_papers: number
  allow_cloud: boolean
}

export type ResearchResponse = {
  request_id: string
  status: 'scaffold' | 'processing' | 'completed' | 'failed'
  question: string
  answer: string | null
  sources: unknown[]
  evidence: unknown[]
  routing: {
    provider: 'ollama' | 'cloud' | null
    model: string | null
    reason: string
  }
  message: string
}

export type ModelTier = 'base' | 'large'

export type ModelCatalog = {
  roles: Array<{
    tier: ModelTier
    name: string
    installed: boolean
    active: boolean
  }>
  running: Array<{
    name: string
    size_bytes: number
    size_vram_bytes: number
    vram_percent: number
    processor: string
    context_length?: number | null
  }>
  policy: string
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const body = await response.text()
    throw new Error(body || `HTTP ${response.status}`)
  }
  return response.json() as Promise<T>
}

export async function getReadiness(): Promise<ReadinessResponse> {
  return parseResponse(await fetch('/api/v1/health/ready'))
}

export async function createResearchRequest(
  payload: ResearchRequest,
): Promise<ResearchResponse> {
  return parseResponse(
    await fetch('/api/v1/research', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  )
}

export async function getModels(): Promise<ModelCatalog> {
  return parseResponse(await fetch('/api/v1/models'))
}

export async function switchModel(tier: ModelTier): Promise<void> {
  await parseResponse(
    await fetch('/api/v1/models/switch', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tier }),
    }),
  )
}
