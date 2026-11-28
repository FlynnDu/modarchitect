FROM python:3.12-slim@sha256:520153e2deb359602c9cffd84e491e3431d76e7bf95a3255c9ce9433b76ab99a
WORKDIR /component
COPY sigmoid_curves/requirements.txt ./
COPY wheels/ /wheels/
RUN python -m pip install --no-index --find-links=/wheels --require-hashes -r requirements.txt && rm -rf /wheels
COPY template/file_protocol.py components/template/
COPY chain_tables.py components/
COPY sigmoid_curves/numerics.py sigmoid_curves/component.py sigmoid_curves/entrypoint.py components/sigmoid_curves/
ARG COMPONENT_CODE
ENV COMPONENT_CODE=$COMPONENT_CODE OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
USER 65532:65532
ENTRYPOINT ["python", "-B", "-m", "components.sigmoid_curves.entrypoint"]
