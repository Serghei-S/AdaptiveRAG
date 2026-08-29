# Тестовый корпус: RAG и снижение галлюцинаций

Корпус создан из результатов arXiv-запроса:

```text
all:"retrieval augmented generation" AND
(all:hallucination OR all:faithfulness OR all:groundedness)
```

## Состав

| arXiv ID | Страниц | Фрагментов | Статья |
|---|---:|---:|---|
| 2510.22344 | 30 | 92 | FAIR-RAG: Faithful Adaptive Iterative Refinement for Retrieval-Augmented Generation |
| 2503.16581 | 11 | 43 | Investigating Retrieval-Augmented Generation in Quranic Studies: A Study of 13 Open-Source Large Language Models |
| 2508.03553 | 14 | 49 | MultiRAG: A Knowledge-guided Framework for Mitigating Hallucination in Multi-source Retrieval Augmented Generation |
| 2604.08082 | 6 | 26 | From Binary Groundedness to Support Relations: Towards a Reader-Centred Taxonomy for Comprehension of AI Output |
| 2404.08189 | 11 | 31 | Reducing hallucination in structured outputs via Retrieval-Augmented Generation |
| 2505.15633 | 15 | 43 | Listen to the Context: Towards Faithful Large Language Models for Retrieval Augmented Generation on Climate Questions |

Итого: 6 статей, 87 страниц, 284 фрагмента и 7,73 МБ локальных файлов.

## Артефакты

```text
data/sample_rag_hallucination/
├── manifest.json    параметры и результат подготовки
├── papers.jsonl     метаданные статей
├── chunks.jsonl     page-aware фрагменты для retrieval
├── pdfs/            исходные PDF
└── text/            извлечённый текст с маркерами страниц
```

Каждый фрагмент содержит `chunk_id`, `arxiv_id`, заголовок, авторов, дату, страницу, приблизительный раздел, текст и ссылки на abstract/PDF.

Формат идентификатора:

```text
{arxiv_id}:p{page}:c{chunk_index}
```

## Вопросы для первой проверки

1. Какие стратегии используют FAIR-RAG и MultiRAG для снижения галлюцинаций?
2. Чем faithfulness отличается от groundedness в работах корпуса?
3. Как RAG влияет на структурированные ответы?
4. Какие проблемы возникают при использовании RAG в узких предметных областях?
5. Какие методы оценки использованы для climate question answering?
6. Сравни подходы, которые улучшают retrieval, и подходы, которые улучшают использование контекста генератором.

## Ограничения parser

- Текст извлекается локально через PyMuPDF с сохранением номера страницы.
- Раздел определяется эвристически и может иметь значение `Unknown`.
- Таблицы, формулы и многоколоночная вёрстка могут извлекаться неидеально.
- Сканированные PDF без текстового слоя потребуют отдельного OCR fallback.
- Лицензия каждой статьи индивидуальна; корпус предназначен для локальной разработки и не публикуется автоматически.

