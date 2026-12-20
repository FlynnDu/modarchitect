# -*- coding: utf-8 -*-
# @Time    : 2026/11/29 12:14
# @Author  : Codex
# @File    : test_collection_timing_policy.py
"""共享采样锚点、跨日配对与分页调度的独立预期及失败边界。"""

from copy import deepcopy
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

import pytest

from modarchitect.collection_schedule import collection_dates, date_allowed, manual_interval, schedule_windows
from modarchitect.contracts.research.collection_settings import CollectionTiming, CollectionSchedulerInstance, PlannedCollectionItem
from modarchitect.observation_alignment import validate_alignment
from modarchitect.sample_datasets import sample_model_table
from modarchitect.study_loop_routes import advance_scheduled_page


def planned_rule(start, end, *, interval=3, policy=True):
    """以十月一日为独立预期锚点，指标窗口故意各不相同。"""
    definition = {"observation_windows": [{"start_month_day": "10-01", "end_month_day": "10-31"}]}
    if policy:
        definition["collection_timing"] = {"version": "1.0", "manual_interval_days": interval}
    context = {"business_binding": {"sowing_date": "2026-09-01", "harvest_date": "2026-12-01"}}
    windows = schedule_windows(definition, context, {}, date(2026, 10, start), date(2026, 10, end), align_manual=True)
    return {"interval_days": interval, "window_start": "2026-10-01", "window_end": "2026-10-31", **windows}


def test_shared_anchor_survives_different_indicator_windows():
    """不同指标首日不再改变共同频率；录入门禁与日历使用同一网格。"""
    a, b = planned_rule(11, 26), planned_rule(12, 26)
    expected = [date(2026, 10, n) for n in (13, 16, 19, 22, 25)]
    assert collection_dates(a) == collection_dates(b) == expected
    for day in range(1, 32):
        assert date_allowed(a, date(2026, 10, day)) == (date(2026, 10, day) in expected)


def test_legacy_dates_keep_original_phase():
    """缺新合同的准确旧计划继续从其有效窗口起算。"""
    a, b = planned_rule(11, 26, policy=False), planned_rule(12, 26, policy=False)
    assert collection_dates(a)[0] == date(2026, 10, 11)
    assert not set(collection_dates(a)) & set(collection_dates(b))
    assert "sampling_anchor" not in a["execution_windows"][0]


def test_short_stage_without_grid_date_is_rejected():
    """短阶段没有共同采样日时不能悄悄改到第一天或实施空任务。"""
    with pytest.raises(ValueError, match="No collection date"):
        collection_dates(planned_rule(11, 12))


@pytest.mark.parametrize("value", [0, -1, 367, 1.5, True, "3"])
def test_invalid_global_intervals(value):
    """HTTP合同拒绝越界、浮点、布尔和数字字符串。"""
    with pytest.raises(ValueError):
        CollectionTiming(manual_interval_days=value)


@pytest.mark.parametrize(("setting", "expected"), [({}, 3), ({"frequency_mode": "inherit"}, 3),
    ({"frequency_mode": "event"}, None), ({"frequency_mode": "interval", "interval_days": 7}, 7)])
def test_manual_default_and_explicit_exceptions(setting, expected):
    """共享默认与单独间隔、事件型例外含义互不混淆。"""
    assert manual_interval({"collection_timing": {"manual_interval_days": 3}}, setting, 10) == expected


