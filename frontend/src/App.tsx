import { FormEvent, useEffect, useState } from 'react'

import {
  createResearchRequest,
  getCorpusStatus,
  getModels,
  getReadiness,
  indexCorpus,
  switchModel,
  type CorpusStatus,
  type ModelCatalog,
  type ModelTier,
  type ResearchModelTier,
  type ReadinessResponse,
  type ResearchResponse,
} from './api'

const EXAMPLE_QUESTION = 'Сравни современные подходы к RAG'

function App() {
  const [question, setQuestion] = useState(EXAMPLE_QUESTION)
  const [maxPapers, setMaxPapers] = useState(8)
  const [allowCloud, setAllowCloud] = useState(false)
  const [modelTier, setModelTier] = useState<ResearchModelTier>('auto')
  const [health, setHealth] = useState<ReadinessResponse | null>(null)
  const [healthError, setHealthError] = useState('')
  const [models, setModels] = useState<ModelCatalog | null>(null)
  const [modelError, setModelError] = useState('')
  const [switchingTier, setSwitchingTier] = useState<ModelTier | null>(null)
  const [corpus, setCorpus] = useState<CorpusStatus | null>(null)
  const [corpusError, setCorpusError] = useState('')
  const [isIndexing, setIsIndexing] = useState(false)
  const [result, setResult] = useState<ResearchResponse | null>(null)
  const [submitError, setSubmitError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  useEffect(() => {
    getReadiness()
      .then(setHealth)
      .catch((error: unknown) => {
        setHealthError(error instanceof Error ? error.message : String(error))
      })
    getModels()
      .then(setModels)
      .catch((error: unknown) => {
        setModelError(error instanceof Error ? error.message : String(error))
      })
    getCorpusStatus()
      .then(setCorpus)
      .catch((error: unknown) => {
        setCorpusError(error instanceof Error ? error.message : String(error))
      })
  }, [])

  async function handleIndexCorpus() {
    setIsIndexing(true)
    setCorpusError('')
    try {
      setCorpus(await indexCorpus(corpus?.status === 'partial'))
      setModels(await getModels())
    } catch (error) {
      setCorpusError(error instanceof Error ? error.message : String(error))
    } finally {
      setIsIndexing(false)
    }
  }

  async function handleModelSwitch(tier: ModelTier) {
    setSwitchingTier(tier)
    setModelError('')
    try {
      await switchModel(tier)
      setModels(await getModels())
    } catch (error) {
      setModelError(error instanceof Error ? error.message : String(error))
    } finally {
      setSwitchingTier(null)
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setIsSubmitting(true)
    setSubmitError('')
    setResult(null)

    try {
      const response = await createResearchRequest({
        question,
        max_papers: maxPapers,
        allow_cloud: allowCloud,
        model_tier: modelTier,
      })
      setResult(response)
    } catch (error) {
      setSubmitError(error instanceof Error ? error.message : String(error))
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <main className="page-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="arXiv Research Assistant">
          <span className="brand-mark">A</span>
          <span>
            <strong>arXiv Research</strong>
            <small>local-first assistant</small>
          </span>
        </a>
        <div className={`system-pill ${health?.status ?? 'unknown'}`}>
          <span className="status-dot" />
          {health ? `Система: ${health.status}` : 'Проверка системы'}
        </div>
      </header>

      <section className="hero">
        <p className="eyebrow">RESEARCH WORKSPACE</p>
        <h1>Научный поиск с доказательствами, а не догадками.</h1>
        <p className="hero-copy">
          Задайте вопрос — система найдёт статьи arXiv, выделит релевантные
          фрагменты и подготовит ответ с проверяемыми источниками.
        </p>
      </section>

      <section className="workspace-grid">
        <form className="query-card" onSubmit={handleSubmit}>
          <label htmlFor="question">Исследовательский вопрос</label>
          <textarea
            id="question"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            minLength={3}
            maxLength={2000}
            rows={7}
            required
          />

          <div className="form-row">
            <label className="compact-field">
              <span>Статей</span>
              <input
                type="number"
                min={1}
                max={25}
                value={maxPapers}
                onChange={(event) => setMaxPapers(Number(event.target.value))}
              />
            </label>

            <label className="compact-field model-select">
              <span>Маршрут</span>
              <select
                value={modelTier}
                onChange={(event) =>
                  setModelTier(event.target.value as ResearchModelTier)
                }
              >
                <option value="auto">Авто</option>
                <option value="base">Базовая 4B</option>
                <option value="large">Большая 9B</option>
              </select>
            </label>

            <label className="toggle-field">
              <input
                type="checkbox"
                checked={allowCloud}
                onChange={(event) => setAllowCloud(event.target.checked)}
              />
              <span>Разрешить cloud fallback</span>
            </label>
          </div>

          <button
            type="submit"
            disabled={isSubmitting || corpus?.status !== 'ready'}
          >
            {isSubmitting
              ? 'Модель анализирует статьи…'
              : corpus?.status !== 'ready'
                ? 'Сначала создайте индекс'
                : 'Начать исследование'}
          </button>
          {submitError && <p className="error-message">{submitError}</p>}
        </form>

        <aside className="status-card">
          <div className="card-heading">
            <div>
              <p className="eyebrow">INFRASTRUCTURE</p>
              <h2>Состояние сервисов</h2>
            </div>
            <button
              type="button"
              className="text-button"
              onClick={() => getReadiness().then(setHealth)}
            >
              Обновить
            </button>
          </div>

          {healthError && <p className="error-message">{healthError}</p>}
          {!health && !healthError && <p className="muted">Подключение…</p>}
          {health && (
            <div className="dependency-list">
              {Object.entries(health.dependencies).map(([name, dependency]) => (
                <div className="dependency" key={name}>
                  <span className={`status-dot ${dependency.status}`} />
                  <strong>{name}</strong>
                  <span>{dependency.latency_ms.toFixed(0)} ms</span>
                </div>
              ))}
            </div>
          )}

          <div className="corpus-panel">
            <div className="corpus-title">
              <div>
                <p className="eyebrow">KNOWLEDGE BASE</p>
                <h3>Локальный корпус</h3>
              </div>
              <span className={`corpus-state ${corpus?.status ?? 'unknown'}`}>
                {corpus?.status ?? 'проверка'}
              </span>
            </div>
            {corpusError && <p className="error-message">{corpusError}</p>}
            {corpus && (
              <>
                <p className="corpus-copy">
                  {corpus.indexed_chunks} / {corpus.dataset_chunks} фрагментов ·{' '}
                  {corpus.embedding_model}
                </p>
                <button
                  type="button"
                  className="secondary-button"
                  disabled={!corpus.dataset_available || isIndexing}
                  onClick={handleIndexCorpus}
                >
                  {isIndexing
                    ? 'Индексация — это займёт несколько минут…'
                    : corpus.status === 'ready'
                      ? 'Переиндексировать'
                      : 'Создать индекс'}
                </button>
              </>
            )}
          </div>

          <div className="model-manager">
            <p className="eyebrow">MODEL ROUTER</p>
            <h3>Локальные модели</h3>
            {modelError && <p className="error-message">{modelError}</p>}
            {!models && !modelError && <p className="muted">Читаю Ollama…</p>}
            {models?.roles.map((role) => {
              const runtime = models.running.find((item) => item.name === role.name)
              return (
                <div className="model-role" key={role.tier}>
                  <div>
                    <span>{role.tier === 'base' ? 'Базовая' : 'Большая'}</span>
                    <strong>{role.name}</strong>
                    <small>
                      {!role.installed
                        ? 'не установлена'
                        : runtime?.processor ?? 'выгружена'}
                    </small>
                  </div>
                  <button
                    type="button"
                    disabled={!role.installed || role.active || switchingTier !== null}
                    onClick={() => handleModelSwitch(role.tier)}
                  >
                    {switchingTier === role.tier
                      ? 'Загрузка…'
                      : role.active
                        ? 'Активна'
                        : 'Загрузить'}
                  </button>
                </div>
              )
            })}
            <p className="model-policy">В памяти одновременно только одна модель.</p>
          </div>
        </aside>
      </section>

      {result && (
        <section className="result-card">
          <div className="result-heading">
            <div>
              <p className="eyebrow">GROUNDED ANSWER</p>
              <h2>Результат исследования</h2>
            </div>
            <span className="route-badge">
              {result.routing.provider} · {result.routing.model}
            </span>
          </div>
          <p className="answer-text">{result.answer}</p>
          <div className="result-meta">
            <span>{(result.duration_ms / 1000).toFixed(1)} сек.</span>
            <span>Покрытие источников: {Math.round(result.citation_coverage * 100)}%</span>
            <span>{result.message}</span>
          </div>

          <div className="source-section">
            <h3>Использованные статьи</h3>
            <div className="source-grid">
              {result.sources.map((source) => (
                <a
                  className="source-card"
                  href={source.url}
                  target="_blank"
                  rel="noreferrer"
                  key={source.arxiv_id}
                >
                  <span>[{source.citation}] · arXiv:{source.arxiv_id}</span>
                  <strong>{source.title}</strong>
                </a>
              ))}
            </div>
          </div>

          <div className="evidence-section">
            <h3>Релевантные фрагменты</h3>
            {result.evidence.map((item) => (
              <details key={item.chunk_id}>
                <summary>
                  [{item.citation}] стр. {item.page ?? '—'} · {item.section ?? 'раздел не указан'}
                  <span>{item.score.toFixed(3)}</span>
                </summary>
                <p>{item.text}</p>
              </details>
            ))}
          </div>
        </section>
      )}

      <footer>
        <span>Данные остаются локальными по умолчанию.</span>
        <a href="http://localhost:8000/docs" target="_blank" rel="noreferrer">
          API documentation ↗
        </a>
        <a href="http://localhost:3001" target="_blank" rel="noreferrer">
          Grafana ↗
        </a>
      </footer>
    </main>
  )
}

export default App
