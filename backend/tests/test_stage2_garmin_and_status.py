from datetime import date, datetime, timezone
import io
import json
import zipfile

from app.models.user import User


def _register_and_auth(client, username: str):
    resp = client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "pass123456", "nickname": username},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    return body["user"], {"Authorization": f"Bearer {body['access_token']}"}


def test_garmin_uds_sleep_merge_and_dedup(test_env):
    client = test_env["client"]
    _, headers = _register_and_auth(client, "garmin_user")

    uds_payload = [
        {
            "userProfilePK": 12345,
            "calendarDate": {"date": "Dec 1, 2026 12:00:00 AM"},
            "restingHeartRate": 58,
            "totalSteps": 8420,
            "allDayStress": {
                "aggregatorList": [
                    {"type": "TOTAL", "averageStressLevel": 24, "maxStressLevel": 68}
                ]
            },
            "bodyBattery": {
                "bodyBatteryStatList": [
                    {
                        "bodyBatteryStatType": "HIGHEST",
                        "statsValue": 92,
                        "statTimestamp": {"date": "Dec 1, 2026 7:00:00 AM"},
                    },
                    {
                        "bodyBatteryStatType": "LOWEST",
                        "statsValue": 35,
                        "statTimestamp": {"date": "Dec 1, 2026 9:00:00 PM"},
                    },
                    {
                        "bodyBatteryStatType": "MOSTRECENT",
                        "statsValue": 41,
                        "statTimestamp": {"date": "Dec 1, 2026 10:30:00 PM"},
                    },
                ]
            },
        }
    ]

    # 1. 首次导入 UDSFile.json
    r1 = client.post(
        "/api/v1/garmin/import-file",
        headers=headers,
        files={
            "file": (
                "UDSFile_2026-12-01.json",
                json.dumps(uds_payload).encode("utf-8"),
                "application/json",
            )
        },
    )
    assert r1.status_code == 200, r1.text
    b1 = r1.json()
    assert b1["status"] == "completed"
    # 1 条 daily metric + 3 条 body_battery sample
    assert b1["inserted_count"] == 4
    assert b1["updated_count"] == 0
    assert b1["skipped_count"] == 0

    # 2. 重复导入同一个 UDSFile.json -> 必须全部跳过，不重复入库
    r2 = client.post(
        "/api/v1/garmin/import-file",
        headers=headers,
        files={
            "file": (
                "UDSFile_2026-12-01.json",
                json.dumps(uds_payload).encode("utf-8"),
                "application/json",
            )
        },
    )
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["inserted_count"] == 0
    assert b2["updated_count"] == 0
    assert b2["skipped_count"] == 4

    # 检查当日状态：未导入睡眠前，missing_fields 必须显式标出缺失 sleep_minutes 与 sleep_score
    st1 = client.get("/api/v1/status/today?target_date=2026-12-01", headers=headers).json()
    assert st1["latest_metric"]["resting_hr"] == 58
    assert st1["latest_metric"]["steps"] == 8420
    assert st1["latest_metric"]["body_battery_current"] == 41
    assert "sleep_minutes" in st1["latest_metric"]["missing_fields"]
    assert "sleep_score" in st1["latest_metric"]["missing_fields"]
    assert len(st1["recent_samples"]) == 3

    # 3. 接着导入同日 sleepData.json -> 合并更新同一条 metric，且保留已有心率/步数
    sleep_payload = [
        {
            "calendarDate": "2026-12-01",
            "sleepStartTimestampGMT": "2026-11-30T23:15:00.0",
            "sleepEndTimestampGMT": "2026-12-01T06:45:00.0",
            "deepSleepSeconds": 5400,
            "lightSleepSeconds": 14400,
            "remSleepSeconds": 6000,
            "sleepScores": {"overallScore": 84},
        }
    ]
    r3 = client.post(
        "/api/v1/garmin/import-file",
        headers=headers,
        files={
            "file": (
                "2026-12-01_sleepData.json",
                json.dumps(sleep_payload).encode("utf-8"),
                "application/json",
            )
        },
    )
    assert r3.status_code == 200
    b3 = r3.json()
    assert b3["updated_count"] == 1
    assert b3["inserted_count"] == 0

    st2 = client.get("/api/v1/status/today?target_date=2026-12-01", headers=headers).json()
    assert st2["latest_metric"]["resting_hr"] == 58
    assert st2["latest_metric"]["steps"] == 8420
    assert st2["latest_metric"]["sleep_minutes"] == 430
    assert st2["latest_metric"]["sleep_score"] == 84
    assert st2["latest_metric"]["missing_fields"] == []


