from tests.conftest import create_provider


def test_mask_and_encrypt(client, headers):
    client.post("/api/v1/model-providers", headers=headers,
                json={"name": "mask", "provider_type": "ark", "api_key": "sk-secret-4321", "available_models": ["m"]})
    text = client.get("/api/v1/model-providers", headers=headers).text
    assert "sk-secret-4321" not in text
    assert "****4321" in text


def test_embedding_config_stored(client, headers):
    p = create_provider(client, headers, name="emb", emb=["text-embedding-3"])
    detail = client.get(f"/api/v1/model-providers/{p['id']}", headers=headers).json()["data"]
    assert detail["embedding_models"] == ["text-embedding-3"]


def test_test_requires_models(client, headers):
    p = client.post("/api/v1/model-providers", headers=headers,
                    json={"name": "nomodel", "provider_type": "ark", "api_key": "k", "available_models": []}).json()["data"]
    assert client.post(f"/api/v1/model-providers/{p['id']}/test", headers=headers).status_code == 400
