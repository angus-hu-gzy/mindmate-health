import csv
from datetime import date, datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import re
from typing import Any
import uuid
import zipfile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.models.health import (
    Activity,
    DataImportBatch,
    WearableMetric,
    WearableSample,
)

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_ZIP_UNCOMPRESSED_BYTES = 150 * 1024 * 1024
ALLOWED_EXTENSIONS = {".json", ".csv", ".zip"}

TRACKED_DAILY_FIELDS = (
    "sleep_minutes",
    "sleep_score",
    "resting_hr",
    "steps",
    "body_battery_current",
    "stress_avg",
)

METRIC_MERGE_FIELDS = (
    "sleep_minutes",
    "sleep_score",
    "deep_sleep_minutes",
    "light_sleep_minutes",
    "rem_sleep_minutes",
    "resting_hr",
    "avg_hr",
    "steps",
    "body_battery_high",
    "body_battery_low",
    "body_battery_current",
    "stress_avg",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    """SQLite may return timezone-aware columns as naive UTC datetimes."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _safe_filename(filename: str | None) -> str:
    base = Path(filename or "upload.json").name
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "_", base)
    return cleaned[:120] or "upload.json"


def _compute_hash(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _parse_int(val: Any) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        try:
            return int(round(val)) if math.isfinite(float(val)) else None
        except (OverflowError, ValueError):
            return None
    text = str(val).strip()
    if not text or text in {"--", "N/A", "null", "None"}:
        return None
    text = text.replace(",", "")
    try:
        return int(round(float(text)))
    except (OverflowError, ValueError):
        return None


def _parse_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        parsed = float(val)
        return parsed if math.isfinite(parsed) else None
    text = str(val).strip().replace(",", "")
    if not text or text in {"--", "N/A", "null", "None"}:
        return None
    try:
        parsed = float(text)
        return parsed if math.isfinite(parsed) else None
    except (OverflowError, ValueError):
        return None


def _unwrap_garmin_date_value(raw: Any) -> str | None:
    if raw is None:
        return None
    if isinstance(raw, dict):
        raw = raw.get("date")
    if raw is None:
        return None
    return str(raw).strip() or None


def _parse_garmin_datetime(
    raw: Any,
    fallback_date: date | None = None,
    default_timezone=timezone.utc,
) -> datetime | None:
    text = _unwrap_garmin_date_value(raw)
    if text:
        # 处理 Garmin 常见格式："2025-11-07T21:28:34.0", "2025-11-08 07:30:00", "Mar 15, 2022 12:00:00 AM"
        normalized = text.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(normalized)
            localized = dt if dt.tzinfo else dt.replace(tzinfo=default_timezone)
            return localized.astimezone(timezone.utc)
        except ValueError:
            pass

        for fmt in (
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y/%m/%d %H:%M:%S",
            "%Y/%m/%d %H:%M",
            "%b %d, %Y %I:%M:%S %p",
            "%b %d, %Y %H:%M:%S",
            "%Y-%m-%d",
        ):
            try:
                dt = datetime.strptime(text, fmt)
                return dt.replace(tzinfo=default_timezone).astimezone(timezone.utc)
            except ValueError:
                continue

    if fallback_date is not None:
        local_dt = datetime(
            fallback_date.year,
            fallback_date.month,
            fallback_date.day,
            tzinfo=default_timezone,
        )
        return local_dt.astimezone(timezone.utc)
    return None


def _parse_garmin_date(raw: Any) -> date | None:
    text = _unwrap_garmin_date_value(raw)
    if not text:
        return None
    if len(text) >= 10 and re.match(r"^\d{4}-\d{2}-\d{2}", text):
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            pass
    dt = _parse_garmin_datetime(text)
    return dt.date() if dt else None


def _parse_duration_minutes(time_str: str | None) -> int | None:
    if not time_str:
        return None
    text = time_str.strip()
    if not text or text == "--":
        return None
    parts = text.split(":")
    try:
        if len(parts) == 3:
            hours, minutes, seconds = int(parts[0]), int(parts[1]), float(parts[2])
            result = int(round(hours * 60 + minutes + seconds / 60))
        elif len(parts) == 2:
            minutes, seconds = int(parts[0]), float(parts[1])
            result = int(round(minutes + seconds / 60))
        else:
            result = int(round(float(text)))
        return result if 0 <= result <= 1440 else None
    except (OverflowError, ValueError):
        return None


def _compute_missing_fields(metric: WearableMetric) -> list[str]:
    return [field for field in TRACKED_DAILY_FIELDS if getattr(metric, field) is None]


def _bounded_int(
    value: int | None,
    minimum: int,
    maximum: int,
    field: str,
    errors: list[dict],
    stats: dict[str, int],
) -> int | None:
    if value is None:
        return None
    if minimum <= value <= maximum:
        return value
    stats["errors"] += 1
    errors.append({"reason": f"{field} 超出有效范围，已按缺失值处理"})
    return None


def _upsert_wearable_metric(
    db: Session,
    *,
    user_id: str,
    batch_id: str,
    source: str,
    is_demo: bool,
    metric_date: date,
    measured_at: datetime,
    fields: dict[str, int | None],
    raw_payload: dict[str, Any],
) -> str:
    """
    Upsert / Merge 每日穿戴指标：
    - 新日期直接插入
    - 同 (user_id, metric_date, source) 再次导入时：合并非空字段，保留已有非空数据，更新 missing_fields 与 synced_at
    """
    now = _utc_now()
    existing = (
        db.query(WearableMetric)
        .filter(
            WearableMetric.user_id == user_id,
            WearableMetric.metric_date == metric_date,
            WearableMetric.source == source,
        )
        .first()
    )

    clean_fields = {k: fields.get(k) for k in METRIC_MERGE_FIELDS}

    if existing is None:
        metric = WearableMetric(
            user_id=user_id,
            import_batch_id=batch_id,
            metric_date=metric_date,
            source=source,
            is_demo=is_demo,
            measured_at=measured_at,
            synced_at=now,
            raw_payload=raw_payload,
            **clean_fields,
        )
        metric.missing_fields = _compute_missing_fields(metric)
        metric.content_hash = _compute_hash(
            {k: getattr(metric, k) for k in METRIC_MERGE_FIELDS}
        )
        db.add(metric)
        db.flush()
        return "inserted"

    changed = False
    for key, incoming_val in clean_fields.items():
        if incoming_val is not None and getattr(existing, key) != incoming_val:
            setattr(existing, key, incoming_val)
            changed = True

    if not changed:
        return "skipped"

    existing.import_batch_id = batch_id
    existing.synced_at = now
    if _as_utc(measured_at) > _as_utc(existing.measured_at):
        existing.measured_at = measured_at
    existing.missing_fields = _compute_missing_fields(existing)
    existing.content_hash = _compute_hash(
        {k: getattr(existing, k) for k in METRIC_MERGE_FIELDS}
    )
    if raw_payload:
        merged_raw = dict(existing.raw_payload or {})
        merged_raw.update(raw_payload)
        existing.raw_payload = merged_raw
    db.flush()
    return "updated"


def _upsert_wearable_sample(
    db: Session,
    *,
    user_id: str,
    batch_id: str,
    source: str,
    is_demo: bool,
    sample_type: str,
    sample_time: datetime,
    value_num: float | None,
    value_text: str | None,
    unit: str | None,
    raw_payload: dict[str, Any],
) -> str:
    now = _utc_now()
    existing = (
        db.query(WearableSample)
        .filter(
            WearableSample.user_id == user_id,
            WearableSample.sample_type == sample_type,
            WearableSample.sample_time == sample_time,
            WearableSample.source == source,
        )
        .first()
    )
    sample_hash = _compute_hash(
        {"v": value_num, "t": value_text, "u": unit}
    )

    if existing is None:
        db.add(
            WearableSample(
                user_id=user_id,
                import_batch_id=batch_id,
                sample_type=sample_type,
                sample_time=sample_time,
                value_num=value_num,
                value_text=value_text,
                unit=unit,
                source=source,
                is_demo=is_demo,
                measured_at=sample_time,
                synced_at=now,
                sample_hash=sample_hash,
                raw_payload=raw_payload,
            )
        )
        db.flush()
        return "inserted"

    if existing.sample_hash == sample_hash:
        return "skipped"

    existing.value_num = value_num
    existing.value_text = value_text
    existing.unit = unit
    existing.import_batch_id = batch_id
    existing.synced_at = now
    existing.sample_hash = sample_hash
    existing.raw_payload = raw_payload
    db.flush()
    return "updated"


def _upsert_external_activity(
    db: Session,
    *,
    user_id: str,
    batch_id: str,
    source: str,
    is_demo: bool,
    external_id: str,
    activity_type: str,
    title: str,
    started_at: datetime,
    duration_minutes: int | None,
    avg_hr: int | None,
    calories: int | None,
) -> str:
    now = _utc_now()
    existing = (
        db.query(Activity)
        .filter(
            Activity.user_id == user_id,
            Activity.source == source,
            Activity.external_id == external_id,
        )
        .first()
    )
    content_hash = _compute_hash(
        {
            "activity_type": activity_type,
            "title": title,
            "started_at": started_at.isoformat(),
            "duration_minutes": duration_minutes,
            "avg_hr": avg_hr,
            "calories": calories,
        }
    )

    if existing is None:
        db.add(
            Activity(
                user_id=user_id,
                import_batch_id=batch_id,
                external_id=external_id,
                activity_type=activity_type,
                title=title,
                started_at=started_at,
                duration_minutes=duration_minutes,
                avg_hr=avg_hr,
                calories=calories,
                source=source,
                is_demo=is_demo,
                measured_at=started_at,
                synced_at=now,
                content_hash=content_hash,
            )
        )
        db.flush()
        return "inserted"

    if existing.content_hash == content_hash:
        return "skipped"

    existing.activity_type = activity_type
    existing.title = title
    existing.started_at = started_at
    existing.duration_minutes = duration_minutes
    existing.avg_hr = avg_hr
    existing.calories = calories
    existing.import_batch_id = batch_id
    existing.synced_at = now
    existing.content_hash = content_hash
    db.flush()
    return "updated"


def _apply_stats(stats: dict[str, int], outcome: str) -> None:
    stats["total"] += 1
    if outcome == "inserted":
        stats["inserted"] += 1
    elif outcome == "updated":
        stats["updated"] += 1
    else:
        stats["skipped"] += 1


def _extract_uds_record(
    db: Session,
    *,
    user_id: str,
    batch_id: str,
    entry: dict[str, Any],
    default_timezone,
    stats: dict[str, int],
    errors: list[dict],
) -> None:
    metric_date = _parse_garmin_date(entry.get("calendarDate") or entry.get("date"))
    if metric_date is None:
        stats["total"] += 1
        stats["errors"] += 1
        errors.append({"reason": "缺少有效的 calendarDate"})
        return

    # 提取 Body Battery 极值与最新值（来自 UDSFile bodyBattery.bodyBatteryStatList）
    bb_high = None
    bb_low = None
    bb_current = None
    latest_measured = _parse_garmin_datetime(
        entry.get("calendarDate"), fallback_date=metric_date, default_timezone=default_timezone
    )

    bb_obj = entry.get("bodyBattery")
    if isinstance(bb_obj, dict):
        for stat in bb_obj.get("bodyBatteryStatList") or []:
            if not isinstance(stat, dict):
                continue
            stat_type = str(stat.get("bodyBatteryStatType") or "").upper()
            val = _bounded_int(
                _parse_int(stat.get("statsValue")), 0, 100, "Body Battery", errors, stats
            )
            stat_ts = _parse_garmin_datetime(
                stat.get("statTimestamp"),
                fallback_date=metric_date,
                default_timezone=default_timezone,
            )
            if val is None:
                continue
            if stat_type == "HIGHEST":
                bb_high = val
            elif stat_type == "LOWEST":
                bb_low = val
            elif stat_type == "MOSTRECENT":
                bb_current = val

            if stat_ts is not None:
                if latest_measured is None or stat_ts > latest_measured:
                    latest_measured = stat_ts
                sample_outcome = _upsert_wearable_sample(
                    db,
                    user_id=user_id,
                    batch_id=batch_id,
                    source="garmin_file",
                    is_demo=False,
                    sample_type="body_battery",
                    sample_time=stat_ts,
                    value_num=float(val),
                    value_text=stat_type or None,
                    unit="score",
                    raw_payload=stat,
                )
                _apply_stats(stats, sample_outcome)

    # 提取全天平均压力（来自 UDSFile allDayStress.aggregatorList；Garmin 用 -1/-2 表示当日未测到压力）
    stress_avg = None
    stress_obj = entry.get("allDayStress")
    if isinstance(stress_obj, dict):
        for agg in stress_obj.get("aggregatorList") or []:
            if isinstance(agg, dict) and str(agg.get("type") or "").upper() == "TOTAL":
                raw_stress = _parse_int(agg.get("averageStressLevel"))
                if raw_stress in (-1, -2):
                    raw_stress = None
                stress_avg = _bounded_int(raw_stress, 0, 100, "平均压力", errors, stats)
                break

    sleep_secs = _bounded_int(
        _parse_int(entry.get("sleepSeconds") or entry.get("sleepingSeconds")),
        0,
        86400,
        "睡眠秒数",
        errors,
        stats,
    )
    sleep_mins = int(round(sleep_secs / 60)) if sleep_secs is not None else None
    steps = _bounded_int(
        _parse_int(entry.get("totalSteps") if "totalSteps" in entry else entry.get("steps")),
        0,
        200000,
        "步数",
        errors,
        stats,
    )
    resting_hr = _bounded_int(
        _parse_int(entry.get("restingHeartRate")), 30, 240, "静息心率", errors, stats
    )

    outcome = _upsert_wearable_metric(
        db,
        user_id=user_id,
        batch_id=batch_id,
        source="garmin_file",
        is_demo=False,
        metric_date=metric_date,
        measured_at=latest_measured or _utc_now(),
        fields={
            "sleep_minutes": sleep_mins,
            "resting_hr": resting_hr,
            "steps": steps,
            "body_battery_high": bb_high,
            "body_battery_low": bb_low,
            "body_battery_current": bb_current if bb_current is not None else bb_high,
            "stress_avg": stress_avg,
        },
        raw_payload={"uds": entry},
    )
    _apply_stats(stats, outcome)


def _extract_sleep_record(
    db: Session,
    *,
    user_id: str,
    batch_id: str,
    entry: dict[str, Any],
    stats: dict[str, int],
    errors: list[dict],
) -> None:
    metric_date = _parse_garmin_date(entry.get("calendarDate"))
    if metric_date is None:
        stats["total"] += 1
        stats["errors"] += 1
        errors.append({"reason": "睡眠记录缺少有效的 calendarDate"})
        return

    deep_secs = _bounded_int(_parse_int(entry.get("deepSleepSeconds")), 0, 86400, "深睡秒数", errors, stats)
    light_secs = _bounded_int(_parse_int(entry.get("lightSleepSeconds")), 0, 86400, "浅睡秒数", errors, stats)
    rem_secs = _bounded_int(_parse_int(entry.get("remSleepSeconds")), 0, 86400, "快速眼动睡眠秒数", errors, stats)
    total_secs = _bounded_int(_parse_int(entry.get("sleepTimeSeconds")), 0, 86400, "总睡眠秒数", errors, stats)

    deep_mins = int(round(deep_secs / 60)) if deep_secs is not None else None
    light_mins = int(round(light_secs / 60)) if light_secs is not None else None
    rem_mins = int(round(rem_secs / 60)) if rem_secs is not None else None

    if total_secs is not None:
        sleep_mins = int(round(total_secs / 60))
    elif any(v is not None for v in (deep_mins, light_mins, rem_mins)):
        sleep_mins = (deep_mins or 0) + (light_mins or 0) + (rem_mins or 0)
    else:
        sleep_mins = None

    sleep_scores = entry.get("sleepScores")
    overall_score = None
    if isinstance(sleep_scores, dict):
        overall_score = _bounded_int(
            _parse_int(sleep_scores.get("overallScore")), 0, 100, "睡眠评分", errors, stats
        )

    measured_at = _parse_garmin_datetime(
        entry.get("sleepEndTimestampGMT") or entry.get("sleepStartTimestampGMT"),
        fallback_date=metric_date,
    )

    outcome = _upsert_wearable_metric(
        db,
        user_id=user_id,
        batch_id=batch_id,
        source="garmin_file",
        is_demo=False,
        metric_date=metric_date,
        measured_at=measured_at or _utc_now(),
        fields={
            "sleep_minutes": sleep_mins,
            "sleep_score": overall_score,
            "deep_sleep_minutes": deep_mins,
            "light_sleep_minutes": light_mins,
            "rem_sleep_minutes": rem_mins,
        },
        raw_payload={"sleep": entry},
    )
    _apply_stats(stats, outcome)


def _parse_epoch_ms(val: Any) -> datetime | None:
    num = _parse_float(val)
    if num is None or num <= 0:
        return None
    # Garmin timestamps in summarizedActivitiesExport are in milliseconds
    secs = num / 1000.0 if num > 1e11 else num
    try:
        return datetime.fromtimestamp(secs, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _extract_summarized_activities(
    db: Session,
    *,
    user_id: str,
    batch_id: str,
    activities: list[Any],
    default_timezone,
    stats: dict[str, int],
    errors: list[dict],
) -> None:
    for item in activities:
        if not isinstance(item, dict):
            continue
        activity_type = str(item.get("activityType") or item.get("sportType") or "").strip()
        started_at = (
            _parse_epoch_ms(item.get("beginTimestamp"))
            or _parse_epoch_ms(item.get("startTimeGmt"))
            or _parse_garmin_datetime(item.get("startTimeLocal"), default_timezone=default_timezone)
        )
        if not activity_type or started_at is None:
            continue

        title = str(item.get("name") or activity_type).strip()[:160] or activity_type
        raw_dur_ms = _parse_float(item.get("duration"))
        duration_mins = None
        if raw_dur_ms is not None and raw_dur_ms > 0:
            # Garmin summarizedActivitiesExport duration is in milliseconds
            mins = int(round(raw_dur_ms / 60000.0)) if raw_dur_ms >= 1000 else int(round(raw_dur_ms / 60.0))
            if 1 <= mins <= 1440:
                duration_mins = mins

        avg_hr = _bounded_int(_parse_int(item.get("avgHr")), 30, 240, "平均心率", errors, stats)
        calories = _bounded_int(_parse_int(item.get("calories")), 0, 10000, "热量", errors, stats)
        ext_raw = item.get("activityId")
        external_id = (
            str(ext_raw)
            if ext_raw is not None
            else hashlib.sha256(f"{activity_type}|{started_at.isoformat()}|{title}".encode("utf-8")).hexdigest()[:32]
        )

        outcome = _upsert_external_activity(
            db,
            user_id=user_id,
            batch_id=batch_id,
            source="garmin_file",
            is_demo=False,
            external_id=external_id,
            activity_type=activity_type,
            title=title,
            started_at=started_at,
            duration_minutes=duration_mins,
            avg_hr=avg_hr,
            calories=calories,
        )
        _apply_stats(stats, outcome)


def _extract_biometric_weight(
    db: Session,
    *,
    user_id: str,
    batch_id: str,
    entry: dict[str, Any],
    default_timezone,
    stats: dict[str, int],
) -> None:
    weight_obj = entry.get("weight")
    if not isinstance(weight_obj, dict):
        return
    raw_grams = _parse_float(weight_obj.get("weight"))
    if raw_grams is None or raw_grams <= 0:
        return
    weight_kg = round(raw_grams / 1000.0, 1) if raw_grams > 500 else round(raw_grams, 1)
    if not (25.0 <= weight_kg <= 250.0):
        return
    meta = entry.get("metaData") if isinstance(entry.get("metaData"), dict) else {}
    measured_at = (
        _parse_garmin_datetime(weight_obj.get("timestampGMT"), default_timezone=timezone.utc)
        or _parse_garmin_datetime(meta.get("calendarDate"), default_timezone=default_timezone)
    )
    if measured_at is None:
        return

    now = _utc_now()
    existing = (
        db.query(WearableSample)
        .filter(
            WearableSample.user_id == user_id,
            WearableSample.sample_type == "weight_kg",
            WearableSample.sample_time == measured_at,
            WearableSample.source == "garmin_file",
        )
        .first()
    )
    if existing:
        if existing.value_num == weight_kg:
            _apply_stats(stats, "skipped")
        else:
            existing.value_num = weight_kg
            existing.synced_at = now
            _apply_stats(stats, "updated")
    else:
        db.add(
            WearableSample(
                user_id=user_id,
                import_batch_id=batch_id,
                sample_type="weight_kg",
                sample_time=measured_at,
                value_num=weight_kg,
                unit="kg",
                source="garmin_file",
                is_demo=False,
                measured_at=measured_at,
                synced_at=now,
            )
        )
        _apply_stats(stats, "inserted")


def _process_json_bytes(
    db: Session,
    *,
    user_id: str,
    batch_id: str,
    filename: str,
    raw_bytes: bytes,
    default_timezone,
    stats: dict[str, int],
    errors: list[dict],
) -> None:
    try:
        payload = json.loads(raw_bytes.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        stats["errors"] += 1
        errors.append({"file": filename, "reason": f"JSON 解析失败: {exc}"})
        return

    records = payload if isinstance(payload, list) else [payload]
    for idx, entry in enumerate(records):
        if not isinstance(entry, dict):
            stats["total"] += 1
            stats["errors"] += 1
            errors.append({"file": filename, "index": idx, "reason": "记录格式不是 JSON 对象"})
            continue

        # 跳过 Garmin sleepData 中的空 retro 占位对象
        if set(entry.keys()) <= {"retro"}:
            continue

        # Garmin summarizedActivitiesExport 活动汇总 JSON
        if isinstance(entry.get("summarizedActivitiesExport"), list):
            _extract_summarized_activities(
                db,
                user_id=user_id,
                batch_id=batch_id,
                activities=entry["summarizedActivitiesExport"],
                default_timezone=default_timezone,
                stats=stats,
                errors=errors,
            )
            continue

        # Garmin userBioMetrics 体成分 JSON
        if "metaData" in entry and ("weight" in entry or "height" in entry or "userSetNullForWeight" in entry):
            _extract_biometric_weight(
                db,
                user_id=user_id,
                batch_id=batch_id,
                entry=entry,
                default_timezone=default_timezone,
                stats=stats,
            )
            continue

        is_sleep = any(
            k in entry
            for k in ("deepSleepSeconds", "lightSleepSeconds", "remSleepSeconds", "sleepScores")
        )
        is_uds = any(
            k in entry
            for k in ("restingHeartRate", "totalSteps", "bodyBattery", "allDayStress")
        )

        if is_sleep:
            _extract_sleep_record(
                db, user_id=user_id, batch_id=batch_id, entry=entry, stats=stats, errors=errors
            )
        elif is_uds:
            _extract_uds_record(
                db,
                user_id=user_id,
                batch_id=batch_id,
                entry=entry,
                default_timezone=default_timezone,
                stats=stats,
                errors=errors,
            )
        else:
            stats["total"] += 1
            stats["errors"] += 1
            errors.append({"file": filename, "index": idx, "reason": "未识别的 Garmin JSON 结构"})


def _process_csv_bytes(
    db: Session,
    *,
    user_id: str,
    batch_id: str,
    filename: str,
    raw_bytes: bytes,
    default_timezone,
    stats: dict[str, int],
    errors: list[dict],
) -> None:
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        stats["errors"] += 1
        errors.append({"file": filename, "reason": f"CSV 编码解析失败: {exc}"})
        return

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or not {"Activity Type", "Date"}.issubset(set(reader.fieldnames)):
        stats["errors"] += 1
        errors.append({"file": filename, "reason": "CSV 缺少 Garmin 活动必要列 (Activity Type, Date)"})
        return

    for row_num, row in enumerate(reader, start=2):
        activity_type = (row.get("Activity Type") or "").strip()
        started_at = _parse_garmin_datetime(row.get("Date"), default_timezone=default_timezone)
        if not activity_type or started_at is None:
            stats["total"] += 1
            stats["errors"] += 1
            errors.append({"file": filename, "row": row_num, "reason": "缺少有效的 Activity Type 或 Date"})
            continue

        title = (row.get("Title") or activity_type).strip()
        duration_mins = _parse_duration_minutes(row.get("Time"))
        if (row.get("Time") or "").strip() not in {"", "--"} and duration_mins is None:
            stats["errors"] += 1
            errors.append({"file": filename, "row": row_num, "reason": "活动时长超出有效范围或格式无效"})
        avg_hr = _bounded_int(_parse_int(row.get("Avg HR")), 30, 240, "平均心率", errors, stats)
        calories = _bounded_int(_parse_int(row.get("Calories")), 0, 10000, "热量", errors, stats)
        external_id = hashlib.sha256(
            f"{activity_type}|{started_at.isoformat()}|{title}".encode("utf-8")
        ).hexdigest()[:32]

        outcome = _upsert_external_activity(
            db,
            user_id=user_id,
            batch_id=batch_id,
            source="garmin_file",
            is_demo=False,
            external_id=external_id,
            activity_type=activity_type,
            title=title,
            started_at=started_at,
            duration_minutes=duration_mins,
            avg_hr=avg_hr,
            calories=calories,
        )
        _apply_stats(stats, outcome)


async def import_garmin_upload(
    db: Session,
    *,
    user_id: str,
    timezone_name: str,
    upload: UploadFile,
) -> DataImportBatch:
    """
    接收并校验用户上传的 Garmin 导出文件（.json / .csv / .zip），
    保留原始文件以便注销时彻底清理，并记录批次去重与合并统计。
    """
    safe_name = _safe_filename(upload.filename)
    try:
        default_timezone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, TypeError):
        default_timezone = timezone.utc
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"不支持的文件类型 '{ext}'，仅支持 .json、.csv 或 Garmin 导出 .zip",
        )

    # Read one byte past the limit so oversized uploads are rejected without
    # buffering an unbounded request body in memory.
    raw_bytes = await upload.read(MAX_UPLOAD_BYTES + 1)
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="上传文件为空",
        )
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="文件超过 50MB 限制",
        )

    batch_id = str(uuid.uuid4())
    user_upload_dir = settings.uploads_path / user_id
    user_upload_dir.mkdir(parents=True, exist_ok=True)
    saved_path = user_upload_dir / f"{batch_id}_{safe_name}"
    saved_path.write_bytes(raw_bytes)

    file_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    batch = DataImportBatch(
        id=batch_id,
        user_id=user_id,
        source="garmin_file",
        file_name=safe_name,
        file_path=str(saved_path),
        file_sha256=file_sha256,
        status="pending",
        is_demo=False,
    )
    db.add(batch)
    db.flush()

    stats = {"total": 0, "inserted": 0, "updated": 0, "skipped": 0, "errors": 0}
    errors: list[dict] = []

    if ext == ".json":
        _process_json_bytes(
            db,
            user_id=user_id,
            batch_id=batch.id,
            filename=safe_name,
            raw_bytes=raw_bytes,
            default_timezone=default_timezone,
            stats=stats,
            errors=errors,
        )
    elif ext == ".csv":
        _process_csv_bytes(
            db,
            user_id=user_id,
            batch_id=batch.id,
            filename=safe_name,
            raw_bytes=raw_bytes,
            default_timezone=default_timezone,
            stats=stats,
            errors=errors,
        )
    elif ext == ".zip":
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                total_uncompressed = 0
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    member_path = Path(info.filename)
                    if member_path.is_absolute() or ".." in member_path.parts:
                        errors.append({"file": info.filename, "reason": "不安全的压缩包路径"})
                        stats["errors"] += 1
                        continue
                    total_uncompressed += info.file_size
                    if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail="压缩包解压总大小超过 150MB 安全限制",
                        )
                    lower_name = member_path.name.lower()
                    if lower_name.endswith(".json") and (
                        "udsfile" in lower_name
                        or "sleepdata" in lower_name
                        or "summarizedactivities" in lower_name
                        or "userbiometrics" in lower_name
                    ):
                        _process_json_bytes(
                            db,
                            user_id=user_id,
                            batch_id=batch.id,
                            filename=info.filename,
                            raw_bytes=zf.read(info),
                            default_timezone=default_timezone,
                            stats=stats,
                            errors=errors,
                        )
                    elif lower_name.endswith(".csv") and "activit" in lower_name:
                        _process_csv_bytes(
                            db,
                            user_id=user_id,
                            batch_id=batch.id,
                            filename=info.filename,
                            raw_bytes=zf.read(info),
                            default_timezone=default_timezone,
                            stats=stats,
                            errors=errors,
                        )
        except zipfile.BadZipFile:
            stats["errors"] += 1
            errors.append({"file": safe_name, "reason": "无效的 ZIP 压缩包"})

    batch.total_records = stats["total"]
    batch.inserted_count = stats["inserted"]
    batch.updated_count = stats["updated"]
    batch.skipped_count = stats["skipped"]
    batch.error_count = stats["errors"]
    batch.error_summary = errors[:20]
    batch.completed_at = _utc_now()

    if stats["errors"] > 0 and (stats["inserted"] + stats["updated"] + stats["skipped"]) == 0:
        batch.status = "failed"
    elif stats["errors"] > 0:
        batch.status = "partial"
    else:
        batch.status = "completed"

    db.commit()
    db.refresh(batch)
    return batch