def test_garmin_csv_zip_and_security_validation(test_env):
    client = test_env["client"]
    _, headers = _register_and_auth(client, "csv_zip_user")

    # 1. 不支持的扩展名必须返回 400
    bad_ext = client.post(
        "/api/v1/garmin/import-file",
        headers=headers,
        files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # 2. Garmin Activities.csv 导入（包含 "--" 缺失值和千分位热量）
    csv_content = (
        "Activity Type,Date,Favorite,Title,Distance,Calories,Time,Avg HR,Max HR\n"
        'Running,2026-12-02 18:10:00,false,操场慢跑,5.12,"1,020",0:32:15,148,169\n'
        "Walking,2026-12-02 20:00:00,false,晚饭散步,1.80,85,22:30,--,--\n"
    )
    r_csv = client.post(
        "/api/v1/garmin/import-file",
        headers=headers,
        files={"file": ("Activities.csv", csv_content.encode("utf-8"), "text/csv")},
    )
    assert r_csv.status_code == 200, r_csv.text
    assert r_csv.json()["inserted_count"] == 2

    # 重复导入相同 CSV 应全部跳过
    r_csv_dup = client.post(
        "/api/v1/garmin/import-file",
        headers=headers,
        files={"file": ("Activities.csv", csv_content.encode("utf-8"), "text/csv")},
    )
    assert r_csv_dup.json()["skipped_count"] == 2

    # 3. ZIP 压缩包导入（含合法 UDSFile + 恶意路径遍历条目）
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "DI_CONNECT/DI-Connect-Aggregator/UDSFile_2026-12-02.json",
            json.dumps(
                [
                    {
                        "calendarDate": "2026-12-02",
                        "restingHeartRate": 60,
                        "totalSteps": 9100,
                    }
                ]
            ),
        )
        zf.writestr("../escape.json", "{}")
    buf.seek(0)

    r_zip = client.post(
        "/api/v1/garmin/import-file",
        headers=headers,
        files={"file": ("garmin_export.zip", buf.getvalue(), "application/zip")},
    )
    assert r_zip.status_code == 200
    zb = r_zip.json()
    assert zb["inserted_count"] == 1
    assert zb["error_count"] == 1
    assert zb["status"] == "partial"


def test_developer_only_personal_api_guard(test_env, monkeypatch):
    client = test_env["client"]
    SessionLocal = test_env["session_factory"]
    user, headers = _register_and_auth(client, "normal_student")

    # 普通多用户禁止访问开发者个人 API
    r_forbidden = client.post("/api/v1/garmin/sync-personal", headers=headers)
    assert r_forbidden.status_code == 403

    # 设为开发者后，在未配置个人 key 时返回 503 提示（TestEnv 中配置了测试 key，清空测试它）
    with SessionLocal() as db:
        u = db.query(User).filter(User.id == user["id"]).first()
        u.is_developer = True
        db.commit()

    from app.config import settings

    monkeypatch.setattr(settings, "garmin_personal_developer_user_id", "another-user-id")
    mismatched = client.post("/api/v1/garmin/sync-personal", headers=headers)
    assert mismatched.status_code == 403

    monkeypatch.setattr(settings, "garmin_personal_developer_user_id", user["id"])
    monkeypatch.setattr(settings, "garmin_personal_api_key", "")
    r_unconfigured = client.post("/api/v1/garmin/sync-personal", headers=headers)
    assert r_unconfigured.status_code == 503


def test_personal_api_is_mocked_and_token_never_leaves_backend(test_env, monkeypatch):
    client = test_env["client"]
    SessionLocal = test_env["session_factory"]
    user, headers = _register_and_auth(client, "personal_api_owner")

    with SessionLocal() as db:
        db.query(User).filter(User.id == user["id"]).update({"is_developer": True})
        db.commit()

    from app.config import settings

    monkeypatch.setattr(settings, "garmin_personal_developer_user_id", user["id"])
    monkeypatch.setattr(settings, "garmin_personal_api_key", "mock-secret-garmin-key")
    captured = {}

    class MockResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"access_token": "mock-access-token", "expires_in": 86400}

    def mock_post(url, *, headers, timeout):
        captured.update(url=url, headers=headers, timeout=timeout)
        return MockResponse()

    monkeypatch.setattr("app.connectors.garmin_personal_api.httpx.post", mock_post)
    response = client.post("/api/v1/garmin/sync-personal", headers=headers)

    assert response.status_code == 200, response.text
    assert captured["url"].endswith("/personal-api-key/token")
    assert captured["headers"]["Authorization"] == "ApiKey mock-secret-garmin-key"
    assert response.json()["token_keys"] == ["access_token", "expires_in"]
    assert "mock-secret-garmin-key" not in response.text
    assert "mock-access-token" not in response.text


