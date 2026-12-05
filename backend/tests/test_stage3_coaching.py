import json

from app.config import settings


def _register_and_auth(client, username: str):
    response = client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "pass123456", "nickname": username},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return body["user"], {"Authorization": f"Bearer {body['access_token']}"}


def test_rules_fallback_is_local_and_respects_insufficient_data(test_env, monkeypatch):
    client = test_env["client"]
    _, headers = _register_and_auth(client, "rules_only_user")
    monkeypatch.setattr(settings, "llm_api_key", "")

    generated = client.post("/api/v1/recommendations/generate", headers=headers)
    assert generated.status_code == 201, generated.text
    item = generated.json()
    assert item["is_fallback"] is True
    assert item["suggestions"]
    assert "真实穿戴数据不足" in item["uncertainty"]
    assert "诊断" in item["uncertainty"] or "医学判断" in item["uncertainty"]
    assert "穿戴数据不足" in item["uncertainty"]


def test_llm_receives_only_deidentified_structured_context(test_env, monkeypatch):
    client = test_env["client"]
    user, headers = _register_and_auth(client, "private_context_user")
    client.post(
        "/api/v1/checkins",
        headers=headers,
        json={
            "energy_level": 2,
            "mood_valence": 3,
            "stress_feeling": 4,
            "note": "PRIVATE free text must not leave the backend",
        },
    )
    monkeypatch.setattr(settings, "llm_api_key", "server-only-secret")
    monkeypatch.setattr("app.services.coaching_service._in_quiet_hours", lambda *args: False)
    captured = {}

    class MockResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "observation": "目前可用的真实穿戴数据不足，先以你的自我感受为主。",
                                    "evidence": ["最近 7 天有 1 次主观打卡"],
                                    "uncertainty": "样本较少，无法判断长期变化。",
                                    "suggestions": [
                                        {
                                            "title": "安排一段轻松休息",
                                            "category": "rest",
                                            "duration_minutes": 10,
                                            "rationale": "你可以按自己的感觉决定是否尝试。",
                                        }
                                    ],
                                },
                                ensure_ascii=False,
                            )
                        }
                    }
                ]
            }

    def mock_post(url, *, headers, json, timeout):
        captured.update(url=url, headers=headers, payload=json)
        return MockResponse()

    monkeypatch.setattr("app.services.coaching_service.httpx.post", mock_post)
    result = client.post("/api/v1/recommendations/generate", headers=headers)

    assert result.status_code == 201, result.text
    assert result.json()["is_fallback"] is False
    serialized_context = captured["payload"]["messages"][1]["content"]
    assert user["id"] not in serialized_context
    assert user["username"] not in serialized_context
    assert "PRIVATE free text" not in serialized_context
    assert "note" not in serialized_context
    assert "server-only-secret" not in serialized_context
    assert captured["headers"]["Authorization"] == "Bearer server-only-secret"
    assert "context_snapshot" not in result.json()


