# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 22:30
# @Author  : Codex
# @File    : historical_input_fixtures.py
"""重建变更前已保存方案的测试夹具，不修改准确来源或当前执行校验。"""

from contextlib import contextmanager

import pytest

from modarchitect import system_inputs


@contextmanager
def historical_input_adoption():
    """仅在创建历史夹具时恢复当时采用资格，退出后按现行规则执行和回读。"""
    original = system_inputs.input_catalog

    def historical_catalog():
        """旧来源当时可采用；来源身份、测量及执行合同保持准确原版。"""
        result = original()
        for entry in result["items"]:
            if entry["status"] == "historical":
                entry.update(status="enabled", selectable=True)
        return result

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(system_inputs, "input_catalog", historical_catalog)
        yield
