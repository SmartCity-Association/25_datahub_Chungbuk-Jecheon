ARG PYTHON_IMAGE=python:3.13.8-slim-bookworm
FROM ${PYTHON_IMAGE} AS runtime

ENV PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 PATH="/opt/analysis-venv/bin:$PATH" \
    PYTHONPATH=/app ANALYSIS_REQUIRE_NATIVE=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt constraints-tested.txt ./
COPY preprocessing/requirements.txt preprocessing/requirements.txt
RUN python -m venv /opt/analysis-venv \
    && python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt \
    && python -m pip check

COPY run_analysis.py receive_data.py data_pretreat.py ./
COPY config/ config/
COPY module/ module/
COPY preprocessing/ preprocessing/
COPY sql/ sql/
RUN --mount=type=bind,source=native,target=/tmp/native \
    cd /tmp/native && sha256sum --strict --check SHA256SUMS.txt \
    && install -d /app/module/cores /app/preprocessing/reference \
    && install -m 0644 cores/*.cpython-313-x86_64-linux-gnu.so /app/module/cores/ \
    && install -m 0644 private_etl.cpython-313-x86_64-linux-gnu.so /app/module/ \
    && install -d -o 10001 -g 10001 /app/data

USER 10001:10001
RUN --mount=type=bind,source=docker/check_runtime.py,target=/tmp/check_runtime.py \
    python /tmp/check_runtime.py
ENTRYPOINT ["python", "/app/run_analysis.py"]
CMD ["--help"]
