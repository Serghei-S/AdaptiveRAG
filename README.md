# AdaptiveRAG

Локально-ориентированный AI-ассистент для анализа научных статей arXiv. MVP индексирует подготовленный корпус в Qdrant, находит релевантные фрагменты multilingual-моделью embeddings и формирует проверяемый ответ через Ollama с привязкой `[S#]` к статьям и evidence.

## Что работает

- Полный pipeline: вопрос → embedding → Qdrant retrieval → context builder → LLM → проверка ссылок.
- Локальный корпус по RAG и снижению галлюцинаций: 6 статей, 284 page-aware фрагмента.
- `qwen3-embedding:0.6b` с векторами размерности 768 для русских и английских запросов.
- Адаптивный выбор между `qwen3.5:4b-q4_K_M` и `qwen3.5:9b-q4_K_M`; одновременно загружается только одна модель.
- Опциональный fallback на OpenAI-compatible cloud endpoint, выключенный по умолчанию.
- Web UI с ответом, источниками, релевантными фрагментами, score и решением model router.
- Prometheus-метрики HTTP, этапов RAG, индексации, генерации, CPU/RAM backend и загрузки Ollama.
- Автоматически подготовленный dashboard Grafana.

## Быстрый запуск

Требования: Docker Desktop и Ollama для Windows.

```powershell
Copy-Item .env.example .env
ollama pull qwen3.5:4b-q4_K_M
ollama pull qwen3.5:9b-q4_K_M
ollama pull qwen3-embedding:0.6b
docker compose up --build -d
```

При первом запуске создайте векторный индекс кнопкой «Создать индекс» в UI или через API:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/v1/corpus/index `
  -H "Content-Type: application/json" `
  -d '{"recreate":false}'
```

На текущем ноутбуке индексация 284 фрагментов занимает около трёх минут. Индекс хранится в Docker volume и переживает обычный перезапуск контейнеров.

Сервисы:

- UI: http://localhost:3000
- API docs: http://localhost:8000/docs
- readiness: http://localhost:8000/api/v1/health/ready
- corpus status: http://localhost:8000/api/v1/corpus/status
- Qdrant: http://localhost:6333/dashboard
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3001/d/adaptive-rag-mvp/adaptiverag-mvp

Grafana доступна без входа в режиме Viewer. Для администрирования локальные значения по умолчанию — `admin` / `admin`; перед любым сетевым развёртыванием обязательно задайте `GRAFANA_ADMIN_PASSWORD`.

## Research API

```http
POST /api/v1/research
Content-Type: application/json

{
  "question": "Какие методы снижения галлюцинаций используются в RAG?",
  "max_papers": 6,
  "allow_cloud": false,
  "model_tier": "auto"
}
```

`model_tier` принимает `auto`, `base` или `large`. Ответ содержит текст, модель и причину маршрутизации, список статей, evidence с номером страницы и score, долю процитированных источников и полное время обработки.

## Модели и ресурсы

- 4B — основной быстрый tier; в измерении на этом ноутбуке около 12,45 ток/с.
- 9B — tier для сравнений и аналитических запросов; около 4,95 ток/с и частичный CPU offload.
- Embedding-модель целиком помещается в GTX 1650 4 ГБ и выгружается перед генерацией.
- Контекст ограничен 4096 токенами; evidence builder дополнительно ограничивает объём контекста.

Подробности: [docs/model-capacity.md](docs/model-capacity.md).

## Разработка и проверки

Backend:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".\backend[dev]"
.\.venv\Scripts\python.exe -m ruff check backend\src backend\tests
.\.venv\Scripts\python.exe -m pytest backend\tests
```

Frontend:

```powershell
Set-Location frontend
npm install
npm run lint
npm run build
```

## Ограничения текущего MVP

- Поиск выполняется по подготовленному локальному корпусу; live-поиск arXiv и фоновое пополнение индекса ещё не подключены к UI.
- Проверка `[S#]` гарантирует существование ссылки, но не заменяет entailment-проверку каждого утверждения.
- История запросов и многопользовательская авторизация пока не реализованы.

Следующий практический этап — live ingestion arXiv, очередь фоновой обработки PDF и автоматические quality evals. Архитектура и корпус описаны в [docs/architecture.md](docs/architecture.md) и [docs/sample-dataset.md](docs/sample-dataset.md).