def test_item_policy_keeps_independent_dates_and_legacy_serialization():
    """新策略无全局间隔，两项频率独立且共同起点不被指标窗口重置。"""
    original = {"version": "1.0", "manual_interval_days": 3}
    assert CollectionTiming.model_validate(original).model_dump(mode="json") == original
    policy = CollectionTiming(version="2.0").model_dump(mode="json")
    assert policy == {"version": "2.0"}
    definition = {"collection_timing": policy,
                  "observation_windows": [{"start_month_day": "10-01", "end_month_day": "10-31"}]}
    context = {"business_binding": {"sowing_date": "2026-09-01", "harvest_date": "2026-12-01"}}
    actual = []
    for interval in (3, 5):
        setting = {"frequency_mode": "interval", "interval_days": interval}
        rule = {"interval_days": manual_interval(definition, setting, 99),
                **schedule_windows(definition, context, setting, date(2026, 10, 11), date(2026, 10, 26), align_manual=True)}
        actual.append(collection_dates(rule))
    assert actual == [[date(2026, 10, n) for n in (13, 16, 19, 22, 25)],
                      [date(2026, 10, n) for n in (11, 16, 21, 26)]]
    for setting in ({}, {"frequency_mode": "inherit"}, {"frequency_mode": "interval"}):
        with pytest.raises(ValueError, match="per-item"):
            manual_interval(definition, setting, 99)
    assert manual_interval(definition, {"frequency_mode": "event"}, 99) is None
    assert manual_interval({}, {"frequency_mode": "event"}, 99) is None
    assert manual_interval({}, {}, 7) == 7
    with pytest.raises(ValueError, match="annual observation windows"):
        schedule_windows({"collection_timing": policy}, context, {}, date(2026, 10, 1), date(2026, 10, 2))


@pytest.mark.parametrize("policy", [{"version": "1.0"}, {"version": "2.0", "manual_interval_days": 3}])
def test_collection_policy_rejects_missing_or_hidden_global_interval(policy):
    """版本契约不允许旧版缺省或新版偷偷继承全局默认值。"""
    with pytest.raises(ValueError):
        CollectionTiming.model_validate(policy)


def test_per_item_draft_can_precede_shared_dates_and_legacy_event_is_explicit():
    """先保存单项草稿不要求虚构共同日期；旧无策略可显式设置事件。"""
    from modarchitect.contracts.research.plans import ResearchPlan
    from modarchitect.study_templates import template

    plan = deepcopy(template("soil-weather-lai")["definition"])
    plan["crop_code"] = "potato"
    plan["collection_timing"] = {"version": "2.0"}
    plan["collection_plan"] = [{"item_code": "manual_example", "item_version": "1",
                                "frequency_mode": "interval", "interval_days": 5,
                                "completion_window": {"duration_days": 3}}]
    result = ResearchPlan.model_validate(plan).model_dump(mode="json")
    assert "observation_windows" not in result
    assert result["collection_plan"][0]["interval_days"] == 5
    plan.pop("collection_timing")
    plan["collection_plan"][0].update(frequency_mode="event", interval_days=None)
    assert ResearchPlan.model_validate(plan).collection_plan[0].frequency_mode == "event"
    plan["collection_plan"][0]["frequency_mode"] = "inherit"
    with pytest.raises(ValueError, match="Inherited collection frequency"):
        ResearchPlan.model_validate(plan)


@pytest.mark.parametrize("policy", ["1.0", "2.0"])
def test_item_policy_keeps_same_day_waiting_data_recheck(monkeypatch, policy):
    """单项策略继续重查同一天待补资料，不丢失已经封存的训练边界。"""
    from datetime import timedelta
    from modarchitect.daily_training import advance_daily_training
    from modarchitect.collection_tasks import BUSINESS_ZONE

    instant = datetime(2026, 11, 29, 12, tzinfo=BUSINESS_ZONE)
    monkeypatch.setattr("modarchitect.daily_training.now", lambda: instant)
    store, studies = Mock(), Mock()
    studies.runtime.overview_studies = frozenset()
    store.read.return_value = {"status": "active", "created_at": instant - timedelta(days=10),
                              "settings_json": {"daily_training_time": "08:00", "auto_train": True,
                                                "collection_timing": {"version": policy}}}
    store.daily_cycles.return_value = [{"scheduled_date": instant.date(), "dataset_id": None,
                                       "run_id": None, "training_json": {"status": "waiting_collection"}}]
    store.daily_training.return_value = {"dataset_id": None, "training_json": {"status": "preparing"}}
    studies.applied.return_value = ({"observation_start": date(2026, 11, 1), "observation_end": date(2026, 12, 1)}, {})
    loop = SimpleNamespace(store=store, studies=studies,
                           readiness=Mock(return_value=({"status": "waiting_data"}, None)))
    advance_daily_training(loop, None, UUID(int=1), instant)
    assert loop.readiness.call_count == 1
    assert store.daily_training.call_args_list[0].kwargs == {"recheck_waiting": True}
    studies.run.assert_not_called()


