"""MinIO (Azure Blob stand-in): buckets exist; upload and download a test file."""

import os

import boto3
import pytest

from tests.smoke.conftest import unique

BUCKETS = {"episodes-raw", "datasets", "mlflow-artifacts"}


@pytest.fixture(scope="module")
def s3(env):
    return boto3.client(
        "s3",
        endpoint_url=f"http://127.0.0.1:{env['MINIO_API_PORT']}",
        aws_access_key_id=env["MINIO_ROOT_USER"],
        aws_secret_access_key=env["MINIO_ROOT_PASSWORD"],
        region_name="us-east-1",
    )


def test_buckets_exist(s3, detail):
    names = {b["Name"] for b in s3.list_buckets()["Buckets"]}
    missing = BUCKETS - names
    assert not missing, f"missing buckets: {missing}"
    detail(", ".join(sorted(BUCKETS)))


def test_upload_download_roundtrip(s3, detail):
    data = os.urandom(256 * 1024)  # 256 KiB of random bytes
    key = f"smoke/{unique('roundtrip')}.bin"
    s3.put_object(Bucket="episodes-raw", Key=key, Body=data)
    try:
        got = s3.get_object(Bucket="episodes-raw", Key=key)["Body"].read()
        assert got == data, "downloaded bytes differ from uploaded bytes"
    finally:
        s3.delete_object(Bucket="episodes-raw", Key=key)
    detail(f"256 KiB to episodes-raw/{key}, bytes identical")
