from __future__ import annotations

import json
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pymupdf

ARXIV_API_URL = "https://export.arxiv.org/api/query"
DEFAULT_QUERY = (
    'all:"retrieval augmented generation" AND '
    '(all:hallucination OR all:faithfulness OR all:groundedness)'
)
ATOM_NS = "http://www.w3.org/2005/Atom"
ARXIV_NS = "http://arxiv.org/schemas/atom"


@dataclass(slots=True)
class ArxivPaper:
    arxiv_id: str
    title: str
    abstract: str
    authors: list[str]
    categories: list[str]
    published_at: str
    updated_at: str
    abstract_url: str
    pdf_url: str
    doi: str | None = None
    journal_reference: str | None = None


@dataclass(slots=True)
class ParsedPaper:
    paper: ArxivPaper
    pdf_path: str
    text_path: str
    page_count: int
    character_count: int
    chunk_count: int


def search_arxiv(
    client: httpx.Client,
    query: str,
    limit: int,
) -> list[ArxivPaper]:
    response = request_with_retries(
        client,
        ARXIV_API_URL,
        params={
            "search_query": query,
            "start": 0,
            "max_results": limit,
            "sortBy": "relevance",
            "sortOrder": "descending",
        },
    )
    return parse_atom_feed(response.text)


def parse_atom_feed(xml_text: str) -> list[ArxivPaper]:
    root = ET.fromstring(xml_text)
    papers: list[ArxivPaper] = []

    for entry in root.findall(f"{{{ATOM_NS}}}entry"):
        abstract_url = _element_text(entry, f"{{{ATOM_NS}}}id")
        arxiv_id = extract_arxiv_id(abstract_url)
        links = entry.findall(f"{{{ATOM_NS}}}link")
        pdf_url = next(
            (
                link.attrib.get("href", "")
                for link in links
                if link.attrib.get("title") == "pdf"
                or link.attrib.get("type") == "application/pdf"
            ),
            f"https://arxiv.org/pdf/{arxiv_id}",
        )
        papers.append(
            ArxivPaper(
                arxiv_id=arxiv_id,
                title=normalize_inline_text(_element_text(entry, f"{{{ATOM_NS}}}title")),
                abstract=normalize_inline_text(
                    _element_text(entry, f"{{{ATOM_NS}}}summary")
                ),
                authors=[
                    normalize_inline_text(_element_text(author, f"{{{ATOM_NS}}}name"))
                    for author in entry.findall(f"{{{ATOM_NS}}}author")
                ],
                categories=[
                    category.attrib["term"]
                    for category in entry.findall(f"{{{ATOM_NS}}}category")
                    if "term" in category.attrib
                ],
                published_at=_element_text(entry, f"{{{ATOM_NS}}}published"),
                updated_at=_element_text(entry, f"{{{ATOM_NS}}}updated"),
                abstract_url=abstract_url,
                pdf_url=pdf_url.replace("http://", "https://", 1),
                doi=_optional_element_text(entry, f"{{{ARXIV_NS}}}doi"),
                journal_reference=_optional_element_text(
                    entry, f"{{{ARXIV_NS}}}journal_ref"
                ),
            )
        )

    return papers


def extract_arxiv_id(value: str) -> str:
    arxiv_id = value.rstrip("/").rsplit("/", maxsplit=1)[-1]
    return re.sub(r"v\d+$", "", arxiv_id)