@pytest.mark.parametrize("mode", ["inherit", "event"])
def test_frequency_mode_cannot_hide_conflicting_interval(mode):
    """继承和事件模式不能同时偷带另一个间隔。"""
    with pytest.raises(ValueError):
        PlannedCollectionItem(item_code="manual", item_version="1", frequency_mode=mode, interval_days=2)


def alignment_case():
    """真实配表函数使用模拟单元与回执，目标样本保持原编号。"""
    definition = {"purpose": "train", "evaluation": {"target_codes": ["y"]},
        "input_recipes": {"table": {"kind": "observations", "variable_codes": ["x", "y"]}},
        "collection_requirements": [{"code": "x", "variable_code": "x", "source": "manual", "unit_kind": "point"},
                                    {"code": "y", "variable_code": "y", "source": "manual", "unit_kind": "quadrat"}],
        "variables": [{"code": "x", "name": "冠层", "unit": "fraction"}, {"code": "y", "name": "干物质", "unit": "kg_ha"}],
        "observation_alignment": {"version": "1.0", "purpose": "retrospective", "incomplete_rows": "reject",
                                  "past_inputs": [{"variable_code": "x", "max_age_days": 2, "rationale": "仅用于模拟合同验收"}]}}
    identity = {"object": {"field_ref": "f", "season_ref": "s", "crop_code": "potato"}, "variety_no": "v", "point_ref": "P1",
                "sample_ref": "P1", "planned_growth_stage": {"template_sha256": "a" * 64, "stages": [{"code": "growth"}]}}
    products = {"issues": [], "daily": [
        {**deepcopy(identity), "business_date": "2026-10-11", "variable_code": "x", "unit_kind": "point", "value": 0.5, "submission_ids": ["receipt-x"]},
        {**deepcopy(identity), "business_date": "2026-10-13", "variable_code": "y", "unit_kind": "quadrat", "value": 1000, "submission_ids": ["receipt-y"]}]}
    return definition, products


def test_past_input_uses_exact_sample_and_preserves_provenance():
    """真实装配保留目标日期及原观测日期，不篡改原始日值。"""
    definition, products = alignment_case()
    original = deepcopy(products["daily"])
    table, refs = sample_model_table(definition, products)
    assert table.rows[0].business_date == date(2026, 10, 13)
    assert table.rows[0].values == {"x": 0.5, "y": 1000}
    assert refs == ["receipt-x", "receipt-y"] and products["daily"] == original
    proof = next(row for row in products["alignment_evidence"]["values"] if row["variable_code"] == "x")
    assert proof["source_date"] == "2026-10-11" and proof["age_days"] == 2


@pytest.mark.parametrize("change", [{"point_ref": "P2"}, {"variety_no": "v2"}])
def test_lineage_retains_the_target_when_sample_names_repeat(change):
    """同名子样跨点或跨品种时，每个值都要追溯到配对选中的目标。"""
    definition, products = alignment_case()
    original = products["daily"]
    for row in original:
        row["sample_ref"] = "S1"
    products["daily"] = original + [{**row, **change} for row in original]
    expected = {}
    for index, row in enumerate(products["daily"]):
        key = str(index)
        row["submission_ids"] = [key]
        row["source_observations"] = [{"observation_id": key, "revision": index + 1}]
        expected[key] = row["point_ref"], row["variety_no"]
    table, refs = sample_model_table(definition, products)
    assert len(table.rows) == 2 and len(refs) == 4
    entries = products["collection_lineage"]["values"]
    assert len(entries) == 4
    for entry in entries:
        sample = entry["target"]["sample"]
        source = entry["source_observations"][0]
        assert (sample["point_ref"], sample["variety_no"]) == expected[source["observation_id"]]
        assert entry["target"]["business_date"] == "2026-10-13"


@pytest.mark.parametrize("mutation", ["future", "old", "point", "variety", "season", "stage", "missing_stage", "legacy"])
def test_past_pairing_rejects_unsafe_candidates(mutation):
    """不能越过未来、最大时效、对象、阶段或未声明规则的边界。"""
    definition, products = alignment_case()
    row = products["daily"][0]
    if mutation in {"future", "old"}:
        row["business_date"] = "2026-10-14" if mutation == "future" else "2026-10-10"
    elif mutation == "point":
        row["point_ref"] = "P2"
    elif mutation == "variety":
        row["variety_no"] = "other"
    elif mutation == "season":
        row["object"]["season_ref"] = "other"
    elif mutation == "stage":
        row["planned_growth_stage"]["stages"] = [{"code": "other"}]
    elif mutation == "missing_stage":
        row.pop("planned_growth_stage")
    else:
        definition.pop("observation_alignment")
    with pytest.raises(ValueError, match="does not cover sample"):
        sample_model_table(definition, products)


