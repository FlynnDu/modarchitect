# -*- coding: utf-8 -*-
# @Time    : 2026/11/18 14:52
# @Author  : Codex
# @File    : test_logistic_v4_point_inputs.py
"""覆盖可信点位拆分、V4 数值拟合及独立文件协议的反例。"""

from datetime import date, timedelta
from hashlib import sha256
import json
import math
from pathlib import Path

import pytest

from components.field_research.calendar import calendar_axis
from components.logistic_growth.fit import fit_component
from components.logistic_growth.fit_entrypoint import calculate_fit
from components.template.file_protocol import run
from modarchitect.catalog import catalog
from modarchitect.contracts.identifiers import identity_sha256
from modarchitect.contracts.research.field_selection import FieldSelectionCandidate
from modarchitect.contracts.research.plans import CollectionRequirement
from modarchitect.contracts.research.variables import Variable
from modarchitect.input_sources.business_points import (
    BusinessPointCollection,
    prepare_point_inputs,
)
from modarchitect.system_inputs import configure_input


ORIGIN = date(2026, 5, 1)
CUTOFF = ORIGIN + timedelta(days=100)
PARAMETERS = {
    "operation": "fit",
    "x_code": "date_axis",
    "target_code": "height_cm",
    "axis_kind": "elapsed_days",
    "cutoff": CUTOFF.isoformat(),
    "simulation_only": True,
}


def authorized_field() -> FieldSelectionCandidate:
    """两个点位同地块同季，必须产生两份互相独立的科学数据。"""
    obj = {"field_ref": "field-a", "crop_code": "maize", "season_ref": "season-1"}
    return FieldSelectionCandidate.model_validate(
        {
            "field_name": "地块 A",
            "boundary_ref": "boundary-v1",
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[120, 30], [121, 30], [120, 31], [120, 30]]],
            },
            "context": {
                "project_ref": "project-a",
                "season_start": ORIGIN,
                "season_end": CUTOFF,
                "units": [
                    {
                        **obj,
                        "kind": "field_season",
                        "unit_ref": "root",
                        "experimental_unit_ref": "root",
                    },
                    *[
                        {
                            **obj,
                            "kind": "point",
                            "unit_ref": point,
                            "experimental_unit_ref": "root",
                            "parent_ref": "root",
                        }
                        for point in ("p-1", "p-2")
                    ],
                ],
            },
        }
    )


def collection(records: list[dict]) -> BusinessPointCollection:
    """模拟经可信业务采集适配器归一的测试资料。"""
    return BusinessPointCollection.model_validate(
        {
            "task_ref": "task-a",
            "variable_code": "height_cm",
            "unit": "cm",
            "records": records,
        }
    )


def prepare(data: BusinessPointCollection):
    """以系统冻结株高定义和获权点位调用真实组表逻辑。"""
    configured = configure_input(
        "sampling_indicator:height_cm@1.0.0", {}, "target", required_for=("fit",)
    )
    return prepare_point_inputs(
        data,
        task_ref="task-a",
        variable=Variable.model_validate(configured["variable"]),
        requirement=CollectionRequirement.model_validate(configured["requirement"]),
        fields=(authorized_field(),),
        selected_points=("p-1", "p-2"),
        start=ORIGIN,
        cutoff=CUTOFF,
    )


def reading(point: str, offset: int, value: float) -> dict:
    """生成可区分点位、日期与观测记录的测试数据。"""
    return {
        "record_id": f"{point}/{offset}",
        "point_ref": point,
        "business_date": ORIGIN + timedelta(days=offset),
        "value": value,
    }


def test_point_observations_accept_the_current_professional_indicator_name():
    """点位观测使用新专业名称，仍按原始指标和实测点位封存。"""
    configured = configure_input("sampling_indicator:lai@1.1.0", {}, "target", required_for=("fit",))
    records = BusinessPointCollection.model_validate({
        "task_ref": "task-a", "variable_code": "lai", "unit": "m2_m2", "records": [reading("p-1", 0, 1.5)],
    })
    prepared = prepare_point_inputs(
        records, task_ref="task-a", variable=Variable.model_validate(configured["variable"]),
        requirement=CollectionRequirement.model_validate(configured["requirement"]),
        fields=(authorized_field(),), selected_points=("p-1",), start=ORIGIN, cutoff=CUTOFF,
    )
    assert prepared["p-1"].observations["columns"][0]["name"] == "叶面积指数"


@pytest.fixture
def numeric_protocol(monkeypatch):
    """用随仓数值代码测试适配，生产冻结身份在其他用例中单独验证。"""
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "components/logistic_growth/src")
    )
    from mlgrowth_logistic_growth import protocol

    identity = {"test_runtime": True}
    monkeypatch.setattr(protocol, "runtime_identity", lambda: identity)
    return protocol, identity


