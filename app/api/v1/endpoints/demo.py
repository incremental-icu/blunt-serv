"""公开只读接口（预览模式专用）。

固定读取 user_id=1（inrenping）的数据，供未登录访客预览产品界面使用。
- 仅暴露读接口，不做任何写入。
- 生产接口（base/garmin/main 等）零改动，本模块可整体删除。
- 睡眠/心率/HRV 读接口复用 garmin 路由的匿名回退能力，无需在此重复实现。
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import desc, func
from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, HTTPException

from app.db.session import get_db
from app.models.base_activity import BaseActivity
from app.models.base_connect import BaseConnect
from app.models.run_record import RunRecord
from app.models.run_split import RunSplit
from app.models.garmin_training_status import GarminTrainingStatus
from app.models.garmin_fitness_age import GarminFitnessAge
from app.models.garmin_personal_record import GarminPersonalRecord
from app.models.garmin_race_prediction import GarminRacePrediction
from app.models.main_activity import MainActivity
from app.services import base_connect_service, sync_run_service
from app.utils.activity_type_config import ACTIVITY_CONFIG

router = APIRouter()

# 预览固定展示的账号（与 garmin 匿名回退默认账号一致）
DEMO_USER_ID = 1


def _demo_user(db: Session):
    from app.models.user import User

    user = db.query(User).filter(User.id == DEMO_USER_ID).first()
    if not user:
        raise HTTPException(status_code=404, detail="默认用户 inrenping 不存在")
    return user


@router.get("/getConnectConfigs")
def demo_get_connect_configs(db: Session = Depends(get_db)):
    """预览用：获取 inrenping 的连接配置列表。"""
    user = _demo_user(db)
    return base_connect_service.get_connects(db, user)


@router.get("/getRunningTotal")
def demo_get_running_total(db: Session = Depends(get_db)):
    """预览用：获取 inrenping 的月跑量/年跑量（只统计主账号的跑步数据）。"""
    master_connect = (
        db.query(BaseConnect)
        .filter(BaseConnect.user_id == DEMO_USER_ID, BaseConnect.master == True)  # noqa: E712
        .first()
    )
    if not master_connect:
        return {
            "status": "success",
            "data": {"monthly_total": 0, "yearly_total": 0},
        }

    from app.models.user import User as _User

    demo_user = db.query(_User).filter(_User.id == DEMO_USER_ID).first()

    running_types = [
        "running",
        "treadmill_running",
        "trail_running",
        "track_running",
        "indoor_running",
        "100",
        "101",
        "102",
        "103",
    ]

    now = datetime.now()
    current_year = now.year
    current_month = now.month

    def _query(year_filter=None, month_filter=None):
        q = (
            db.query(BaseActivity)
            .filter(
                BaseActivity.user_id == DEMO_USER_ID,
                BaseActivity.base_connect_id == master_connect.id,
                BaseActivity.sport_type_raw.in_(running_types),
            )
        )
        if year_filter is not None:
            q = q.filter(func.extract("year", BaseActivity.start_time_local) == year_filter)
        if month_filter is not None:
            q = q.filter(func.extract("month", BaseActivity.start_time_local) == month_filter)
        return q.all()

    yearly_activities = _query(year_filter=current_year)
    monthly_activities = _query(year_filter=current_year, month_filter=current_month)

    yearly_total = (
        sum(
            float(a.distance_meters)
            for a in yearly_activities
            if a.distance_meters is not None
        )
        or 0
    )
    yearly_count = len(yearly_activities)
    yearly_duration = (
        sum(
            float(a.duration_seconds)
            for a in yearly_activities
            if a.duration_seconds is not None
        )
        / 3600
        if yearly_activities
        else 0
    )

    monthly_total = (
        sum(
            float(a.distance_meters)
            for a in monthly_activities
            if a.distance_meters is not None
        )
        or 0
    )
    monthly_count = len(monthly_activities)
    monthly_duration = (
        sum(
            float(a.duration_seconds)
            for a in monthly_activities
            if a.duration_seconds is not None
        )
        / 3600
        if monthly_activities
        else 0
    )

    yearly_target = demo_user.yearly_target or current_year
    monthly_target = yearly_target / 12

    monthly_total_km = monthly_total / 1000 if monthly_total else 0
    yearly_total_km = yearly_total / 1000 if yearly_total else 0

    return {
        "status": "success",
        "data": {
            "monthly_total": round(monthly_total_km or 0, 2),
            "monthly_target": round(monthly_target, 2),
            "monthly_count": monthly_count,
            "monthly_duration": round(monthly_duration or 0, 2),
            "yearly_total": round(yearly_total_km or 0, 2),
            "yearly_target": yearly_target,
            "yearly_count": yearly_count,
            "yearly_duration": round(yearly_duration or 0, 2),
        },
    }


@router.get("/getFitnessMetrics")
def demo_get_fitness_metrics(db: Session = Depends(get_db)):
    """预览用：读取 inrenping 的体能指标快照（训练状态/体能年龄/个人记录/比赛预测）。"""

    def _num(value):
        return float(value) if value is not None else None

    status = (
        db.query(GarminTrainingStatus)
        .filter(GarminTrainingStatus.user_id == DEMO_USER_ID)
        .first()
    )
    fitness_age = (
        db.query(GarminFitnessAge)
        .filter(GarminFitnessAge.user_id == DEMO_USER_ID)
        .first()
    )
    records = (
        db.query(GarminPersonalRecord)
        .filter(GarminPersonalRecord.user_id == DEMO_USER_ID)
        .order_by(GarminPersonalRecord.type_id, GarminPersonalRecord.activity_type)
        .all()
    )
    predictions = (
        db.query(GarminRacePrediction)
        .filter(GarminRacePrediction.user_id == DEMO_USER_ID)
        .order_by(GarminRacePrediction.race_type)
        .all()
    )

    return {
        "status": "success",
        "data": {
            "training_status": (
                {
                    "calendar_date": (
                        status.calendar_date.isoformat() if status.calendar_date else None
                    ),
                    "training_status": status.training_status,
                    "training_status_feedback_phrase": (
                        status.training_status_feedback_phrase
                    ),
                    "training_paused": status.training_paused,
                    "weekly_training_load": _num(status.weekly_training_load),
                    "daily_training_load_acute": _num(status.daily_training_load_acute),
                    "daily_training_load_chronic": _num(status.daily_training_load_chronic),
                    "acute_chronic_workload_ratio": _num(status.acute_chronic_workload_ratio),
                    "acwr_status": status.acwr_status,
                    "load_tunnel_min": _num(status.load_tunnel_min),
                    "load_tunnel_max": _num(status.load_tunnel_max),
                    "vo2_max_value": _num(status.vo2_max_value),
                    "vo2_max_running": _num(status.vo2_max_running),
                    "vo2_max_cycling": _num(status.vo2_max_cycling),
                    "synced_at": (
                        status.synced_at.isoformat() if status.synced_at else None
                    ),
                }
                if status
                else None
            ),
            "fitness_age": (
                {
                    "calendar_date": (
                        fitness_age.calendar_date.isoformat()
                        if fitness_age.calendar_date
                        else None
                    ),
                    "fitness_age": _num(fitness_age.fitness_age),
                    "vo2_max_value": _num(fitness_age.vo2_max_value),
                    "max_met": _num(fitness_age.max_met),
                    "synced_at": (
                        fitness_age.synced_at.isoformat()
                        if fitness_age.synced_at
                        else None
                    ),
                }
                if fitness_age
                else None
            ),
            "personal_records": [
                {
                    "type_id": r.type_id,
                    "type_key": r.type_key,
                    "activity_type": r.activity_type,
                    "unit": r.unit,
                    "value": r.value,
                    "value_seconds": r.value_seconds,
                    "value_meters": r.value_meters,
                    "activity_name": r.activity_name,
                    "achieved_at": (
                        r.achieved_at.isoformat() if r.achieved_at else None
                    ),
                    "activity_id": r.activity_id,
                }
                for r in records
            ],
            "race_predictions": [
                {
                    "race_type": p.race_type,
                    "distance_meters": _num(p.distance_meters),
                    "predicted_seconds": _num(p.predicted_seconds),
                    "predicted_time_text": p.predicted_time_text,
                    "synced_at": (
                        p.synced_at.isoformat() if p.synced_at else None
                    ),
                }
                for p in predictions
            ],
        },
    }


@router.get("/getActivitiesByPage")
def demo_get_activities_by_page(
    connect_id: int,
    page_size: int = 10,
    page_count: int = 1,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    sport_types: Optional[str] = None,
    name: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """预览用：分页查询 inrenping 的活动记录（t_base_activity，与 base 路由同参）。"""
    base_connect = (
        db.query(BaseConnect)
        .filter(BaseConnect.id == connect_id, BaseConnect.user_id == DEMO_USER_ID)
        .first()
    )
    if not base_connect:
        return {"status": "success", "data": [], "total": 0}

    query = db.query(BaseActivity).filter(
        BaseActivity.user_id == DEMO_USER_ID,
        BaseActivity.base_connect_id == base_connect.id,
    )

    if start_date:
        query = query.filter(BaseActivity.start_time_local >= start_date)
    if end_date:
        _end = end_date if len(end_date) > 10 else end_date + " 23:59:59"
        query = query.filter(BaseActivity.start_time_local <= _end)

    if sport_types:
        key_list = [t.strip() for t in sport_types.split(",")]
        key_list.extend(
            [item["name"] for item in ACTIVITY_CONFIG if item["key"] in key_list]
        )
        query = query.filter(BaseActivity.sport_type_raw.in_(key_list))

    if name:
        search_pattern = f"%{name}%"
        query = query.filter(BaseActivity.activity_name.ilike(search_pattern))

    total = query.count()
    result = (
        query.order_by(desc(BaseActivity.start_time_local))
        .limit(page_size)
        .offset((page_count - 1) * page_size)
        .all()
    )
    return {"status": "success", "data": result, "total": total}


@router.get("/getMainActivitiesByPage")
def demo_get_main_activities_by_page(
    connect_id: Optional[int] = None,
    page_size: int = 10,
    page_count: int = 1,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    sport_types: Optional[str] = None,
    name: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """预览用：分页查询 inrenping 的主数据源活动记录（t_main_activity）。"""
    query = db.query(MainActivity).filter(MainActivity.user_id == DEMO_USER_ID)

    if connect_id:
        base_connect = (
            db.query(BaseConnect)
            .filter(BaseConnect.id == connect_id, BaseConnect.user_id == DEMO_USER_ID)
            .first()
        )
        if not base_connect:
            return {"status": "success", "data": [], "total": 0}
        query = query.filter(MainActivity.base_connect_id == connect_id)

    if start_date:
        query = query.filter(MainActivity.start_time_local >= start_date)
    if end_date:
        _end = end_date if len(end_date) > 10 else end_date + " 23:59:59"
        query = query.filter(MainActivity.start_time_local <= _end)

    if sport_types:
        key_list = [t.strip() for t in sport_types.split(",")]
        key_list.extend(
            [item["name"] for item in ACTIVITY_CONFIG if item["key"] in key_list]
        )
        query = query.filter(MainActivity.sport_type_raw.in_(key_list))

    if name:
        query = query.filter(MainActivity.activity_name.ilike(f"%{name}%"))

    total = query.count()
    result = (
        query.order_by(desc(MainActivity.start_time_local))
        .limit(page_size)
        .offset((page_count - 1) * page_size)
        .all()
    )
    return {"status": "success", "data": result, "total": total}


@router.get("/getActivity")
def demo_get_activity(id: int, db: Session = Depends(get_db)):
    """预览用：查询单个活动摘要。"""
    activity = (
        db.query(BaseActivity)
        .filter(BaseActivity.user_id == DEMO_USER_ID, BaseActivity.id == id)
        .first()
    )
    if not activity:
        raise HTTPException(status_code=404, detail="未找到对应的活动记录")
    return {"status": "success", "data": activity}


@router.get("/getRunFit/{activity_id}")
def demo_get_run_fit(activity_id: int, db: Session = Depends(get_db)):
    """预览用：查询单个活动的跑步明细（分段 + 每秒点位）。"""
    activity = (
        db.query(BaseActivity)
        .filter(
            BaseActivity.user_id == DEMO_USER_ID, BaseActivity.id == activity_id
        )
        .first()
    )
    if not activity:
        raise HTTPException(status_code=404, detail="未找到对应的活动记录")

    splits = (
        db.query(RunSplit)
        .filter(RunSplit.base_activity_id == activity_id)
        .order_by(RunSplit.lap_index)
        .all()
    )
    records = (
        db.query(RunRecord)
        .filter(RunRecord.base_activity_id == activity_id)
        .order_by(RunRecord.timestamp)
        .all()
    )
    return {
        "activity_id": activity_id,
        "splits": [
            {
                "lap_index": s.lap_index,
                "start_time": s.start_time.isoformat() if s.start_time else None,
                "distance_m": float(s.distance_m) if s.distance_m is not None else None,
                "duration_s": float(s.duration_s) if s.duration_s is not None else None,
                "pace_s": float(s.pace_s) if s.pace_s is not None else None,
                "avg_hr": s.avg_hr,
                "max_hr": s.max_hr,
                "elevation_gain": (
                    float(s.elevation_gain) if s.elevation_gain is not None else None
                ),
                "avg_cadence": s.avg_cadence,
            }
            for s in splits
        ],
        "records": [
            {
                "timestamp": r.timestamp.isoformat() if r.timestamp else None,
                "hr": r.hr,
                "speed": float(r.speed) if r.speed is not None else None,
                "elevation": float(r.elevation) if r.elevation is not None else None,
            }
            for r in records
        ],
        "split_count": len(splits),
        "record_count": len(records),
    }


@router.get("/getRunFitTrack/{activity_id}")
def demo_get_run_fit_track(activity_id: int, db: Session = Depends(get_db)):
    """预览用：查询单个活动的轨迹折线（抽稀后的 [lat, lon] 点序列）。"""
    import bisect

    activity = (
        db.query(BaseActivity)
        .filter(
            BaseActivity.user_id == DEMO_USER_ID, BaseActivity.id == activity_id
        )
        .first()
    )
    if not activity:
        raise HTTPException(status_code=404, detail="未找到对应的活动记录")

    points = (
        db.query(RunRecord.latitude, RunRecord.longitude, RunRecord.timestamp)
        .filter(
            RunRecord.base_activity_id == activity_id,
            RunRecord.latitude.isnot(None),
            RunRecord.longitude.isnot(None),
        )
        .order_by(RunRecord.timestamp)
        .all()
    )
    if not points:
        return {"polyline": [], "start": None, "end": None, "km_markers": [], "point_count": 0}

    # 抽稀到上限 1200 点
    max_points = 1200
    if len(points) > max_points:
        step = len(points) / max_points
        picked = [points[int(i * step)] for i in range(max_points)]
    else:
        picked = points

    polyline = [[p.latitude, p.longitude] for p in picked]
    timestamps = [p.timestamp for p in picked]

    # 每公里 marker：按 split.start_time 对齐最近 record
    splits = (
        db.query(RunSplit)
        .filter(RunSplit.base_activity_id == activity_id)
        .order_by(RunSplit.lap_index)
        .all()
    )
    km_markers = []
    for s in splits:
        if not s.start_time:
            continue
        idx = bisect.bisect_left(timestamps, s.start_time)
        if 0 <= idx < len(picked):
            km_markers.append({"distance_km": s.lap_index + 1, "lat": picked[idx].latitude, "lon": picked[idx].longitude})

    return {
        "polyline": polyline,
        "start": [picked[0].latitude, picked[0].longitude],
        "end": [picked[-1].latitude, picked[-1].longitude],
        "km_markers": km_markers,
        "point_count": len(polyline),
    }


@router.get("/getSyncRuns")
def demo_list_sync_runs(
    limit: int = 10,
    page: int = 1,
    db: Session = Depends(get_db),
):
    """预览用：查询 inrenping 的一键同步批次列表（只读）。"""
    user = _demo_user(db)
    runs, total = sync_run_service.list_runs(db, user, limit, page)
    region_map = sync_run_service.get_region_map(db, runs)
    data = [
        {
            "id": r.id,
            "source_platform": r.source_platform,
            "source_account": r.source_account,
            "source_region": region_map.get(r.source_connect_id),
            "target_platform": r.target_platform,
            "target_account": r.target_account,
            "target_region": region_map.get(r.target_connect_id),
            "window_size": r.window_size,
            "diff_count": r.diff_count,
            "uploaded_count": r.uploaded_count,
            "duplicated_count": r.skipped_count,
            "failed_count": r.failed_count,
            "status": r.status,
            "task_id": r.task_id,
            "trigger_mode": r.trigger_mode,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
            "duration_ms": r.duration_ms,
        }
        for r in runs
    ]
    return {
        "status": "success",
        "message": "查询成功",
        "data": data,
        "total": total,
        "page": page,
        "limit": limit,
    }
