-- 给 t_run_record 补 GPS 坐标列（纯 SVG 轨迹渲染用）
-- 口径：存 FIT 原始 WGS84 十进制度；纯 SVG 无底图，不做 GCJ-02 转换
-- 幂等：可重复执行

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 't_run_record' AND column_name = 'latitude'
    ) THEN
        ALTER TABLE t_run_record ADD COLUMN latitude DOUBLE PRECISION;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 't_run_record' AND column_name = 'longitude'
    ) THEN
        ALTER TABLE t_run_record ADD COLUMN longitude DOUBLE PRECISION;
    END IF;
END $$;

COMMENT ON COLUMN t_run_record.latitude IS 'WGS84 纬度（度，record message position_lat 半圆换算）';
COMMENT ON COLUMN t_run_record.longitude IS 'WGS84 经度（度，record message position_long 半圆换算）';
