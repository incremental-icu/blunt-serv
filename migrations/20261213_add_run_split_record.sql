-- 迁移：新增跑步每公里配速/心率主子表 t_run_split / t_run_record（20261213）
--
-- 背景：解析 Garmin FIT 文件（record / lap message），落库「每公里配速+心率」
--       与「每秒点位（心率/速度/海拔）」两层明细。
--       结构沿用项目主子表模式：t_run_split 挂 user_id + base_activity_id，
--       t_run_record 无 user_id，靠 base_activity_id 隔离（与睡眠/心率明细同口径）。
--
-- 幂等：全部使用 IF NOT EXISTS / DO $$，可重复执行。

CREATE TABLE IF NOT EXISTS public.t_run_split (
    id               bigserial PRIMARY KEY,
    user_id          int4 NOT NULL REFERENCES public.t_users (id),
    base_activity_id bigint NOT NULL REFERENCES public.t_base_activity (id) ON DELETE CASCADE,
    lap_index        int4 NOT NULL,
    start_time       timestamptz,
    distance_m       numeric(12, 2),
    duration_s       numeric(10, 2),
    pace_s           numeric(10, 2),
    avg_hr           int4,
    max_hr           int4,
    elevation_gain   numeric(10, 2),
    avg_cadence      int4,
    created_at       timestamptz DEFAULT now(),
    updated_at       timestamptz
);

COMMENT ON TABLE public.t_run_split IS '跑步每公里分段（FIT lap message）';
COMMENT ON COLUMN public.t_run_split.base_activity_id IS '关联平台活动ID(t_base_activity.id)';
COMMENT ON COLUMN public.t_run_split.lap_index IS '公里序号，从1起';
COMMENT ON COLUMN public.t_run_split.start_time IS '该公里开始时刻(UTC)，取自 lap.timestamp';
COMMENT ON COLUMN public.t_run_split.distance_m IS '该公里实际距离(米)，FIT total_distance 换算';
COMMENT ON COLUMN public.t_run_split.duration_s IS '该公里净耗时(秒)，FIT total_timer_time';
COMMENT ON COLUMN public.t_run_split.pace_s IS '配速(秒/公里)，duration_s / (distance_m/1000)';
COMMENT ON COLUMN public.t_run_split.avg_hr IS '该公里平均心率';
COMMENT ON COLUMN public.t_run_split.max_hr IS '该公里最高心率';
COMMENT ON COLUMN public.t_run_split.elevation_gain IS '该公里累计爬升(米)';
COMMENT ON COLUMN public.t_run_split.avg_cadence IS '该公里平均步频(步/分钟)';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uk_t_run_split_act_lap'
    ) THEN
        ALTER TABLE public.t_run_split
            ADD CONSTRAINT uk_t_run_split_act_lap UNIQUE (base_activity_id, lap_index);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_t_run_split_user_id
    ON public.t_run_split (user_id);
CREATE INDEX IF NOT EXISTS idx_t_run_split_base_activity_id
    ON public.t_run_split (base_activity_id);

CREATE TABLE IF NOT EXISTS public.t_run_record (
    id               bigserial PRIMARY KEY,
    base_activity_id bigint NOT NULL REFERENCES public.t_base_activity (id) ON DELETE CASCADE,
    timestamp        timestamptz NOT NULL,
    hr               int4,
    speed            numeric(8, 3),
    elevation        numeric(10, 2),
    created_at       timestamptz DEFAULT now()
);

COMMENT ON TABLE public.t_run_record IS '跑步每秒点位（FIT record message，心率/速度/海拔）';
COMMENT ON COLUMN public.t_run_record.base_activity_id IS '关联平台活动ID(t_base_activity.id)，按此隔离用户';
COMMENT ON COLUMN public.t_run_record.timestamp IS '采样时刻(UTC)，FIT record.timestamp';
COMMENT ON COLUMN public.t_run_record.hr IS '瞬时心率';
COMMENT ON COLUMN public.t_run_record.speed IS '瞬时速度(m/s)，FIT speed 原始口径';
COMMENT ON COLUMN public.t_run_record.elevation IS '瞬时海拔(米)，FIT enhanced_altitude';

CREATE INDEX IF NOT EXISTS idx_t_run_record_base_activity_id
    ON public.t_run_record (base_activity_id);
CREATE INDEX IF NOT EXISTS idx_t_run_record_timestamp
    ON public.t_run_record (timestamp);
