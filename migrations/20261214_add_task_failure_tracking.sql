-- 为 t_sync_run 添加 error_type 字段，用于区分认证失败/网络/数据/未知错误
ALTER TABLE t_sync_run ADD COLUMN IF NOT EXISTS error_type VARCHAR(32);
COMMENT ON COLUMN t_sync_run.error_type IS '错误类型：auth/network/data/unknown，仅 status=failed/error 时有值';

-- 为 t_task 添加连续失败计数与最后失败时间
ALTER TABLE t_task ADD COLUMN IF NOT EXISTS consecutive_failures INTEGER DEFAULT 0;
COMMENT ON COLUMN t_task.consecutive_failures IS '连续认证失败次数，成功后归零，达阈值自动停用';

ALTER TABLE t_task ADD COLUMN IF NOT EXISTS last_failure_at TIMESTAMPTZ;
COMMENT ON COLUMN t_task.last_failure_at IS '最后一次认证失败时间';
