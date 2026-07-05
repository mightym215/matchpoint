def _redeem_mentee(client, coordinator):
    _, coordinator_token = coordinator
    code = client.post(
        "/auth/invite",
        json={"role": "mentee"},
        headers={"Authorization": f"Bearer {coordinator_token}"},
    ).json()["code"]

    redeem = client.post(
        "/auth/redeem",
        json={"code": code, "name": "Mentee One", "email": "mentee1@example.com"},
    ).json()
    return redeem["token"]


def test_profile_requires_auth(client):
    resp = client.post("/profiles", json={"interests": ["python"]})
    assert resp.status_code == 401


def test_get_profile_before_creation_404s(client, coordinator):
    token = _redeem_mentee(client, coordinator)
    resp = client.get("/profiles/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 404


def test_create_and_fetch_profile(client, coordinator):
    token = _redeem_mentee(client, coordinator)
    headers = {"Authorization": f"Bearer {token}"}

    body = {
        "interests": ["machine learning", "robotics"],
        "goals": "Land an AI engineering internship",
        "availability": {"monday": ["evening"], "wednesday": ["afternoon"]},
        "major": "Computer Science",
        "year": "Junior",
        "bio": "Scholar interested in agentic systems.",
    }
    create_resp = client.post("/profiles", json=body, headers=headers)
    assert create_resp.status_code == 200
    created = create_resp.json()
    assert created["interests"] == body["interests"]
    assert created["name"] == "Mentee One"
    assert created["role"] == "mentee"

    fetch_resp = client.get("/profiles/me", headers=headers)
    assert fetch_resp.status_code == 200
    assert fetch_resp.json() == created


def test_profile_upsert_overwrites(client, coordinator):
    token = _redeem_mentee(client, coordinator)
    headers = {"Authorization": f"Bearer {token}"}

    client.post("/profiles", json={"interests": ["a"], "bio": "first"}, headers=headers)
    second = client.post("/profiles", json={"interests": ["b"], "bio": "second"}, headers=headers)

    assert second.json()["interests"] == ["b"]
    assert second.json()["bio"] == "second"
