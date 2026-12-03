# -*- coding: utf-8 -*-
# @Time    : 2026/11/26 21:55
# @Author  : Codex
# @File    : test_sampling_scope_review.py
"""复核两类空间对象、测量身份和准确来源的正反例。"""

from copy import deepcopy

import pytest

from test_collection_tasks_api import maize  # noqa: F401
from test_design_api import live_design_api  # noqa: F401

from modarchitect.contracts.research.field_selection import FieldSelectionCandidate
from modarchitect.sample_datasets import sample_model_table
from modarchitect.study_templates import templates, template
from modarchitect.system_inputs import configure_input, input_catalog, resolve_input, validate_input_adoption, validate_input_bindings


FIXED = {"canopy_cover": "point", "lai": "point", "agb_kg_ha": "quadrat", "tuber_dm_kg_ha": "quadrat"}


@pytest.mark.parametrize("code,kind", FIXED.items())
def test_one_current_source_keeps_accurate_history(code, kind):
    """每项指标只有一个当前采样范围，历史来源仍可准确解释。"""
    entries = [item for item in input_catalog()["items"] if item["variable"]["code"] == code]
    assert [(item["key"], item["unit_kind"]) for item in entries if item["selectable"]] == [
        ("sampling_indicator:%s@1.1.0" % code, kind)]
    old = next(item for item in entries if item["key"].endswith("@1.0.0"))
    assert resolve_input(old["source"]["binding"])["unit_kind"] == "field_season"
    with pytest.raises(ValueError, match="not available"):
        configure_input(old["key"], {})
    retained = {"collection_requirements": [{"variable_code": code, "catalog_binding": old["source"]["binding"],
                                            "method": old["source"]["method"]}]}
    validate_input_adoption(retained, retained_definition=retained)
    with pytest.raises(ValueError, match="not new adoption"):
        validate_input_adoption(retained)


@pytest.mark.parametrize("code", FIXED)
def test_client_cannot_change_the_fixed_sampling_scope(code):
    """伪造地块尺度或来源摘要不能绕过采样单元要求。"""
    adopted = configure_input("sampling_indicator:%s@1.1.0" % code, {})
    for change in ("unit_kind", "source"):
        requirement = deepcopy(adopted["requirement"])
        if change == "unit_kind":
            requirement.update(unit_kind="field_season", requires_sampling_points=False)
        else:
            requirement["catalog_binding"]["contract_sha256"] = "0" * 64
        with pytest.raises(ValueError):
            validate_input_bindings({"variables": [adopted["variable"]], "collection_requirements": [requirement]})


def test_all_current_templates_use_fixed_sources():
    """检查全部模板而非仅修复马铃薯截图中的单个目标。"""
    current = templates()
    assert len(current) == 24
    for row in current:
        for requirement in row["definition"]["collection_requirements"]:
            code = requirement["variable_code"]
            if code in FIXED:
                assert requirement["unit_kind"] == FIXED[code], row["id"]
                assert requirement["catalog_binding"]["definition_version"] == "1.1.0"
                assert requirement["requires_sampling_points"] is True


def test_replaced_templates_keep_all_exact_crop_and_method_relations():
    """23 份旧模板继续准确解析，新版继承全部作物及 19 种方法关系。"""
    from importlib.resources import files
    import json
    from modarchitect.persistence.study_template_crop_store import study_template_crop_scopes
    from modarchitect.persistence.study_template_method_store import bundled_template_methods

    scopes = json.loads(files("modarchitect.contracts").joinpath("study-template-fixed-sampling-v1.json").read_bytes())
    crops, methods = study_template_crop_scopes(), bundled_template_methods()
    assert len(scopes) == 23
    for name, row in scopes.items():
        oldkey, newkey = (name, row["previous_sha256"]), (name, row["sha256"])
        old, new = template(*oldkey), template(*newkey)
        assert new["revision"] == old["revision"] + 1
        assert crops[oldkey] == crops[newkey]
        assert set(methods[oldkey]) | {("multivariate_linear_training", 3)} == set(methods[newkey])
        assert any(req["unit_kind"] == "field_season" and req["variable_code"] in FIXED
                   for req in old["definition"]["collection_requirements"])


def candidate(geometry):
    """受信业务响应中地块和其内部独立采样区域的最小合同。"""
    obj = {"field_ref": "field", "crop_code": "maize", "season_ref": "season"}
    return {"field_name": "模拟地块", "boundary_ref": "boundary-v1",
            "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]]},
            "context": {"project_ref": "project", "season_start": "2025-04-01", "season_end": "2025-09-01",
                        "units": [{**obj, "unit_ref": "field", "kind": "field_season", "experimental_unit_ref": "field"},
                                  {**obj, "unit_ref": "unit-a", "kind": "point", "parent_ref": "field",
                                   "experimental_unit_ref": "field"}]},
            "sampling_geometries": {"unit-a": geometry}}


@pytest.mark.parametrize("geometry", [
    {"type": "Point", "coordinates": [1, 1]},
    {"type": "Polygon", "coordinates": [[[1, 1], [2, 1], [2, 2], [1, 2], [1, 1]]]},
])
def test_authorized_location_can_be_a_point_or_polygon(geometry):
    """几何类型不新增采样对象类别，准确几何进入封存身份。"""
    raw = candidate(geometry)
    parsed = FieldSelectionCandidate.model_validate(raw)
    assert parsed.model_dump(mode="json")["sampling_geometries"] == raw["sampling_geometries"]
    raw.pop("sampling_geometries")
    assert "sampling_geometries" not in FieldSelectionCandidate.model_validate(raw).model_dump(mode="json")


