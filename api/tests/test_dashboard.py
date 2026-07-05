from models import Pair, PairStatus, Profile, Role, User


def _make_user_with_profile(db, role, name, email):
    user = User(role=role, name=name, email=email, active=True)
    db.add(user)
    db.flush()
    db.add(Profile(user_id=user.id, interests=[], goals="", availability={}))
    db.commit()
    db.refresh(user)
    return user


def test_dashboard_summary_requires_coordinator(client):
    resp = client.get("/dashboard/summary")
    assert resp.status_code == 401


def test_dashboard_summary_reports_counts_and_lists(client, coordinator, db_session):
    mentor = _make_user_with_profile(db_session, Role.mentor, "Mentor One", "mentor1@example.com")
    mentee = _make_user_with_profile(db_session, Role.mentee, "Mentee One", "mentee1@example.com")
    unmatched_mentee = _make_user_with_profile(
        db_session, Role.mentee, "Mentee Two", "mentee2@example.com"
    )

    pair = Pair(
        mentor_id=mentor.id,
        mentee_id=mentee.id,
        status=PairStatus.proposed,
        match_rationale="shared interests",
    )
    db_session.add(pair)
    db_session.commit()

    _, token = coordinator
    resp = client.get("/dashboard/summary", headers={"Authorization": f"Bearer {token}"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["counts"]["proposed"] == 1
    assert body["counts"]["unmatched_mentees"] == 1
    assert any(u["user_id"] == unmatched_mentee.id for u in body["unmatched_users"])
    assert len(body["proposed_pairs"]) == 1
    assert body["proposed_pairs"][0]["mentor_name"] == "Mentor One"
    assert body["stale_pairs"] == []
