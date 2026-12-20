# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 16:42
# @Author  : Codex
# @File    : 0056_dataset.py
"""研究数据集独立模式。授权、发布与冻结引用同一份不可变清洗矩阵。"""

from alembic import op
import sqlalchemy as sa

from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.persistence.wide_table import materials, matrix_tables, restore_matrices, store_matrix

revision = "0056_dataset"
down_revision = "0055_component_catalog"
branch_labels = None
depends_on = None

columns, samples = matrix_tables(legacy=True)
SNAPSHOTS = "research_dataset_snapshots"
OVERVIEWS = "research_dataset_overviews"
TABLES = (SNAPSHOTS, OVERVIEWS, "research_dataset_summaries")


def _move(source, target):
    """表对象和策略保持不变。函数中按名称引用的源表同步切换。"""
    conn = op.get_bind()
    for table in TABLES:
        op.execute(f"ALTER TABLE {source}.{table} SET SCHEMA {target}")
    definition = conn.scalar(sa.text("SELECT pg_get_functiondef('public.check_research_summary_source()'::regprocedure)"))
    conn.exec_driver_sql(definition.replace(f"{source}.{SNAPSHOTS}", f"{target}.{SNAPSHOTS}"))


def _convert(forward):
    """有历史快照的验证副本必须逐份往返校验。新建库直接跳过。"""
    conn = op.get_bind()
    op.execute(f"ALTER TABLE dataset.{SNAPSHOTS} DISABLE TRIGGER immutable_dataset_snapshot")
    for table, pk in ((SNAPSHOTS, "dataset_id"), (OVERVIEWS, "study_id")):
        query = sa.text(f"SELECT {pk} AS id,study_id,content_json,material_id FROM dataset.{table} "
                        "WHERE study_id IS NOT NULL AND content_json IS NOT NULL")
        statement = sa.text(f"UPDATE dataset.{table} SET content_json=:content, material_id=:material WHERE {pk}=:id"
                            ).bindparams(sa.bindparam("content", type_=sa.JSON))
        for row in conn.execute(query).mappings():
            if forward:
                original = row["content_json"]
                material, content = store_matrix(conn, row["study_id"], original, tables=(columns, samples))
                restored, = restore_matrices(conn, [dict(content_json=content, material_id=material)], tables=(columns, samples))
                if identity_sha256(original) != identity_sha256(restored["content_json"]):
                    raise ValueError("Dataset matrix conversion differs")
            else:
                restored, = restore_matrices(conn, [row], tables=(columns, samples))
                material, content = None, restored["content_json"]
            conn.execute(statement, dict(id=row["id"], content=content, material=material))
    op.execute(f"ALTER TABLE dataset.{SNAPSHOTS} ENABLE TRIGGER immutable_dataset_snapshot")


def upgrade():
    """独立授权只授予应用查询、追加及原有发布权限。"""
    op.execute("CREATE SCHEMA dataset")
    op.execute("REVOKE ALL ON SCHEMA dataset FROM PUBLIC")
    _move("public", "dataset")
    for table in (materials, columns, samples):
        table.create(op.get_bind())
        op.execute(f"CREATE TRIGGER immutable_research BEFORE UPDATE OR DELETE ON {table.fullname} "
                   "FOR EACH ROW EXECUTE FUNCTION public.reject_frozen_research_change()")
        op.execute(f"ALTER TABLE {table.fullname} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table.fullname} FORCE ROW LEVEL SECURITY")
        condition = ("study_id IN (SELECT study_id FROM public.research_studies)" if table is materials
                     else "material_id IN (SELECT material_id FROM dataset.wide_tables)")
        op.execute(f"CREATE POLICY ownership ON {table.fullname} USING ({condition})")
    for table in (SNAPSHOTS, OVERVIEWS):
        op.execute(f"ALTER TABLE dataset.{table} ADD COLUMN material_id uuid, "
                   "ADD FOREIGN KEY (study_id,material_id) REFERENCES dataset.wide_tables(study_id,material_id), "
                   "ADD CHECK (material_id IS NULL OR study_id IS NOT NULL)")
    op.execute(f"ALTER TABLE dataset.{SNAPSHOTS} ADD COLUMN training_scope_id uuid "
               "GENERATED ALWAYS AS ((content_json #>> '{training_scope,scope_id}')::uuid) STORED")
    op.execute(f"ALTER TABLE dataset.{OVERVIEWS} ADD COLUMN request_key varchar(128) "
               "GENERATED ALWAYS AS (summary_json ->> 'request_key') STORED")
    op.execute(f"CREATE INDEX ix_dataset_study_scope ON dataset.{SNAPSHOTS}(study_id,training_scope_id,created_at DESC)")
    _convert(True)
    op.execute("""DO $$ DECLARE app name; BEGIN
        FOR app IN SELECT grantee FROM information_schema.table_privileges
            WHERE table_schema='dataset' AND table_name='research_dataset_snapshots'
              AND privilege_type='INSERT' AND grantee NOT IN (current_user,'PUBLIC')
        LOOP
            EXECUTE format('GRANT USAGE ON SCHEMA dataset TO %I', app);
            EXECUTE format('GRANT SELECT,INSERT ON dataset.wide_tables,dataset.wide_rows,dataset.wide_columns TO %I', app);
        END LOOP;
    END $$""")


def downgrade():
    """复原签名输入后才回收独立模式。"""
    _convert(False)
    for table, col in ((SNAPSHOTS, "training_scope_id"), (OVERVIEWS, "request_key")):
        op.execute(f"ALTER TABLE dataset.{table} DROP COLUMN material_id, DROP COLUMN {col}")
    for table in (samples, columns, materials):
        table.drop(op.get_bind())
    op.execute("DROP TYPE IF EXISTS dataset.value_kind, dataset.sample_kind")
    _move("dataset", "public")
    op.execute("DROP SCHEMA dataset")
