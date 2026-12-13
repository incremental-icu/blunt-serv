from datetime import datetime, timezone
from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.db.session import Base


class RunSplit(Base):
    """
    跑步每公里分段模型，对应表 `t_run_split`。

    数据来自 Garmin FIT 文件的 lap message（手表按 1km 切 lap）。
    通过 base_activity_id 关联平台活动表，与 t_run_record 组成主子表。
    """

    __tablename__ = "t_run_split"

    __table_args__ = (
        # 联合唯一约束: 同一活动同一公里序号唯一（幂等重写靠它）
        UniqueConstraint(
            "base_activity_id", "lap_index", name="uk_t_run_split_act_lap"
        ),
        Index("idx_t_run_split_base_activity_id", "base_activity_id"),
        Index("idx_t_run_split_user_id", "user_id"),
    )

    # SQLite 下退化为 INTEGER 自增（仅测试用；Postgres 仍是 bigserial）
    id = Column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
        comment="主键ID",
    )
    user_id = Column(
        Integer,
        ForeignKey("t_users.id", ondelete="CASCADE"),
        nullable=False,
        comment="用户ID",
    )
    base_activity_id = Column(
        BigInteger,
        ForeignKey("t_base_activity.id", ondelete="CASCADE"),
        nullable=False,
        comment="关联平台活动ID",
    )

    lap_index = Column(Integer, nullable=False, comment="公里序号，从1起")
    start_time = Column(
        DateTime(timezone=True), nullable=True, comment="该公里开始时刻(UTC)"
    )
    distance_m = Column(Numeric(12, 2), nullable=True, comment="该公里实际距离(米)")
    duration_s = Column(Numeric(10, 2), nullable=True, comment="该公里净耗时(秒)")
    pace_s = Column(Numeric(10, 2), nullable=True, comment="配速(秒/公里)")
    avg_hr = Column(Integer, nullable=True, comment="该公里平均心率")
    max_hr = Column(Integer, nullable=True, comment="该公里最高心率")
    elevation_gain = Column(Numeric(10, 2), nullable=True, comment="该公里累计爬升(米)")
    avg_cadence = Column(Integer, nullable=True, comment="该公里平均步频(步/分钟)")

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        comment="创建时间",
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        comment="更新时间",
    )

    activity = relationship("BaseActivity")
