# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 00:40
# @Author  : Codex
# @File    : verify.py
"""按冻结输入及独立常量真值验收八个准确样本组件镜像。"""

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

from modarchitect.runtime.containers import Artifact, ContainerRunner


def verify(algorithm: str, profiles: dict, runner: ContainerRunner) -> dict:
    """核对双样方、双目标及无标签推理，并拒绝科学输入反例。"""
    examples = Path(__file__).parent / "examples"
    table = json.loads((examples / "observations.json").read_text(encoding="utf-8"))
    parameters = json.loads((examples / "parameters.json").read_text(encoding="utf-8"))
    expected = json.loads((examples / "expected.json").read_text(encoding="utf-8"))
    training, inference = algorithm + "_training", algorithm + "_predict"

    def call(code, values, config):
        """仅调用显式登记的准确制品，不允许输入文件指定镜像。"""
        return runner.call({"code": code, "revision": 2}, profiles[code + "@2"], config,
                           {port: Artifact.encode(value) for port, value in values.items()})

    result = call(training, {"observations": table}, parameters)
    model = result["trained_model"].value
    assert model["training_rows"] == 32 and len(model["training_objects"]) == 2
    future = {**table, "columns": table["columns"][:2], "rows": [
        {**row, "values": {code: row["values"][code] for code in parameters["features"]}}
        for row in table["rows"] if row["business_date"] > parameters["training_end"]]}
    predicted = call(inference, {"observations": future, "model": model}, {})["predictions"].value
    assert len(predicted["rows"]) == expected["prediction_rows"]
    assert {json.dumps(row["sample"], sort_keys=True) for row in predicted["rows"]} == {
        json.dumps(row["sample"], sort_keys=True) for row in future["rows"]}
    for row in predicted["rows"]:
        for code, truth in expected["constant_targets"].items():
            assert math.isclose(row["values"][code], truth, abs_tol=expected["absolute_tolerance"])
    invalid_unit = deepcopy(future)
    invalid_unit["columns"][0]["unit"] = "kelvin"
    invalid_scale = deepcopy(future)
    for row in invalid_scale["rows"]:
        row["sample"]["kind"] = "plant"
    invalid_labels = deepcopy(table)
    invalid_labels["columns"][2]["value_kind"] = "estimated"
    for code, inputs, config in (
        (inference, {"observations": invalid_unit, "model": model}, {}),
        (inference, {"observations": invalid_scale, "model": model}, {}),
        (training, {"observations": invalid_labels}, parameters),
    ):
        try:
            call(code, inputs, config)
        except ValueError:
            pass
        else:
            raise AssertionError("An invalid scientific input was accepted")
    return {"algorithm": algorithm, "two_distinct_samples": True, "two_targets": True,
            "prediction_rows": len(predicted["rows"]), "constant_truth_verified": True,
            "wrong_unit_rejected": True, "wrong_scale_rejected": True, "estimated_target_rejected": True,
            "network": "none"}


def main() -> None:
    """按显式制品清单独立复跑并保存可审计结果。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    runner = ContainerRunner()
    try:
        profiles = json.loads(args.profiles.read_text(encoding="utf-8"))
        proof = [verify(algorithm, profiles, runner)
                 for algorithm in ("multivariate_linear", "random_forest", "xgboost", "gaussian_process")]
        args.output.write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("Verified eight exact images and their scientific rejection cases")
    finally:
        runner.close()


if __name__ == "__main__":
    main()
