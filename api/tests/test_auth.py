def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_non_coordinator_cannot_create_invite(client):
    resp = client.post("/auth/invite", json={"role": "mentee"})
    assert resp.status_code == 401


def test_coordinator_creates_invite_and_redeem_succeeds(client, coordinator):
    _, token = coordinator

    invite_resp = client.post(
        "/auth/invite",
        json={"role": "mentee"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert invite_resp.status_code == 200
    code = invite_resp.json()["code"]
    assert invite_resp.json()["role"] == "mentee"

    redeem_resp = client.post(
        "/auth/redeem",
        json={"code": code, "name": "New Mentee", "email": "mentee@example.com"},
    )
    assert redeem_resp.status_code == 200
    body = redeem_resp.json()
    assert body["role"] == "mentee"
    assert "token" in body


def test_redeem_twice_fails(client, coordinator):
    _, token = coordinator
    code = client.post(
        "/auth/invite",
        json={"role": "mentor"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()["code"]

    first = client.post(
        "/auth/redeem",
        json={"code": code, "name": "A", "email": "a@example.com"},
    )
    assert first.status_code == 200

    second = client.post(
        "/auth/redeem",
        json={"code": code, "name": "B", "email": "b@example.com"},
    )
    assert second.status_code == 409


def test_redeem_unknown_code_fails(client):
    resp = client.post(
        "/auth/redeem",
        json={"code": "NOPE1234", "name": "A", "email": "a@example.com"},
    )
    assert resp.status_code == 404
