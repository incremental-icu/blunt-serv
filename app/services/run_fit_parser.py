"""跑步 FIT 明细解析服务。

把 Garmin FIT 文件解析成两层数据落库：
- t_run_split：每公里分段（FIT lap message）
- t_run_record：每秒点位（FIT record message，心率/速度/海拔）

设计约定（与项目主子表模式一致）：
- 幂等：同一活动重复解析 = 先删后整批重写
- FIT 来源优先级：对象存储缓存 → Garmin 实时下载
- 仅处理跑步类活动（调用方先按 sport_type_raw 过滤）
"""

import io
import zipfile
from datetime import timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.base_activity import BaseActivity
from app.models.run_record import RunRecord
from app.models.run_split import RunSplit
from app.services import garmin_service
from app.services.oss.oss_service import (
    check_fit_file_exists,
    download_fit_file,
    generate_fit_oss_key,
)

# Garmin activityType.typeKey 里的跑步类（ACTIVITY_CONFIG 同口径）
RUNNING_SPORT_KEYS = {
    "running",
    "treadmill_running",
    "indoor_running",
    "trail_running",
    "track_running",
}


def _extract_fit_bytes(raw: bytes) -> bytes:
    """Garmin 下载可能是 zip 包，取出里面的 .fit。"""
    if raw.startswith(b"PK"):
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            fit_names = [n for n in zf.namelist() if n.endswith(".fit")]
            if fit_names:
                return zf.read(fit_names[0])
    return raw


def _field(mesg, name: str):
    """fitparse DataMessage 字段读取（get_value 直取，缺失返回 None）。"""
    try:
        return mesg.get_value(name)
    except Exception:
        return None


def _to_seconds(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value):
    if value is None:
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _to_degrees(value) -> float | None:
    """FIT position_lat/long 是 semicircle 单位，换算成十进制度。"""
    if value is None:
        return None
    try:
        return float(value) * 180.0 / 2**31
    except (TypeError, ValueError):
        return None


def parse_run_fit(data: bytes) -> dict:
    """解析 FIT 字节，返回 {"splits": [...], "records": [...]}。

    splits: lap_index, start_time, distance_m, duration_s, pace_s,
            avg_hr, max_hr, elevation_gain, avg_cadence
    records: timestamp, hr, speed, elevation, latitude, longitude
    """
    from fitparse import FitFile

    fitfile = FitFile(io.BytesIO(data))

    splits = []
    records = []

    # fitparse 实测字段名（2026-12 Garmin 跑步 FIT）：
    # lap: total_distance(m) / total_timer_time(s) / avg_heart_rate / max_heart_rate
    #      / total_ascent(m) / avg_running_cadence(strides/min)
    # 注意：实测 lap.timestamp 不可靠（多份 lap 全等于 session 开始时刻），
    # 起跑时刻改用「首条 record 时间戳 + 前面各段累计耗时」推算。
    raw_laps = []
    for mesg in fitfile.get_messages("lap"):
        distance_m = _to_seconds(_field(mesg, "total_distance"))
        duration_s = _to_seconds(_field(mesg, "total_timer_time"))
        if distance_m is None or duration_s is None:
            continue
        raw_laps.append(
            {
                "distance_m": distance_m,
                "duration_s": duration_s,
                "avg_hr": _to_int(_field(mesg, "avg_heart_rate")),
                "max_hr": _to_int(_field(mesg, "max_heart_rate")),
                "elevation_gain": _to_seconds(_field(mesg, "total_ascent")),
                # FIT avg_running_cadence 单位是 strides/min，与 t_base_activity
                # 的 steps/min 口径差 2 倍，统一换算成 steps/min 存
                "avg_cadence": _to_int(_field(mesg, "avg_running_cadence")),
            }
        )

    # record 的 timestamp 范围即活动窗口，取首条作为第 1 公里起跑时刻基准
    base_ts = None
    for mesg in fitfile.get_messages("record"):
        ts = _field(mesg, "timestamp")
        if ts is not None:
            base_ts = ts
            break

    elapsed = 0.0

    for lap_index, lap in enumerate(raw_laps, start=1):
        pace_s = None
        if lap["distance_m"] > 0:
            pace_s = lap["duration_s"] / (lap["distance_m"] / 1000.0)
        start_time = (
            base_ts + timedelta(seconds=elapsed) if base_ts else None
        )
        splits.append(
            {
                "lap_index": lap_index,
                "start_time": start_time,
                "distance_m": lap["distance_m"],
                "duration_s": lap["duration_s"],
                "pace_s": pace_s,
                "avg_hr": lap["avg_hr"],
                "max_hr": lap["max_hr"],
                "elevation_gain": lap["elevation_gain"],
                "avg_cadence": (
                    lap["avg_cadence"] * 2 if lap["avg_cadence"] is not None else None
                ),
            }
        )
        elapsed += lap["duration_s"]

    # record: heart_rate / enhanced_speed(m/s) / enhanced_altitude(m)
    for mesg in fitfile.get_messages("record"):
        ts = _field(mesg, "timestamp")
        if ts is None:
            continue
        elevation = _field(mesg, "enhanced_altitude")
        if elevation is None:
            elevation = _field(mesg, "altitude")
        speed = _field(mesg, "enhanced_speed")
        if speed is None:
            speed = _field(mesg, "speed")
        records.append(
            {
                "timestamp": ts,
                "hr": _to_int(_field(mesg, "heart_rate")),
                "speed": _to_seconds(speed),
                "elevation": _to_seconds(elevation),
                "latitude": _to_degrees(_field(mesg, "position_lat")),
                "longitude": _to_degrees(_field(mesg, "position_long")),
            }
        )

    return {"splits": splits, "records": records}