def test_recommendation_can_be_accepted_modified_rejected_and_scoped(test_env, monkeypatch):
    client = test_env["client"]
    _, owner_headers = _register_and_auth(client, "recommendation_owner")
    _, other_headers = _register_and_auth(client, "recommendation_other")
    monkeypatch.setattr(settings, "llm_api_key", "")

    generated = client.post("/api/v1/recommendations/generate", headers=owner_headers)
    rec = generated.json()
    rec_id = rec["id"]
    decision = client.post(
        f"/api/v1/recommendations/{rec_id}/decision",
        headers=owner_headers,
        json={"decision": "modified", "suggestion_index": 0, "modified_title": "按我的节奏散步", "modified_duration_minutes": 15},
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["status"] == "modified"
    assert decision.json()["user_modified_data"]["title"] == "按我的节奏散步"
    assert decision.json()["user_modified_data"]["duration_minutes"] == 15

    feedback = client.post(
        "/api/v1/feedback",
        headers=owner_headers,
        json={
            "recommendation_id": rec_id,
            "pleasure_score": 4,
            "engagement_score": 3,
            "recovery_effect": "helped",
            "would_repeat": True,
            "comment": "这次安排比较合适",
        },
    )
    assert feedback.status_code == 201, feedback.text
    assert client.get("/api/v1/feedback", headers=owner_headers).json()[0]["id"] == feedback.json()["id"]
    assert client.get("/api/v1/feedback", headers=other_headers).json() == []
    assert client.post(
        f"/api/v1/recommendations/{rec_id}/decision",
        headers=other_headers,
        json={"decision": "rejected", "reject_reason": "not mine"},
    ).status_code == 404

    accepted = client.post("/api/v1/recommendations/generate", headers=owner_headers).json()
    accepted_response = client.post(
        f"/api/v1/recommendations/{accepted['id']}/decision",
        headers=owner_headers,
        json={"decision": "accepted", "suggestion_index": 0},
    )
    assert accepted_response.status_code == 200
    assert accepted_response.json()["status"] == "accepted"

    rejected = client.post("/api/v1/recommendations/generate", headers=owner_headers).json()
    rejected_response = client.post(
        f"/api/v1/recommendations/{rejected['id']}/decision",
        headers=owner_headers,
        json={"decision": "rejected", "reject_reason": "今天不需要"},
    )
    assert rejected_response.status_code == 200
    assert rejected_response.json()["status"] == "rejected"


def test_quiet_hours_skip_external_llm_and_muted_categories(test_env, monkeypatch):
    client = test_env["client"]
    user, headers = _register_and_auth(client, "quiet_hours_user")
    session = test_env["session_factory"]
    with session() as db:
        from app.models.user import UserPreference

        pref = db.query(UserPreference).filter(UserPreference.user_id == user["id"]).first()
        pref.muted_categories = ["rest", "movement", "self_checkin"]
        db.commit()

    monkeypatch.setattr(settings, "llm_api_key", "configured-secret")
    monkeypatch.setattr("app.services.coaching_service._in_quiet_hours", lambda *args: True)

    def unexpected_llm_call(*args, **kwargs):
        raise AssertionError("LLM must not be called during quiet hours")

    monkeypatch.setattr("app.services.coaching_service.httpx.post", unexpected_llm_call)
    response = client.post("/api/v1/recommendations/generate", headers=headers)
    assert response.status_code == 201, response.text
    assert response.json()["is_fallback"] is True
    assert response.json()["suggestions"] == []
    assert "静默时段" in response.json()["reason"]


def test_llm_transport_failure_falls_back_without_logging_secrets(test_env, monkeypatch, caplog):
    import httpx

    client = test_env["client"]
    _, headers = _register_and_auth(client, "llm_failure_user")
    monkeypatch.setattr(settings, "llm_api_key", "do-not-log-this-key")
    monkeypatch.setattr("app.services.coaching_service._in_quiet_hours", lambda *args: False)

    def failing_post(*args, **kwargs):
        raise httpx.ConnectError("do-not-log-this-key")

    monkeypatch.setattr("app.services.coaching_service.httpx.post", failing_post)
    response = client.post("/api/v1/recommendations/generate", headers=headers)

    assert response.status_code == 201, response.text
    assert response.json()["is_fallback"] is True
    assert "do-not-log-this-key" not in response.text
    assert "do-not-log-this-key" not in caplog.text


def test_preference_schema_validates_quiet_hours_and_durations(test_env):
    client = test_env["client"]
    _, headers = _register_and_auth(client, "preference_validation_user")
    invalid_quiet = client.put(
        "/api/v1/me/preferences",
        headers=headers,
        json={"quiet_hours": {"start": "late", "end": "07:30"}},
    )
    assert invalid_quiet.status_code == 422
    invalid_duration = client.put(
        "/api/v1/me/preferences",
        headers=headers,
        json={"preferred_durations": [500]},
    )
    assert invalid_duration.status_code == 422
