# -*- coding: utf-8 -*-
# @Time    : 2026/12/16 10:00
# @Author  : Codex
# @File    : sharing.py
"""仅持业务服务凭据的授权方声明团队和当前数据规则，不接收观测值。"""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, PositiveInt

from ..model_center.definitions import Contract

Actor = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,18}$")]
Ref = Annotated[str, Field(min_length=1, max_length=256)]


class DataGrant(Contract):
    """AgentP 同步核验的有效数据规则。"""

    share_id: PositiveInt
    source_id: PositiveInt
    target_id: PositiveInt
    status: Literal["active"]
    valid_until: AwareDatetime | None


class ShareAuthorization(Contract):
    """运行时重新核验，不从快照推断当前授权。"""

    actor_id: Actor
    team_id: PositiveInt
    grants: Annotated[tuple[DataGrant, ...], Field(min_length=1, max_length=50)]


class RecordProjection(Contract):
    """原任务回执、投影字段和业务归属。"""

    study_id: UUID
    task_id: UUID
    submission_id: UUID
    record_ref: Ref
    fields: Annotated[tuple[Ref, ...], Field(min_length=1, max_length=256)]
    team_id: PositiveInt
    team_name: str
    share_id: PositiveInt | None = None
    table: Ref
    record_id: PositiveInt


class Sharing(ShareAuthorization):
    """本次有权采用的完整记录集合，包含自有记录。"""

    records: Annotated[tuple[RecordProjection, ...], Field(min_length=1, max_length=10000)]
