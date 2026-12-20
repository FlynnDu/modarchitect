# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 22:11
# @Author  : Codex
# @File    : study_template_method_store.py
"""读取准确模板的计算方式采用范围。"""

from functools import cache
from importlib.resources import files
import json

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import ProgrammingError

from ..contracts.platform_codes import Space, platform_code
from .schema import study_template_methods


class StudyTemplateMethodUnavailable(RuntimeError):
    """模板适用方法目录尚未初始化或读取权限不足。"""


@cache
def bundled_template_methods() -> dict[tuple[str, str], tuple[tuple[str, int], ...]]:
    """无数据库演示按准确摘要保留各次发布的方法范围。"""
    resources = files("modarchitect.contracts")
    return {
        (name, row["sha256"]): tuple((method["code"], method["revision"]) for method in row["methods"])
        for filename in ("study-template-methods-v1.json", "study-template-environment-scopes-v1.json",
                         "study-template-ndvi-scopes-v1.json", "study-template-method-compatibility-v2.json",
                         "study-template-sample-methods-v2.json", "study-template-tomato-scopes-v1.json",
                         "study-template-curve-methods-v1.json", "study-template-extended-methods-v1.json",
                         "study-template-fixed-sampling-v1.json", "study-template-adaptive-methods-v3.json",
                         "study-template-curated-scopes-v2.json", "study-template-scale-agg-scopes-v1.json")
        for name, row in json.loads(resources.joinpath(filename).read_bytes()).items()
    }


def study_template_method_scope(key: tuple[str, str], engine: Engine | None) -> tuple[tuple[str, int], ...]:
    """连接研究库时以精确查询为准，空范围表示无可采用方法。"""
    if engine is None:
        return bundled_template_methods().get(key, ())
    try:
        platform_code(Space.TEMPLATE, key[0])
    except LookupError:
        return ()
    table = study_template_methods.c
    stmt = select(table.method_code, table.method_revision).where(
        table.template_id == key[0], table.template_sha256 == key[1],
    )
    try:
        with engine.connect() as connection:
            return tuple(sorted((code, revision) for code, revision in connection.execute(stmt)))
    except ProgrammingError as exc:
        if getattr(exc.orig, "sqlstate", None) in {"42P01", "42501"}:
            raise StudyTemplateMethodUnavailable("Study template method directory is unavailable") from exc
        raise