def test_demo_isolation_and_real_baseline_gating(test_env):
    client = test_env["client"]
    _, headers = _register_and_auth(client, "baseline_user")

    # 1. 加载 5 天演示数据：has_demo_data=True，但 baseline_ready 必须仍为 False
    seed_resp = client.post("/api/v1/demo/seed", headers=headers)
    assert seed_resp.status_code == 200
    assert seed_resp.json()["is_demo"] is True

    st_demo = client.get("/api/v1/status/today", headers=headers).json()
    assert st_demo["has_demo_data"] is True
    assert st_demo["latest_metric"]["is_demo"] is True
    assert st_demo["completeness"]["demo_days"] == 5
    assert st_demo["completeness"]["valid_real_days"] == 0
    assert st_demo["completeness"]["baseline_ready"] is False
    assert st_demo["baseline_7d"] is None

    # 2. 录入 1 条真实手动活动 + 3 天真实 Garmin 数据
    act_resp = client.post(
        "/api/v1/activities",
        headers=headers,
        json={
            "idempotency_key": "real-study-1",
            "activity_type": "study",
            "title": "真实线性代数自习",
            "started_at": datetime.now(timezone.utc).isoformat(),
            "duration_minutes": 50,
        },
    )
    assert act_resp.status_code == 201

    real_uds = [
        {"calendarDate": "2026-12-01", "restingHeartRate": 60, "totalSteps": 6000, "sleepSeconds": 25200},
        {"calendarDate": "2026-12-02", "restingHeartRate": 62, "totalSteps": 8000, "sleepSeconds": 27000},
        {"calendarDate": "2026-12-03", "restingHeartRate": 59, "totalSteps": 7000, "sleepSeconds": 26400},
    ]
    imp_resp = client.post(
        "/api/v1/garmin/import-file",
        headers=headers,
        files={"file": ("UDSFile_3days.json", json.dumps(real_uds).encode("utf-8"), "application/json")},
    )
    assert imp_resp.status_code == 200
    assert imp_resp.json()["inserted_count"] == 3

    # 3. 清除演示数据：真实活动与 3 天真实 Garmin 数据必须保留，且个人 7 日基线生效
    clr_resp = client.delete("/api/v1/demo/clear", headers=headers)
    assert clr_resp.status_code == 200
    assert clr_resp.json()["deleted_metrics"] == 5

    st_real = client.get("/api/v1/status/today?target_date=2026-12-03", headers=headers).json()
    assert st_real["completeness"]["valid_real_days"] == 3
    assert st_real["completeness"]["demo_days"] == 0
    assert st_real["completeness"]["baseline_ready"] is True
    assert st_real["baseline_7d"] is not None
    assert st_real["baseline_7d"]["sample_days"] == 3
    assert st_real["baseline_7d"]["avg_steps"] == 7000.0

    # 真实手动活动仍然存在
    acts = client.get("/api/v1/activities", headers=headers).json()
    assert len(acts) == 1
    assert acts[0]["title"] == "真实线性代数自习"


def test_manual_activity_idempotency_and_checkin_ownership(test_env):
    client = test_env["client"]
    _, headers_a = _register_and_auth(client, "owner_a")
    _, headers_b = _register_and_auth(client, "owner_b")

    now_iso = datetime.now(timezone.utc).isoformat()

    # 用户 A 同日记录两次相同类型活动（不同 idempotency_key）必须都成功
    a1 = client.post(
        "/api/v1/activities",
        headers=headers_a,
        json={
            "idempotency_key": "k-morning",
            "activity_type": "study",
            "title": "早间英语阅读",
            "started_at": now_iso,
            "duration_minutes": 40,
        },
    )
    a2 = client.post(
        "/api/v1/activities",
        headers=headers_a,
        json={
            "idempotency_key": "k-evening",
            "activity_type": "study",
            "title": "晚间专业课复习",
            "started_at": now_iso,
            "duration_minutes": 60,
        },
    )
    assert a1.status_code == 201
    assert a2.status_code == 201
    assert a1.json()["id"] != a2.json()["id"]

    # 相同 idempotency_key 重复提交返回同一条记录，不产生重复数据
    a1_dup = client.post(
        "/api/v1/activities",
        headers=headers_a,
        json={
            "idempotency_key": "k-morning",
            "activity_type": "study",
            "title": "早间英语阅读",
            "started_at": now_iso,
            "duration_minutes": 40,
        },
    )
    assert a1_dup.json()["id"] == a1.json()["id"]
    assert len(client.get("/api/v1/activities", headers=headers_a).json()) == 2

    # 用户 B 试图把情绪打卡关联到用户 A 的活动 ID，必须被拒绝 (404)
    cross_checkin = client.post(
        "/api/v1/checkins",
        headers=headers_b,
        json={
            "energy_level": 4,
            "mood_valence": 4,
            "context_activity_id": a1.json()["id"],
        },
    )
    assert cross_checkin.status_code == 404

    # 用户 A 关联自己的活动打卡成功
    ok_checkin = client.post(
        "/api/v1/checkins",
        headers=headers_a,
        json={
            "energy_level": 4,
            "mood_valence": 5,
            "stress_feeling": 2,
            "mood_tags": ["专注", "充实"],
            "context_activity_id": a1.json()["id"],
        },
    )
    assert ok_checkin.status_code == 201
    assert ok_checkin.json()["source"] == "manual"
    assert ok_checkin.json()["is_demo"] is False


