import math

from app.services import chunk_text, parse_document
from app.utils import cosine_similarity, keyword_score, local_hash_vector


def test_chunk_text_creates_overlap():
    text = "abcdefghij" * 30
    chunks = chunk_text(text, chunk_size=100, overlap=20)
    assert len(chunks) > 1
    assert chunks[0][-20:] == chunks[1][:20]


def test_chunk_text_rejects_invalid_overlap():
    import pytest
    with pytest.raises(Exception):
        chunk_text("text", chunk_size=10, overlap=10)


def test_local_hash_vector_is_normalized():
    vector = local_hash_vector("SQLite PostgreSQL 私有化部署")
    assert len(vector) == 256
    assert math.isclose(sum(value * value for value in vector), 1.0, rel_tol=1e-6)


def test_cosine_similarity():
    assert cosine_similarity([1, 0], [1, 0]) > 0.99
    assert cosine_similarity([1, 0], [0, 1]) < 0.01


def test_parse_txt_and_csv():
    assert parse_document("a.txt", "你好".encode()) == "你好"
    assert "名称" in parse_document("a.csv", "名称,数量\nAgent,1".encode())


def test_parse_docx():
    from docx import Document
    document = Document()
    document.add_paragraph("DOCX 内容")
    import io
    buffer = io.BytesIO()
    document.save(buffer)
    assert parse_document("a.docx", buffer.getvalue()) == "DOCX 内容"
