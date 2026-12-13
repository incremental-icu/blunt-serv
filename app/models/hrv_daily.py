from datetime import datetime, timezone
from sqlalchemy import (
    BigInteger,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.db.session import Base


class HrvDaily(Base):
    """
    用户每日 HRV 汇总数据模型，对应表 `t_hrv_daily`。

    口径说明：calendar_date 采用佳明口径，即**起床那天**
    （12/11 00:25 睡到 12/12 07:44 记为 12/12），与 t_sleep_daily 一致。

    数据来源：Garmin connectapi GET /hrv-service/hrv/{day} 的 hrvSummary。
    实测注意：
        1. 账号 onboarding 期间 baseline 为 null，相关列全部允许 NULL；
        2. 历史只保留约 6~8 周，更早日期接口返回空，同步时幂等跳过；
        3. 字段名走宽松解析，raw 列保留原始响应，之后可收紧键名。
    """

    __tablename__ = "t_hrv_daily"

    # ---- 索引与联合约束配置 ----
    __table_args__ = (
        # 联合唯一约束: 同一用户每天只有一条 HRV 汇总
        UniqueConstraint("user_id", "calendar_date", name="uk_t_hrv_daily_user_date"),
        # 单列索引: 用户ID
        Index("idx_t_hrv_daily_user_id", "user_id"),
        # 单列索引: 统计日期
        Index("idx_t_hrv_daily_calendar_date", "calendar_date"),
    )

    # ---- 主键与关联外键 ----
    id = Column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        comment="主键ID",
    )
    user_id = Column(
        BigInteger,
        ForeignKey("t_users.id"),
        nullable=False,
        comment="用户ID",
    )
    connect_id = Column(
        BigInteger,
        nullable=True,
        comment="数据来源连接ID(t_base_connect)",
    )

    # ---- 核心数据 ----
    calendar_date = Column(
        Date,
        nullable=False,
        comment="统计日期(佳明口径: 起床那天)",
    )
    hrv_value = Column(
        Integer,
        nullable=True,
        comment="当夜 HRV 均值(ms), 即 lastNightAvg",
    )
    weekly_avg = Column(
        Integer,
        nullable=True,
        comment="7 天滚动均值(ms)",
    )
    last_night_5min_high = Column(
        Integer,
        nullable=True,
        comment="当夜 5 分钟最高 HRV(ms)",
    )
    baseline_low = Column(
        Integer,
        nullable=True,
        comment="个人基线区间下界(ms), onboarding 期为 NULL",
    )
    balanced_low = Column(
        Integer,
        nullable=True,
        comment="基线 balanced 区间下界(ms)",
    )
    balanced_upper = Column(
        Integer,
        nullable=True,
        comment="基线 balanced 区间上界(ms)",
    )
    baseline_marker_value = Column(
        Float,
        nullable=True,
        comment="基线 marker 值(ms)",
    )
    status = Column(
        String(64),
        nullable=True,
        comment="佳明状态枚举: PRODUCING_BETTER/LOWER/HIGHER/ONBOARDING/NONE",
    )
    feedback_phrase = Column(
        String(128),
        nullable=True,
        comment="佳明反馈短语, 如 ONBOARDING_1",
    )
    sleep_start_at = Column(
        DateTime(timezone=True),
        nullable=True,
        comment="睡眠窗口开始(UTC), 与 t_sleep_daily 互证",
    )
    sleep_end_at = Column(
        DateTime(timezone=True),
        nullable=True,
        comment="睡眠窗口结束(UTC), 与 t_sleep_daily 互证",
    )
    raw = Column(
        JSONB,
        nullable=True,
        comment="佳明原始响应 JSON",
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
    user = relationship("User")
    readings = relationship(
        "HrvReading",
        back_populates="daily",
        cascade="all, delete-orphan",
    )