def test_today_status_uses_user_local_day_for_history(test_env):
    client = test_env["client"]
    _, headers = _register_and_auth(client, "timezone_user")

    # 16:30 UTC on Nov 30 is 00:30 on Dec 1 in the user's Asia/Shanghai zone.
    activity = client.post(
        "/api/v1/activities",
        headers=headers,
        json={
            "idempotency_key": "local-midnight-activity",
            "activity_type": "study",
            "title": "本地日期跨日活动",
            "started_at": "2026-11-30T16:30:00+00:00",
            "duration_minutes": 30,
        },
    )
    assert activity.status_code == 201, activity.text

    status_response = client.get(
        "/api/v1/status/today?target_date=2026-12-01", headers=headers
    )
    assert status_response.status_code == 200
    assert [item["id"] for item in status_response.json()["timeline_activities"]] == [
        activity.json()["id"]
    ]


def test_garmin_rejects_non_finite_and_out_of_range_values(test_env):
    client = test_env["client"]
    _, headers = _register_and_auth(client, "invalid_metrics_user")
    payload = [
        {
            "calendarDate": "2026-12-04",
            "restingHeartRate": float("nan"),
            "totalSteps": 999999999,
            "bodyBattery": {
                "bodyBatteryStatList": [
                    {
                        "bodyBatteryStatType": "HIGHEST",
                        "statsValue": 150,
                        "statTimestamp": "2026-12-04T12:00:00Z",
                    }
                ]
            },
        }
    ]
    response = client.post(
        "/api/v1/garmin/import-file",
        headers=headers,
        files={"file": ("UDSFile_invalid.json", json.dumps(payload).encode(), "application/json")},
    )
    assert response.status_code == 200, response.text
    batch = response.json()
    assert batch["status"] == "partial"
    assert batch["error_count"] >= 2

    status_response = client.get(
        "/api/v1/status/today?target_date=2026-12-04", headers=headers
    )
    metric = status_response.json()["latest_metric"]
    assert metric["resting_hr"] is None
    assert metric["steps"] is None
    assert metric["body_battery_high"] is None


def test_garmin_malformed_json_returns_failed_batch(test_env):
    client = test_env["client"]
    _, headers = _register_and_auth(client, "malformed_json_user")
    response = client.post(
        "/api/v1/garmin/import-file",
        headers=headers,
        files={"file": ("UDSFile_broken.json", b"{invalid", "application/json")},
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "failed"
    assert response.json()["error_count"] == 1
    assert "JSON 解析失败" in response.json()["error_summary"][0]["reason"]


def test_health_and_import_batches_are_user_scoped(test_env):
    client = test_env["client"]
    _, owner_headers = _register_and_auth(client, "health_owner")
    _, other_headers = _register_and_auth(client, "health_other")
    imported = client.post(
        "/api/v1/garmin/import-file",
        headers=owner_headers,
        files={
            "file": (
                "UDSFile_owner.json",
                json.dumps([{"calendarDate": "2026-12-04", "totalSteps": 5000}]).encode(),
                "application/json",
            )
        },
    )
    assert imported.status_code == 200, imported.text

    owner_status = client.get(
        "/api/v1/status/today?target_date=2026-12-04", headers=owner_headers
    )
    other_status = client.get(
        "/api/v1/status/today?target_date=2026-12-04&user_id=ignored-owner-id",
        headers=other_headers,
    )
    assert owner_status.json()["latest_metric"]["steps"] == 5000
    assert other_status.json()["latest_metric"] is None
    assert client.get("/api/v1/garmin/batches", headers=other_headers).json() == []


def test_request_validation_rejects_invalid_timezone_and_unbounded_tags(test_env):
    client = test_env["client"]
    invalid_timezone = client.post(
        "/api/v1/auth/register",
        json={
            "username": "bad_timezone",
            "password": "pass123456",
            "nickname": "bad_timezone",
            "timezone": "Not/A_Real_Zone",
        },
    )
    assert invalid_timezone.status_code == 422

    _, headers = _register_and_auth(client, "bounded_tags")
    too_many_tags = client.post(
        "/api/v1/checkins",
        headers=headers,
        json={"energy_level": 3, "mood_valence": 3, "mood_tags": [f"tag-{n}" for n in range(21)]},
    )
    assert too_many_tags.status_code == 422
