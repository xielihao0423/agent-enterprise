from app.services import rag


def test_chunk_text():
    text = "\n\n".join(["段落" * 60] * 3)
    chunks = rag.chunk_text(text, size=100, overlap=20)
    assert len(chunks) >= 3
    assert all(len(c) <= 120 for c in chunks)


def test_local_embed_deterministic():
    a = rag.local_embed("E81 控制台地址")
    b = rag.local_embed("E81 控制台地址")
    assert a == b and len(a) == 512
    assert abs(sum(v * v for v in a) - 1.0) < 1e-6


def test_lexical_and_query_terms():
    terms = rag._query_terms("E81 控制台地址是什么")
    assert "e81" in terms
    assert "控制" in terms
    assert "什么" not in terms


def test_cosine():
    assert abs(rag._cosine([1, 0], [1, 0]) - 1.0) < 1e-9
    assert rag._cosine([1, 0], [0, 1]) == 0
    assert rag._cosine([1], [1, 2]) == 0