@pytest.mark.parametrize("bad", [
    {"unit-a": {"type": "Point", "coordinates": [5, 1]}},
    {"outside": {"type": "Point", "coordinates": [1, 1]}},
    {"unit-a": {"type": "Polygon", "coordinates": [[[3, 1], [5, 1], [5, 2], [3, 2], [3, 1]]]}},
    {"unit-a": {"type": "Polygon", "coordinates": [[[1, 1], [3, 3], [1, 3], [3, 1], [1, 1]]]}},
])
def test_invalid_or_unrelated_sampling_geometry_is_rejected(bad):
    """拒绝越界、未知单元及无效拓扑，不能默默修复后封存。"""
    with pytest.raises(ValueError):
        FieldSelectionCandidate.model_validate({**candidate({"type": "Point", "coordinates": [1, 1]}),
                                                "sampling_geometries": bad})


def test_historical_field_reference_does_not_require_a_new_geometry_or_parent_field():
    """旧响应已由完整地块引用确定归属，不为历史记录补造新结构。"""
    raw = candidate({"type": "Point", "coordinates": [1, 1]})
    raw.pop("sampling_geometries")
    raw["context"]["units"][1]["parent_ref"] = None
    assert FieldSelectionCandidate.model_validate(raw).context.units[1].field_ref == "field"


def paired_data():
    """样方本身就是采样区域时，保留同一单元身份和各指标原始回执。"""
    configured = [configure_input("sampling_indicator:%s@1.1.0" % code, {}, "target") for code in ("lai", "agb_kg_ha")]
    definition = {"variables": [item["variable"] for item in configured],
                  "collection_requirements": [item["requirement"] for item in configured],
                  "evaluation": {"target_codes": ["lai", "agb_kg_ha"]},
                  "input_recipes": {"observations": {"kind": "observations", "variable_codes": ["lai", "agb_kg_ha"]}}}
    obj = {"field_ref": "field", "crop_code": "maize", "season_ref": "season"}
    base = {"object": obj, "business_date": "2025-04-01", "variety_no": "v1", "point_ref": "unit-a"}
    products = {"issues": [], "daily": [
        {**base, "variable_code": "lai", "unit_kind": "point", "value": 2, "submission_ids": ["lai-proof"]},
        {**base, "variable_code": "agb_kg_ha", "unit_kind": "quadrat", "sample_ref": "unit-a", "value": 500,
         "submission_ids": ["mass-proof"]}]}
    return definition, products


def test_same_sampling_unit_targets_pair_without_losing_receipts():
    """同区域的点位观测和样方测量可在同一行配对，不要求拆掉双目标模板。"""
    definition, products = paired_data()
    table, receipts = sample_model_table(definition, products)
    assert len(table.rows) == 1
    assert table.rows[0].values == {"lai": 2, "agb_kg_ha": 500}
    assert table.rows[0].sample.point_ref == table.rows[0].sample.sample_ref == "unit-a"
    assert receipts == ["lai-proof", "mass-proof"]


@pytest.mark.parametrize("change", ["subsample", "point", "date", "variety", "extra_target", "wrong_kind", "missing_target"])
def test_spatial_closeness_does_not_allow_target_broadcast(change):
    """同位置的子样不是整个区域，不跨日期、品种或位置补标签。"""
    definition, products = paired_data()
    row = products["daily"][1]
    if change == "subsample":
        row["sample_ref"] = "separate-subquadrat"
    elif change == "point":
        row["point_ref"] = row["sample_ref"] = "unit-b"
    elif change == "date":
        row["business_date"] = "2025-04-02"
    elif change == "variety":
        row["variety_no"] = "v2"
    elif change == "extra_target":
        extra = deepcopy(products["daily"][0])
        extra["point_ref"] = "unit-b"
        products["daily"].append(extra)
    elif change == "missing_target":
        products["daily"].pop(0)
    else:
        row["unit_kind"] = "field_season"
    with pytest.raises(ValueError):
        sample_model_table(definition, products)


@pytest.mark.parametrize("algorithm", ["multivariate_linear", "random_forest"])
def test_polygon_tasks_pair_targets_train_and_predict(maize, monkeypatch, tmp_path, algorithm):  # noqa: F811
    """模拟业务圈定区域通过实际任务、原始数据、双目标训练和独立预测全部入口。"""
    import test_design_api
    from test_collection_sample_contracts import sample_cycle

    original = test_design_api._candidate

    def with_regions(ref, *, point):
        """复用业务响应授权，只添加真实边界内的模拟区域证据。"""
        result = original(ref, point=point)
        if point:
            result["sampling_geometries"] = {ref + "-point": deepcopy(result["geometry"])}
        return result

    monkeypatch.setattr(test_design_api, "_candidate", with_regions)
    proof = sample_cycle(maize, monkeypatch, tmp_path, "quadrat", "agb_kg_ha", "1.1.0", algorithm,
                         paired_targets=("lai",))
    from test_design_api import AUTH

    study = maize.get(proof["study_path"], headers=AUTH).raise_for_status().json()
    assert len(study["sampling_points"]) == 2
    assert all(unit["geometry"]["type"] == "Polygon" for unit in study["sampling_points"])
