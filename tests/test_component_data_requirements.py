# -*- coding: utf-8 -*-
# @Time    : 2026/11/28 01:05
# @Author  : Codex
# @File    : test_component_data_requirements.py
"""取数窗口必须来自真实消费节点，不能由配方顺序或无关同名字段决定。"""

from copy import deepcopy
from datetime import date, timedelta
import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from modarchitect.data_requirements import background_window_covers, missing_window_dates, resolved_data_windows
from modarchitect.report_tasks.service import ReportTasks
from modarchitect.report_tasks.contracts import trigger_time
from modarchitect.input_sources.service import execute_acquisition
from test_research_runtime import BASE, WRITE, WORKER, ScientificRunner, calculate_next
from test_research_runtime import runtime_clients as runtime_clients
from test_design_api import live_design_api as live_design_api
from test_input_acquisition import SOURCE_INTERNAL, weather_response
from test_growth_research_catalog import confirm_template_collection


def weather_plan(rule):
    """从正式准确模板读取实际天气组件，不另造算法合同。"""
    rows = json.loads((Path(__file__).parents[1] / "modarchitect/contracts/study-templates-v1.json").read_bytes())
    return deepcopy(next(row["definition"] for row in rows if any(
        recipe.get("kind") == "configuration" and recipe.get("value", {}).get("rule") == rule
        for recipe in row.get("definition", {}).get("input_recipes", {}).values())))


def window(plan, day=date(2025, 4, 30)):
    """测试无IO的公开需求计算，外部来源和数据库不会在预检阶段被调用。"""
    task = {"definition_json": plan, "settings_json": {"model_id": None}, "observation_start": date(2025, 4, 1)}
    return ReportTasks(None, None).input_window(task, day)


def test_unused_configuration_cannot_control_collection_history():
    """没有节点消费的window_days不能扩大或缩短真实7日回溯。"""
    plan = weather_plan("frost_exposure")
    plan["input_recipes"] = {"unused": {"kind": "configuration", "value": {"window_days": 1}}, **plan["input_recipes"]}
    assert window(plan) == (date(2025, 4, 24), date(2025, 4, 30))


def test_combined_nodes_require_union_independent_of_recipe_order():
    """7日和30日组件共同消费资料时必须覆盖30日，配方重排不改变需求。"""
    plan = weather_plan("frost_exposure")
    other = weather_plan("rainfall_deficit")
    node = deepcopy(other["composition"]["nodes"][0])
    node["code"] = "rainfall_analysis"
    for binding in node["bindings"]:
        original = binding["source"]["port"]
        alias = "rainfall_" + original
        binding["source"]["port"] = alias
        plan["input_recipes"][alias] = deepcopy(other["input_recipes"][original])
    plan["composition"]["nodes"].append(node)
    assert window(plan) == (date(2025, 4, 1), date(2025, 4, 30))
    plan["input_recipes"] = dict(reversed(list(plan["input_recipes"].items())))
    assert window(plan) == (date(2025, 4, 1), date(2025, 4, 30))


@pytest.mark.parametrize(("day", "first"), [(date(2027, 1, 3), "2026-12-28"), (date(2028, 3, 1), "2028-02-24")])
def test_required_background_preserves_real_dates_across_calendar_boundaries(day, first):
    """回溯按实际日而不是月日字符串减法，保留跨年和闰年背景。"""
    [required] = resolved_data_windows(weather_plan("frost_exposure"), day)
    assert required["start_date"] == first and required["end_date"] == day.isoformat()
    assert required["window_days"] == 7 and required["continuity"] == "daily"


@pytest.mark.parametrize("days", [True, 7.0, 0, 6, 30, 367])
def test_window_cannot_override_exact_method_requirements(days):
    """霜冻7日合同不能被客户端改成30日或非法值，即使该组件另一个方法允许30日。"""
    plan = weather_plan("frost_exposure")
    plan["input_recipes"]["settings"]["value"]["window_days"] = days
    with pytest.raises(ValueError):
        resolved_data_windows(plan, date(2025, 4, 30))


def test_calendar_underflow_is_a_contract_rejection():
    """极早截止日无法容纳背景窗口时返回领域拒绝，不溢出成服务端错误。"""
    with pytest.raises(ValueError, match="supported calendar"):
        resolved_data_windows(weather_plan("frost_exposure"), date.min)


