# -*- coding: utf-8 -*-
# @Time    : 2026/11/11 19:25
# @Author  : Codex
# @File    : chain_tables.py
"""组合组件共用的日期、对象键和数值表检查。"""

from datetime import date
import math
import re

CODE = re.compile(r"[a-z][a-z0-9_]{0,95}")
CHECKSUM = re.compile(r"[0-9a-f]{64}")


def business_date(value: str) -> date:
    """只接受 ISO 业务日期。"""
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("Invalid business date")
    return day


def code(value: str) -> str:
    """校验可作为数值表列身份的代码。"""
    if not CODE.fullmatch(value):
        raise ValueError("Invalid variable code")
    return value


def number(value: object) -> float:
    """拒绝空值、布尔值及非有限数值。"""
    if type(value) not in {int, float} or not math.isfinite(value):
        raise ValueError("A finite numeric value is required")
    return float(value)


def optional_number(value: object) -> float | None:
    """允许特征列显式为 None（留待训练期防泄漏填补），仍严格拒绝布尔值与非有限数。"""
    if value is None:
        return None
    return number(value)


def fit_feature_matrix(rows: list[dict], codes: list[str]) -> tuple[object, list[float], bool]:
    """仅从训练行拟合每列中位数并填补缺失特征；禁止整列全缺，返回 (X, medians, has_missing)。"""
    import numpy as np

    if not rows or not codes:
        raise ValueError("Feature matrix fitting requires non-empty rows and feature codes")
    raw = [[optional_number(row["values"][col]) for col in codes] for row in rows]
    medians: list[float] = []
    has_missing = False
    for col_idx, col in enumerate(codes):
        finite_vals = [r[col_idx] for r in raw if r[col_idx] is not None]
        if not finite_vals:
            raise ValueError(f"Training feature '{col}' has no finite observations")
        med = float(np.median(finite_vals))
        medians.append(med)
        for r in raw:
            if r[col_idx] is None:
                r[col_idx] = med
                has_missing = True
    return np.asarray(raw, dtype=float), medians, has_missing


def apply_feature_matrix(
    rows: list[dict],
    codes: list[str],
    fill_values: list[float] | None = None,
) -> object:
    """使用训练集冻结填补值填充验证或预测特征矩阵；无冻结填补值遇 None 时拒绝。"""
    import numpy as np

    if not rows:
        return np.empty((0, len(codes)), dtype=float)
    if fill_values is not None and len(fill_values) != len(codes):
        raise ValueError("Frozen feature imputation length differs from feature columns")
    matrix = []
    for row in rows:
        parsed = []
        for idx, col in enumerate(codes):
            val = optional_number(row["values"][col])
            if val is None:
                if fill_values is None:
                    raise ValueError("Regression requires complete finite observations")
                val = number(fill_values[idx])
            parsed.append(val)
        matrix.append(parsed)
    return np.asarray(matrix, dtype=float)


def parse_holdout_objects(value: object) -> set[tuple[str, str, str]]:
    """校验并规范化按地块种植季留出的对象集合（field_ref, crop_code, season_ref）。"""
    if not isinstance(value, list) or not value:
        raise ValueError("holdout_objects must be a non-empty list of field-season objects")
    result: set[tuple[str, str, str]] = set()
    for item in value:
        if (
            not isinstance(item, dict)
            or set(item) != {"field_ref", "crop_code", "season_ref"}
            or any(not isinstance(item[k], str) or not item[k].strip() for k in ("field_ref", "crop_code", "season_ref"))
        ):
            raise ValueError("Invalid holdout object identity")
        result.add((item["field_ref"], item["crop_code"], item["season_ref"]))
    return result


def split_train_eval(
    keyed: dict[tuple, dict],
    cutoff: date,
    *,
    holdout_objects: list[dict] | None = None,
) -> tuple[list[dict], list[dict]]:
    """按日期截点（默认）或按独立地块种植季对象集合严格划分训练集与留出验证集。"""
    ordered = sorted(keyed.items())
    if holdout_objects is not None:
        holdout = parse_holdout_objects(holdout_objects)
        training = [row for key, row in ordered if key[:3] not in holdout]
        future = [row for key, row in ordered if key[:3] in holdout]
        return training, future
    training = [row for key, row in ordered if key[3] <= cutoff]
    future = [row for key, row in ordered if key[3] > cutoff]
    return training, future


def read_table(
    table: dict, *, forecast: bool = False, allow_empty_columns: bool = False, sample_aware: bool = False
) -> tuple[dict[str, dict], dict[tuple, dict]]:
    """解析列、来源及完整对象日索引，并禁止重复对象日期。"""
    fields = {"columns", "rows", "source_sha256"}
    if forecast:
        fields.add("fit_through")
    if set(table) != fields or not all(
        isinstance(table[name], list) and (table[name] or name == "columns" and allow_empty_columns)
        for name in ("columns", "rows", "source_sha256")
    ):
        raise ValueError("Invalid research table shape")
    sources = table["source_sha256"]
    if any(not CHECKSUM.fullmatch(item) for item in sources) or len(set(sources)) != len(sources):
        raise ValueError("Invalid table source checksums")
    columns = {}
    for column in table["columns"]:
        column_code = code(column["code"])
        if column_code in columns or any(
            not isinstance(column[name], str) or not column[name].strip()
            for name in ("name", "unit", "value_kind")
        ):
            raise ValueError("Invalid or repeated column metadata")
        if forecast and column["value_kind"] != "predicted":
            raise ValueError("Forecast features must be marked predicted")
        columns[column_code] = column
    rows = {}
    cutoff = business_date(table["fit_through"]) if forecast else None
    for row in table["rows"]:
        obj = row["object"]
        day = business_date(row["business_date"])
        key = (obj["field_ref"], obj["crop_code"], obj["season_ref"], day)
        sample = row.get("sample")
        if sample is not None:
            if (not sample_aware or not isinstance(sample, dict)
                    or set(sample) != {"kind", "point_ref", "sample_ref", "variety_no"}
                    or sample["kind"] not in {"point", "plant", "quadrat"}
                    or any(not isinstance(value, str) or not value.strip() for value in sample.values())
                    or sample["kind"] == "point" and sample["sample_ref"] != sample["point_ref"]):
                raise ValueError("The component does not accept this sampling identity")
            key += tuple(sample[name] for name in ("kind", "point_ref", "sample_ref", "variety_no"))
        if (
            key in rows
            or any(not isinstance(item, str) or not item.strip() for item in key[:3])
            or set(row["values"]) != columns.keys()
            or (cutoff is not None and day <= cutoff)
        ):
            raise ValueError("Invalid, duplicate or non-historical object date")
        rows[key] = row
    return columns, rows
