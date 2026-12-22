import json

from app.config import settings
from app.services.coaching_service import _in_quiet_hours as _real_in_quiet_hours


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


def test_weekly_report_prefer_demo_preserves_14d_recovery_after_watch_checkin(test_env):
    client = test_env["client"]
    _, headers = _register_and_headers(client, "prefer_demo_report_user")

    seed = client.post(
        "/api/v1/demo/seed",
        headers=headers,
        json={"scenario": "recovery_progress"},
    )
    assert seed.status_code == 200, seed.text

    # 模拟手表端刚提交 1 条真实主观打卡
    ck = client.post(
        "/api/v1/checkins",
        headers=headers,
        json={"energy_level": 2, "mood_valence": 2, "stress_feeling": 4, "note": "手表端 3 秒打卡"},
    )
    assert ck.status_code == 201, ck.text

    # prefer_demo=true：保留完整 14 天演示趋势并合并实时主观打卡
    demo_rep = client.get("/api/v1/reports/weekly?days=14&prefer_demo=true", headers=headers)
    assert demo_rep.status_code == 200, demo_rep.text
    demo_body = demo_rep.json()
    assert demo_body["is_demo_data"] is True
    assert len(demo_body["daily_series"]) == 14
    assert all(p["sleep_hours"] is not None for p in demo_body["daily_series"])
    assert demo_body["summary"]["checkin_count"] == 15  # 14 天演示打卡 + 1 条实时打卡
    assert "已同步展示你刚提交的实时互动打卡" in demo_body["data_notice"]

    # 默认 prefer_demo=false：保持原有真实数据优先隔离语义
    real_rep = client.get("/api/v1/reports/weekly?days=14", headers=headers)
    assert real_rep.status_code == 200, real_rep.text
    real_body = real_rep.json()
    assert real_body["is_demo_data"] is False
    assert real_body["summary"]["checkin_count"] == 1
    assert all(p["sleep_hours"] is None for p in real_body["daily_series"])


def test_agent_intervention_copy_stays_synced_with_lead_suggestion(test_env, monkeypatch):
    client = test_env["client"]
    _, headers = _register_and_headers(client, "synced_copy_user")
    monkeypatch.setattr(settings, "llm_api_key", "")

    # 创建高亲和度且已有正向反馈的兴趣类别，使 suggestions[0] 覆盖初始轻养生预设动作
    interest = client.post(
        "/api/v1/interests",
        headers=headers,
        json={"name": "校园慢走摄影", "category": "movement", "origin": "user_added"},
    )
    assert interest.status_code == 201
    interest_id = interest.json()["id"]
    client.post(
        f"/api/v1/interests/{interest_id}/try",
        headers=headers,
        json={
            "actual_minutes": 15,
            "pleasure_score": 5,
            "engagement_score": 5,
            "recovery_effect": "recharged",
            "would_repeat": True,
        },
    )
    # 先生成并采纳一次 movement 反馈，使 movement 成为 preferred_category 排到首位
    first = client.post("/api/v1/recommendations/generate", headers=headers).json()
    idx = next(i for i, s in enumerate(first["suggestions"]) if s["category"] == "movement")
    client.post(
        f"/api/v1/recommendations/{first['id']}/decision",
        headers=headers,
        json={"decision": "accepted", "suggestion_index": idx},
    )
    client.post(
        "/api/v1/feedback",
        headers=headers,
        json={
            "recommendation_id": first["id"],
            "pleasure_score": 5,
            "engagement_score": 5,
            "recovery_effect": "helped",
            "would_repeat": True,
        },
    )

    rec = client.post("/api/v1/recommendations/generate", headers=headers)
    assert rec.status_code == 201, rec.text
    body = rec.json()
    lead = body["suggestions"][0]
    iv = body["agent_trace"]["intervention"]
    assert iv["micro_action_title"] == lead["title"]
    assert lead["title"] in iv["earphone_script"]
    assert lead["title"] in iv["pet_bubble"]
    if lead.get("style_tag") != "中式轻养生":
        assert "太阳穴" not in iv["earphone_script"]
        assert "温水" not in iv["pet_bubble"]