def test_points_stay_separate_through_calendar_and_fit_file_protocol(
    tmp_path, numeric_protocol
):
    """同日不同点不冲突，稀疏日期与原采集证据贯穿两个实际计算端口。"""
    protocol, identity = numeric_protocol
    records = [
        reading(point, offset, limit / (1 + math.exp(-0.1 * (offset - 50))))
        for offset in range(100, -1, -10)
        for point, limit in (("p-1", 100), ("p-2", 160))
    ]
    prepared = prepare(collection(records))
    source_hashes = set()
    for point, limit in (("p-1", 100), ("p-2", 160)):
        candidate = prepared[point]
        source_hash = identity_sha256(candidate.evidence)
        source_hashes.add(source_hash)
        table = calendar_axis(
            {"observations": candidate.observations},
            {"origin_date": "1970-01-01", "output_code": "date_axis"},
        )["table"]
        source, output = tmp_path / point / "input", tmp_path / point / "output"
        source.mkdir(parents=True)
        output.mkdir()
        raw = json.dumps(table).encode()
        (source / "observations.json").write_bytes(raw)
        invocation = "0196d000-0000-7000-8000-000000000001"
        (source / "request.json").write_text(
            json.dumps(
                {
                    "protocol_version": "1.0",
                    "invocation_id": invocation,
                    "component": {"code": "logistic_growth_curve", "revision": 4},
                    "parameters": PARAMETERS,
                    "inputs": {
                        "observations": {
                            "path": "observations.json",
                            "sha256": sha256(raw).hexdigest(),
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        run(
            source,
            output,
            "logistic_growth_curve",
            4,
            ("observations",),
            lambda inputs, params: fit_component(
                inputs, params, protocol.calculate, identity
            ),
        )
        receipt = json.loads((output / "result.json").read_bytes())
        assert receipt["invocation_id"] == invocation
        assert set(receipt["outputs"]) == {"curve", "fitted"}
        fitted = json.loads((output / "fitted.json").read_bytes())["payload"]
        curve = json.loads((output / "curve.json").read_bytes())
        assert fitted["qualification"] == "research_only" and fitted["simulation_only"]
        assert fitted["series"][0]["parameters"]["asymptote"] == pytest.approx(limit)
        assert fitted["series"][0]["diagnostics"]["sample_count"] == 11
        assert fitted["source_sha256"] == [source_hash]
        assert curve["source_sha256"] == [source_hash, fitted["result_sha256"]]
        assert [row["business_date"] for row in curve["rows"]] == [
            (ORIGIN + timedelta(days=offset)).isoformat()
            for offset in range(0, 101, 10)
        ]
    assert len(source_hashes) == 2


@pytest.mark.parametrize(
    ("records", "message"),
    [
        ([reading("other", 0, 1)], "approved point"),
        ([reading("p-1", 0, 1), reading("p-1", 0, 2)], "duplicated"),
        ([reading("p-1", 101, 1)], "date window"),
        ([reading("p-1", 0, -1)], "invalid value"),
    ],
)
def test_collection_rejects_invalid_record_scope(records, message):
    """超权、重采未归一或单位范围不合格的记录不得进入拟合。"""
    with pytest.raises(ValueError, match=message):
        prepare(collection(records))


def test_empty_collection_and_fit_guards(numeric_protocol):
    """空任务不生成观测；拟合拒绝少样本、越界日期及不匹配制品。"""
    protocol, identity = numeric_protocol
    assert all(p.observations is None for p in prepare(collection([])).values())
    records = [
        reading("p-1", offset, 100 / (1 + math.exp(-0.1 * (offset - 50))))
        for offset in range(0, 101, 10)
    ]
    for data, params, expected in [
        (records[:7], PARAMETERS, "at least 8"),
        (
            records,
            {**PARAMETERS, "cutoff": ORIGIN.isoformat()},
            "exceed the fitting cutoff",
        ),
        (records, {**PARAMETERS, "allow_extrapolation": True}, "without extrapolation"),
        (records, PARAMETERS, "runtime differs"),
    ]:
        prepared = prepare(collection(data))["p-1"]
        table = calendar_axis(
            {"observations": prepared.observations},
            {"origin_date": "1970-01-01", "output_code": "date_axis"},
        )["table"]
        with pytest.raises(ValueError, match=expected):
            fit_component(
                {"observations": table},
                params,
                protocol.calculate,
                {**identity, "wrong": True},
            )
    with pytest.raises(ValueError, match="dependency identity differs"):
        calculate_fit({}, {})
    assert catalog()["logistic_growth_curve", 4].definition.revision == 4