def test_missing_row_is_excluded_only_by_explicit_policy():
    """部分完整资料可构表，但必须保留被排除目标及其缺项。"""
    definition, products = alignment_case()
    extra = deepcopy(products["daily"][1])
    extra["business_date"] = "2026-10-20"
    products["daily"].append(extra)
    with pytest.raises(ValueError):
        sample_model_table(definition, products)
    definition["observation_alignment"]["incomplete_rows"] = "exclude"
    table, _ = sample_model_table(definition, products)
    assert len(table.rows) == 1
    assert products["alignment_evidence"]["excluded_rows"][0]["identity"][1] == "2026-10-20"


@pytest.mark.parametrize("invalid", ["target", "source", "subsample", "unused", "duplicate", "native", "predict", "treatment"])
def test_alignment_contract_rejects_unsupported_adoption(invalid):
    """只有明确人工背景输入可声明滞后，不扩张原生和序列输入的资格。"""
    definition, _ = alignment_case()
    if invalid == "target":
        definition["observation_alignment"]["past_inputs"][0]["variable_code"] = "y"
    elif invalid == "source":
        definition["collection_requirements"][0]["source"] = "third_party"
    elif invalid == "subsample":
        definition["collection_requirements"][0]["unit_kind"] = "plant"
    elif invalid == "unused":
        definition["input_recipes"]["table"]["variable_codes"] = ["y"]
    elif invalid == "duplicate":
        definition["observation_alignment"]["past_inputs"] *= 2
    elif invalid == "native":
        definition["input_recipes"]["table"]["kind"] = "artifact"
    elif invalid == "treatment":
        definition["objective"] = "treatment_effect"
    else:
        definition["purpose"] = "predict"
    with pytest.raises(ValueError):
        validate_alignment(definition)


def test_dispatch_paginates_over_twenty_studies_and_fifty_dates():
    """真实分页入口推进25个研究，每研究两批；一个坏研究不饿死后续研究。"""
    ids = [UUID(int=n) for n in range(1, 26)]
    visits = {}
    def advance(owner, identity, **kwargs):
        """替换外部提交边界，模拟每份研究75个历史日。"""
        visits[identity] = visits.get(identity, 0) + 1
        if identity == ids[3]:
            raise ValueError("isolated dependency")
        return {"has_pending_work": visits[identity] == 1}
    store = SimpleNamespace(next_study=lambda after: next((("owner", x) for x in ids if after is None or x > after), None), ticked=Mock())
    service = SimpleNamespace(store=store, advance=advance)
    cursor = None
    for _ in range(60):
        result = advance_scheduled_page(service, datetime.now(timezone.utc), CollectionSchedulerInstance(scheduler_instance_id="1", paginated=True, after_study_id=cursor))
        if result["done"]:
            break
        cursor = result["next_after_study_id"]
    else:
        pytest.fail("Pagination did not finish")
    assert len(visits) == 25 and visits[ids[-1]] == 2 and visits[ids[3]] == 1


def test_maintenance_only_requests_recovery_not_daily_retries():
    """维护时钟仅允许恢复已过期但未提交的新版任务，不重设取数时刻。"""
    service = SimpleNamespace(store=SimpleNamespace(next_study=lambda _: ("owner", UUID(int=1))), advance=Mock(return_value={}))
    advance_scheduled_page(service, datetime.now(timezone.utc), CollectionSchedulerInstance(scheduler_instance_id="1", paginated=True, purpose="maintenance"))
    assert service.advance.call_args.kwargs["collect"] is False
    assert service.advance.call_args.kwargs["recover"] is True


