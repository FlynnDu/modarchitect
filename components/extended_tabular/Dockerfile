FROM python:3.12-slim@sha256:520153e2deb359602c9cffd84e491e3431d76e7bf95a3255c9ce9433b76ab99a
WORKDIR /component
COPY extended_tabular/requirements.txt ./
COPY wheels/ /wheels/
RUN python -m pip install --no-index --find-links=/wheels --require-hashes -r requirements.txt && rm -rf /wheels
RUN python -c "import glob,os; os.symlink(glob.glob('/usr/local/lib/python3.12/site-packages/scikit_learn.libs/libgomp*')[0], '/usr/local/lib/libgomp.so.1')"
COPY template/file_protocol.py components/template/
COPY chain_tables.py components/
COPY multivariate_regression/component.py components/multivariate_regression/
COPY extended_tabular/specs.py extended_tabular/estimators.py extended_tabular/component.py extended_tabular/entrypoint.py components/extended_tabular/
ARG COMPONENT_CODE
ENV COMPONENT_CODE=$COMPONENT_CODE OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 LD_LIBRARY_PATH=/usr/local/lib MPLCONFIGDIR=/tmp/matplotlib
USER 65532:65532
ENTRYPOINT ["python", "-B", "-m", "components.extended_tabular.entrypoint"]
