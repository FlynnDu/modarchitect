# 冻结已验收数学实现及依赖；构建上下文为仓库根目录。
ARG BASE_IMAGE
FROM ${BASE_IMAGE}
COPY components/adaptive_regression/component.py components/adaptive_regression/entrypoint.py /component/components/adaptive_regression/
COPY modarchitect/contracts/research/feature_selection.py /component/modarchitect/contracts/research/
ARG ADAPTIVE_COMPONENT_CODE
ENV COMPONENT_CODE=$ADAPTIVE_COMPONENT_CODE
ENTRYPOINT ["python", "-B", "-m", "components.adaptive_regression.entrypoint"]
