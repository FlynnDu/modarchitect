# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 17:21
# @Author  : Codex
# @File    : collection_numeric_columns.py
"""旧归档与共享结果复用准确profile科学类型列及数值约束。"""

from decimal import Decimal
import re

from sqlalchemy import CheckConstraint, Column, Numeric


def scientific_columns(profile, reserved=()):
    """只接受登记字段，不复制或猜测单位、整数性和科学上下限。"""
    columns, constraints = [], []
    for field in profile["columns"]:
        code, schema = field["code"], field["schema"]
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", code) or code in reserved:
            raise ValueError("Invalid registered archive field")
        columns.append(
            Column(code, Numeric, comment=field["name"] + " / " + field["unit"])
        )
        expression = f"{code} > '-Infinity'::numeric AND {code} < 'Infinity'::numeric"
        if schema.get("type") == "integer":
            expression += f" AND {code} = trunc({code})"
        for key, operator in (
            ("minimum", ">="),
            ("maximum", "<="),
            ("exclusiveMinimum", ">"),
            ("exclusiveMaximum", "<"),
        ):
            if key in schema:
                expression += f" AND {code} {operator} {Decimal(str(schema[key]))}"
        constraints.append(CheckConstraint(expression))
    return columns, constraints
