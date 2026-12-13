-- 迁移：新增 HRV（心率变异性）主子表 t_hrv_daily / t_hrv_reading（20261213）
--
-- 背景：Garmin connectapi GET /hrv-service/hrv/{day} 提供夜间 HRV 读数
--       （summary + 逐条 readings），与睡眠同口径（calendar_date = 起床那天）。
--       实测 garmin.cn 可用，历史约保留 6~8 周，更早日期返回空（幂等跳过）。
--       注意：账号 onboarding 期间 hrvSummary.baseline 为 null，全部允许 NULL。
--
-- 结构照抄睡眠/心率的主子表模式：*_daily 带 user_id，*_reading 靠 daily_id 隔离。
--
-- 幂等：全部使用 IF NOT EXISTS / DO $$，可重复执行。

CREATE TABLE IF NOT EXISTS public.t_hrv_daily (
    id                    bigserial PRIMARY KEY,
    user_id               bigint       NOT NULL REFERENCES public.t_users (id),
    connect_id            bigint,
    calendar_date        date         NOT NULL,
    hrv_value             integer,
    weekly_avg            integer,
    last_night_5min_high  integer,
    baseline_low          integer,
    balanced_low          integer,
    balanced_upper        integer,
    baseline_marker_value float,
    status                varchar(64),
    feedback_phrase       varchar(128),
    sleep_start_at        timestamptz,
    sleep_end_at          timestamptz,
    raw                   jsonb,
    created_at            timestamptz,
    updated_at            timestamptz
);

COMMENT ON TABLE public.t_hrv_daily IS 'HRV 每日汇总（佳明 hrvSummary，起床日口径）';
COMMENT ON COLUMN public.t_hrv_daily.connect_id IS '数据来源连接ID(t_base_connect)';
COMMENT ON COLUMN public.t_hrv_daily.hrv_value IS '当夜 HRV 均值(ms)，即 lastNightAvg';
COMMENT ON COLUMN public.t_hrv_daily.weekly_avg IS '7 天滚动均值(ms)';
COMMENT ON COLUMN public.t_hrv_daily.last_night_5min_high IS '当夜 5 分钟最高 HRV(ms)';
COMMENT ON COLUMN public.t_hrv_daily.baseline_low IS '个人基线区间下界(ms)，onboarding 期为 NULL';
COMMENT ON COLUMN public.t_hrv_daily.balanced_low IS '基线 balanced 区间下界(ms)';
COMMENT ON COLUMN public.t_hrv_daily.balanced_upper IS '基线 balanced 区间上界(ms)';
COMMENT ON COLUMN public.t_hrv_daily.baseline_marker_value IS '基线 marker 值(ms)';
COMMENT ON COLUMN public.t_hrv_daily.status IS '佳明状态枚举，如 PRODUCING_BETTER / LOWER / HIGHER / ONBOARDING / NONE';
COMMENT ON COLUMN public.t_hrv_daily.feedback_phrase IS '佳明反馈短语，如 ONBOARDING_1';
COMMENT ON COLUMN public.t_hrv_daily.sleep_start_at IS '睡眠窗口开始(UTC)，与 t_sleep_daily 互证';
COMMENT ON COLUMN public.t_hrv_daily.sleep_end_at IS '睡眠窗口结束(UTC)，与 t_sleep_daily 互证';
COMMENT ON COLUMN public.t_hrv_daily.raw IS '佳明原始响应 JSON，宽松解析期保留';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uk_t_hrv_daily_user_date'
    ) THEN
        ALTER TABLE public.t_hrv_daily
            ADD CONSTRAINT uk_t_hrv_daily_user_date UNIQUE (user_id, calendar_date);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_t_hrv_daily_user_id
    ON public.t_hrv_daily (user_id);
CREATE INDEX IF NOT EXISTS idx_t_hrv_daily_calendar_date
    ON public.t_hrv_daily (calendar_date);

CREATE TABLE IF NOT EXISTS public.t_hrv_reading (
    id               bigserial PRIMARY KEY,
    daily_id         bigint      NOT NULL REFERENCES public.t_hrv_daily (id) ON DELETE CASCADE,
    hrv_value        integer     NOT NULL,
    reading_time_gmt timestamptz NOT NULL,
    reading_time_local timestamptz,
    created_at       timestamptz,
    updated_at       timestamptz
);

COMMENT ON TABLE public.t_hrv_reading IS 'HRV 夜间逐条读数（佳明 hrvReadings）';
COMMENT ON COLUMN public.t_hrv_reading.hrv_value IS '该时刻 HRV 读数(ms)';
COMMENT ON COLUMN public.t_hrv_reading.reading_time_gmt IS '读数时刻(UTC)';
COMMENT ON COLUMN public.t_hrv_reading.reading_time_local IS '读数时刻(设备本地)';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uk_t_hrv_reading_daily_time'
    ) THEN
        ALTER TABLE public.t_hrv_reading
            ADD CONSTRAINT uk_t_hrv_reading_daily_time UNIQUE (daily_id, reading_time_gmt);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_t_hrv_reading_daily_id
    ON public.t_hrv_reading (daily_id);
CREATE INDEX IF NOT EXISTS idx_t_hrv_reading_reading_time_gmt
    ON public.t_hrv_reading (reading_time_gmt);