def test_preview_and_actual_alignment_use_the_same_stage_and_date_rules():
    """预览使用计划身份，实表使用验收记录，两者对同一情景得出相同覆盖。"""
    from modarchitect.collection_coverage import planned_model_coverage

    definition, products = alignment_case()
    obj = products["daily"][0]["object"]
    context = {"objects": [{"object": obj}], "variety_stage_schedule": {
        "template_sha256": "a" * 64, "durations_sha256": "b" * 64, "sowing_date": "2026-10-01", "variety_no": "v",
        "stages": [{"code": "growth", "duration_days": 31, "start_date": "2026-10-01", "end_date": "2026-10-31"}]}}
    events = [{"kind": "manual", "business_date": date.fromisoformat(row["business_date"]), "spec": {
        "request": {"field_ref": "f", "variety_no": "v", "point_ref": "P1", "sample_ref": "P1"},
        "rule": {"indicators": [{"variable": {"code": row["variable_code"]}}]}}} for row in products["daily"]]
    coverage = planned_model_coverage(definition, context, events)
    assert coverage["complete_rows"] == len(sample_model_table(definition, products)[0].rows) == 1
    assert coverage["same_day_rows"] == 0 and coverage["past_input_rows"] == 1 and coverage["object_count"] == 1
    context.pop("variety_stage_schedule")
    assert planned_model_coverage(definition, context, events)["complete_rows"] == 0


def test_alignment_contract_and_legacy_plan_roundtrip():
    """新增合同不向旧定义插入空字段；新规则真实进入序列化和摘要。"""
    from modarchitect.contracts.research.plans import ResearchPlan
    from modarchitect.study_templates import template

    definition = deepcopy(template("canopy-weather-tuber-dry-matter")["definition"])
    original = ResearchPlan.model_validate(definition).model_dump(mode="json")
    assert "observation_alignment" not in original and "collection_timing" not in original
    definition["observation_alignment"] = {"version": "1.0", "purpose": "retrospective", "incomplete_rows": "exclude",
        "past_inputs": [{"variable_code": "canopy_cover", "max_age_days": 2, "rationale": "模拟限定窗口"}]}
    revised = ResearchPlan.model_validate(definition).model_dump(mode="json")
    assert revised["observation_alignment"] == definition["observation_alignment"]
    assert ResearchPlan.model_validate(original).model_dump(mode="json") == original

