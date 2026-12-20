# -*- coding: utf-8 -*-
# @Time    : 2026/12/18 12:54
# @Author  : Codex
# @File    : 0067_wide_missing.py
"""允许宽表保留合法缺测，继续拒绝 NaN 和无穷大；组件自行执行缺测资格。"""

from alembic import op

revision = "0067_wide_missing"
down_revision = "0066_structured"
branch_labels = None
depends_on = None


def upgrade():
    """仅放宽持久化约束，不改写已有矩阵与冻结摘要。"""
    op.drop_constraint("ck_wide_finite", "wide_rows", schema="dataset", type_="check")
    op.create_check_constraint("ck_wide_finite", "wide_rows",
                               "array_ndims(readings)=1 AND cardinality(readings) BETWEEN 1 AND 256 "
                               "AND '-Infinity' < ALL(readings) AND 'Infinity' > ALL(readings)", schema="dataset")


def downgrade():
    """只有不存在缺测时才能恢复旧约束，数据库验证失败会回滚本次降级。"""
    op.drop_constraint("ck_wide_finite", "wide_rows", schema="dataset", type_="check")
    op.create_check_constraint("ck_wide_finite", "wide_rows",
                               "array_ndims(readings)=1 AND cardinality(readings) BETWEEN 1 AND 256 "
                               "AND array_position(readings,NULL) IS NULL "
                               "AND '-Infinity' < ALL(readings) AND 'Infinity' > ALL(readings)", schema="dataset")