def _load_fit_bytes(
    db: Session, activity: BaseActivity, current_user
) -> bytes:
    """优先对象存储缓存，缺失则从 Garmin 实时下载。"""
    oss_key = generate_fit_oss_key(activity.activity_id)
    if check_fit_file_exists(oss_key):
        data = download_fit_file(oss_key)
        if data:
            print(f"[run_fit] 使用存储缓存: {activity.activity_id}.fit")
            return data

    print(f"[run_fit] 存储无缓存，从佳明下载: {activity.activity_id}")
    data, _ = garmin_service.get_garmin_activity_download_info(
        db, current_user, activity.id
    )
    return _extract_fit_bytes(data)


def parse_and_save_activity(
    db: Session, activity: BaseActivity, current_user
) -> dict:
    """解析单个活动的 FIT 并幂等落库，返回统计信息。"""
    if activity.source_type != "garmin":
        raise ValueError(f"暂不支持的平台: {activity.source_type}")
    if (activity.sport_type_raw or "").lower() not in RUNNING_SPORT_KEYS:
        raise ValueError(f"非跑步类活动，跳过: {activity.sport_type_raw}")

    data = _load_fit_bytes(db, activity, current_user)
    parsed = parse_run_fit(data)

    # 幂等：先删旧数据再整批写入
    db.execute(
        delete(RunSplit).where(RunSplit.base_activity_id == activity.id)
    )
    db.execute(
        delete(RunRecord).where(RunRecord.base_activity_id == activity.id)
    )

    for s in parsed["splits"]:
        db.add(
            RunSplit(
                user_id=activity.user_id,
                base_activity_id=activity.id,
                lap_index=s["lap_index"],
                start_time=s["start_time"],
                distance_m=s["distance_m"],
                duration_s=s["duration_s"],
                pace_s=s["pace_s"],
                avg_hr=s["avg_hr"],
                max_hr=s["max_hr"],
                elevation_gain=s["elevation_gain"],
                avg_cadence=s["avg_cadence"],
            )
        )

    for r in parsed["records"]:
        db.add(
            RunRecord(
                base_activity_id=activity.id,
                timestamp=r["timestamp"],
                hr=r["hr"],
                speed=r["speed"],
                elevation=r["elevation"],
                latitude=r["latitude"],
                longitude=r["longitude"],
            )
        )

    db.commit()
    print(
        f"[run_fit] 解析完成 {activity.activity_id}: "
        f"{len(parsed['splits'])} 分段, {len(parsed['records'])} 点位"
    )
    return {
        "activity_id": activity.id,
        "split_count": len(parsed["splits"]),
        "record_count": len(parsed["records"]),
    }
