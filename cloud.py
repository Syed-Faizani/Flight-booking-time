"""THE CLOUD. This is the only file to change for a different storage provider.

AWS S3  : used when a bucket is configured. A bucket is configured by
          a) running:  python run_pipeline.py s3://my-bucket/path/file.parquet
             (the name is remembered in cloud_settings.json), or
          b) setting CLOUD_BUCKET.  PowerShell:  $env:CLOUD_BUCKET = "my-bucket"
          Log in once with `aws configure` (or a ~/.aws/credentials file).
Default : no bucket configured = a local folder called "cloud" (a stand-in for demos).

No password or access key is ever written in this code.
"""
import json
import os
import pathlib
import shutil

ROOT = pathlib.Path(__file__).parent
SETTINGS = ROOT / "cloud_settings.json"


def _configured_bucket():
    name = os.environ.get("CLOUD_BUCKET")
    if not name and SETTINGS.exists():
        name = json.loads(SETTINGS.read_text(encoding="utf-8-sig")).get("bucket")
    return name or None


BUCKET = _configured_bucket()


def client():
    import boto3
    from botocore.config import Config
    # Short time-outs: without a network the dashboard should not hang.
    return boto3.client("s3", config=Config(connect_timeout=5, read_timeout=60,
                                            retries={"max_attempts": 2}))


def _key(layer, table):
    # One folder per table, so a query service such as Athena can read it later.
    return f"{layer}/{table}/{table}.parquet"


def upload(local_file, layer, table):
    """Put a file into the cloud. Returns where it went."""
    key = _key(layer, table)
    if BUCKET:
        client().upload_file(str(local_file), BUCKET, "flights/" + key)
        return f"s3://{BUCKET}/flights/{key}"
    target = ROOT / "cloud" / key
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(local_file, target)
    return f"cloud/{key}"


def download(layer, table):
    """Get a file from the cloud. Returns the path of a local copy."""
    key = _key(layer, table)
    if BUCKET:
        local = ROOT / "work" / "download" / key
        local.parent.mkdir(parents=True, exist_ok=True)
        client().download_file(BUCKET, "flights/" + key, str(local))
        return local
    local = ROOT / "cloud" / key
    if not local.exists():
        raise FileNotFoundError(f"{local} not found. Run: python run_pipeline.py")
    return local


def fetch_input(url):
    """Read the input data from the cloud.

    url is one file (s3://bucket/path/file.parquet or .csv) or a folder of
    Parquet files ending in "/". The results then go to the same bucket.
    """
    global BUCKET
    bucket, _, key = url[len("s3://"):].partition("/")
    folder = ROOT / "work" / "input"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    s3 = client()
    if key and not key.endswith("/"):
        local = folder / pathlib.PurePosixPath(key).name
        s3.download_file(bucket, key, str(local))
    else:
        pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=key)
        keys = [o["Key"] for page in pages for o in page.get("Contents", [])
                if o["Key"].endswith(".parquet")]
        if not keys:
            raise SystemExit(f"No Parquet files found in {url}")
        for number, one in enumerate(keys):
            s3.download_file(bucket, one, str(folder / f"part{number:04d}.parquet"))
        local = folder / "*.parquet"
    if not os.environ.get("CLOUD_BUCKET"):
        BUCKET = bucket
        SETTINGS.write_text(json.dumps({"bucket": bucket}), encoding="utf-8")
    return local
