import uuid


def test_register_login_and_protected_route(client):
    email = f"pytest_{uuid.uuid4().hex}@example.com"

    register_resp = client.post("/auth/register", json={"email": email, "password": "hunter2pass"})
    assert register_resp.status_code == 200
    assert "access_token" in register_resp.json()

    dup_resp = client.post("/auth/register", json={"email": email, "password": "hunter2pass"})
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"

    login_resp = client.post("/auth/login", json={"email": email, "password": "hunter2pass"})
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    bad_login_resp = client.post("/auth/login", json={"email": email, "password": "wrongpass"})
    assert bad_login_resp.status_code == 401
    assert bad_login_resp.json()["error"]["code"] == "INVALID_CREDENTIALS"

    me_resp = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == email

    no_token_resp = client.get("/api/me")
    assert no_token_resp.status_code == 401
    assert no_token_resp.json()["error"]["code"] == "NOT_AUTHENTICATED"

    bad_token_resp = client.get("/api/me", headers={"Authorization": "Bearer garbage.token.here"})
    assert bad_token_resp.status_code == 401
    assert bad_token_resp.json()["error"]["code"] == "INVALID_TOKEN"
