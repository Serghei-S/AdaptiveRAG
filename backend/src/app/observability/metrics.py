from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS = Counter(
    "adaptive_rag_http_requests_total",
    "HTTP requests handled by the backend.",
    ("method", "route", "status"),
)
HTTP_DURATION = Histogram(
    "adaptive_rag_http_request_duration_seconds",
    "HTTP request duration.",
    ("method", "route"),
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 15, 30, 60, 180),
)
DEPENDENCY_UP = Gauge(
    "adaptive_rag_dependency_up",
    "Whether a backend dependency is reachable.",
    ("dependency",),
)
RESEARCH_REQUESTS = Counter(
    "adaptive_rag_research_requests_total",
    "Research requests by result and model tier.",
    ("status", "tier"),
)
RAG_STAGE_DURATION = Histogram(
    "adaptive_rag_stage_duration_seconds",
    "Duration of retrieval-augmented generation stages.",
    ("stage",),
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 180, 600),
)
RETRIEVED_CHUNKS = Histogram(
    "adaptive_rag_retrieved_chunks",
    "Number of evidence chunks selected per request.",
    buckets=(1, 2, 3, 4, 6, 8, 10, 15, 20, 30),
)
INDEXED_CHUNKS = Gauge(
    "adaptive_rag_indexed_chunks",
    "Number of chunks currently indexed in Qdrant.",
)
CITATION_COVERAGE = Gauge(
    "adaptive_rag_last_citation_coverage_ratio",
    "Fraction of retrieved sources cited by the latest answer.",
)
OLLAMA_SWITCHES = Counter(
    "adaptive_rag_ollama_model_switches_total",
    "Ollama model loads requested by tier.",
    ("tier",),
)
OLLAMA_GENERATION_DURATION = Histogram(
    "adaptive_rag_ollama_generation_duration_seconds",
    "Ollama generation duration.",
    ("model",),
    buckets=(0.1, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300, 600),
)
OLLAMA_TOKENS = Counter(
    "adaptive_rag_ollama_tokens_total",
    "Tokens processed by Ollama.",
    ("model", "type"),
)
OLLAMA_TOKENS_PER_SECOND = Gauge(
    "adaptive_rag_ollama_tokens_per_second",
    "Generation speed of the latest Ollama response.",
    ("model",),
)
OLLAMA_LOADED_SIZE = Gauge(
    "adaptive_rag_ollama_loaded_size_bytes",
    "Total size of the latest observed loaded Ollama model.",
)
OLLAMA_LOADED_VRAM = Gauge(
    "adaptive_rag_ollama_loaded_vram_bytes",
    "VRAM occupied by the latest observed loaded Ollama model.",
)


def observe_runtime(model: dict[str, object] | None) -> None:
    if model is None:
        OLLAMA_LOADED_SIZE.set(0)
        OLLAMA_LOADED_VRAM.set(0)
        return
    OLLAMA_LOADED_SIZE.set(float(model.get("size_bytes") or 0))
    OLLAMA_LOADED_VRAM.set(float(model.get("size_vram_bytes") or 0))
