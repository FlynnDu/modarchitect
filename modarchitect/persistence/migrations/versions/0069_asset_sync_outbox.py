# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 20:15
# @Author  : Antigravity
# @File    : 0069_asset_sync_outbox.py
"""建立多源农学观测资产表与内网回推 Outbox 队列，并启用强制 RLS 与最小权限授权。"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0069_asset_sync_outbox"
down_revision = "0068_collection_progress"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """创建 research_asset_observations 与 research_delivery_outbox 并配置 RLS 及权限。"""
    op.create_table(
        "research_asset_observations",
        sa.Column("observation_id", sa.Uuid(), nullable=False),
        sa.Column("company_source", sa.String(length=128), nullable=False),
        sa.Column("company_id", sa.BigInteger(), nullable=False),
        sa.Column("entity_id", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("entity_info_id", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("dept_id", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("site_id", sa.BigInteger(), nullable=False),
        sa.Column("season_ref", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("crop_code", sa.String(length=96), nullable=False),
        sa.Column("crop_variety_no", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("unit_kind", sa.String(length=32), nullable=False),
        sa.Column("point_ref", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("sample_ref", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("item_code", sa.String(length=128), nullable=False),
        sa.Column("item_version", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("form_code", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("form_version", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("observed_on", sa.Date(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("sampler_id", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("operator_id", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("source_channel", sa.String(length=32), nullable=False, server_default="manual"),
        sa.Column("source_system", sa.String(length=64), nullable=False, server_default="service-agentp"),
        sa.Column("source_record_id", sa.String(length=128), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("void_reason", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("measurements_json", postgresql.JSONB(none_as_null=True), nullable=False),
        sa.Column("source_record_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("company_id > 0 AND site_id > 0 AND revision >= 1", name="ck_asset_obs_positive"),
        sa.CheckConstraint(
            "source_channel IN ('manual', 'weather', 'soil', 'satellite', 'iot', 'third_party')",
            name="ck_asset_obs_channel",
        ),
        sa.CheckConstraint("source_record_sha256 ~ '^[a-f0-9]{64}$'", name="ck_asset_obs_sha256"),
        sa.PrimaryKeyConstraint("observation_id"),
        sa.UniqueConstraint(
            "company_id",
            "source_system",
            "source_record_id",
            "revision",
            name="uq_asset_obs_source_rev",
        ),
    )
    op.create_index(
        "ix_asset_obs_scope_query",
        "research_asset_observations",
        ["company_id", "entity_info_id", "crop_code", "site_id", "item_code", "observed_on"],
        unique=False,
    )

    op.create_table(
        "research_delivery_outbox",
        sa.Column("delivery_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("company_source", sa.String(length=128), nullable=False),
        sa.Column("company_id", sa.BigInteger(), nullable=False),
        sa.Column("topic", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("payload_json", postgresql.JSONB(none_as_null=True), nullable=False),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("lease_owner", sa.String(length=128), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_http_status", sa.Integer(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("company_id > 0 AND attempt_count >= 0", name="ck_delivery_outbox_positive"),
        sa.CheckConstraint("status IN ('pending', 'sending', 'delivered', 'dead')", name="ck_delivery_outbox_status"),
        sa.CheckConstraint("payload_sha256 ~ '^[a-f0-9]{64}$'", name="ck_delivery_outbox_sha256"),
        sa.PrimaryKeyConstraint("delivery_id"),
        sa.UniqueConstraint("idempotency_key", name="uq_delivery_outbox_idempotency"),
    )
    op.create_index(
        "ix_delivery_outbox_poll",
        "research_delivery_outbox",
        ["status", "next_attempt_at", "delivery_id"],
        unique=False,
    )

    op.execute("ALTER TABLE public.research_asset_observations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.research_asset_observations FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY company_isolation ON public.research_asset_observations "
        "USING (company_source = current_setting('modarchitect.company_source', true) "
        "AND company_id = NULLIF(current_setting('modarchitect.company_id', true), '')::bigint) "
        "WITH CHECK (company_source = current_setting('modarchitect.company_source', true) "
        "AND company_id = NULLIF(current_setting('modarchitect.company_id', true), '')::bigint)"
    )

    op.execute("ALTER TABLE public.research_delivery_outbox ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.research_delivery_outbox FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY relay_or_company ON public.research_delivery_outbox "
        "USING (current_setting('modarchitect.relay_role', true) = 'outbox_relay' "
        "OR (company_source = current_setting('modarchitect.company_source', true) "
        "AND company_id = NULLIF(current_setting('modarchitect.company_id', true), '')::bigint)) "
        "WITH CHECK (current_setting('modarchitect.relay_role', true) = 'outbox_relay' "
        "OR (company_source = current_setting('modarchitect.company_source', true) "
        "AND company_id = NULLIF(current_setting('modarchitect.company_id', true), '')::bigint))"
    )

    op.execute("""DO $$ DECLARE entry record; BEGIN
        FOR entry IN SELECT DISTINCT grantee FROM information_schema.table_privileges
          WHERE table_schema='public' AND table_name='research_studies' AND privilege_type='INSERT'
            AND grantee <> current_user AND grantee <> 'PUBLIC'
        LOOP
          EXECUTE format('GRANT SELECT, INSERT ON public.research_asset_observations TO %I', entry.grantee);
          EXECUTE format('GRANT SELECT, INSERT, UPDATE ON public.research_delivery_outbox TO %I', entry.grantee);
          EXECUTE format('GRANT USAGE, SELECT ON SEQUENCE public.research_delivery_outbox_delivery_id_seq TO %I', entry.grantee);
        END LOOP;
    END $$""")


def downgrade() -> None:
    """回滚观测资产表与内网回推 Outbox 队列。"""
    op.drop_index("ix_delivery_outbox_poll", table_name="research_delivery_outbox")
    op.drop_table("research_delivery_outbox")
    op.drop_index("ix_asset_obs_scope_query", table_name="research_asset_observations")
    op.drop_table("research_asset_observations")
