# MLflow tracking server + model registry.
# The official image has no Postgres driver or S3 client, so we add them (pinned).
# SQLAlchemy 2.1 uses psycopg 3 for "postgresql://" URLs (not the older psycopg2).
FROM ghcr.io/mlflow/mlflow:v3.18.0

RUN pip install --no-cache-dir \
      "psycopg[binary]==3.3.9" \
      boto3==1.44.19

ENV MLFLOW_DISABLE_AGENT_HINT=1
EXPOSE 5000
