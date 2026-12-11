FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN apt-get update \
  && apt-get install -y --no-install-recommends curl \
  && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
  && pip check \
  && python -c "import psycopg; import psycopg2"

# Keep the upstream registry pages and restrict browser navigation to Models.
# This is applied at build time so the server and one-off clients use one image.
ARG MLFLOW_MODELS_ONLY_UI=true
COPY models-only-ui /opt/mlflow-models-only-ui
RUN if [ "$MLFLOW_MODELS_ONLY_UI" = "true" ]; then \
      python /opt/mlflow-models-only-ui/install.py; \
    elif [ "$MLFLOW_MODELS_ONLY_UI" != "false" ]; then \
      echo "MLFLOW_MODELS_ONLY_UI must be true or false" >&2; exit 1; \
    fi
