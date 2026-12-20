# -*- coding: utf-8 -*-
# @Time    : 2026/12/17 17:45
# @Author  : Codex
# @File    : platform_codes.py
"""平台数字编号和准确合同技术键的唯一对照，编号随安装包登记，运行时不分配。"""

from enum import IntEnum
from importlib.resources import files
import json
from types import MappingProxyType


class Space(IntEnum):
    """高两位定义编号用途。版本、组件端口方向及采样尺度由各自合同约束。"""

    COMPONENT = 10
    PORT = 11
    PARAMETER = 12
    TEMPLATE = 20
    FORM = 40
    ITEM = 41
    PROFILE = 42
    FIELD = 43
    INDICATOR = 50
    UNIT = 51
    VARIABLE = 52


BLOCK = 1_000_000


def _load():
    """拒绝重复 JSON 键、同域一名多号、未分配号段及零序号。"""
    path = files("modarchitect.contracts").joinpath("platform-codes-v1.json")
    names, numbers = {}, {}
    for raw, key in json.loads(path.read_bytes(), object_pairs_hook=list):
        number = int(raw)
        prefix, serial = divmod(number, BLOCK)
        ref = Space(prefix), key
        if (str(number) != raw or not serial or not key or key != key.strip()
                or number in names or ref in numbers):
            raise ValueError(f"Invalid or duplicate platform code {raw}")
        names[number] = key
        numbers[ref] = number
    return MappingProxyType(names), MappingProxyType(numbers)


KEYS, _NUMBERS = _load()


def platform_code(space: Space, key: str) -> int:
    """只有已登记的准确技术键可以取得平台编号。"""
    try:
        return _NUMBERS[space, key]
    except KeyError as exc:
        raise LookupError(f"Unregistered {space.name} key: {key}") from exc


def contract_key(space: Space, number: int) -> str:
    """禁止跨号段转用同一整数，即使两个目录有同名技术键。"""
    if type(number) is not int or number // BLOCK != space or number not in KEYS:
        raise LookupError(f"Unknown {space.name} platform code")
    return KEYS[number]


def directory_key(space: Space, value: str) -> str:
    """目录按平台编号查找，技术键由原有合同解析器验证。"""
    if not value.isdecimal():
        return value
    if len(value) != 8 or not value.isascii():
        raise LookupError("Invalid platform code")
    return contract_key(space, int(value))


# 发行标签只存在于签名合同。数据库引用稳定的数字修订，禁止从日期或字符串推断修订。
ITEM_REVISIONS = MappingProxyType({
    "2026-11-24.draft.1": 1, "2026-12-02.1": 2, "2026-12-02.2": 3, "2026-12-03.1": 4,
})
FORM_REVISIONS = MappingProxyType({
    "2026-11-24.draft.2": 1, "2026-11-25.draft.3": 2, "2026-11-25.draft.6": 3,
})


def indicator_number(key: str) -> int:
    """来源类别进入编号，准确版本与签名独立验证。"""
    return platform_code(Space.INDICATOR, key.partition("@")[0])
