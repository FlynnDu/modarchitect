# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 22:38
# @Author  : Codex
# @File    : conftest.py
"""显式区分旧地块目录的历史回归与现行固定采样单元的采用验收。"""

import pytest

from historical_input_fixtures import historical_input_adoption


@pytest.fixture
def legacy_field_directory():
    """仅供显式标记的旧地块样例回归；不修改来源、授权、录入或执行校验。"""
    with historical_input_adoption():
        yield
