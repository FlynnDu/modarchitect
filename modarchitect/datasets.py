# -*- coding: utf-8 -*-
# @Time    : 2026/11/13 13:41
# @Author  : Codex
# @File    : datasets.py
"""按科学列及完整对象日期装配数据，封存可复用的受权研究输入。"""

from uuid import UUID

from .contracts.enterprise.identity import VerifiedPrincipal
from .contracts.identifiers import identity_sha256
from .designs import ResearchDesigns
from .persistence.dataset_store import DatasetStore
from .persistence.source_store import SourceStore
from .runtime.contracts import ObservationTable
from .system_inputs import seal_input_sources
from .observation_products import source_report_bindings
from .observation_alignment import excludes_incomplete


class SourceCoverageMissing(ValueError):
    """来源缺对象日期记录；持续研究可保留截止日并等待补齐。"""


def record_key(row: dict) -> tuple:
    """完整对象包含地块、作物和种植季，不能仅用日期或地块号配对。"""
    return (identity_sha256(row["object"]), row["business_date"],
            identity_sha256(row["sample"]) if row.get("sample") else None)


def assemble_tables(tables: list[dict], *, base: dict | None = None, exclusions: list | None = None) -> dict:
    """来源列按键连接，基础观测限定日期；无基础时要求所有列完整覆盖并集。"""
    columns, values, objects, samples = {}, {}, {}, {}
    for table in tables:
        parsed = ObservationTable.model_validate(table).model_dump(mode="json")
        for column in parsed["columns"]:
            code = column["code"]
            if code in columns and columns[code] != column:
                raise ValueError("Dataset scientific columns differ: %s" % code)
            columns[code] = column
            for row in parsed["rows"]:
                key = record_key(row)
                objects[key] = row["object"]
                if row.get("sample"):
                    samples[key] = row["sample"]
                value_key = key + (code,)
                if value_key in values:
                    raise ValueError("Dataset records overlap: %s" % code)
                values[value_key] = row["values"][code]
    if base is not None:
        parsed_base = ObservationTable.model_validate(base).model_dump(mode="json")
        for column in parsed_base["columns"]:
            if column["code"] in columns:
                raise ValueError("Manual columns cannot replace acquired source values")
            columns[column["code"]] = column
        keys = []
        for row in parsed_base["rows"]:
            key = record_key(row)
            keys.append(key)
            objects[key] = row["object"]
            if row.get("sample"):
                samples[key] = row["sample"]
            for code, value in row["values"].items():
                values[key + (code,)] = value
    else:
        keys = sorted(objects, key=lambda key: (key[0], key[1], key[2] or ""))
    rows = []
    for key in keys:
        resolved = {}
        for code in columns:
            direct = key + (code,)
            parent = (*key[:2], None, code)
            if direct in values:
                resolved[code] = values[direct]
            elif key in samples and parent in values:
                resolved[code] = values[parent]
        if set(resolved) != columns.keys():
            if exclusions is not None and base is not None:
                exclusions.append({"object": objects[key], "business_date": key[1], "sample": samples.get(key),
                                   "missing_indicators": sorted(columns.keys() - resolved.keys())})
                continue
            raise SourceCoverageMissing(
                "Dataset sources do not cover every object, date and column"
            )
        rows.append(
            {
                "object": objects[key],
                "business_date": key[1],
                "values": resolved,
                **({"sample": samples[key]} if key in samples else {}),
            }
        )
    return ObservationTable.model_validate(
        {"columns": list(columns.values()), "rows": rows}
    ).sealed()


def training_input_digest(content: dict) -> str:
    """比较真正参与训练的值和来源；截止日或未纳入资料变化不触发重复训练。"""
    selected = {"observations": content["observations"]}
    for key in ("source_snapshot_ids", "collection_submission_ids"):
        if key in content:
            selected[key] = sorted(content[key])
    if content.get("observation_alignment"):
        selected["observation_alignment"] = {key: content["observation_alignment"][key] for key in ("policy", "values")}
    if content.get("training_scope"):
        selected["training_scope"] = {key: content["training_scope"][key] for key in ("scope_id", "scope_sha256")}
    revisions = sorted((source["observation_id"], value["variable_code"], source["revision"],
                        source["field"]["revision_sha256"])
                       for value in content.get("collection_lineage", {}).get("values", ())
                       for source in value["source_observations"] if source.get("revision", 1) > 1)
    if revisions:
        selected["observation_revisions"] = revisions
    if "exploration" in content:
        selected["exploration"] = content["exploration"]
    return identity_sha256(selected)


