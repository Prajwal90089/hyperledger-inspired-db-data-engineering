# Runs user code. Started by the backend with no network, a read-only root and no privileges.
ARG BASE=python:3.12-slim
FROM ${BASE}
ARG PIP_INDEX_URL=https://pypi.org/simple
RUN pip install --no-cache-dir --disable-pip-version-check "pandas>=3,<4" numpy pyarrow matplotlib seaborn scipy scikit-learn statsmodels openpyxl
COPY runner.py /runner.py
ENV MPLBACKEND=Agg MPLCONFIGDIR=/tmp/mpl HOME=/tmp PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=2
USER 10001:10001
WORKDIR /tmp
CMD ["python", "-u", "/runner.py"]
