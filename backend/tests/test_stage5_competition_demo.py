import json

from app.config import settings


def _register_and_headers(client, username: str):
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "password": "password123",
            "nickname": username,
            "timezone": "Asia/Shanghai",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["user"], {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_dual_demo_scenarios_and_real_isolation(test_env):
    client = test_env["client"]
    _, headers = _register_and_headers(client, "dual_demo_user")

    # 1. exam_burnout: 7 天数据，前 4 天正常，近 3 天深睡骤降、心率偏高、压力升高，且严格隔离真实基线
    r_burnout = client.post(
        "/api/v1/demo/seed",
        headers=headers,
        json={"scenario": "exam_burnout"},
    )
    assert r_burnout.status_code == 200, r_burnout.text
    b_body = r_burnout.json()
    assert b_body["is_demo"] is True
    assert b_body["scenario"] == "exam_burnout"
    assert b_body["seeded_metrics"] == 7

    st_burnout = client.get("/api/v1/status/today", headers=headers).json()
    assert st_burnout["has_demo_data"] is True
    assert st_burnout["completeness"]["demo_days"] == 7
    assert st_burnout["completeness"]["valid_real_days"] == 0
    assert st_burnout["completeness"]["baseline_ready"] is False
    assert st_burnout["baseline_7d"] is None
    assert st_burnout["latest_metric"]["deep_sleep_minutes"] < 45
    assert st_burnout["latest_metric"]["resting_hr"] >= 68
    assert st_burnout["latest_metric"]["stress_avg"] >= 70

    # 2. recovery_progress: 14 天微行动回升，报告呈现明显睡眠/情绪正向回升与中置信关联
    r_recovery = client.post(
        "/api/v1/demo/seed?scenario=recovery_progress",
        headers=headers,
    )
    assert r_recovery.status_code == 200, r_recovery.text
    rec_body = r_recovery.json()
    assert rec_body["is_demo"] is True
    assert rec_body["scenario"] == "recovery_progress"
    assert rec_body["seeded_metrics"] == 14

    st_rec = client.get("/api/v1/status/today", headers=headers).json()
    assert st_rec["completeness"]["demo_days"] == 14
    assert st_rec["completeness"]["baseline_ready"] is False

    rep = client.get("/api/v1/reports/weekly?days=14", headers=headers)
    assert rep.status_code == 200, rep.text
    rep_json = rep.json()
    assert rep_json["is_demo_data"] is True
    assert len(rep_json["daily_series"]) == 14
    first_sleep = rep_json["daily_series"][0]["sleep_hours"]
    last_sleep = rep_json["daily_series"][-1]["sleep_hours"]
    first_mood = rep_json["daily_series"][0]["mood_valence"]
    last_mood = rep_json["daily_series"][-1]["mood_valence"]
    assert last_sleep > first_sleep
    assert last_mood > first_mood
    assert any(
        c["activity_type"] == "walking" and c["mood_delta"] is not None and c["mood_delta"] > 0
        for c in rep_json["activity_correlations"]
    )
    assert any(
        c["activity_type"] == "meditation" and c["sample_days"] >= 5
        for c in rep_json["activity_correlations"]
    )


def test_agent_trace_rules_fallback_watch_trigger_and_tcm_wellness(test_env, monkeypatch):
    client = test_env["client"]
    _, headers = _register_and_headers(client, "agent_trace_rules_user")
    monkeypatch.setattr(settings, "llm_api_key", "")

    # 加载期末连熬剧本后触发主动 Agent（无 Key -> 规则引擎无缝回退）
    client.post("/api/v1/demo/seed", headers=headers, json={"scenario": "exam_burnout"})
    gen = client.post(
        "/api/v1/recommendations/generate",
        headers=headers,
        json={"available_minutes": 5, "trigger_source": "today_card", "focus_tag": "auto"},
    )
    assert gen.status_code == 201, gen.text
    item = gen.json()
    assert item["is_fallback"] is True
    assert "context_snapshot" not in item

    trace = item["agent_trace"]
    assert trace is not None
    assert trace["mode"] == "rules"
    assert trace["perception"]["alert_level"] == "burnout_alert"
    assert len(trace["perception"]["triggers"]) >= 2
    assert "is_demo=True" in trace["perception"]["data_basis"]
    assert len(trace["reasoning"]["factors"]) >= 2
    assert trace["intervention"]["style_tag"] == "中式轻养生"
    assert 3 <= trace["intervention"]["duration_minutes"] <= 5
    assert trace["intervention"]["earphone_script"]
    assert "不构成医疗诊断" in trace["disclaimer"]
    assert any(s.get("style_tag") == "中式轻养生" for s in item["suggestions"])

    # 无数据时从手表端点击模拟异常，也能完整返回 3 步推理与模拟标记
    _, empty_headers = _register_and_headers(client, "watch_sim_user")
    sim_gen = client.post(
        "/api/v1/recommendations/generate",
        headers=empty_headers,
        json={"available_minutes": 5, "trigger_source": "watch_anomaly"},
    )
    assert sim_gen.status_code == 201, sim_gen.text
    sim_trace = sim_gen.json()["agent_trace"]
    assert sim_trace["perception"]["alert_level"] == "burnout_alert"
    assert "模拟" in sim_trace["perception"]["data_basis"]

    # 采纳并提交快捷反馈闭环
    sim_id = sim_gen.json()["id"]
    dec = client.post(
        f"/api/v1/recommendations/{sim_id}/decision",
        headers=empty_headers,
        json={"decision": "accepted", "suggestion_index": 0},
    )
    assert dec.status_code == 200
    fb = client.post(
        "/api/v1/feedback",
        headers=empty_headers,
        json={
            "recommendation_id": sim_id,
            "pleasure_score": 5,
            "engagement_score": 4,
            "recovery_effect": "helped",
            "would_repeat": True,
        },
    )
    assert fb.status_code == 201


def test_agent_trace_llm_preserves_deidentification_and_quiet_hours(test_env, monkeypatch):
    client = test_env["client"]
    user, headers = _register_and_headers(client, "agent_llm_privacy_user")
    client.post(
        "/api/v1/checkins",
        headers=headers,
        json={
            "energy_level": 2,
            "mood_valence": 2,
            "stress_feeling": 4,
            "note": "TOP_SECRET_USER_NOTE_DO_NOT_SEND",
        },
    )
    monkeypatch.setattr(settings, "llm_api_key", "server-only-llm-key")
    monkeypatch.setattr("app.services.coaching_service._in_quiet_hours", lambda *args: False)
    captured = {}

    class MockResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "observation": "主观精力与心情略偏低，先给自己留 3 分钟缓冲。",
                                    "evidence": ["近期主观打卡精力偏低"],
                                    "uncertainty": "真实穿戴数据不足，无法作医学判断。",
                                    "suggestions": [
                                        {
                                            "title": "3 分钟内关穴轻按 + 4-6 慢呼吸",
                                            "category": "rest",
                                            "duration_minutes": 3,
                                            "rationale": "温和放慢紧绷节奏。",
                                            "style_tag": "中式轻养生",
                                        }
                                    ],
                                    "agent_trace": {
                                        "perception": {
                                            "alert_level": "attention",
                                            "headline": "主观紧绷感偏高，建议轻量调节",
                                            "triggers": ["主观精力 2/5"],
                                            "data_basis": "依据近期主观打卡统计",
                                        },
                                        "reasoning": {
                                            "headline": "结合当前 5 分钟可用时长筛选低门槛选项",
                                            "factors": ["避开屏蔽类别", "优先轻量放松"],
                                        },
                                        "intervention": {
                                            "micro_action_title": "3 分钟内关穴轻按 + 4-6 慢呼吸",
                                            "category": "rest",
                                            "duration_minutes": 3,
                                            "style_tag": "中式轻养生",
                                            "action_guide": "轻按内关处，吸气 4 秒呼气 6 秒。",
                                            "earphone_script": "先慢下来，轻按手腕内侧跟着呼吸三分钟。",
                                            "pet_mood_hint": "stressed",
                                            "pet_bubble": "一起慢呼吸三分钟喵～",
                                        },
                                    },
                                },
                                ensure_ascii=False,
                            )
                        }
                    }
                ]
            }

    def mock_post(url, *, headers, json, timeout):
        captured["body"] = json["messages"][1]["content"]
        return MockResp()

    monkeypatch.setattr("app.services.coaching_service.httpx.post", mock_post)
    resp = client.post(
        "/api/v1/recommendations/generate",
        headers=headers,
        json={"available_minutes": 5, "trigger_source": "today_card", "focus_tag": "tcm_wellness"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["is_fallback"] is False
    assert body["agent_trace"]["mode"] == "llm"
    assert body["agent_trace"]["intervention"]["style_tag"] == "中式轻养生"
    assert user["id"] not in captured["body"]
    assert user["username"] not in captured["body"]
    assert "TOP_SECRET_USER_NOTE_DO_NOT_SEND" not in captured["body"]
    assert "note" not in captured["body"]
    assert "server-only-llm-key" not in captured["body"]

    # 静默时段绝不调用外部 LLM
    monkeypatch.setattr("app.services.coaching_service._in_quiet_hours", lambda *args: True)
    monkeypatch.setattr(
        "app.services.coaching_service.httpx.post",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("should not call LLM")),
    )
    quiet_resp = client.post("/api/v1/recommendations/generate", headers=headers)
    assert quiet_resp.status_code == 201
    assert quiet_resp.json()["is_fallback"] is True
    assert quiet_resp.json()["suggestions"] == []
    assert "静默时段" in quiet_resp.json()["reason"]
