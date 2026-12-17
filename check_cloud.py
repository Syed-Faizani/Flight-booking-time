"""Test the cloud login and list the files in a bucket.

    python check_cloud.py my-bucket-name
"""
import sys

import cloud


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage:  python check_cloud.py <bucket-name>")
    bucket = sys.argv[1].replace("s3://", "").split("/")[0]
    try:
        pages = cloud.client().get_paginator("list_objects_v2").paginate(Bucket=bucket)
        files = [o for page in pages for o in page.get("Contents", [])]
    except Exception as error:
        raise SystemExit(f"Could not read the bucket: {error}\n"
                         "Check the bucket name and your login (aws configure).")
    print(f"Connected. {len(files)} files in {bucket}:")
    for o in files[:100]:
        print(f"  {o['Size'] / 1e6:10.1f} MB   s3://{bucket}/{o['Key']}")


if __name__ == "__main__":
    main()
