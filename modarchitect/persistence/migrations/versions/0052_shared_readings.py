# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 15:00
# @Author  : Codex
# @File    : 0052_shared_readings.py
"""微环境同一份结果可包含连续仪器读数，既有单值序号固定为零。"""

from alembic import op

revision = "0052_shared_readings"
down_revision = "0051_daily_overviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """以整批作业归属核验替代逐行重复查同一份回执，保留外键、RLS 和不可变约束。"""
    op.execute("""
        ALTER TABLE public.research_shared_micro_environment
          ADD COLUMN reading_no integer NOT NULL DEFAULT 0,
          DROP CONSTRAINT research_shared_micro_environment_pkey,
          ADD PRIMARY KEY (result_id,reading_no);
        CREATE FUNCTION public.check_micro_readings() RETURNS trigger
          LANGUAGE plpgsql SET search_path=pg_catalog,public AS $check$
        BEGIN
          IF EXISTS (
            SELECT FROM (
              SELECT result_id,observation_id,capture_id,min(reading_no) lo,max(reading_no) hi,count(*) n,
                     bool_and(canopy_ppfd_observed IS NOT NULL AND canopy_air_co2_ppm IS NOT NULL
                         AND root_zone_temperature_10cm IS NOT NULL AND substrate_water_content_observed IS NOT NULL) complete
              FROM incoming GROUP BY result_id,observation_id,capture_id
            ) r
            LEFT JOIN public.research_shared_observations o ON o.observation_id=r.observation_id
            LEFT JOIN public.research_collection_captures c ON c.capture_id=r.capture_id AND c.job_id=o.job_id
            LEFT JOIN public.research_collection_jobs j ON j.job_id=c.job_id
            WHERE j.signature_json->>'profile_code' IS DISTINCT FROM 'micro_environment'
               OR CASE WHEN c.manifest_json ? 'series' THEN
                    r.lo<>1 OR r.hi<>r.n OR NOT r.complete
                    OR r.n IS DISTINCT FROM (c.manifest_json#>>'{series,count}')::bigint
                    OR r.result_id IS DISTINCT FROM (c.manifest_json#>>'{series,result_id}')::uuid
                    OR r.observation_id IS DISTINCT FROM (c.manifest_json#>>'{records,0,observation_id}')::uuid
                  ELSE r.lo<>0 OR r.hi<>0 END
          ) THEN RAISE EXCEPTION 'Microenvironment readings differ from the authorized capture'; END IF;
          RETURN NULL;
        END $check$;
        DROP TRIGGER shared_result_job ON public.research_shared_micro_environment;
        CREATE TRIGGER shared_result_job AFTER INSERT ON public.research_shared_micro_environment
          REFERENCING NEW TABLE AS incoming FOR EACH STATEMENT EXECUTE FUNCTION public.check_micro_readings();
    """)


def downgrade() -> None:
    """已有序列不能无损降级，禁止截断或用日均值覆盖原始读数。"""
    op.execute("""
        LOCK TABLE public.research_shared_micro_environment IN ACCESS EXCLUSIVE MODE;
        DO $$ BEGIN
            IF EXISTS (SELECT FROM public.research_shared_micro_environment WHERE reading_no<>0)
            THEN RAISE EXCEPTION 'Cannot downgrade with retained instrument readings'; END IF;
        END $$;
        DROP TRIGGER shared_result_job ON public.research_shared_micro_environment;
        DROP FUNCTION public.check_micro_readings();
        ALTER TABLE public.research_shared_micro_environment
          DROP CONSTRAINT research_shared_micro_environment_pkey,
          DROP COLUMN reading_no, ADD PRIMARY KEY(result_id);
        CREATE TRIGGER shared_result_job BEFORE INSERT ON public.research_shared_micro_environment
          FOR EACH ROW EXECUTE FUNCTION public.check_shared_result_job('micro_environment');
    """)