@pytest.mark.parametrize('invalid', [None, 'timezone', 'minute', 'offline', 'missing_maintenance', 'same_workflow'])
def test_daily_scheduler_requires_separate_verified_maintenance(monkeypatch, invalid):
    """真实调度校验函数核对两个时钟，不只检查环境变量中的cron字符串。"""
    import httpx
    from modarchitect.collection_scheduler import require_collection_schedule, BUSINESS_ZONE
    from modarchitect.business import BusinessUnavailable

    instant = datetime(2026, 11, 29, 12, tzinfo=BUSINESS_ZONE)
    monkeypatch.setattr('modarchitect.collection_scheduler.now', lambda: instant)
    monkeypatch.delenv('MODARCHITECT_DS_OVERVIEW_TIME', raising=False)
    monkeypatch.setenv('MODARCHITECT_DS_COLLECTION_WORKFLOW', '11')
    monkeypatch.setenv('MODARCHITECT_DS_COLLECTION_VERSION', '1')
    monkeypatch.setenv('MODARCHITECT_DS_MAINTENANCE_WORKFLOW', '11' if invalid == 'same_workflow' else '22')
    monkeypatch.setenv('MODARCHITECT_DS_MAINTENANCE_VERSION', '1')
    monkeypatch.setattr('modarchitect.collection_scheduler._require_shanghai_account', lambda _: 'simulated')

    def response(request):
        """模拟海豚HTTP，不绕过生产校验分支。"""
        workflow = request.url.params['workflowDefinitionCode']
        maintenance = workflow == '22'
        row = {'releaseState': 'ONLINE', 'timezoneId': 'Asia/Shanghai',
               'crontab': {'33': '0 0 3 * * ?', '55': '0 7 13 * * ?', '22': '0 15 * * * ?'}.get(workflow, '0 0 2 * * ?'),
               'startTime': '2026-01-01T00:00:00', 'endTime': '2027-01-01T00:00:00'}
        if not maintenance:
            if invalid == 'timezone':
                row['timezoneId'] = 'UTC'
            elif invalid == 'minute':
                row['crontab'] = '0 2 0 * * ?'
            elif invalid == 'offline':
                row['releaseState'] = 'OFFLINE'
        return httpx.Response(200, json={'code': 0, 'data': {'totalList': [] if maintenance and invalid == 'missing_maintenance' else [row]}})

    def scheduler():
        """为递归检查建立独立客户端，保证关闭不影响另一个工作流。"""
        client = httpx.Client(base_url='https://scheduler.invalid/', transport=httpx.MockTransport(response))
        return SimpleNamespace(client=client, project='1', close=client.close)

    monkeypatch.setattr('modarchitect.collection_scheduler.DolphinScheduler', scheduler)
    if invalid:
        with pytest.raises(BusinessUnavailable):
            require_collection_schedule()
    else:
        assert require_collection_schedule()['cadence'] == 'daily_0200'
        monkeypatch.setenv('MODARCHITECT_DS_OVERVIEW_VERSION', '1')
        for code in ('11', '22', '44'):
            monkeypatch.setenv('MODARCHITECT_DS_OVERVIEW_WORKFLOW', code)
            with pytest.raises(BusinessUnavailable):
                require_collection_schedule(purpose='overview')
        monkeypatch.setenv('MODARCHITECT_DS_OVERVIEW_WORKFLOW', '33')
        assert require_collection_schedule(purpose='overview')['cadence'] == 'daily_0300'
        monkeypatch.setenv('MODARCHITECT_DS_OVERVIEW_TIME', '13:07')
        with pytest.raises(BusinessUnavailable):
            require_collection_schedule(purpose='overview')
        assert require_collection_schedule()['cadence'] == 'daily_0200'
        monkeypatch.setenv('MODARCHITECT_DS_OVERVIEW_WORKFLOW', '55')
        assert require_collection_schedule(purpose='overview')['cadence'] == 'daily_1307'
        for invalid_time in ('', '7:00', '24:00', '12:60', '03:00:00', '* *'):
            monkeypatch.setenv('MODARCHITECT_DS_OVERVIEW_TIME', invalid_time)
            with pytest.raises(BusinessUnavailable):
                require_collection_schedule(purpose='overview')


@pytest.mark.parametrize(('policy', 'scheduled', 'expected'), [("1.0", True, 1), ("2.0", True, 1), (None, True, 0), ("2.0", False, 0)])
def test_maintenance_recovers_only_unissued_elapsed_new_events(monkeypatch, policy, scheduled, expected):
    """维护恢复首次实施欠采；不重投已有身份、不提前投递未来事件、不绕过海豚门禁。"""
    from datetime import timedelta
    from modarchitect.study_loop import StudyCollectionLoop

    instant = datetime(2026, 11, 29, 4, tzinfo=timezone.utc)
    monkeypatch.setattr('modarchitect.study_loop.now', lambda: instant)
    event = {'event_id': UUID(int=1), 'scheduled_at': instant - timedelta(hours=2), 'acquisition_id': None, 'status': 'planned'}
    service = SimpleNamespace(store=Mock(), studies=Mock(), binding_issue=lambda *_: None, materialize=Mock(return_value=1),
                              acquire_event=Mock(return_value={'acquisition_id': str(UUID(int=9))}), view=Mock(return_value={}))
    service.store.read.return_value = {'status': 'active', 'settings_json': {'auto_train': False, **({'collection_timing': {'version': policy}} if policy else {})}}
    service.enqueue_due = lambda *args: StudyCollectionLoop.enqueue_due(service, *args)
    service.studies.applied.return_value = ({'study_id': UUID(int=5), 'observation_start': date(2026, 11, 1), 'observation_end': date(2026, 12, 1)}, {})
    service.store.list_events.return_value = [event, {**event, 'event_id': UUID(int=2), 'acquisition_id': UUID(int=10)},
                                            {**event, 'event_id': UUID(int=3), 'scheduled_at': instant + timedelta(days=1)}]
    StudyCollectionLoop.advance(service, None, UUID(int=5), collect=False, recover=True, scheduled=scheduled)
    assert service.acquire_event.call_count == expected
    service.store.retry_candidates.assert_not_called()