def download_pdf(
    client: httpx.Client,
    paper: ArxivPaper,
    destination: Path,
    force: bool = False,
) -> None:
    if destination.exists() and not force:
        return

    response = request_with_retries(client, paper.pdf_url)
    content = response.content
    if not content.startswith(b"%PDF"):
        raise ValueError(f"arXiv returned a non-PDF response for {paper.arxiv_id}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = destination.with_suffix(".pdf.part")
    temporary_path.write_bytes(content)
    temporary_path.replace(destination)


def extract_pdf(
    paper: ArxivPaper,
    pdf_path: Path,
    text_path: Path,
    chunk_chars: int = 1_800,
    overlap_chars: int = 250,
) -> tuple[ParsedPaper, list[dict[str, Any]]]:
    pages: list[str] = []
    chunks: list[dict[str, Any]] = []
    current_section = "Unknown"

    with pymupdf.open(pdf_path) as document:
        for page_number, page in enumerate(document, start=1):
            page_text = normalize_page_text(page.get_text("text", sort=True))
            pages.append(page_text)
            current_section = detect_section(page_text, current_section)
            for chunk_index, text in enumerate(
                chunk_page_text(page_text, chunk_chars, overlap_chars)
            ):
                chunks.append(
                    {
                        "chunk_id": f"{paper.arxiv_id}:p{page_number}:c{chunk_index}",
                        "arxiv_id": paper.arxiv_id,
                        "title": paper.title,
                        "authors": paper.authors,
                        "published_at": paper.published_at,
                        "page": page_number,
                        "section": current_section,
                        "chunk_index": chunk_index,
                        "text": text,
                        "source_url": paper.abstract_url,
                        "pdf_url": paper.pdf_url,
                    }
                )

    text_path.parent.mkdir(parents=True, exist_ok=True)
    rendered_pages = [
        f"\n\n===== PAGE {page_number} =====\n\n{page_text}"
        for page_number, page_text in enumerate(pages, start=1)
    ]
    text_path.write_text("".join(rendered_pages).strip() + "\n", encoding="utf-8")

    parsed = ParsedPaper(
        paper=paper,
        pdf_path=pdf_path.as_posix(),
        text_path=text_path.as_posix(),
        page_count=len(pages),
        character_count=sum(len(page) for page in pages),
        chunk_count=len(chunks),
    )
    return parsed, chunks


def chunk_page_text(
    text: str,
    target_chars: int = 1_800,
    overlap_chars: int = 250,
) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if target_chars <= overlap_chars:
        raise ValueError("target_chars must be larger than overlap_chars")

    chunks: list[str] = []
    start = 0
    while start < len(text):
        tentative_end = min(start + target_chars, len(text))
        end = tentative_end
        if tentative_end < len(text):
            lower_bound = start + target_chars // 2
            breakpoints = [
                text.rfind("\n\n", lower_bound, tentative_end),
                text.rfind(". ", lower_bound, tentative_end),
                text.rfind("\n", lower_bound, tentative_end),
                text.rfind(" ", lower_bound, tentative_end),
            ]
            best_breakpoint = max(breakpoints)
            if best_breakpoint > start:
                end = best_breakpoint + 1

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break

        next_start = max(end - overlap_chars, start + 1)
        whitespace = text.find(" ", next_start, min(end, next_start + 80))
        start = whitespace + 1 if whitespace != -1 else next_start

    return chunks


def normalize_inline_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def normalize_page_text(text: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    normalized: list[str] = []
    previous_blank = False
    for line in lines:
        if not line:
            if normalized and not previous_blank:
                normalized.append("")
            previous_blank = True
            continue
        normalized.append(line)
        previous_blank = False
    return "\n".join(normalized).strip()


def detect_section(page_text: str, fallback: str) -> str:
    common_headings = {
        "abstract",
        "introduction",
        "background",
        "related work",
        "method",
        "methods",
        "methodology",
        "experiments",
        "results",
        "discussion",
        "conclusion",
        "conclusions",
        "references",
    }
    numbered_heading = re.compile(r"^\d+(?:\.\d+)*\.?\s+[A-Z][^.!?]{2,100}$")

    for line in (item.strip() for item in page_text.splitlines()[:40]):
        lowered = line.lower().rstrip(":")
        if lowered in common_headings or numbered_heading.match(line):
            return line[:120]
    return fallback


def prepare_dataset(
    output_dir: Path,
    query: str = DEFAULT_QUERY,
    limit: int = 6,
    request_delay_seconds: float = 3.0,
    force: bool = False,
    user_agent: str = "arxiv-research-assistant/0.1",
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    pdf_dir = output_dir / "pdfs"
    text_dir = output_dir / "text"
    parsed_papers: list[ParsedPaper] = []
    all_chunks: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    with httpx.Client(
        timeout=httpx.Timeout(90.0),
        follow_redirects=True,
        headers={"User-Agent": user_agent},
        trust_env=False,
    ) as client:
        papers = search_arxiv(client, query, limit)
        for paper in papers:
            if request_delay_seconds > 0:
                time.sleep(request_delay_seconds)
            pdf_path = pdf_dir / f"{safe_filename(paper.arxiv_id)}.pdf"
            text_path = text_dir / f"{safe_filename(paper.arxiv_id)}.txt"
            try:
                download_pdf(client, paper, pdf_path, force=force)
                parsed, chunks = extract_pdf(paper, pdf_path, text_path)
                parsed_papers.append(parsed)
                all_chunks.extend(chunks)
            except Exception as exc:
                errors.append(
                    {
                        "arxiv_id": paper.arxiv_id,
                        "error": f"{type(exc).__name__}: {exc}"[:500],
                    }
                )

    _write_jsonl(
        output_dir / "papers.jsonl",
        [
            {
                **asdict(item.paper),
                "pdf_path": item.pdf_path,
                "text_path": item.text_path,
                "page_count": item.page_count,
                "character_count": item.character_count,
                "chunk_count": item.chunk_count,
            }
            for item in parsed_papers
        ],
    )
    _write_jsonl(output_dir / "chunks.jsonl", all_chunks)

    manifest: dict[str, Any] = {
        "name": output_dir.name,
        "created_at": datetime.now(UTC).isoformat(),
        "source": "arXiv API and article PDFs",
        "query": query,
        "requested_papers": limit,
        "parsed_papers": len(parsed_papers),
        "chunks": len(all_chunks),
        "request_delay_seconds": request_delay_seconds,
        "chunking": {
            "unit": "page-aware character windows",
            "target_chars": 1_800,
            "overlap_chars": 250,
        },
        "errors": errors,
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def request_with_retries(
    client: httpx.Client,
    url: str,
    params: dict[str, Any] | None = None,
    attempts: int = 3,
) -> httpx.Response:
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            response = client.get(url, params=params)
            response.raise_for_status()
            return response
        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            last_error = exc
            if attempt < attempts:
                time.sleep(2 ** (attempt - 1))
    if last_error is None:
        raise RuntimeError("request failed without an exception")
    raise last_error


def safe_filename(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", value)


def _write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")


def _element_text(parent: ET.Element, path: str) -> str:
    element = parent.find(path)
    return element.text.strip() if element is not None and element.text else ""


def _optional_element_text(parent: ET.Element, path: str) -> str | None:
    value = _element_text(parent, path)
    return value or None
