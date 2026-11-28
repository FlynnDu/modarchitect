# -*- coding: utf-8 -*-
# @Time    : 2026/11/25 16:57
# @Author  : Codex
# @File    : sentinel_indices.py
"""按同景有效像元计算植被指数及参考窗口的空间统计。"""

import math
from collections.abc import Iterable
from statistics import fmean, median, pstdev
from typing import Callable


INDEX_CODES = ("ndvi", "gndvi", "savi", "evi2", "ndre", "ndmi")
INDEX_BANDS = ("B03", "B04", "B05", "B08", "B8A", "B11")
SPATIAL_REDUCERS: dict[str, Callable[[list[float]], float]] = {
    "mean": fmean, "max": max, "min": min, "median": median, "std": pstdev,
}
MIN_VALID_PIXELS = 5


def pixel_indices(green: float, red: float, edge: float, nir: float,
                  narrow_nir: float, swir: float) -> dict[str, float]:
    """以反射率计算指数，逐指数排除零分母和非有限值。"""
    terms = {
        "ndvi": (nir - red, nir + red),
        "gndvi": (nir - green, nir + green),
        "savi": (1.5 * (nir - red), nir + red + 0.5),
        "evi2": (2.5 * (nir - red), nir + 2.4 * red + 1),
        "ndre": (narrow_nir - edge, narrow_nir + edge),
        "ndmi": (narrow_nir - swir, narrow_nir + swir),
    }
    return {code: numerator / denominator for code, (numerator, denominator) in terms.items()
            if denominator > 0 and math.isfinite(numerator / denominator)}


def index_pixels(pixels: Iterable[Iterable[float]]) -> dict[str, list[float]]:
    """先用 SCL 与 dataMask 排除无效像元，再逐像元计算指数。"""
    values = {code: [] for code in INDEX_CODES}
    for pixel in pixels:
        *bands, scl, mask = map(float, pixel)
        if mask != 1 or scl not in {4, 5} or not all(math.isfinite(value) and value >= 0 for value in bands):
            continue
        for code, value in pixel_indices(*bands).items():
            values[code].append(value)
    return values
