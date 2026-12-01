# -*- coding: utf-8 -*-
# @Time    : 2026/12/01 20:40
# @Author  : Codex
# @File    : method_presentation.py
"""与执行合同分离的有界方法原理说明，不接收可执行图形或外部资源。"""

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, StrictBool, model_validator

from .components import Code, ComponentReference, Contract, Revision


PRINCIPLE_NOTICE = "原理示意，不代表本次训练数据或结果。"
DiagramRole = Literal["input", "sample", "model", "prediction", "result", "reference"]
CoordinateX = Annotated[float, Field(strict=True, ge=0, le=240, allow_inf_nan=False)]
CoordinateY = Annotated[float, Field(strict=True, ge=0, le=140, allow_inf_nan=False)]


def plain_text(value: str) -> str:
    """说明只承载文本，拒绝标签、资源地址和脚本协议，不解释公式比较符。"""
    if re.search(r"<\s*/?\s*[a-zA-Z][^>]*>|<!--|(?:https?|javascript|vbscript|data|file):", value, re.IGNORECASE):
        raise ValueError("Method presentation text cannot contain markup, scripts or resource URLs")
    return value


Title = Annotated[str, Field(min_length=1, max_length=80, pattern=r"\S"), AfterValidator(plain_text)]
Description = Annotated[str, Field(min_length=1, max_length=600, pattern=r"\S"), AfterValidator(plain_text)]
Caption = Annotated[str, Field(min_length=1, max_length=120, pattern=r"\S"), AfterValidator(plain_text)]


class DiagramDot(Contract):
    """统一图例角色的示意点，半径和颜色由前端统一控制。"""

    type: Literal["dot"]
    x: CoordinateX
    y: CoordinateY
    role: DiagramRole


class DiagramLine(Contract):
    """画布内有限折线，箭头只表达说明中声明的方向。"""

    type: Literal["line"]
    points: Annotated[tuple[tuple[CoordinateX, CoordinateY], ...], Field(min_length=2, max_length=32)]
    role: DiagramRole
    arrow: StrictBool = False


class DiagramBox(Contract):
    """不允许超出统一画布的数据或方法说明框。"""

    type: Literal["box"]
    x: CoordinateX
    y: CoordinateY
    width: Annotated[float, Field(strict=True, gt=0, le=240, allow_inf_nan=False)]
    height: Annotated[float, Field(strict=True, gt=0, le=140, allow_inf_nan=False)]
    label: Title
    role: DiagramRole

    @model_validator(mode="after")
    def contained_box(self):
        """框的右侧和底侧都必须位于画布内。"""
        if self.x + self.width > 240 or self.y + self.height > 140:
            raise ValueError("Method diagram box exceeds its fixed canvas")
        return self


class DiagramText(Contract):
    """文字通过安全文本节点绘制，不携带字体、样式或交互脚本。"""

    type: Literal["text"]
    x: CoordinateX
    y: CoordinateY
    text: Caption
    role: DiagramRole


DiagramMark = Annotated[DiagramDot | DiagramLine | DiagramBox | DiagramText, Field(discriminator="type")]


class DiagramLegend(Contract):
    """用明确文字解释图形角色，不仅依赖颜色。"""

    role: DiagramRole
    label: Title


class MethodDiagram(Contract):
    """240×140 的只读原理画布及等价文字说明。"""

    alt: Description
    marks: Annotated[tuple[DiagramMark, ...], Field(min_length=1, max_length=80)]
    legend: Annotated[tuple[DiagramLegend, ...], Field(min_length=1, max_length=6)]

    @model_validator(mode="after")
    def distinct_legend(self):
        """同一图形角色只对应一条图例，避免互相矛盾的说明。"""
        if len({item.role for item in self.legend}) != len(self.legend):
            raise ValueError("Method diagram legend roles must be unique")
        return self


class MethodStep(Contract):
    """按说明顺序展示一步原理，不作为调度或执行节点。"""

    code: Code
    title: Title
    description: Description
    diagram: MethodDiagram


class MethodPresentation(Contract):
    """独立修订的准确方法说明，不承诺本次运行状态或新增成果。"""

    schema_version: Literal["1.0"] = "1.0"
    kind: Literal["method_principle"] = "method_principle"
    code: Code
    revision: Revision
    title: Title
    summary: Annotated[str, Field(min_length=1, max_length=800, pattern=r"\S"), AfterValidator(plain_text)]
    notice: Literal[PRINCIPLE_NOTICE] = PRINCIPLE_NOTICE
    steps: Annotated[tuple[MethodStep, ...], Field(min_length=3, max_length=6)]
    boundaries: Annotated[tuple[Annotated[str, Field(min_length=1, max_length=400, pattern=r"\S"), AfterValidator(plain_text)], ...], Field(min_length=1, max_length=8)]

    @model_validator(mode="after")
    def distinct_steps(self):
        """准确说明内的步骤身份不能重复。"""
        if len({step.code for step in self.steps}) != len(self.steps):
            raise ValueError("Method presentation step codes must be unique")
        return self


class PresentationComponent(Contract):
    """图解仅绑定准确组件引用及已经封存的原合同摘要。"""

    component: ComponentReference
    contract_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class MethodPresentationRecord(Contract):
    """多个准确组件版本可以共享一份已核实的原理说明。"""

    components: Annotated[tuple[PresentationComponent, ...], Field(min_length=1, max_length=64)]
    presentation: MethodPresentation
