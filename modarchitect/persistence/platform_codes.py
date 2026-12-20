# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 17:45
# @Author  : Codex
# @File    : platform_codes.py
"""关系表使用整数，合同编解码集中在数据库边界。"""

from sqlalchemy import (
    CheckConstraint, Column, Computed, ForeignKey, Integer, SmallInteger, String, Table, Text,
    UniqueConstraint, inspect, select,
)
from sqlalchemy.types import TypeDecorator
from sqlalchemy.dialects.postgresql import ARRAY

from .vocabulary import BINDING, ITEM_STATE, LABELS
from .classifications import TYPES, SCALE, CHANNEL, verify_classifications

from ..contracts.platform_codes import BLOCK, FORM_REVISIONS, ITEM_REVISIONS, KEYS, Space, contract_key, platform_code


def code_table(metadata):
    """数据库提供可读的编号字典，种类由编号生成，避免两份可修改的分类。"""
    return Table(
        "platform_codes", metadata,
        Column("code", Integer, primary_key=True, autoincrement=False),
        Column("namespace", SmallInteger, Computed(f"code / {BLOCK}", persisted=True), nullable=False),
        Column("contract_key", Text, nullable=False),
        UniqueConstraint("namespace", "contract_key", name="uq_platform_key"),
        CheckConstraint(f"namespace IN ({','.join(str(s.value) for s in Space)}) "
                        f"AND code % {BLOCK} > 0 AND contract_key <> '' AND btrim(contract_key) = contract_key",
                        name="ck_platform_code"),
    )


class CatalogNumber(TypeDecorator):
    """领域模型继续使用执行合同键，绑定参数及库内连接均使用整数。"""

    impl = Integer
    cache_ok = True

    def __init__(self, space):
        super().__init__()
        self.space = space

    def process_bind_param(self, value, dialect):
        """禁止将任意外部输入当作内部编号写入。"""
        return None if value is None else platform_code(self.space, value)

    def process_result_value(self, value, dialect):
        """回读时核对号段并还原签名所需的准确键。"""
        return None if value is None else contract_key(self.space, value)


def code_column(name, space, *, primary_key=False):
    """整数外键防止未登记编号入库，号段约束拒绝把作物编号写作组件。"""
    return Column(name, CatalogNumber(space), ForeignKey("platform_codes.code"),
                  CheckConstraint(f"{name} / {BLOCK} = {space.value}"),
                  nullable=False, primary_key=primary_key)


def verify_codes(connection, table):
    """启动时一次比对持久编号及安装包，目录用户仅能查看。"""
    if connection.exec_driver_sql(
        "SELECT has_table_privilege(current_user,'public.platform_codes','INSERT,UPDATE,DELETE,TRUNCATE')"
    ).scalar_one() or dict(connection.execute(select(table.c.code, table.c.contract_key)).all()) != KEYS:
        raise RuntimeError("Platform codes differ from the installed catalog or are writable")
    verify_classifications(connection, table.metadata)
    actual = {t["name"]: t["labels"] for t in inspect(connection).get_enums(schema="public")}
    for name, labels in LABELS.items():
        if actual.get(name) != labels:
            raise RuntimeError(f"Platform vocabulary differs from installed contracts: {name}")


class ReleaseNumber(TypeDecorator):
    """数据库只存数字修订，技术标签由不可变发行清单解析。"""

    impl = SmallInteger
    cache_ok = True

    def __init__(self, space):
        super().__init__()
        self.space = space
        self.revisions = {Space.ITEM: ITEM_REVISIONS, Space.FORM: FORM_REVISIONS}[space]
        self.labels = {v: k for k, v in self.revisions.items()}

    def process_bind_param(self, value, dialect):
        return None if value is None else self.revisions[value]

    def process_result_value(self, value, dialect):
        return None if value is None else self.labels[value]


