"""THE CLOUD. This is the only file a company changes to use its own storage.

Default : a folder called "cloud" next to this file (a dummy cloud for demos).
AWS S3  : set CLOUD_BUCKET to your bucket name and log in once with `aws configure`.
          Windows PowerShell:  $env:CLOUD_BUCKET = "my-company-bucket"
Other providers (Azure, Google): rewrite upload() and download() below.

No password or access key is ever written in this code.
"""
import os
import pathlib
import shutil

ROOT = pathlib.Path(__file__).parent
BUCKET = os.environ.get("CLOUD_BUCKET")  # empty = use the dummy cloud folder


def _key(layer, table):
    # One folder per table, so a query service such as Athena can read it later.
    return f"{layer}/{table}/{table}.parquet"


def upload(local_file, layer, table):
    """Put a file into the cloud. Returns where it went."""
    key = _key(layer, table)
    if BUCKET:
        import boto3
        boto3.client("s3").upload_file(str(local_file), BUCKET, "flights/" + key)
        return f"s3://{BUCKET}/flights/{key}"
    target = ROOT / "cloud" / key
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(local_file, target)
    return f"cloud/{key}"


def download(layer, table):
    """Get a file from the cloud. Returns the path of a local copy."""
    key = _key(layer, table)
    if BUCKET:
        import boto3
        local = ROOT / "work" / "download" / key
        local.parent.mkdir(parents=True, exist_ok=True)
        boto3.client("s3").download_file(BUCKET, "flights/" + key, str(local))
        return local
    local = ROOT / "cloud" / key
    if not local.exists():
        raise FileNotFoundError(f"{local} not found. Run: python run_pipeline.py")
    return local
