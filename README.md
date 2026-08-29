# AdaptiveRAG

Локально-ориентированный AI-ассистент для поиска и анализа научных статей arXiv. Это начальный скелет проекта: веб-интерфейс, API, PostgreSQL, Qdrant и подключение к Ollama, установленному в Windows.

## Что уже работает

- React/Vite-интерфейс с формой исследовательского запроса.
- FastAPI с версионированным API и OpenAPI-документацией.
- Health-check PostgreSQL, Qdrant и Ollama.
- Model manager для безопасного переключения 4B/9B: одновременно в памяти
  находится не более одной модели.
- Тестовый chat endpoint для прямой проверки локальных моделей.
- Начальный контракт `POST /api/v1/research`.
- Docker Compose для инфраструктуры и приложений.
- Облачный fallback выключен по умолчанию.

Сам research pipeline пока намеренно не реализован. Следующая итерация: поиск arXiv, загрузка PDF и построение индексируемых фрагментов.

## Структура

```text
.
├── backend/              FastAPI API
├── frontend/             React/Vite UI
├── docs/                 Архитектурные решения
├── compose.yaml          Все контейнерные сервисы
└── .env.example          Настройки окружения
```

## Быстрый запуск

Требования: Docker Desktop и Ollama для Windows.

1. Создайте локальный файл настроек:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Убедитесь, что Ollama отвечает:

   ```powershell
   curl.exe --noproxy "*" http://127.0.0.1:11434/api/version
   ```

3. Загрузите две локальные модели:

   ```powershell
   ollama pull qwen3.5:4b-q4_K_M
   ollama pull qwen3.5:9b-q4_K_M
   ```

4. Запустите Docker Desktop, затем проект:

   ```powershell
   docker compose up --build
   ```

5. Откройте:

   - UI: http://localhost:3000
   - API docs: http://localhost:8000/docs
   - readiness: http://localhost:8000/api/v1/health/ready
   - model manager: http://localhost:8000/api/v1/models
   - Qdrant dashboard: http://localhost:6333/dashboard

Если команда `ollama` не появилась в уже открытом терминале, перезапустите терминал. Стандартный путь Windows: `%LOCALAPPDATA%\Programs\Ollama\ollama.exe`.

## Локальная разработка

Backend:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".\backend[dev]"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend\src --reload
```

Frontend:

```powershell
Set-Location frontend
npm install
npm run dev
```

При локальном запуске backend вне Docker задайте доступный `DATABASE_URL` либо используйте только liveness endpoint. Readiness ожидаемо отметит незапущенные зависимости как `down`.

## API-контракт скелета

```http
POST /api/v1/research
Content-Type: application/json

{
  "question": "Сравни современные подходы к RAG",
  "max_papers": 8,
  "allow_cloud": false
}
```

Сейчас endpoint возвращает идентификатор запроса и статус `scaffold`. Это позволяет развивать frontend и backend независимо, не выдавая заглушку за реальный научный ответ.

## Локальные модели

- `qwen3.5:4b-q4_K_M` — базовая локальная модель.
- `qwen3.5:9b-q4_K_M` — большая модель, загружаемая только по требованию.
- Контекст по умолчанию ограничен 4096 токенами с учётом 4 ГБ VRAM.
- Перед сменой tier backend явно выгружает текущую модель; Ollama дополнительно
  настроена на `OLLAMA_MAX_LOADED_MODELS=1` и `OLLAMA_NUM_PARALLEL=1`.

На текущем ноутбуке под полным Docker-стеком измерено около 12,45 ток/с для
4B и 4,95 ток/с для 9B в коротком non-thinking тесте. 9B использует примерно
73% CPU / 27% GPU и должна выгружаться после сложного запроса. Подробности:
[docs/model-capacity.md](docs/model-capacity.md).

Переключить модель через API:

```powershell
curl.exe -X POST http://localhost:8000/api/v1/models/switch `
  -H "Content-Type: application/json" `
  -d '{"tier":"large"}'
```

Прямая проверка генерации доступна через `POST /api/v1/models/chat`. Этот endpoint
проверяет model tier, но не заменяет будущий research pipeline с retrieval и цитатами.

Повторить benchmark:

```powershell
.\.venv\Scripts\python.exe backend\scripts\benchmark_ollama.py
```

## Тестовый корпус

Подготовлен небольшой корпус по теме RAG и снижения галлюцинаций: 6 статей, 87 страниц и 284 page-aware фрагмента. Данные находятся в `data/sample_rag_hallucination` и не добавляются в Git.

Повторить загрузку и парсинг:

```powershell
.\.venv\Scripts\python.exe backend\scripts\prepare_arxiv_dataset.py `
  --limit 6 `
  --output data\sample_rag_hallucination
```

Описание корпуса: [docs/sample-dataset.md](docs/sample-dataset.md).

## Следующие этапы

1. Подключение arXiv/PDF parser к API и фоновому worker.
2. Нормализация и расширение русскоязычного поискового запроса.
3. Multilingual embeddings и Qdrant collection.
4. Retrieval, context builder и ответы Ollama с цитатами.
5. Набор оценки качества и только затем model router/cloud fallback.

Подробнее: [docs/architecture.md](docs/architecture.md).
