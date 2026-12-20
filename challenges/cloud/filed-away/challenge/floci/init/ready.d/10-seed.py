#!/usr/bin/env python3
"""Seed the Filed Away challenge."""

import json
import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

ENDPOINT = "http://127.0.0.1:4566"

BUCKET = "filed-away"
REPORT_KEY = "report.txt"

REPORT = """\
Storage report

Status: archived.
Owner: facilities.

This cover page is intentionally empty. The useful information was filed
as metadata on the object, not in the body.
"""

DECOYS = {
    "notes/cover.txt": "The cover sheet was printed twice.\n",
    "notes/index.txt": "One report. No missing pages.\n",
}


def doc(statements: list) -> str:
    return json.dumps({"Version": "2012-10-17", "Statement": statements})


def s3_client():
    return boto3.client(
        "s3",
        endpoint_url=ENDPOINT,
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
        config=Config(
            s3={"addressing_style": "path"},
            signature_version="s3v4",
            retries={"max_attempts": 10, "mode": "standard"},
        ),
    )


def ensure_bucket(s3, name: str) -> None:
    try:
        s3.create_bucket(Bucket=name)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code not in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}:
            raise


def clear_public_access_block(s3, name: str) -> None:
    try:
        s3.delete_public_access_block(Bucket=name)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code != "NoSuchPublicAccessBlockConfiguration":
            raise


def main() -> None:
    flag = os.environ.get("FLAG") or os.environ.get("RCTF_FLAG")
    if not flag:
        raise SystemExit("FLAG is not set")

    s3 = s3_client()

    ensure_bucket(s3, BUCKET)
    s3.put_object(
        Bucket=BUCKET,
        Key=REPORT_KEY,
        Body=REPORT.encode(),
        ContentType="text/plain; charset=utf-8",
        Metadata={"flag": flag},
    )
    for key, body in DECOYS.items():
        s3.put_object(
            Bucket=BUCKET,
            Key=key,
            Body=body.encode(),
            ContentType="text/plain; charset=utf-8",
        )

    clear_public_access_block(s3, BUCKET)
    s3.put_bucket_policy(
        Bucket=BUCKET,
        Policy=doc([
            {
                "Sid": "PublicList",
                "Effect": "Allow",
                "Principal": "*",
                "Action": "s3:ListBucket",
                "Resource": f"arn:aws:s3:::{BUCKET}",
            },
            {
                "Sid": "PublicRead",
                "Effect": "Allow",
                "Principal": "*",
                "Action": "s3:GetObject",
                "Resource": f"arn:aws:s3:::{BUCKET}/*",
            },
        ]),
    )

    print(f"seeded s3://{BUCKET}/{REPORT_KEY} with flag metadata", flush=True)


if __name__ == "__main__":
    main()
