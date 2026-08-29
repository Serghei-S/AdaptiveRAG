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
  model_tier: ResearchModelTier
}

export type ResearchModelTier = 'auto' | 'base' | 'large'

export type SourceReference = {
  citation: string
  arxiv_id: string
  title: string
  url: string
  pdf_url?: string | null
}

export type EvidenceReference = {
  citation: string
  chunk_id: string
  arxiv_id: string
  page?: number | null
  section?: string | null
  text: string
  score: number
}

export type ResearchResponse = {
  request_id: string
  status: 'scaffold' | 'processing' | 'completed' | 'failed'
  question: string
  answer: string | null
  sources: SourceReference[]
  evidence: EvidenceReference[]
  routing: {
    provider: 'ollama' | 'cloud' | null
    model: string | null
    reason: string
  }
  message: string
  citation_coverage: number
  duration_ms: number
}

export type CorpusStatus = {
  status: 'not_indexed' | 'partial' | 'ready' | 'unavailable'
  dataset_available: boolean
  dataset_chunks: number
  indexed_chunks: number
  collection: string
  embedding_model: string
  embedding_dimensions: number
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

export async function getCorpusStatus(): Promise<CorpusStatus> {
  return parseResponse(await fetch('/api/v1/corpus/status'))
}

export async function indexCorpus(recreate = false): Promise<CorpusStatus> {
  return parseResponse(
    await fetch('/api/v1/corpus/index', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ recreate }),
    }),
  )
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