# 归档表按此顺序生成列，四字节目录编号集中在两字节版本号前。
COLLECTION_TYPES = {
    "profile_code": CatalogNumber(Space.PROFILE), "item_code": CatalogNumber(Space.ITEM),
    "form_code": CatalogNumber(Space.FORM),
    "item_version": ReleaseNumber(Space.ITEM), "form_version": ReleaseNumber(Space.FORM),
}

UNIT_NUMBER = CatalogNumber(Space.UNIT)
CATALOG_TYPES = {k: v for k, v in COLLECTION_TYPES.items() if k != "profile_code"}
CATALOG_TYPES.update(
    crop_code=String(96), unit_code=UNIT_NUMBER, collection_kind=CHANNEL, state=ITEM_STATE, field_role=TYPES["collection_field_role"],
    observation_scales=ARRAY(SCALE), source_kind=TYPES["input_source_kind"], unit_kind=SCALE,
    mapping_kind=TYPES["indicator_mapping"], binding_state=BINDING,
)


def item_reference(row):
    """原生 SQL 的采集项参数与 ORM 共用编号和版本。"""
    return dict(item_code=platform_code(Space.ITEM, row["item_code"]), item_version=ITEM_REVISIONS[row["item_version"]])


def item_table(metadata):
    """同一份发布清单约束目录的采集项版本与表单版本，登记不等同于批准。"""
    return Table(
        "platform_collection_versions", metadata,
        code_column("item_code", Space.ITEM, primary_key=True),
        Column("item_version", COLLECTION_TYPES["item_version"], primary_key=True),
        code_column("form_code", Space.FORM),
        Column("form_version", COLLECTION_TYPES["form_version"], nullable=False),
        CheckConstraint("item_version > 0 AND form_version > 0", name="ck_platform_revision"),
        UniqueConstraint("item_code", "item_version", "form_code", "form_version", name="uq_platform_form"),
    )


def item_releases():
    """原表单入口和细分采集项均从同一份审定清单展开，禁止同一修订改绑表单。"""
    from ..collection_archives import ARCHIVE_VERSIONS, archive_manifest

    records = {}
    for version in ARCHIVE_VERSIONS:
        manifest = archive_manifest(version)
        for item in (*manifest["items"], *manifest["automatic_items"]):
            for prefix in ("", "parent_"):
                key = item[prefix + "item_code"], item[prefix + "item_version"]
                form = item["form_code"], item["form_version"]
                if records.setdefault(key, form) != form:
                    raise ValueError("A registered item revision cannot change its form")
    return [dict(item_code=k[0], item_version=k[1], form_code=v[0], form_version=v[1])
            for k, v in sorted(records.items())]


def input_table(metadata, *, source_type=None):
    """外部产品码与科学变量分开。来源版本必须跟随已登记的完整签名。"""
    return Table(
        "platform_input_versions", metadata,
        code_column("indicator_code", Space.INDICATOR),
        code_column("variable_code", Space.VARIABLE),
        Column("catalog_key", Text, primary_key=True),
        Column("source_kind", source_type, nullable=False) if source_type else TYPES["input_source_kind"].column("source_kind"),
        Column("source_code", Text, nullable=False),
        Column("source_version", Text, nullable=False),
        Column("source_sha256", Text, primary_key=True),
        UniqueConstraint("catalog_key", "source_kind", "source_code", "source_version", "source_sha256",
                         name="uq_platform_source"),
    )


def input_releases():
    """从随包的科学合同登记来源，不能根据库中任意已有值创建资格。"""
    from ..system_inputs import _historical_catalog_entries, input_catalog

    rows = {}
    for item in (*_historical_catalog_entries(), *input_catalog()["items"]):
        binding = item["source"]["binding"]
        key = item["key"], binding["contract_sha256"]
        record = dict(indicator_code=item["key"].partition("@")[0], variable_code=item["variable"]["code"],
                      catalog_key=item["key"], source_kind=binding["kind"], source_code=binding["code"],
                      source_version=binding["definition_version"], source_sha256=binding["contract_sha256"])
        if rows.setdefault(key, record) != record:
            raise ValueError("An input identity cannot refer to different variables")
    return list(rows.values())
