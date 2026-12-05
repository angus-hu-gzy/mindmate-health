from datetime import date, datetime, timezone
from pathlib import Path

from app.core.cache import user_cache
from app.models.coaching import ActionRecord, Feedback, Interest, Recommendation
from app.models.health import (
    Activity,
    DataImportBatch,
    MoodCheckin,
    WearableMetric,
    WearableSample,
)
from app.models.user import User, UserPreference


def _register_and_auth(client, username: str, password: str = "pass123456", nickname: str = "测试同学"):
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "password": password,
            "nickname": nickname,
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    return body["user"], headers


def test_healthz_never_exposes_secrets(test_env):
    client = test_env["client"]
    resp = client.get("/api/v1/healthz")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert data["llm_configured"] is True
    assert data["garmin_personal_api_configured"] is True
    assert "secret-test-llm-key" not in resp.text
    assert "secret-garmin-key" not in resp.text


def test_auth_and_strict_ownership_protection(test_env):
    client = test_env["client"]

    # 未认证禁止访问任何个人接口
    assert client.get("/api/v1/me").status_code == 401
    assert client.get("/api/v1/me/preferences").status_code == 401
    assert client.get("/api/v1/me/export").status_code == 401
    assert client.delete("/api/v1/me").status_code == 401

    # 伪造 token 禁止访问
    assert client.get("/api/v1/me", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code == 401

    user_a, headers_a = _register_and_auth(client, "student_a", nickname="同学A")
    user_b, headers_b = _register_and_auth(client, "student_b", nickname="同学B")

    # 重复用户名返回 409
    dup = client.post(
        "/api/v1/auth/register",
        json={"username": "student_a", "password": "pass123456", "nickname": "重复"},
    )
    assert dup.status_code == 409

    # 错误密码返回 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"username": "student_a", "password": "wrong_password"},
    )
    assert bad_login.status_code == 401

    # 正确登录成功
    ok_login = client.post(
        "/api/v1/auth/login",
        json={"username": "student_a", "password": "pass123456"},
    )
    assert ok_login.status_code == 200

    # 用户 A 修改自己的偏好，不影响用户 B
    put_resp = client.put(
        "/api/v1/me/preferences",
        headers=headers_a,
        json={
            "companion_style": "quiet_minimal",
            "muted_categories": ["high_intensity_workout"],
            "allow_ai_analysis": False,
        },
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["user_id"] == user_a["id"]
    assert put_resp.json()["allow_ai_analysis"] is False

    pref_b = client.get("/api/v1/me/preferences", headers=headers_b).json()
    assert pref_b["user_id"] == user_b["id"]
    assert pref_b["allow_ai_analysis"] is True
    assert pref_b["muted_categories"] == []


def test_data_completeness_blocks_insufficient_or_demo_baselines(test_env):
    client = test_env["client"]
    SessionLocal = test_env["session_factory"]

    user, headers = _register_and_auth(client, "completeness_user")
    uid = user["id"]
    now = datetime.now(timezone.utc)

    # 1. 仅写入 5 天演示数据，真实天数仍为 0，绝不允许 baseline_ready=True
    with SessionLocal() as db:
        for i in range(1, 6):
            db.add(
                WearableMetric(
                    user_id=uid,
                    metric_date=date(2026, 11, i),
                    sleep_minutes=420,
                    source="demo",
                    is_demo=True,
                    measured_at=now,
                    synced_at=now,
                    missing_fields=[],
                )
            )
        db.commit()

    r1 = client.get("/api/v1/me/completeness", headers=headers).json()
    assert r1["valid_real_days"] == 0
    assert r1["demo_days"] == 5
    assert r1["baseline_ready"] is False
    assert r1["status"] == "no_real_data"

    # 2. 写入 2 天真实数据（少于最低要求 3 天），仍不允许基线就绪
    with SessionLocal() as db:
        for i in range(1, 3):
            db.add(
                WearableMetric(
                    user_id=uid,
                    metric_date=date(2026, 12, i),
                    sleep_minutes=410,
                    source="garmin_file",
                    is_demo=False,
                    measured_at=now,
                    synced_at=now,
                    missing_fields=["body_battery_current"],
                )
            )
        db.commit()

    r2 = client.get("/api/v1/me/completeness", headers=headers).json()
    assert r2["valid_real_days"] == 2
    assert r2["baseline_ready"] is False
    assert r2["status"] == "insufficient_data"

    # 3. 补足第 3 天真实数据，基线状态转为 ready
    with SessionLocal() as db:
        db.add(
            WearableMetric(
                user_id=uid,
                metric_date=date(2026, 12, 3),
                sleep_minutes=435,
                source="garmin_file",
                is_demo=False,
                measured_at=now,
                synced_at=now,
                missing_fields=[],
            )
        )
        db.commit()

    r3 = client.get("/api/v1/me/completeness", headers=headers).json()
    assert r3["valid_real_days"] == 3
    assert r3["baseline_ready"] is True
    assert r3["status"] == "ready"


def test_export_and_full_account_deletion_across_all_assets(test_env):
    client = test_env["client"]
    SessionLocal = test_env["session_factory"]
    storage_dir: Path = test_env["storage_dir"]

    user_target, headers_target = _register_and_auth(client, "delete_me", nickname="待注销用户")
    user_keep, headers_keep = _register_and_auth(client, "keep_me", nickname="保留用户")
    uid = user_target["id"]
    now = datetime.now(timezone.utc)

    # 在全部 11 张表以及上传文件、缓存、个人授权凭据中写入目标用户的数据
    upload_dir = storage_dir / "uploads" / uid
    upload_dir.mkdir(parents=True, exist_ok=True)
    uploaded_file = upload_dir / "garmin_export.json"
    uploaded_file.write_text('{"sample": true}', encoding="utf-8")

    cred_dir = storage_dir / "credentials" / uid
    cred_dir.mkdir(parents=True, exist_ok=True)
    cred_file = cred_dir / "garmin_personal_token.json"
    cred_file.write_text('{"token": "demo"}', encoding="utf-8")

    user_cache.set(uid, "today_summary", {"cached": True})

    with SessionLocal() as db:
        batch = DataImportBatch(
            user_id=uid,
            source="garmin_file",
            file_name="garmin_export.json",
            file_path=str(uploaded_file),
            status="completed",
            total_records=1,
            inserted_count=1,
            is_demo=False,
        )
        db.add(batch)
        db.flush()

        db.add(
            WearableMetric(
                user_id=uid,
                import_batch_id=batch.id,
                metric_date=date(2026, 12, 4),
                sleep_minutes=400,
                resting_hr=62,
                steps=6500,
                body_battery_current=55,
                source="garmin_file",
                is_demo=False,
                measured_at=now,
                synced_at=now,
                missing_fields=["rem_sleep_minutes"],
            )
        )
        db.add(
            WearableSample(
                user_id=uid,
                import_batch_id=batch.id,
                sample_type="heart_rate",
                sample_time=now,
                value_num=68.0,
                unit="bpm",
                source="garmin_file",
                is_demo=False,
                measured_at=now,
                synced_at=now,
            )
        )
        act = Activity(
            user_id=uid,
            idempotency_key="manual-key-1",
            activity_type="study",
            title="图书馆自习",
            started_at=now,
            duration_minutes=90,
            source="manual",
            is_demo=False,
            measured_at=now,
            synced_at=now,
        )
        db.add(act)
        db.flush()

        db.add(
            MoodCheckin(
                user_id=uid,
                checked_at=now,
                energy_level=3,
                mood_valence=4,
                stress_feeling=2,
                mood_tags=["专注"],
                context_activity_id=act.id,
                source="manual",
                is_demo=False,
                measured_at=now,
                synced_at=now,
            )
        )
        interest = Interest(user_id=uid, name="吉他弹唱", category="music")
        db.add(interest)
        db.flush()

        rec = Recommendation(
            user_id=uid,
            observation="下午久坐时间较长",
            evidence=["连续学习 90 分钟"],
            uncertainty="缺少当天后半段心率采样",
            suggestions=[{"title": "户外散步 15 分钟", "category": "walk"}],
            reason="轻度活动有助于恢复注意力",
            status="accepted",
        )
        db.add(rec)
        db.flush()

        action = ActionRecord(
            user_id=uid,
            recommendation_id=rec.id,
            interest_id=interest.id,
            title="户外散步 15 分钟",
            category="walk",
            planned_minutes=15,
            actual_minutes=15,
            status="completed",
        )
        db.add(action)
        db.flush()

        db.add(
            Feedback(
                user_id=uid,
                action_record_id=action.id,
                recommendation_id=rec.id,
                pleasure_score=4,
                engagement_score=4,
                recovery_effect="energized",
                would_repeat=True,
            )
        )
        db.commit()

    # 1. 验证数据导出完整且不泄露密码哈希、不混入其他用户
    export_resp = client.get("/api/v1/me/export", headers=headers_target)
    assert export_resp.status_code == 200
    exported = export_resp.json()
    assert exported["user"]["id"] == uid
    assert "password_hash" not in exported["user"]
    assert len(exported["data_import_batches"]) == 1
    assert len(exported["wearable_metrics"]) == 1
    assert exported["wearable_metrics"][0]["source"] == "garmin_file"
    assert exported["wearable_metrics"][0]["is_demo"] is False
    assert len(exported["wearable_samples"]) == 1
    assert len(exported["activities"]) == 1
    assert len(exported["mood_checkins"]) == 1
    assert len(exported["interests"]) == 1
    assert len(exported["recommendations"]) == 1
    assert len(exported["action_records"]) == 1
    assert len(exported["feedback"]) == 1

    # 2. 执行彻底注销删除
    del_resp = client.delete("/api/v1/me", headers=headers_target)
    assert del_resp.status_code == 200
    del_data = del_resp.json()
    assert del_data["deleted"] is True
    assert del_data["cleared_database"] is True
    assert del_data["cleared_uploads"] is True
    assert del_data["cleared_cache"] is True
    assert del_data["cleared_credentials"] is True

    # 3. 验证文件、缓存与凭据已彻底消失
    assert not uploaded_file.exists()
    assert not upload_dir.exists()
    assert not cred_file.exists()
    assert not cred_dir.exists()
    assert user_cache.get(uid, "today_summary") is None
    assert not (storage_dir / "cache" / uid).exists()

    # 4. 验证数据库记录全部级联清空
    with SessionLocal() as db:
        assert db.query(User).filter(User.id == uid).count() == 0
        assert db.query(UserPreference).filter(UserPreference.user_id == uid).count() == 0
        assert db.query(DataImportBatch).filter(DataImportBatch.user_id == uid).count() == 0
        assert db.query(WearableMetric).filter(WearableMetric.user_id == uid).count() == 0
        assert db.query(WearableSample).filter(WearableSample.user_id == uid).count() == 0
        assert db.query(Activity).filter(Activity.user_id == uid).count() == 0
        assert db.query(MoodCheckin).filter(MoodCheckin.user_id == uid).count() == 0
        assert db.query(Interest).filter(Interest.user_id == uid).count() == 0
        assert db.query(Recommendation).filter(Recommendation.user_id == uid).count() == 0
        assert db.query(ActionRecord).filter(ActionRecord.user_id == uid).count() == 0
        assert db.query(Feedback).filter(Feedback.user_id == uid).count() == 0

    # 5. 原令牌失效，且保留用户丝毫不受影响
    assert client.get("/api/v1/me", headers=headers_target).status_code == 401
    keep_me = client.get("/api/v1/me", headers=headers_keep)
    assert keep_me.status_code == 200
    assert keep_me.json()["id"] == user_keep["id"]


def test_schema_dedup_constraints_for_metrics_samples_and_activities(test_env):
    import pytest
    from sqlalchemy.exc import IntegrityError

    client = test_env["client"]
    SessionLocal = test_env["session_factory"]
    user, _ = _register_and_auth(client, "dedup_user")
    uid = user["id"]
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        # 1. 手动活动允许同日多次同类活动，仅通过 idempotency_key 防止重复提交
        db.add(
            Activity(
                user_id=uid,
                idempotency_key="req-1",
                activity_type="study",
                title="上午自习",
                started_at=now,
                duration_minutes=45,
                source="manual",
                is_demo=False,
                measured_at=now,
                synced_at=now,
            )
        )
        db.add(
            Activity(
                user_id=uid,
                idempotency_key="req-2",
                activity_type="study",
                title="下午自习",
                started_at=now,
                duration_minutes=60,
                source="manual",
                is_demo=False,
                measured_at=now,
                synced_at=now,
            )
        )
        db.commit()

        # 相同 idempotency_key 必须被拒绝
        db.add(
            Activity(
                user_id=uid,
                idempotency_key="req-1",
                activity_type="study",
                title="重复请求",
                started_at=now,
                duration_minutes=45,
                source="manual",
                is_demo=False,
                measured_at=now,
                synced_at=now,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # 2. 外部活动按 (user_id, source, external_id) 去重
        db.add(
            Activity(
                user_id=uid,
                external_id="garmin-act-999",
                activity_type="running",
                title="校园夜跑",
                started_at=now,
                duration_minutes=30,
                source="garmin_file",
                is_demo=False,
                measured_at=now,
                synced_at=now,
            )
        )
        db.commit()

        db.add(
            Activity(
                user_id=uid,
                external_id="garmin-act-999",
                activity_type="running",
                title="校园夜跑重复",
                started_at=now,
                duration_minutes=30,
                source="garmin_file",
                is_demo=False,
                measured_at=now,
                synced_at=now,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
