# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 19:49
# @Author  : Codex
# @File    : classifications.py
"""共享分类在数据库中用短整数，在原合同中保留准确的标签。"""

from sqlalchemy import CheckConstraint, Column, ForeignKey, SmallInteger, Table, Text, UniqueConstraint, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.types import TypeDecorator

from ..contracts.classifications import CLASSIFICATIONS


def dictionary(metadata):
    """公共目录按号段隔离含义，不以数据库枚举顺序分配号码。"""
    return Table(
        "platform_classifications", metadata,
        Column("code", SmallInteger, primary_key=True, autoincrement=False),
        Column("family", Text, nullable=False),
        Column("symbol", Text, nullable=False),
        Column("display_name", Text, nullable=False),
        UniqueConstraint("family", "symbol", name="uq_classification_symbol"),
        CheckConstraint("code > 0 AND code % 100 <> 0 AND family ~ '^[A-Z][A-Z0-9_]*$' "
                        "AND symbol ~ '^[A-Z][A-Z0-9_]*$' AND btrim(display_name) <> ''",
                        name="ck_classification_format"),
    )


def records():
    """迁移、启动校验共用不可重排的发行清单。"""
    return [dict(code=code, family=family.upper(), symbol=symbol, display_name=title)
            for family, items in CLASSIFICATIONS.items() for code, (symbol, title) in items.items()]


def verify_classifications(connection, metadata):
    """仅启动时校验一次，列表查询和训练无需逐行补查字典。"""
    table = metadata.tables["platform_classifications"]
    if connection.exec_driver_sql(
        "SELECT has_table_privilege(current_user,'public.platform_classifications','INSERT,UPDATE,DELETE,TRUNCATE')"
    ).scalar_one() or connection.execute(select(table).order_by(table.c.code)).mappings().all() != sorted(
        records(), key=lambda row: row["code"]
    ):
        raise RuntimeError("Platform classifications differ from installed contracts or are writable")


class Classification(TypeDecorator):
    """对称编解码，拒绝未知标签、跨分类编号及将编号作为接口输入。"""

    impl = SmallInteger
    cache_ok = True

    def __init__(self, family):
        super().__init__()
        self.family = family
        self.labels = {code: symbol.lower() for code, (symbol, _) in CLASSIFICATIONS[family].items()}
        self.codes = {label: code for code, label in self.labels.items()}

    def process_bind_param(self, value, dialect):
        return None if value is None else self.codes[value]

    def process_result_value(self, value, dialect):
        return None if value is None else self.labels[value]

    def constraint(self, key, *, many=False):
        """外键保证编号已登记，号段防止其他类别的合法编号串入。"""
        if many:
            return f"{key} <@ ARRAY{list(self.labels)}::smallint[] AND coalesce(array_ndims({key}),1)=1"
        start = min(self.labels) // 100 * 100
        return f"{key} BETWEEN {start + 1} AND {start + 99}"

    def column(self, key, *, nullable=False, many=False):
        check = CheckConstraint(self.constraint(key, many=many), name="ck_class_" + key)
        if many:
            return Column(key, ARRAY(self), check, nullable=nullable)
        return Column(key, self, ForeignKey("platform_classifications.code"), check, nullable=nullable)


TYPES = {family: Classification(family) for family in CLASSIFICATIONS}
SCALE = TYPES["observation_scale"]
CHANNEL = TYPES["collection_channel"]
SOURCE = TYPES["archive_source"]
EVIDENCE = TYPES["observation_evidence"]
CALENDAR = TYPES["research_collection_kind"]
