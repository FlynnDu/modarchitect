# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 20:48
# @Author  : Codex
# @File    : verify.py
"""通过生产隔离运行器逐方法验证离线训练、状态复用及输入拒绝。"""

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.runtime.containers import Artifact, ContainerRunner


def verify(root: Path, runner: ContainerRunner) -> list[dict]:
    """每份清单与准确镜像绑定，预测仅消费冻结模型与因素。"""
    profiles = json.loads((root / "runtime-profiles.json").read_bytes())
    example = json.loads((root / "examples/observations.json").read_bytes())
    results = []
    for key, profile in profiles.items():
        if not key.endswith("_training@1"):
            continue
        algorithm = key.removesuffix("_training@1")
        declaration = json.loads((root / "manifests" / (algorithm + "_training.json")).read_bytes())
        parameters = {k: v for k, v in example["parameters"].items() if k in declaration["contract"]["request_schema"]["properties"]}

        def call(action: str, inputs: dict, parameters: dict) -> dict:
            """所有调用身份来自已固定镜像，不接受例子覆盖组件代码。"""
            code = algorithm + "_" + action
            registered = profiles[code + "@1"]
            manifest = json.loads((root / "manifests" / (code + ".json")).read_bytes())
            assert registered["image"] == manifest["artifact"]["manifest_digest"]
            assert registered["manifest_digest"] == "sha256:" + identity_sha256(manifest)
            return runner.call({"code": code, "revision": 1}, registered, parameters,
                               {port: Artifact.encode(value) for port, value in inputs.items()})

        trained = call("training", {"observations": example["observations"]}, parameters)
        model = trained["trained_model"].value
        predicted = call("predict", {"observations": example["future"], "model": model}, {})
        assert predicted["predictions"].value == trained["predictions"].value
        rows = predicted["predictions"].value["rows"]
        assert len(rows) == len(example["future"]["rows"])
        assert all(r["sample"] == source["sample"] and all(math.isfinite(v) for v in r["values"].values())
                   for r, source in zip(rows, example["future"]["rows"], strict=True))
        bad_unit, bad_target = deepcopy(example["future"]), deepcopy(example["observations"])
        bad_unit["columns"][0]["unit"] = "wrong_unit"
        bad_target["columns"][2]["value_kind"] = "estimated"
        rejected = []
        for label, action, inputs, parameters in (
            ("wrong_unit", "predict", {"observations": bad_unit, "model": model}, {}),
            ("estimated_label", "training", {"observations": bad_target}, parameters),
        ):
            try:
                call(action, inputs, parameters)
            except ValueError:
                rejected.append(label)
            else:
                raise AssertionError("Invalid input was accepted: " + label)
        results.append({"algorithm": algorithm, "prediction_rows": len(rows), "targets": len(model["target_columns"]),
                        "state_sha256": trained["trained_model"].digest, "independent_prediction": "passed",
                        "retained_sample_identity": True, "rejected": rejected})
        print("Verified " + algorithm, flush=True)
    assert len(results) == 15
    return results


def main() -> None:
    """在 WSL Docker socket 环境执行，结果单独保存为工程证据。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    runner = ContainerRunner()
    try:
        rows = verify(Path(__file__).parent, runner)
    finally:
        runner.close()
    args.output.write_text(json.dumps({"results": rows, "network": "none", "user": "nonroot"}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
