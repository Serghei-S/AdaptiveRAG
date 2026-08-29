from app.services.corpus import point_id_for_chunk
from app.services.rag import (
    build_context,
    choose_model_tier,
    citation_coverage,
)


def test_point_id_is_a_stable_uuid() -> None:
    first = point_id_for_chunk("2401.00001:p1:c0")
    assert first == point_id_for_chunk("2401.00001:p1:c0")
    assert first != point_id_for_chunk("2401.00001:p1:c1")


def test_auto_router_uses_large_tier_for_comparison() -> None:
    assert choose_model_tier("Сравни два метода RAG", "auto", 4_000) == "large"
    assert choose_model_tier("Что такое groundedness?", "auto", 4_000) == "base"
    assert choose_model_tier("Сравни два метода", "base", 9_000) == "base"


def test_context_reuses_citation_for_chunks_from_same_paper() -> None:
    chunks = [
        {
            "chunk_id": "a:1",
            "arxiv_id": "a",
            "title": "Paper A",
            "page": 1,
            "section": "Abstract",
            "text": "first evidence",
            "score": 0.9,
        },
        {
            "chunk_id": "a:2",
            "arxiv_id": "a",
            "title": "Paper A",
            "page": 2,
            "section": "Method",
            "text": "second evidence",
            "score": 0.8,
        },
        {
            "chunk_id": "b:1",
            "arxiv_id": "b",
            "title": "Paper B",
            "page": 3,
            "section": "Results",
            "text": "third evidence",
            "score": 0.7,
        },
    ]

    context, used = build_context(chunks, 2_000)

    assert [item["citation"] for item in used] == ["S1", "S1", "S2"]
    assert "[S1] Paper A" in context
    assert "[S2] Paper B" in context


def test_citation_validation_reports_coverage_and_invalid_markers() -> None:
    coverage, invalid = citation_coverage("Claim [S1]. Another [S3].", 2)

    assert coverage == 0.5
    assert invalid == {3}
