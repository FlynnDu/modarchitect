# -*- coding: utf-8 -*-
# @Time    : 2026/12/01 20:40
# @Author  : Codex
# @File    : method_presentations.py
"""独立读取和核验方法说明；展示缺失或损坏不能授予或阻断研究执行资格。"""

from collections.abc import Mapping
from functools import cache
from importlib.resources import files
import logging

from pydantic import TypeAdapter, ValidationError

from .catalog import catalog
from .contracts.model_center.components import ComponentReference
from .contracts.model_center.method_presentation import MethodPresentation, MethodPresentationRecord


logger = logging.getLogger(__name__)
RESOURCE = "research-method-presentations-v1.json"


def load_presentations() -> dict[tuple[str, int], MethodPresentation]:
    """包验收严格核对全部说明和准确摘要，任何错误都显式拒绝。"""
    rows = TypeAdapter(list[MethodPresentationRecord]).validate_json(files("modarchitect.contracts").joinpath(RESOURCE).read_bytes())
    registered = catalog()
    presentations = {}
    identities = set()
    for row in rows:
        identity = (row.presentation.code, row.presentation.revision)
        if identity in identities:
            raise ValueError("Method presentation identity is registered more than once")
        identities.add(identity)
        for binding in row.components:
            key = (binding.component.code, binding.component.revision)
            component = registered.get(key)
            if component is None or component.contract_sha256 != binding.contract_sha256:
                raise ValueError("Method presentation differs from the exact component contract: %s@%s" % key)
            if key in presentations:
                raise ValueError("Method presentation component is registered more than once: %s@%s" % key)
            presentations[key] = row.presentation
    return presentations


@cache
def _available_presentations() -> dict[tuple[str, int], MethodPresentation]:
    """展示资源错误只诊断一次并退回原文字；严格包验收独立调用加载方法。"""
    try:
        return load_presentations()
    except (OSError, ValueError) as exc:
        if isinstance(exc, ValidationError):
            issue = exc.errors(include_input=False, include_context=False)[0]
            detail = "%s at %s" % (issue["type"], ".".join(map(str, issue["loc"])))
        else:
            detail = "resource_read_failed" if isinstance(exc, OSError) else str(exc)
        logger.warning("Method presentations unavailable (%s: %s); keeping existing method descriptions", RESOURCE, detail)
        return {}


def presentation_for(component: ComponentReference | Mapping) -> MethodPresentation | None:
    """按调用方已有的准确组件身份读取说明，不回退到另一个修订或算法。"""
    reference = component if isinstance(component, ComponentReference) else ComponentReference.model_validate(component)
    return _available_presentations().get((reference.code, reference.revision))