def test_background_exception_is_bounded_to_consumed_sources_and_output_day():
    """背景特例不允许任意提前一天、未来一天、未知来源或无关变量混入。"""
    plan = weather_plan("frost_exposure")
    requirements = tuple(row["code"] for row in plan["collection_requirements"])
    last, first = date(2025, 4, 30), date(2025, 4, 24)
    assert background_window_covers(plan, requirements, first, last, last)
    assert not background_window_covers(plan, requirements, date(2025, 4, 23), last, last)
    assert not background_window_covers(plan, requirements, first, date(2025, 5, 1), last)
    assert not background_window_covers(plan, requirements + ("unknown_source",), first, last, last)
    other = deepcopy(plan["collection_requirements"][0])
    other.update(code="unrelated_source", variable_code="unrelated_variable")
    plan["collection_requirements"].append(other)
    assert not background_window_covers(plan, (), first, last, last)


def test_anchor_and_input_port_cannot_be_substituted():
    """错日期锚点或未绑定真实观测端口时阻止自动取数。"""
    plan = weather_plan("frost_exposure")
    plan["input_recipes"]["settings"]["runtime_fields"] = {"as_of": "season_start"}
    with pytest.raises(ValueError, match="anchor"):
        resolved_data_windows(plan, date(2025, 4, 30))
    plan = weather_plan("frost_exposure")
    plan["input_recipes"]["observations"]["variable_codes"] = []
    with pytest.raises(ValueError, match="binding"):
        resolved_data_windows(plan, date(2025, 4, 30))


def test_mixed_history_and_rolling_window_cannot_silently_truncate_training():
    """同图另有未声明窗口的表格训练节点时明确阻止，不能把全部训练历史缩成7天。"""
    from modarchitect.study_templates import template

    plan = weather_plan("frost_exposure")
    training = template("satellite-biomass-prediction")["definition"]
    plan["composition"]["nodes"].extend(training["composition"]["nodes"])
    with pytest.raises(ValueError, match="per-port dataset adapter"):
        resolved_data_windows(plan, date(2025, 4, 30))


def test_filtered_weather_catalog_validates_crop_independently_of_manual_form():
    """筛选后的通用天气项不需要携带人工作物表单；未知作物仍拒绝。"""
    from modarchitect.collection_catalog import _items

    assert _items([], "maize") == {}
    with pytest.raises(ValueError, match="Crop code"):
        _items([], "unknown_crop")


@pytest.mark.parametrize("defect", [None, "date", "object", "variable"])
def test_continuous_background_requires_each_actual_object_date_and_column(defect):
    """完整连续气象通过；缺一天、换地块或换变量均保留准确缺口，不能按总行数通过。"""
    windows = resolved_data_windows(weather_plan("frost_exposure"), date(2025, 4, 30))
    obj = {"field_ref": "simulated-field", "crop_code": "maize", "season_ref": "simulated-season"}
    rows = [{"object": obj, "business_date": (date(2025, 4, 24) + timedelta(days=offset)).isoformat(),
             "values": {"temperature_minimum_daily": 5.0}} for offset in range(7)]
    if defect == "date":
        rows[0]["business_date"] = "2025-04-23"
    elif defect == "object":
        rows[0]["object"] = {**obj, "field_ref": "another-field"}
    elif defect == "variable":
        rows[0]["values"] = {"temperature_maximum_daily": 5.0}
    missing = missing_window_dates(windows, {"rows": rows}, [obj])
    assert len(missing) == (0 if defect is None else 1)
    if missing:
        assert missing[0]["business_date"] == "2025-04-24"
        assert missing[0]["missing_variables"] == ["temperature_minimum_daily"]


@pytest.mark.parametrize(("rule", "first_day"), [("frost_exposure", "2025-04-24"), ("heat_exposure", "2025-04-24"),
                                                ("rainfall_excess", "2025-04-24"), ("rainfall_deficit", "2025-04-01")])
