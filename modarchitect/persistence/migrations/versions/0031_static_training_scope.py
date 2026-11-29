# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 20:42
# @Author  : Codex
# @File    : 0031_static_training_scope.py
"""增加明确训练采用范围与常量处理新组件，不重写历史计划和制品。"""

from importlib.resources import files
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from modarchitect.contracts.identifiers import identity_sha256, new_uuid7

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """冻结成员采用记录并沿既有角色授予最低读写权限。"""
    op.create_table("research_training_scopes",
        sa.Column("scope_id", sa.Uuid(), primary_key=True),
        sa.Column("study_id", sa.Uuid(), sa.ForeignKey("research_studies.study_id"), nullable=False),
        sa.Column("scope_json", sa.JSON(), nullable=False), sa.Column("scope_sha256", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("scope_sha256 ~ '^[a-f0-9]{64}$'", name="ck_training_scope_sha"))
    op.create_index("ix_training_scope_study", "research_training_scopes", ["study_id", "created_at"])
    op.execute("ALTER TABLE public.research_training_scopes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE public.research_training_scopes FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY ownership ON public.research_training_scopes USING (study_id IN (SELECT study_id FROM public.research_studies))")
    op.execute("""CREATE FUNCTION public.protect_training_scope() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Training scopes are immutable'; END $$""")
    op.execute("CREATE TRIGGER protect_training_scope BEFORE UPDATE OR DELETE ON public.research_training_scopes FOR EACH ROW EXECUTE FUNCTION public.protect_training_scope()")
    op.execute("""DO $$ DECLARE entry record; BEGIN
        FOR entry IN SELECT DISTINCT grantee FROM information_schema.table_privileges
          WHERE table_schema='public' AND table_name='research_dataset_snapshots' AND privilege_type='INSERT'
        LOOP EXECUTE format('GRANT SELECT, INSERT ON public.research_training_scopes TO %I', entry.grantee); END LOOP;
        END $$""")
    components = sa.table("model_component_definitions", sa.column("definition_id", sa.Uuid()),
        sa.column("code", sa.String()), sa.column("revision", sa.Integer()), sa.column("contract_json", sa.JSON()), sa.column("contract_sha256", sa.String()))
    methods = sa.table("study_template_methods", sa.column("template_id", sa.String()), sa.column("template_sha256", sa.String()),
        sa.column("method_code", sa.String()), sa.column("method_revision", sa.Integer()))
    connection = op.get_bind()
    for definition in json.loads(files("modarchitect.contracts").joinpath("adaptive-regression-components-v3.json").read_bytes()):
        digest = identity_sha256(definition)
        connection.execute(insert(components).values(definition_id=new_uuid7(), code=definition["code"], revision=definition["revision"],
            contract_json=definition, contract_sha256=digest).on_conflict_do_nothing(index_elements=["code", "revision"]))
        actual = connection.execute(sa.select(components.c.contract_sha256).where(components.c.code == definition["code"],
            components.c.revision == definition["revision"])).scalar_one()
        if actual != digest:
            raise ValueError("Adaptive component identity is already occupied")
    for name, scope in json.loads(files("modarchitect.contracts").joinpath("study-template-adaptive-methods-v3.json").read_bytes()).items():
        connection.execute(insert(methods).values(template_id=name, template_sha256=scope["sha256"],
            method_code="multivariate_linear_training", method_revision=3).on_conflict_do_nothing())


def downgrade() -> None:
    """已经采用新训练范围时拒绝删除证据。"""
    op.execute("ALTER TABLE public.research_training_scopes NO FORCE ROW LEVEL SECURITY")
    if op.get_bind().execute(sa.text("SELECT EXISTS (SELECT 1 FROM public.research_training_scopes)")).scalar_one():
        raise RuntimeError("Training scope evidence prevents migration downgrade")
    op.drop_table("research_training_scopes")
    op.execute("DROP FUNCTION public.protect_training_scope()")
    op.execute("DELETE FROM public.study_template_methods WHERE method_code='multivariate_linear_training' AND method_revision=3")
