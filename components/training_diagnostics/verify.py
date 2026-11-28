# -*- coding: utf-8 -*-
# @Time    : 2026/11/27 14:33
# @Author  : Codex
# @File    : verify.py
"""用明确合成的冻结线性状态，在实际隔离制品上独立复跑诊断正反例。"""

import argparse
from copy import deepcopy
from datetime import date, timedelta
import json
from pathlib import Path

from modarchitect.runtime.containers import Artifact, ContainerRunner


def main():
    """仅调用已登记摘要；不在计算容器中挂载宿主套接字或启用网络。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--profiles", type=Path, default=Path(__file__).with_name("runtime-profiles.json"))
    args = parser.parse_args()
    profile = json.loads(args.profiles.read_bytes())["research_training_diagnostics@1"]
    x = {"code": "x", "name": "合成因素", "unit": "cm", "value_kind": "observed"}
    y = {"code": "y", "name": "合成目标", "unit": "cm", "value_kind": "predicted"}
    rows = [{"object": {"field_ref": "synthetic-field", "crop_code": "maize", "season_ref": "synthetic-season"},
             "business_date": (date(2025, 4, 1) + timedelta(days=i)).isoformat(),
             "values": {"x": i, "y": 1 + 2 * i}} for i in range(10)]
    table = {"columns": [x, {**y, "value_kind": "observed"}], "rows": rows, "source_sha256": ["a" * 64]}
    model = {"format": "linear_state_v1", "feature_columns": [x], "target_columns": [y],
             "training_objects": [["synthetic-field", "maize", "synthetic-season"]],
             "state": {"training_end": "2025-04-08", "source_sha256": table["source_sha256"],
                       "feature_codes": ["x"], "target_codes": ["y"], "intercepts": {"y": 1}, "coefficients": {"x": [2]}}}
    component = {"code": "research_training_diagnostics", "revision": 1}
    parameters = {"training_component": {"code": "multivariate_linear_training", "revision": 1}}
    runner = ContainerRunner()
    try:
        result = runner.call(component, profile, parameters, {"observations": Artifact.encode(table), "model": Artifact.encode(model)})
        fitted = result["fitted_values"].value
        assert len(fitted["rows"]) == 8
        assert [row["business_date"] for row in fitted["rows"]] == [row["business_date"] for row in rows[:8]]
        assert all(abs(row["values"]["y"] - (1 + 2 * index)) < 1e-12 for index, row in enumerate(fitted["rows"]))
        wrong = deepcopy(table)
        wrong["source_sha256"] = ["b" * 64]
        rejected = False
        try:
            runner.call(component, profile, parameters, {"observations": Artifact.encode(wrong), "model": Artifact.encode(model)})
        except ValueError:
            rejected = True
        assert rejected, "Changed training source was not rejected"
        print(json.dumps({"status": "passed", "data_kind": "synthetic_fixture", "image": profile["image"],
                          "training_members": 8, "fitted_sha256": result["fitted_values"].digest, "wrong_source_rejected": True}))
    finally:
        runner.close()


if __name__ == "__main__":
    main()