def test_daily_report_acquires_background_outside_observation_period_and_runs(runtime_clients, monkeypatch, rule, first_day):
    """单日研究实际自动取齐7/30日背景、封存并计算；客户端仍不能自行扩大日期。"""
    from datetime import datetime, timezone

    client, _ = runtime_clients
    service = client.app.state.report_tasks
    monkeypatch.setattr(service, "daily_check", lambda *args: None)
    monkeypatch.setattr(service, "daily_instance_check", lambda *args: None)
    monkeypatch.setenv("MODARCHITECT_WEATHER_ACCESS", "research")
    plan = weather_plan(rule)
    plan["crop_code"] = "maize"
    plan["observation_windows"] = [{"start_month_day": "04-30", "end_month_day": "04-30"}]
    confirm_template_collection(client, plan)
    saved = client.post(BASE + "/plans", headers={**WRITE, "Idempotency-Key": str(uuid4())},
                        json={"definition": plan}).raise_for_status().json()
    published = client.post(BASE + "/plans/" + saved["design_id"] + "/publish", headers=WRITE,
                            json={"expected_revision": saved["revision"]}).raise_for_status().json()
    obj = {"field_ref": "background-test", "crop_code": "maize", "season_ref": "simulated-season"}
    selected = {"object": obj, "reference_point": {"latitude": 39.0, "longitude": 116.0}}
    direct = client.post(BASE + "/plans/" + saved["design_id"] + "/input-acquisitions",
                         headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={**selected,
                         "expected_revision": saved["revision"], "start_date": first_day, "end_date": "2025-04-30"})
    assert direct.status_code == 422
    task = client.post(BASE + "/report-tasks", headers={**WRITE, "Idempotency-Key": str(uuid4())}, json={
        "design_version_id": published["design_version_id"], "observation_start": "2025-04-30",
        "observation_end": "2025-04-30", "objects": [selected]}).raise_for_status().json()
    endpoint = BASE + "/report-tasks/" + task["task_id"] + "/batches"
    client.post("/internal/v1/report-tasks/tick", headers=WORKER,
                json={"scheduled_at": trigger_time(date(2025, 4, 30)).isoformat(), "scheduler_id": "101"}).raise_for_status()
    client.post("/internal/v1/report-tasks/advance", headers=WORKER).raise_for_status()
    job = client.post(SOURCE_INTERNAL + "/dispatch/next", headers=WORKER).raise_for_status().json()["job"]
    assert job is not None, json.dumps(client.get(endpoint).json(), ensure_ascii=False)
    claim = client.post(SOURCE_INTERNAL + "/claim", headers=WORKER,
                        json={key: job[key] for key in ("acquisition_id", "dispatch_token")}).raise_for_status().json()
    assert claim["input"]["request"]["start_date"] == first_day
    assert claim["input"]["request"]["end_date"] == "2025-04-30"

    def provider(request):
        """只替换提供方HTTP，来源合同、数据落库和算法保持真实实现。"""
        assert request.url.host == "archive-api.open-meteo.com"
        return httpx.Response(200, json=weather_response(date.fromisoformat(first_day), date(2025, 4, 30)))

    snapshots = execute_acquisition(claim["input"], lambda: None, transport=httpx.MockTransport(provider))
    client.post(SOURCE_INTERNAL + "/" + job["acquisition_id"] + "/complete", headers=WORKER,
                json={"attempt_id": claim["attempt_id"], "result": {"snapshots": snapshots}}).raise_for_status()
    monkeypatch.setattr("modarchitect.persistence.report_store.now", lambda: datetime.now(timezone.utc) + timedelta(seconds=30))
    client.post("/internal/v1/report-tasks/advance", headers=WORKER).raise_for_status()
    [batch] = client.get(endpoint).raise_for_status().json()["items"]
    assert batch["run_id"] and batch["dataset_id"], batch
    dataset = client.get(BASE + "/datasets/" + batch["dataset_id"]).raise_for_status().json()
    assert len(dataset["observations"]["rows"]) == (date(2025, 4, 30) - date.fromisoformat(first_day)).days + 1
    assert dataset["component_data_windows"] == resolved_data_windows(plan, date(2025, 4, 30))
    completed, _ = calculate_next(client, ScientificRunner())
    assert completed["status"] == "succeeded"
    monkeypatch.setattr("modarchitect.persistence.report_store.now", lambda: datetime.now(timezone.utc) + timedelta(seconds=60))
    client.post("/internal/v1/report-tasks/advance", headers=WORKER).raise_for_status()
    [finished] = client.get(endpoint).raise_for_status().json()["items"]
    assert finished["status"] == "succeeded", finished
    assert client.get(BASE + "/report-tasks/" + task["task_id"]).raise_for_status().json()["status"] == "completed"