def test_demo_mode_recommendation_observation_aligns_with_agent_trace(test_env, monkeypatch):
    client = test_env["client"]
    _, headers = _register_and_headers(client, "aligned_demo_obs_user")
    monkeypatch.setattr(settings, "llm_api_key", "")

    for scenario in ("exam_burnout", "recovery_progress"):
        client.post("/api/v1/demo/seed", headers=headers, json={"scenario": scenario})
        # 在演示模式下提交一条真实主观打卡，校验刷新推理能立即吸收实时主观状态
        if scenario == "exam_burnout":
            client.post(
                "/api/v1/checkins",
                headers=headers,
                json={"energy_level": 1, "mood_valence": 2, "stress_feeling": 5},
            )
        gen = client.post(
            "/api/v1/recommendations/generate",
            headers=headers,
            json={"available_minutes": 5, "trigger_source": "today_card", "focus_tag": "auto"},
        )
        assert gen.status_code == 201, gen.text
        item = gen.json()
        headline = item["agent_trace"]["perception"]["headline"]
        assert headline in item["observation"]
        assert "没有主观打卡" not in item["observation"]
        assert "is_demo=True" in item["uncertainty"]
        assert "真实穿戴数据不足" in item["uncertainty"]
        assert "医疗诊断" in item["uncertainty"]
        if scenario == "exam_burnout":
            assert any("实时主观打卡" in f for f in item["agent_trace"]["reasoning"]["factors"])


def test_prefer_demo_on_account_with_historical_real_garmin_data(test_env, monkeypatch):
    """已有历史真实 Garmin 导入记录的账号在开启演示剧本时，prefer_demo=True 可正常预览演示状态与推理，且绝不污染真实基线。"""
    client = test_env["client"]
    _, headers = _register_and_headers(client, "real_plus_demo_user")
    monkeypatch.setattr(settings, "llm_api_key", "")

    real_uds = [
        {"calendarDate": "2026-11-26", "restingHeartRate": 56, "totalSteps": 9100, "sleepSeconds": 27000},
        {"calendarDate": "2026-11-27", "restingHeartRate": 57, "totalSteps": 8800, "sleepSeconds": 26400},
        {"calendarDate": "2026-11-28", "restingHeartRate": 55, "totalSteps": 9500, "sleepSeconds": 27600},
    ]
    imp = client.post(
        "/api/v1/garmin/import-file",
        headers=headers,
        files={"file": ("UDSFile_nov.json", json.dumps(real_uds).encode("utf-8"), "application/json")},
    )
    assert imp.status_code == 200

    # 加载期末连熬 7 天演示剧本
    client.post("/api/v1/demo/seed", headers=headers, json={"scenario": "exam_burnout"})

    # 默认 prefer_demo=false：优先返回真实导入的最新记录（2026-11-28）
    st_default = client.get("/api/v1/status/today", headers=headers).json()
    assert st_default["latest_metric"]["is_demo"] is False
    assert st_default["latest_metric"]["resting_hr"] == 55

    # prefer_demo=true：今日状态展示刚切换的演示剧本（心率 70、电量 22），同时真实天数仍严格为 3
    st_demo = client.get("/api/v1/status/today?prefer_demo=true", headers=headers).json()
    assert st_demo["latest_metric"]["is_demo"] is True
    assert st_demo["latest_metric"]["resting_hr"] == 70
    assert st_demo["latest_metric"]["body_battery_current"] == 22
    assert st_demo["completeness"]["valid_real_days"] == 3
    assert st_demo["completeness"]["demo_days"] == 7

    # 生成主动 Agent 推理（prefer_demo=true）也能准确感知演示连熬异常
    rec = client.post(
        "/api/v1/recommendations/generate",
        headers=headers,
        json={"available_minutes": 5, "trigger_source": "today_card", "prefer_demo": True},
    )
    assert rec.status_code == 201
    assert rec.json()["agent_trace"]["perception"]["alert_level"] == "burnout_alert"


