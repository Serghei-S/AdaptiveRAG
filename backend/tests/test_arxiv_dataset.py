from app.services.arxiv_dataset import chunk_page_text, extract_arxiv_id, parse_atom_feed


def test_extract_arxiv_id_removes_version() -> None:
    assert extract_arxiv_id("https://arxiv.org/abs/2401.01234v2") == "2401.01234"


def test_chunk_page_text_keeps_overlap_and_content() -> None:
    text = " ".join(f"sentence-{index}." for index in range(100))
    chunks = chunk_page_text(text, target_chars=180, overlap_chars=30)

    assert len(chunks) > 1
    assert all(chunk for chunk in chunks)
    assert chunks[0].startswith("sentence-0")
    assert chunks[-1].endswith("sentence-99.")


def test_parse_atom_feed() -> None:
    xml = """<?xml version="1.0" encoding="utf-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom"
          xmlns:arxiv="http://arxiv.org/schemas/atom">
      <entry>
        <id>https://arxiv.org/abs/2401.01234v2</id>
        <updated>2024-02-01T00:00:00Z</updated>
        <published>2024-01-01T00:00:00Z</published>
        <title>  A Test Paper  </title>
        <summary> Test abstract. </summary>
        <author><name>Ada Lovelace</name></author>
        <category term="cs.CL" />
        <link title="pdf" href="http://arxiv.org/pdf/2401.01234v2" />
        <arxiv:doi>10.0000/example</arxiv:doi>
      </entry>
    </feed>"""

    papers = parse_atom_feed(xml)

    assert len(papers) == 1
    assert papers[0].arxiv_id == "2401.01234"
    assert papers[0].title == "A Test Paper"
    assert papers[0].authors == ["Ada Lovelace"]
    assert papers[0].pdf_url.startswith("https://")