def test_lagged_research_model_cannot_bypass_prediction_provenance():
    """共用推理准备拒绝缺少逐值日期的独立预测，所有入口遵守相同合同。"""
    from modarchitect.runtime.preparation import prepare_prediction

    definition, _ = alignment_case()
    with pytest.raises(ValueError, match='配对合同'):
        prepare_prediction({'model_json': {'plan': definition}}, None, 'user_supplied', 'test', {}, [])


def test_late_exact_observation_creates_new_content_without_changing_old_evidence():
    """迟到同日值优先，重建摘要变化；先前封存的表和来源证明保持不变。"""
    from modarchitect.contracts.identifiers import identity_sha256

    definition, products = alignment_case()
    first, _ = sample_model_table(definition, products)
    sealed = deepcopy({'observations': first.sealed(), 'alignment': products['alignment_evidence']})
    checksum = identity_sha256(sealed)
    late = deepcopy(products['daily'][0])
    late.update(business_date='2026-10-13', value=0.6, submission_ids=['late-exact'])
    products['daily'].append(late)
    second, _ = sample_model_table(definition, products)
    assert second.rows[0].values['x'] == 0.6
    assert identity_sha256({'observations': second.sealed(), 'alignment': products['alignment_evidence']}) != checksum
    assert identity_sha256(sealed) == checksum
    assert sealed['observations']['rows'][0]['values']['x'] == 0.5


def test_final_provenance_excludes_manual_values_without_required_source_rows():
    """气象缺行被排除后，候选人工回执不能继续冒充训练使用的记录。"""
    from modarchitect.observation_alignment import finalize_evidence

    definition, products = alignment_case()
    table, _ = sample_model_table(definition, products)
    evidence, refs = finalize_evidence(products['alignment_evidence'], {'rows': []})
    assert evidence['values'] == [] and refs == []
    assert len(evidence['excluded_source_values']) == 2
    kept, refs = finalize_evidence(products['alignment_evidence'], table.sealed())
    assert len(kept['values']) == 2 and kept['excluded_source_values'] == []
    assert refs == ['receipt-x', 'receipt-y']

@pytest.mark.parametrize(('windows', 'season', 'period', 'expected'), [
    ([{'start_month_day': '12-01', 'end_month_day': '02-28'}], ('2025-11-01', '2026-04-01'), ('2025-12-31', '2026-01-05'), ['2025-12-31', '2026-01-03']),
    ([{'start_month_day': '02-28', 'end_month_day': '03-02'}], ('2024-02-01', '2024-04-01'), ('2024-02-28', '2024-03-02'), ['2024-02-28', '2024-03-02']),
    ([{'start_month_day': '02-28', 'end_month_day': '03-02'}], ('2025-02-01', '2025-04-01'), ('2025-02-28', '2025-03-02'), ['2025-02-28']),
    ([{'start_month_day': '01-01', 'end_month_day': '01-05'}, {'start_month_day': '01-10', 'end_month_day': '01-14'}], ('2026-01-01', '2026-03-01'), ('2026-01-03', '2026-01-14'), ['2026-01-04', '2026-01-10', '2026-01-13']),
    ([{'start_month_day': '01-01', 'end_month_day': '01-05'}, {'start_month_day': '01-06', 'end_month_day': '01-10'}], ('2026-01-01', '2026-03-01'), ('2026-01-01', '2026-01-10'), ['2026-01-01', '2026-01-04', '2026-01-07', '2026-01-10']),
])
def test_shared_anchor_across_years_leap_days_and_separate_windows(windows, season, period, expected):
    """用人工可核对的日历结果验收跨年、闰年、不连续周期及中途实施。"""
    definition = {'observation_windows': windows, 'collection_timing': {'version': '1.0', 'manual_interval_days': 3}}
    context = {'business_binding': dict(zip(('sowing_date', 'harvest_date'), season))}
    rule = {'interval_days': 3, 'window_start': period[0], 'window_end': period[1],
            **schedule_windows(definition, context, {}, *map(date.fromisoformat, period), align_manual=True)}
    assert [day.isoformat() for day in collection_dates(rule)] == expected
    assert all(date_allowed(rule, date.fromisoformat(day)) for day in expected)