class ResearchDatasets:
    """数据集入口只核验并封存来源，不采集、训练或决定模型发布。"""

    def __init__(
        self, designs: ResearchDesigns, store: DatasetStore, sources: SourceStore
    ):
        """显式注入已有方案、数据集存储和来源读取。"""
        self.designs, self.store, self.sources = designs, store, sources

    def create(
        self,
        owner: VerifiedPrincipal,
        design_id: UUID,
        source_ids: tuple[UUID, ...],
        observations: ObservationTable | None,
        data_kind: str,
        *,
        definition: dict | None = None,
    ) -> dict:
        """以方案定义核验准确来源和可选人工列，返回不可变数据集身份。"""
        definition = (
            definition
            if definition is not None
            else self.designs.read(owner, design_id)["configuration"]["definition"]
        )
        content = self.prepare(owner, definition, source_ids, observations, data_kind)
        return self.store.save(owner, design_id, content)

    def prepare(
        self,
        owner: VerifiedPrincipal,
        definition: dict,
        source_ids: tuple[UUID, ...],
        observations: ObservationTable | None,
        data_kind: str,
        *,
        study_id: UUID | None = None,
        allow_prior_unbound: bool = False,
        select_observation_sources: bool = False,
        window_sources: list[dict] | None = None,
    ) -> dict:
        """事务外解析不可变来源并准备准确内容，交给普通或批次原子事务保存。"""
        sources = self.sources.resolve(owner, source_ids, study_id=study_id, allow_prior_unbound=allow_prior_unbound)
        from .input_sources.contracts import source_table

        target_dates = {row.business_date.isoformat() for row in observations.rows} if observations else None
        views = {str(source["snapshot_id"]): source_table(source["snapshot"], target_dates) for source in sources}
        if data_kind == "synthetic" and sources:
            raise ValueError(
                "Synthetic labels cannot be promoted using real provider sources"
            )
        if study_id is not None:
            report_bindings = source_report_bindings(definition)
            sources = [item for item in sources if not any(
                item["snapshot"]["binding"] == binding for binding in report_bindings.values()
            )]
        if window_sources is not None:
            # 仅供本次构表使用，保留前期窗口来源，不扩大当日观测表的授权清单。
            window_sources.extend(sources)
        if select_observation_sources:
            if study_id is None or observations is None:
                raise ValueError("Source selection requires task observations from an applied study")
            dates = {record_key(row)[:2] for row in observations.model_dump(mode="json")["rows"]}
            # 授权已核验；仅排除与本次实际观测无交集的整份快照，不改写原始证据。
            sources = [source for source in sources if any(
                record_key(row)[:2] in dates for row in views[str(source["snapshot_id"])]["rows"])]
            needed = {code for recipe in definition["input_recipes"].values() if recipe["kind"] == "observations"
                      for code in recipe.get("variable_codes", ())}
            required = {row["variable_code"] for row in definition["collection_requirements"]
                        if row["source"] == "third_party" and row["variable_code"] in needed}
            supplied = {column["code"] for source in sources for column in views[str(source["snapshot_id"])]["columns"]}
            if not required <= supplied:
                raise SourceCoverageMissing("Dataset sources do not cover every object, date and column")
        if not sources and observations is None:
            raise ValueError("Dataset requires acquired sources or observations")
        tables = [views[str(s["snapshot_id"])] for s in sources]
        exclusions = [] if excludes_incomplete(definition) and select_observation_sources else None
        table = assemble_tables(
            tables, base=observations.sealed() if observations else None, exclusions=exclusions
        )
        if exclusions:
            dates = {record_key(row)[:2] for row in table["rows"]}
            sources = [source for source in sources if any(record_key(row)[:2] in dates for row in views[str(source["snapshot_id"])]["rows"])]
        manifest = seal_input_sources(
            definition, table, data_kind, owner.subject, source_snapshots=sources
        )
        content = {
            "format": "research_dataset_v1",
            "observations": table,
            "data_kind": data_kind,
            "source_snapshot_ids": [str(item["snapshot_id"]) for item in sources],
            "input_sources": manifest,
        }
        if exclusions is not None:
            content["excluded_source_rows"] = exclusions
        return content

    def resolve(self, owner: VerifiedPrincipal, identity: UUID) -> dict:
        """回读准确数据及来源引用，不因当前提供方更新而重新取数。"""
        return self.store.read(owner, identity)["content_json"]
