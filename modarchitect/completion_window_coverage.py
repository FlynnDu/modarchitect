# -*- coding: utf-8 -*-
# @Time    : 2026/12/07 18:07
# @Author  : Codex
# @File    : completion_window_coverage.py
"""证明完成窗口内是否存在一致采集日期，不把一个作业展开成多次实测。"""

from collections import defaultdict
from copy import deepcopy
from datetime import date, timedelta

from .collection_schedule import planned_growth_stage
from .observation_alignment import excludes_incomplete, stage_identity
from .sample_datasets import sample_identity, sample_input_identity


class WindowSearchLimit(ValueError):
    """复杂安排尚未证明可完成，不能把预检预算耗尽当作科学可行。"""


def feasible_projection(
    definition, context, occurrences, requirements, kind, automatic
):
    """有限约束搜索：每个人工作业最多择一个真实日期，所有目标必须满足原配对规则。"""
    targets = set(definition["evaluation"]["target_codes"])
    manual = {code for code, req in requirements.items() if req["source"] == "manual"}
    primary = min(
        {code for code in targets & manual if requirements[code]["unit_kind"] == kind},
        default=None,
    )
    if primary is None:
        return None
    objects = {row["object"]["field_ref"]: row["object"] for row in context["objects"]}
    slots, index, anchors, target_events = {}, defaultdict(list), [], set()
    for number, event in enumerate(occurrences):
        if event["kind"] != "manual":
            continue
        request = event["spec"]["request"]
        row = {
            **request,
            "object": objects[request["field_ref"]],
            "business_date": event["business_date"].isoformat(),
        }
        window = event["spec"].get("collection_window") or {
            "start_date": row["business_date"],
            "end_date": row["business_date"],
        }
        codes = {
            item["variable"]["code"] for item in event["spec"]["rule"]["indicators"]
        } & manual
        slots[number] = {
            "start": date.fromisoformat(window["start_date"]),
            "end": date.fromisoformat(window["end_date"]),
            "row": row,
        }
        if codes & targets:
            target_events.add(number)
        for code in codes:
            identity = sample_identity(row, requirements[code]["unit_kind"])
            index[(identity[0], *identity[2:], code)].append(number)
        if primary in codes:
            anchors.append((number, sample_identity(row, kind)))
    if not anchors:
        return None
    anchors.sort(
        key=lambda value: (
            slots[value[0]]["end"],
            slots[value[0]]["start"],
            str(value[1]),
        )
    )
    past = {
        row["variable_code"]: row["max_age_days"]
        for row in (definition.get("observation_alignment") or {}).get(
            "past_inputs", []
        )
    }
    steps = [0]

    def spend():
        """限制异常组合开销，保留明确未证明状态。"""
        steps[0] += 1
        if steps[0] > 100000:
            raise WindowSearchLimit(
                "采集窗口组合较复杂，尚未证明能完整配对；请缩小预检范围或调整采样安排。"
            )

    def options(anchor, assigned):
        """每次候选日期都要求完整来源组合，父级背景允许同日服务多个子样。"""
        number, identity = anchor
        first, last = slots[number]["start"], slots[number]["end"]
        for offset in range((last - first).days + 1):
            spend()
            day = first + timedelta(days=offset)
            day_text = day.isoformat()
            if number in assigned and assigned[number] != day:
                continue
            target_identity = (identity[0], day_text, *identity[2:])
            choices, impossible = [], False
            for code, requirement in requirements.items():
                if code not in manual:
                    if (identity[0], day_text, code) not in automatic:
                        impossible = True
                        break
                    continue
                lookup = sample_input_identity(
                    target_identity,
                    requirement["unit_kind"],
                    kind,
                    target=code in targets,
                )
                candidates = []
                for source in index.get((lookup[0], *lookup[2:], code), []):
                    slot = slots[source]
                    earliest = max(
                        slot["start"],
                        day
                        - timedelta(
                            days=past.get(code, 0) if code not in targets else 0
                        ),
                    )
                    latest = min(slot["end"], day)
                    for age in range(max(0, (latest - earliest).days + 1)):
                        actual = latest - timedelta(days=age)
                        if source in assigned and assigned[source] != actual:
                            continue
                        if actual != day:
                            phase = stage_identity(
                                {
                                    "planned_growth_stage": planned_growth_stage(
                                        context, {}, day
                                    )
                                }
                            )
                            source_phase = stage_identity(
                                {
                                    "planned_growth_stage": planned_growth_stage(
                                        context, {}, actual
                                    )
                                }
                            )
                            if not phase or source_phase != phase:
                                continue
                        candidates.append((source, actual))
                if not candidates:
                    impossible = True
                    break
                choices.append(candidates)
            if impossible:
                continue
            choices.sort(key=len)

            def select(position, chosen):
                """同一作业供应多个指标时只能采用同一个实际日期。"""
                if position == len(choices):
                    yield chosen
                    return
                for source, actual in choices[position]:
                    spend()
                    if source not in chosen or chosen[source] == actual:
                        yield from select(position + 1, {**chosen, source: actual})

            for chosen in select(0, {number: day}):
                yield target_identity, chosen
        if excludes_incomplete(definition):
            yield None, {}

    assigned, used_rows, stack = {}, set(), []
    position = 0
    while True:
        if position == len(anchors):
            if excludes_incomplete(definition) or target_events <= assigned.keys():
                break
            position -= 1
            old = stack[position]
            for key in old["added"]:
                assigned.pop(key)
            if old["row"] is not None:
                used_rows.remove(old["row"])
        if len(stack) == position:
            stack.append(
                {
                    "options": iter(options(anchors[position], dict(assigned))),
                    "added": [],
                    "row": None,
                }
            )
        frame = stack[position]
        try:
            row_identity, chosen = next(frame["options"])
        except StopIteration:
            stack.pop()
            if position == 0:
                return None
            position -= 1
            previous = stack[position]
            for key in previous["added"]:
                assigned.pop(key)
            if previous["row"] is not None:
                used_rows.remove(previous["row"])
            continue
        if row_identity in used_rows:
            continue
        frame["added"] = [key for key in chosen if key not in assigned]
        frame["row"] = row_identity
        assigned.update(chosen)
        if row_identity is not None:
            used_rows.add(row_identity)
        position += 1
    projected, suggested = deepcopy(occurrences), []
    for number, day in assigned.items():
        projected[number]["business_date"] = day
        suggested.append(
            {
                "occurrence_sha256": occurrences[number]["identity_sha256"],
                "observed_on": day.isoformat(),
            }
        )
    return projected, suggested
