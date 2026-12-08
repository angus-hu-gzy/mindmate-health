from datetime import datetime, timezone


def _register_and_headers(client, username="student_s4"):
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "password": "password123",
            "nickname": f"昵称_{username}",
            "timezone": "Asia/Shanghai",
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_interests_crud_and_affinity_evolution(test_env):
    client = test_env["client"]
    headers = _register_and_headers(client, "interest_user")

    # 1. 添加兴趣
    create_resp = client.post(
        "/api/v1/interests",
        headers=headers,
        json={"name": "校园慢跑", "category": "movement", "origin": "user_added"},
    )
    assert create_resp.status_code == 201
    interest = create_resp.json()
    assert interest["affinity_score"] == 0.5
    assert interest["try_count"] == 0

    # 重复添加同名称应返回 409
    dup_resp = client.post(
        "/api/v1/interests",
        headers=headers,
        json={"name": "校园慢跑", "category": "movement"},
    )
    assert dup_resp.status_code == 409

    # 2. 记录一次高愉悦/高投入体验，亲和度应上升
    try_resp = client.post(
        f"/api/v1/interests/{interest['id']}/try",
        headers=headers,
        json={
            "actual_minutes": 30,
            "pleasure_score": 5,
            "engagement_score": 5,
            "recovery_effect": "recharged",
            "would_repeat": True,
            "comment": "晚风很舒服",
        },
    )
    assert try_resp.status_code == 201
    try_body = try_resp.json()
    assert try_body["affinity_delta"] > 0
    assert try_body["interest"]["try_count"] == 1
    assert try_body["interest"]["avg_pleasure"] == 5.0
    assert try_body["interest"]["avg_engagement"] == 5.0
    assert try_body["interest"]["affinity_score"] > 0.5

    # 3. 获取动态推荐
    sug_resp = client.get("/api/v1/interests/suggestions", headers=headers)
    assert sug_resp.status_code == 200
    sug_body = sug_resp.json()
    assert len(sug_body["suggestions"]) >= 2
    assert sug_body["suggestions"][0]["kind"] == "favorite"
    assert sug_body["suggestions"][0]["name"] == "校园慢跑"

    # 4. 跨用户隔离
    other_headers = _register_and_headers(client, "other_interest_user")
    assert client.get("/api/v1/interests", headers=other_headers).json() == []
    assert (
        client.delete(f"/api/v1/interests/{interest['id']}", headers=other_headers).status_code
        == 404
    )

    # 5. 更新并删除
    patch_resp = client.patch(
        f"/api/v1/interests/{interest['id']}",
        headers=headers,
        json={"status": "paused"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "paused"

    del_resp = client.delete(f"/api/v1/interests/{interest['id']}", headers=headers)
    assert del_resp.status_code == 204
    assert client.get("/api/v1/interests", headers=headers).json() == []


def test_weekly_report_demo_fallback_and_real_data_priority(test_env):
    client = test_env["client"]
    headers = _register_and_headers(client, "report_user")

    # 1. 加载演示数据后，报告应标记 is_demo_data=True 且包含趋势与关联
    seed_resp = client.post("/api/v1/demo/seed", headers=headers)
    assert seed_resp.status_code == 200

    demo_report = client.get("/api/v1/reports/weekly?days=7", headers=headers)
    assert demo_report.status_code == 200
    body = demo_report.json()
    assert body["is_demo_data"] is True
    assert len(body["daily_series"]) == 7
    assert body["summary"]["avg_sleep_hours"] is not None
    assert body["summary"]["activity_count"] >= 1
    assert len(body["activity_correlations"]) >= 1

    # 2. 写入真实打卡与真实活动后，报告应自动切换为真实数据且不混入演示数据
    act_resp = client.post(
        "/api/v1/activities",
        headers=headers,
        json={
            "activity_type": "running",
            "title": "操场夜跑",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "duration_minutes": 35,
            "idempotency_key": "stage4-run-1",
        },
    )
    assert act_resp.status_code == 201

    checkin_resp = client.post(
        "/api/v1/checkins",
        headers=headers,
        json={"energy_level": 4, "mood_valence": 5, "stress_feeling": 2, "mood_tags": ["轻松"]},
    )
    assert checkin_resp.status_code == 201

    real_report = client.get("/api/v1/reports/weekly?days=7", headers=headers)
    assert real_report.status_code == 200
    real_body = real_report.json()
    assert real_body["is_demo_data"] is False
    assert real_body["summary"]["activity_count"] == 1
    assert real_body["summary"]["total_activity_minutes"] == 35
    assert real_body["summary"]["checkin_count"] == 1
    assert real_body["summary"]["avg_mood"] == 5.0
    assert real_body["activity_correlations"][0]["activity_type"] == "running"


def test_companion_chat_and_interest_fused_recommendation(test_env):
    client = test_env["client"]
    headers = _register_and_headers(client, "companion_s5_user")

    # 添加高亲和度兴趣并记录体验
    i_resp = client.post(
        "/api/v1/interests",
        headers=headers,
        json={"name": "吉他弹唱", "category": "creative", "origin": "user_added"},
    )
    assert i_resp.status_code == 201
    interest_id = i_resp.json()["id"]

    try_resp = client.post(
        f"/api/v1/interests/{interest_id}/try",
        headers=headers,
        json={
            "actual_minutes": 25,
            "pleasure_score": 5,
            "engagement_score": 5,
            "recovery_effect": "recharged",
            "would_repeat": True,
        },
    )
    assert try_resp.status_code == 201

    # 1. 结构化建议应融合高亲和兴趣
    rec_resp = client.post("/api/v1/recommendations/generate", headers=headers)
    assert rec_resp.status_code == 201
    rec_body = rec_resp.json()
    assert any("吉他弹唱" in s["title"] for s in rec_body["suggestions"])

    # 2. 自然语言对话（文本模式）应返回共情回复、追问与微行动
    chat_resp = client.post(
        "/api/v1/companion/chat",
        headers=headers,
        json={"message": "最近复习好累，帮我推荐个放松方式", "history": [], "mode": "text"},
    )
    assert chat_resp.status_code == 200
    chat_body = chat_resp.json()
    assert chat_body["source"] == "local_companion"
    assert chat_body["device_mode"] == "text"
    assert len(chat_body["reply"]) > 0
    assert len(chat_body["follow_up_question"]) > 0
    assert any("吉他弹唱" in ev for ev in chat_body["evidence_used"])

    # 3. 耳机简短语音陪伴模式
    ear_resp = client.post(
        "/api/v1/companion/chat",
        headers=headers,
        json={"message": "压力有点大", "history": [], "mode": "earphone_brief"},
    )
    assert ear_resp.status_code == 200
    assert ear_resp.json()["device_mode"] == "earphone_brief"


def test_body_measurements_and_explainable_wellness_score(test_env):
    client = test_env["client"]
    headers = _register_and_headers(client, "body_score_user")

    # 1. 无数据时评分应诚实标注样本不足
    empty_status = client.get("/api/v1/status/today", headers=headers)
    assert empty_status.status_code == 200
    ws_empty = empty_status.json()["wellness_score"]
    assert ws_empty["total_score"] is None
    assert ws_empty["level"] == "样本不足"

    # 2. 按实际测量时间记录体重和体脂
    measured_iso = "2026-12-07T07:30:00+08:00"
    bm_resp = client.post(
        "/api/v1/body-measurements",
        headers=headers,
        json={"weight_kg": 64.5, "body_fat_pct": 18.2, "measured_at": measured_iso, "note": "晨起空腹"},
    )
    assert bm_resp.status_code == 201
    bm_body = bm_resp.json()
    assert bm_body["weight_kg"] == 64.5
    assert bm_body["body_fat_pct"] == 18.2
    assert bm_body["note"] == "晨起空腹"

    # 3. 结合演示数据与打卡后，应生成可解释 4 维度总分且体成分不混入日内能量采样图
    client.post("/api/v1/demo/seed", headers=headers)
    status_resp = client.get("/api/v1/status/today", headers=headers)
    assert status_resp.status_code == 200
    s_body = status_resp.json()
    assert s_body["latest_body_measurement"]["weight_kg"] == 64.5
    assert all(s["sample_type"] not in {"weight_kg", "body_fat_pct"} for s in s_body["recent_samples"])
    ws = s_body["wellness_score"]
    assert ws["total_score"] is not None
    assert 0 <= ws["total_score"] <= 100
    assert ws["is_demo_based"] is True
    assert len(ws["dimensions"]) == 4
    assert sum(d["effective_weight_pct"] for d in ws["dimensions"] if d["available"]) in (99, 100, 101)
