# Архитектура

## Границы первой версии

Первый вертикальный сценарий:

```text
question
  -> query analysis
  -> arXiv metadata search
  -> PDF download/cache
  -> section-aware chunks
  -> embeddings/Qdrant
  -> retrieval/context
  -> Ollama generation
  -> answer with verifiable citations
```

Полный корпус arXiv в первой версии не зеркалируется. Статьи загружаются по запросу и кэшируются, чтобы соответствовать ресурсам ноутбука и не создавать лишнюю нагрузку на arXiv.

## Компоненты

### Frontend

React + TypeScript + Vite. В production-контейнере статические файлы обслуживает Nginx, который проксирует `/api` в FastAPI. Поэтому браузеру не нужен отдельный адрес backend.

### Backend

FastAPI отвечает за API и оркестрацию pipeline. Интеграции изолируются за сервисными интерфейсами: arXiv, PDF parser, embeddings, vector store, Ollama и cloud provider.

### PostgreSQL

Хранит метаданные статей, версии, пользовательские запросы, результаты обработки, конфигурацию маршрутизации и историю оценок качества.

### Qdrant

Хранит dense/sparse vectors и payload каждого фрагмента. Минимальный payload:

```text
arxiv_id
version
title
authors
published_at
page
section
chunk_index
text
source_url
```

### Ollama

В текущей конфигурации Ollama работает на Windows-хосте. Контейнер backend обращается к нему по `http://host.docker.internal:11434`.

## Принципы

- Облачная отправка данных только при явном разрешении пользователя.
- Любое содержательное утверждение должно ссылаться на существующий retrieved chunk.
- Model router учитывает сложность запроса, размер контекста, RAM/VRAM, загрузку GPU и результат quality gate.
- Решения роутера и метрики сохраняются для последующей оценки.
- Внешние клиенты имеют timeout, retry/backoff и кэширование.

## Планируемые API

```text
GET  /api/v1/health/live
GET  /api/v1/health/ready
POST /api/v1/research
GET  /api/v1/research/{request_id}
GET  /api/v1/papers/{arxiv_id}
GET  /api/v1/models
```

