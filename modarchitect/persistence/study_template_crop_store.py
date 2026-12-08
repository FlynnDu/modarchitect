# -*- coding: utf-8 -*-
# @Time    : 2026/11/24 18:33
# @Author  : Codex
# @File    : study_template_crop_store.py
"""在已连接的研究库读取模板与作物关系，支持无库公开目录。"""

from collections import defaultdict
from functools import lru_cache
from importlib.resources import files
import json

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import ProgrammingError

from .schema import study_template_crops

CropScopes = dict[tuple[str, str], tuple[str, ...]]


class StudyTemplateCropUnavailable(RuntimeError):
    """模板适用作物目录尚未初始化，或当前角色缺少读取权限。"""


@lru_cache(maxsize=1)
def _bundled_scopes() -> CropScopes:
    """无数据库的公开目录按准确摘要保留各次迁移的版本范围。"""
    resources = files("modarchitect.contracts")
    return {
        (template_id, row["sha256"]): tuple(sorted(row["crop_codes"]))
        for filename in ("study-template-crops-v1.json", "study-template-environment-scopes-v1.json",
                         "study-template-ndvi-scopes-v1.json", "study-template-tomato-scopes-v1.json",
                         "study-template-curve-methods-v1.json", "study-template-fixed-sampling-v1.json",
                         "study-template-curated-scopes-v2.json", "study-template-scale-agg-scopes-v1.json")
        for template_id, row in json.loads(resources.joinpath(filename).read_bytes()).items()
    }


def study_template_crop_scopes(engine: Engine | None = None) -> CropScopes:
    """一次取得全部模板版本的适用范围，已连接数据库时以表为准。"""
    if engine is None:
        return _bundled_scopes()
    scopes = defaultdict(list)
    stmt = select(study_template_crops).order_by(study_template_crops.c.crop_code)
    try:
        with engine.connect() as connection:
            for template_id, checksum, crop in connection.execute(stmt):
                scopes[template_id, checksum].append(crop)
    except ProgrammingError as exc:
        if getattr(exc.orig, "sqlstate", None) in {"42P01", "42501"}:
            raise StudyTemplateCropUnavailable("Study template crop directory is unavailable") from exc
        raise
    return {key: tuple(values) for key, values in scopes.items()}
