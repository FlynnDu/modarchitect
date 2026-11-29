# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 21:02
# @Author  : Codex
# @File    : verify.py
"""离线容器验收常量筛选、固定状态预测、训练诊断和科学拒绝边界。"""

import argparse
from copy import deepcopy
from datetime import date, timedelta
import json
from pathlib import Path

from modarchitect.runtime.containers import Artifact, ContainerRunner


def example():
    """明确合成的17个采样日，用已知线性真值作独立验收。"""
    return {"columns": [{"code": code, "name": code, "unit": "1", "value_kind": "observed" if code == "y" else "estimated"} for code in ("soil", "x", "y")],
        "rows": [{"object": {"field_ref": "synthetic-A", "crop_code": "potato", "season_ref": "synthetic-2026"},
            "business_date": (date(2026, 10, 11) + timedelta(days=index * 3)).isoformat(),
            "sample": {"kind": "point", "point_ref": "P01", "sample_ref": "P01", "variety_no": "synthetic-potato"},
            "values": {"soil": 23.3, "x": float(index), "y": 2 + index * .1}} for index in range(17)], "source_sha256": ["a" * 64]}


def main():
    """使用受限容器：无网络、非root、只读根目录和显式资源预算。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--profiles", type=Path, default=Path(__file__).with_name("runtime-profiles.json"))
    args = parser.parse_args()
    profiles = json.loads(args.profiles.read_bytes())
    runner = ContainerRunner()
    def call(key, inputs, parameters):
        """准确制品与文件协议共同限制操作。"""
        code, revision = key.split("@")
        return runner.call({"code": code, "revision": int(revision)}, profiles[key], parameters, {key: Artifact.encode(value) for key, value in inputs.items()})
    table = example()
    parameters = {"features": ["soil", "x"], "targets": ["y"], "training_end": "2026-11-16"}
    try:
        result = call("multivariate_linear_training@3", {"observations": table}, parameters)
        model = result["trained_model"].value
        assert model["feature_selection"]["active_features"] == ["x"]
        assert model["feature_selection"]["constants"] == {"soil": 23.3}
        assert model["base_model"]["training_rows"] == 13
        future = {**table, "rows": deepcopy(table["rows"][-4:])}
        predicted = call("multivariate_linear_predict@3", {"observations": future, "model": model}, {})["predictions"].value
        assert len(predicted["rows"]) == 4
        assert all(abs(row["values"]["y"] - original["values"]["y"]) < 1e-10 for row, original in zip(predicted["rows"], future["rows"], strict=True))
        fitted = call("research_training_diagnostics@2", {"observations": table, "model": model}, {"training_component": {"code": "multivariate_linear_training", "revision": 3}})["fitted_values"].value
        assert len(fitted["rows"]) == 13
        failures = []
        for name in ("background_changed", "missing_background", "wrong_unit"):
            bad = deepcopy(future)
            if name == "background_changed":
                bad["rows"][0]["values"]["soil"] = 99
            elif name == "missing_background":
                bad["rows"][0]["values"].pop("soil")
            else:
                bad["columns"][0]["unit"] = "percent"
            try:
                call("multivariate_linear_predict@3", {"observations": bad, "model": model}, {})
            except ValueError:
                failures.append(name)
        assert len(failures) == 3
        print(json.dumps({"status": "passed", "data_kind": "synthetic_fixture", "training_rows": 13, "holdout_rows": 4,
            "diagnostic_rows": 13, "rejected": failures, "images": {key: value["image"] for key, value in profiles.items()}}, ensure_ascii=False))
    finally:
        runner.close()


if __name__ == "__main__":
    main()
