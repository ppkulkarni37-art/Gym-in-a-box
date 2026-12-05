"""MLflow: log a run (param, metric, artifact), register a model, alias @champion, load it back."""

import boto3
import mlflow
import pandas as pd
import pytest
from mlflow import MlflowClient

MODEL_NAME = "smoke-model"
ALIAS = "champion"


class Doubler(mlflow.pyfunc.PythonModel):
    """Tiny stand-in model: output = input * 2."""

    def predict(self, context, model_input, params=None):
        return model_input * 2


@pytest.fixture(scope="module")
def logged(env):
    mlflow.set_tracking_uri(f"http://127.0.0.1:{env['MLFLOW_PORT']}")
    exp = mlflow.set_experiment("smoke-test")
    with mlflow.start_run(run_name="smoke") as run:
        mlflow.log_param("learning_rate", 0.001)
        mlflow.log_metric("loss", 0.42, step=1)
        mlflow.log_text("hello from the smoke test", "notes/hello.txt")
        info = mlflow.pyfunc.log_model(
            name="model",
            python_model=Doubler(),
            registered_model_name=MODEL_NAME,
            pip_requirements=["mlflow==3.18.0", "pandas"],
        )
    return {"exp": exp, "run": run, "info": info}


def test_log_run(logged, detail):
    run = MlflowClient().get_run(logged["run"].info.run_id)
    assert run.data.params["learning_rate"] == "0.001"
    assert run.data.metrics["loss"] == pytest.approx(0.42)
    detail(f"run {run.info.run_id[:8]}: param + metric stored in Postgres")


def test_artifact_lands_in_minio(logged, env, detail):
    # Clients upload through MLflow (proxied); the file must end up in the MinIO bucket.
    run = logged["run"]
    key = f"{logged['exp'].experiment_id}/{run.info.run_id}/artifacts/notes/hello.txt"
    s3 = boto3.client(
        "s3",
        endpoint_url=f"http://127.0.0.1:{env['MINIO_API_PORT']}",
        aws_access_key_id=env["MINIO_ROOT_USER"],
        aws_secret_access_key=env["MINIO_ROOT_PASSWORD"],
        region_name="us-east-1",
    )
    body = s3.get_object(Bucket="mlflow-artifacts", Key=key)["Body"].read().decode()
    assert body == "hello from the smoke test"
    detail(f"s3://mlflow-artifacts/{key[:40]}...")


def test_register_and_alias(logged, detail):
    client = MlflowClient()
    version = logged["info"].registered_model_version
    client.set_registered_model_alias(MODEL_NAME, ALIAS, version)
    mv = client.get_model_version_by_alias(MODEL_NAME, ALIAS)
    assert mv.version == str(version)
    detail(f"{MODEL_NAME} v{version} -> @{ALIAS}")


def test_load_champion(logged, detail):
    model = mlflow.pyfunc.load_model(f"models:/{MODEL_NAME}@{ALIAS}")
    out = model.predict(pd.DataFrame({"x": [1.0, 2.5]}))
    assert list(out["x"]) == [2.0, 5.0]
    detail(f"models:/{MODEL_NAME}@{ALIAS} predicts [1, 2.5] -> [2, 5]")
