def test_login_success(client):
    r = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["access_token"] and data["user"]["username"] == "admin"


def test_login_wrong_password(client):
    r = client.post("/api/v1/auth/login", json={"username": "admin", "password": "bad"})
    assert r.status_code == 401
    assert r.json()["code"] == 1002


def test_unauthorized_access(client):
    assert client.get("/api/v1/agents").status_code == 401


def test_me_and_logout(client):
    # use a dedicated token so revoking it does not invalidate the shared session token
    tok = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"}).json()["data"]["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert client.get("/api/v1/auth/me", headers=h).json()["data"]["username"] == "admin"
    assert client.post("/api/v1/auth/logout", headers=h).json()["code"] == 0
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401