def test_explicit_source_exclusion_does_not_add_or_modify_labels():
    """自动资料缺日时，仅显式排除策略保留齐全行，并记录被排除身份。"""
    from test_collection_frequency_alignment import tables, scheduled_days
    from modarchitect.datasets import assemble_tables

    _, manual, weather = tables([scheduled_days(5)[0]])
    original = deepcopy(manual)
    exclusions = []
    result = assemble_tables([weather], base=manual, exclusions=exclusions)
    assert len(result['rows']) == 1 and len(exclusions) == len(manual['rows']) - 1
    assert manual == original
    assert result['rows'][0]['values']['tuber_dm_kg_ha'] == 500

@pytest.mark.parametrize('change', ['cutoff', 'excluded', 'source_order', 'value', 'receipt'])
def test_training_fingerprint_ignores_only_nonparticipating_changes(change):
    """截止日推进及缺项说明变化不重复拟合，实际值或来源回执变化则必须区分。"""
    from modarchitect.datasets import training_input_digest

    definition, products = alignment_case()
    table, refs = sample_model_table(definition, products)
    content = {'observations': table.sealed(), 'collection_submission_ids': refs, 'source_snapshot_ids': ['b', 'a'],
               'observation_alignment': products['alignment_evidence'], 'collection_through_date': '2026-10-13'}
    before = training_input_digest(content)
    if change == 'cutoff':
        content['collection_through_date'] = '2026-10-14'
    elif change == 'excluded':
        content['observation_alignment']['excluded_rows'].append({'missing_indicator': 'x'})
    elif change == 'source_order':
        content['source_snapshot_ids'].reverse()
    elif change == 'value':
        content['observations']['rows'][0]['values']['x'] = 0.6
    else:
        content['collection_submission_ids'].append('replacement-receipt')
    assert (training_input_digest(content) == before) == (change in {'cutoff', 'excluded', 'source_order'})


@pytest.mark.parametrize('policy', ["1.0", "2.0"])
def test_later_daily_cutoff_does_not_train_unchanged_inputs(monkeypatch, policy):
    """真实日周期逻辑用输入指纹去重，即使归档截止摘要已改变也不再提交训练。"""
    from datetime import timedelta
    from modarchitect.daily_training import advance_daily_training
    from modarchitect.collection_tasks import BUSINESS_ZONE

    instant = datetime(2026, 11, 29, 12, tzinfo=BUSINESS_ZONE)
    monkeypatch.setattr('modarchitect.daily_training.now', lambda: instant)
    previous = {'scheduled_date': date(2026, 11, 28), 'run_id': None, 'model_id': None,
                'training_json': {'status': 'no_new_data', 'dataset_sha256': 'old-cutoff', 'training_input_sha256': 'same'}}
    store, studies = Mock(), Mock()
    studies.runtime.overview_studies = frozenset()
    store.read.return_value = {'status': 'active', 'created_at': instant - timedelta(days=10),
                              'settings_json': {'daily_training_time': '08:00', 'auto_train': True, 'collection_timing': {'version': policy}}}
    store.daily_cycles.return_value = [previous]
    store.daily_training.return_value = {'dataset_id': None, 'training_json': {'status': 'preparing'}}
    studies.applied.return_value = ({'observation_start': date(2026, 11, 1), 'observation_end': date(2026, 12, 15)}, {})
    loop = SimpleNamespace(store=store, studies=studies, readiness=Mock(return_value=(
        {'status': 'ready', 'dataset_sha256': 'new-cutoff', 'training_input_sha256': 'same'}, {'content_json': {}})))
    advance_daily_training(loop, None, UUID(int=1), instant)
    assert store.daily_training.call_args.args[3]['status'] == 'no_new_data'
    studies.run.assert_not_called()
    studies.runtime.datasets.store.save.assert_not_called()

@pytest.mark.parametrize('evidence', [None, {'policy': {'version': 'wrong'}}])
def test_raw_table_cannot_substitute_sealed_past_pairing_evidence(evidence):
    """绕过任务构表直接提交表格，不能取得具有跨日语义的运行资格。"""
    from modarchitect.runtime.preparation import prepare_observations, ExecutionRejected

    definition, _ = alignment_case()
    with pytest.raises(ExecutionRejected, match='已验收任务'):
        prepare_observations(definition, 'train', None, 'user_supplied', 'test', Mock(), alignment_evidence=evidence)
