from datetime import datetime, timezone
from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.db.session import Base


class HrvReading(Base):
    """
    用户夜间 HRV 逐条读数模型，对应表 `t_hrv_reading`。

    与睡眠明细不同，HRV 读数是**逐时刻采样点**（约每 5 分钟一条，
    一夜 70~90 条），每条约 5 秒一个 hrvValue。
    通过 daily_id 关联每日汇总表，天然按用户隔离。
    同步采用全量替换该日读数，保证重复同步幂等。
    """

    __tablename__ = "t_hrv_reading"

    # ---- 索引与联合约束配置 ----
    __table_args__ = (
        # 联合唯一约束: 同一日同一读数时刻唯一
        UniqueConstraint("daily_id", "reading_time_gmt", name="uk_t_hrv_reading_daily_time"),
        # 单列索引: 每日 HRV 汇总ID
        Index("idx_t_hrv_reading_daily_id", "daily_id"),
        # 单列索引: 读数时刻
        Index("idx_t_hrv_reading_reading_time_gmt", "reading_time_gmt"),
    )

    # ---- 主键与关联外键 ----
    id = Column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        comment="主键ID",
    )
    daily_id = Column(
        BigInteger,
        ForeignKey("t_hrv_daily.id", ondelete="CASCADE"),
        nullable=False,
        comment="每日 HRV 汇总ID",
    )

    # ---- 核心数据 ----
    hrv_value = Column(
        Integer,
        nullable=False,
        comment="该时刻 HRV 读数(ms)",
    )
    reading_time_gmt = Column(
        DateTime(timezone=True),
        nullable=False,
        comment="读数时刻(UTC)",
    )
    reading_time_local = Column(
        DateTime(timezone=True),
        nullable=True,
        comment="读数时刻(设备本地)",
    )

    # ---- 系统时间字段 ----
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

    # ---- 关系映射 ----
    daily = relationship("HrvDaily", back_populates="readings")
