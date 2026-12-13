from datetime import datetime, timezone
from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
)

from app.db.session import Base


class RunRecord(Base):
    """
    跑步每秒点位模型，对应表 `t_run_record`。

    数据来自 Garmin FIT 文件的 record message（每秒一条）。
    无 user_id，靠 base_activity_id 隔离（与 t_sleep_detail 同口径）。
    """

    __tablename__ = "t_run_record"

    __table_args__ = (
        Index("idx_t_run_record_base_activity_id", "base_activity_id"),
        Index("idx_t_run_record_timestamp", "timestamp"),
    )

    # SQLite 下退化为 INTEGER 自增（仅测试用；Postgres 仍是 bigserial）
    id = Column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
        comment="主键ID",
    )
    base_activity_id = Column(
        BigInteger,
        ForeignKey("t_base_activity.id", ondelete="CASCADE"),
        nullable=False,
        comment="关联平台活动ID",
    )

    timestamp = Column(
        DateTime(timezone=True), nullable=False, comment="采样时刻(UTC)"
    )
    hr = Column(Integer, nullable=True, comment="瞬时心率")
    speed = Column(Numeric(8, 3), nullable=True, comment="瞬时速度(m/s)")
    elevation = Column(Numeric(10, 2), nullable=True, comment="瞬时海拔(米)")
    # WGS84 十进制度（FIT position_* 半圆换算），纯 SVG 轨迹渲染用
    latitude = Column(Float, nullable=True, comment="WGS84 纬度(度)")
    longitude = Column(Float, nullable=True, comment="WGS84 经度(度)")

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="创建时间",
    )