def test_quiet_hours_clock_window_and_interactive_late_night_trigger(test_env, monkeypatch):
    """直接验证跨午夜静默窗口计算，以及夜间 23:30 后主动点击演示/手表异常仍能本地响应且不调外部 LLM。"""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Asia/Shanghai")
    qh = {"start": "23:30", "end": "07:30"}
    assert _real_in_quiet_hours(datetime(2026, 12, 21, 15, 45, tzinfo=timezone.utc), qh, tz) is True  # 23:45 CST
    assert _real_in_quiet_hours(datetime(2026, 12, 21, 18, 15, tzinfo=timezone.utc), qh, tz) is True  # 02:15 CST
    assert _real_in_quiet_hours(datetime(2026, 12, 21, 6, 0, tzinfo=timezone.utc), qh, tz) is False   # 14:00 CST

    client = test_env["client"]
    _, headers = _register_and_headers(client, "late_night_demo_user")
    monkeypatch.setattr(settings, "llm_api_key", "configured-secret")
    monkeypatch.setattr("app.services.coaching_service._in_quiet_hours", lambda *args: True)
    monkeypatch.setattr(
        "app.services.coaching_service.httpx.post",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("LLM must be skipped during quiet hours")),
    )

    late_watch = client.post(
        "/api/v1/recommendations/generate",
        headers=headers,
        json={"available_minutes": 5, "trigger_source": "watch_anomaly"},
    )
    assert late_watch.status_code == 201, late_watch.text
    lw = late_watch.json()
    assert lw["is_fallback"] is True
    assert len(lw["suggestions"]) >= 1
    assert "静默时段" in lw["reason"]


def test_e2e_audit_regressions_scenario_switch_tcm_focus_and_negated_disclaimer(test_env, monkeypatch):
    """回归实测发现的 3 个边界问题：
    1) 先在期末连熬剧本做疲惫手表打卡，再切回升剧本时旧打卡不应继续拉响连熬预警；
    2) LLM 输出『不构成医疗诊断或治疗』免责语不应误触发医疗违规回退，且 focus_tag=tcm_wellness 必保中式轻养生置顶；
    3) 真正违规的医疗断言仍被拦截。
    """
    from app.services.coaching_service import _has_prohibited_medical_claim

    assert _has_prohibited_medical_claim("仅作日常参考，不构成医疗诊断或治疗建议。") is False
    assert _has_prohibited_medical_claim("心率不能作医学诊断，不做治疗结论。") is False
    assert _has_prohibited_medical_claim("根据心率诊断你患有焦虑症，需要药物治疗。") is True

    client = test_env["client"]
    _, headers = _register_and_headers(client, "e2e_regression_user")
    monkeypatch.setattr(settings, "llm_api_key", "")

    # 1. 加载连熬剧本 -> 手表提交疲惫打卡 -> 再切到 14 天回升剧本 -> 预警应恢复为 normal
    client.post("/api/v1/demo/seed", headers=headers, json={"scenario": "exam_burnout"})
    client.post(
        "/api/v1/checkins",
        headers=headers,
        json={"energy_level": 2, "mood_valence": 2, "stress_feeling": 4},
    )
    client.post("/api/v1/demo/seed", headers=headers, json={"scenario": "recovery_progress"})
    rec_after_switch = client.post(
        "/api/v1/recommendations/generate",
        headers=headers,
        json={"available_minutes": 5, "trigger_source": "today_card", "prefer_demo": True},
    )
    assert rec_after_switch.status_code == 200 or rec_after_switch.status_code == 201
    assert rec_after_switch.json()["agent_trace"]["perception"]["alert_level"] == "normal"

    # 2. LLM 带免责语不被误杀，且点击 focus_tag=tcm_wellness 时即使模型漏给轻养生标签也保底置顶中式轻养生
    monkeypatch.setattr(settings, "llm_api_key", "server-only-key")

    class MockLLMResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "observation": "近期恢复趋势平稳，适合做一次轻松微行动。",
                                    "evidence": ["睡眠与电量稳步回升"],
                                    "uncertainty": "基于演示数据，不构成医疗诊断或治疗建议。",
                                    "suggestions": [
                                        {
                                            "title": "5 分钟手账涂鸦放空",
                                            "category": "creative",
                                            "duration_minutes": 5,
                                            "rationale": "结合创作偏好放松。",
                                            "style_tag": "兴趣探索",
                                        }
                                    ],
                                },
                                ensure_ascii=False,
                            )
                        }
                    }
                ]
            }

    monkeypatch.setattr("app.services.coaching_service.httpx.post", lambda *a, **kw: MockLLMResp())
    tcm_rec = client.post(
        "/api/v1/recommendations/generate",
        headers=headers,
        json={"available_minutes": 5, "trigger_source": "today_card", "focus_tag": "tcm_wellness", "prefer_demo": True},
    )
    assert tcm_rec.status_code == 201, tcm_rec.text
    tcm_body = tcm_rec.json()
    assert tcm_body["is_fallback"] is False
    assert tcm_body["suggestions"][0]["style_tag"] == "中式轻养生"
    assert tcm_body["agent_trace"]["intervention"]["style_tag"] == "中式轻养生"




