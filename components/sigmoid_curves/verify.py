# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 19:26
# @Author  : Codex
# @File    : verify.py
"""通过生产隔离运行器验收准确曲线镜像、已知参数及科学反例。"""

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.runtime.containers import Artifact, ContainerRunner


def verify(algorithm: str, profiles: dict, runner: ContainerRunner) -> dict:
    """拟合与独立预测读取同一冻结状态，分别拒绝尺度、单位、标签及域外错误。"""
    root = Path(__file__).parent
    example = json.loads((root / "examples" / (algorithm + ".json")).read_bytes())
    training, inference = algorithm + "_curve_training", algorithm + "_curve_predict"

    def call(code: str, values: dict, parameters: dict) -> dict:
        """核对交付清单和准确镜像绑定，不允许调用数据指定制品。"""
        profile = profiles[code + "@1"]
        manifest = json.loads((root / "manifests" / (code + ".json")).read_bytes())
        assert profile["manifest_digest"] == "sha256:" + identity_sha256(manifest)
        assert profile["image"] == manifest["artifact"]["manifest_digest"]
        return runner.call({"code": code, "revision": 1}, profile, parameters,
                           {port: Artifact.encode(value) for port, value in values.items()})

    table, parameters = example["observations"], example["parameters"]
    trained = call(training, {"observations": table}, parameters)
    model = trained["trained_model"].value
    for name, truth in example["expected_parameters"].items():
        assert math.isclose(model["parameters"][name], truth, rel_tol=1e-5, abs_tol=1e-6)
    future = example["future"]
    applied = call(inference, {"observations": future, "model": model}, {})
    for port in ("predictions", "application_report"):
        assert applied[port].value == trained[port].value
    actual = applied["predictions"].value["rows"]
    for row, source, truth in zip(actual, future["rows"], example["expected_values"], strict=True):
        assert row["sample"] == source["sample"] and row["object"] == source["object"]
        assert math.isclose(row["values"]["lai"], truth, rel_tol=1e-6, abs_tol=1e-6)
    cases = []
    for defect in ("unit", "scale", "extrapolation"):
        invalid = deepcopy(future)
        if defect == "unit":
            invalid["columns"][0]["unit"] = "percent"
        elif defect == "scale":
            for row in invalid["rows"]:
                row["sample"]["kind"] = "plant"
        else:
            invalid["rows"][0]["values"]["canopy_cover"] = 1.1
        cases.append((defect, inference, {"observations": invalid, "model": model}, {}))
    missing, estimated = deepcopy(table), deepcopy(table)
    missing["rows"][0]["values"].pop("lai")
    estimated["columns"][1]["value_kind"] = "estimated"
    cases.extend([(label, training, {"observations": value}, parameters)
                  for label, value in (("missing_target", missing), ("estimated_label", estimated))])
    state = deepcopy(model)
    state["parameters"]["rate"] = -1
    cases.append(("invalid_state", inference, {"observations": future, "model": state}, {}))
    rejected = []
    for label, code, inputs, config in cases:
        try:
            call(code, inputs, config)
        except ValueError:
            rejected.append(label)
        else:
            raise AssertionError("Invalid curve input was accepted: %s" % label)
    return {"algorithm": algorithm, "prediction_rows": len(actual), "known_parameters": "passed",
            "independent_prediction_without_labels": "passed", "retained_sample_identity": "passed",
            "rejected": rejected, "network": "none", "model_sha256": trained["trained_model"].digest}


def main() -> None:
    """在可连接 Unix socket 的验收环境执行四个镜像并记录证据。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    profiles = json.loads(args.profiles.read_bytes())
    runner = ContainerRunner()
    try:
        results = [verify(algorithm, profiles, runner) for algorithm in ("gompertz", "richards")]
        args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("Verified four exact curve images, parameter truth and twelve rejection cases")
    finally:
        runner.close()


if __name__ == "__main__":
    main()
