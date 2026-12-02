# -*- coding: utf-8 -*-
# @Time    : 2026/12/02 17:30
# @Author  : Codex
# @File    : research_data_dimensions.py
"""为已有准确输入提供研究内容索引，分类不改变来源、科学合同或执行资格。"""

from functools import cache
from importlib.resources import files
import json


@cache
def research_dimensions() -> dict:
    """加载显式逐键归属，未登记键不能靠名称推测研究维度。"""
    result = json.loads(files("modarchitect.contracts").joinpath("research-data-dimensions-v1.json").read_bytes())
    dimensions = {row["code"] for row in result["dimensions"]}
    topics = {row["code"] for row in result["topics"]}
    if any(row["dimension"] not in dimensions for row in result["topics"]) or any(
            not codes or len(codes) != len(set(codes)) or set(codes) - topics for codes in result["assignments"].values()):
        raise ValueError("Research data dimension index is invalid")
    return result


def attach_research_dimensions(catalog: dict) -> dict:
    """检索信息仅加到目录封套，不进入变量定义和来源指纹。"""
    index = research_dimensions()
    if {entry["key"] for entry in catalog["items"]} != set(index["assignments"]):
        raise ValueError("Research data dimension index does not cover the exact input catalog")
    topics = {row["code"]: row for row in index["topics"]}
    for entry in catalog["items"]:
        entry["research_topics"] = index["assignments"][entry["key"]]
        entry["research_dimensions"] = list(dict.fromkeys(topics[code]["dimension"] for code in entry["research_topics"]))
    catalog["research_dimensions"] = index["dimensions"]
    catalog["research_topics"] = index["topics"]
    return catalog
