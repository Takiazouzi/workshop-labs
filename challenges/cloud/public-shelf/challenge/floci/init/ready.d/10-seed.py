#!/usr/bin/env python3
"""Seed the Public Shelf challenge."""

import json
import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

ENDPOINT = "http://127.0.0.1:4566"

PUBLIC_BUCKET = "public-shelf"
WELCOME_KEY = "welcome.txt"

ARCHIVE_BUCKET = "public-shelf-archive"
FLAG_KEY = "records/flag.txt"

WELCOME = """\
The shelf is open.

The sealed record was moved to the `public-shelf-archive` bucket and filed
under `records/flag.txt`.

The other files here are only leftover inventory notes.
"""

DECOYS = {
    "notes/inventory.txt": "Two boxes. One label is missing.\n",
    "notes/delivery.txt": "The courier left before the signature.\n",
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

    ensure_bucket(s3, PUBLIC_BUCKET)
    s3.put_object(
        Bucket=PUBLIC_BUCKET,
        Key=WELCOME_KEY,
        Body=WELCOME.encode(),
        ContentType="text/plain; charset=utf-8",
    )
    for key, body in DECOYS.items():
        s3.put_object(
            Bucket=PUBLIC_BUCKET,
            Key=key,
            Body=body.encode(),
            ContentType="text/plain; charset=utf-8",
        )

    clear_public_access_block(s3, PUBLIC_BUCKET)
    s3.put_bucket_policy(
        Bucket=PUBLIC_BUCKET,
        Policy=doc([
            {
                "Sid": "PublicList",
                "Effect": "Allow",
                "Principal": "*",
                "Action": "s3:ListBucket",
                "Resource": f"arn:aws:s3:::{PUBLIC_BUCKET}",
            },
            {
                "Sid": "PublicRead",
                "Effect": "Allow",
                "Principal": "*",
                "Action": "s3:GetObject",
                "Resource": f"arn:aws:s3:::{PUBLIC_BUCKET}/*",
            },
        ]),
    )

    # Seed the archive before installing the policy that only allows the one
    # public object. The bucket is deliberately not listable.
    ensure_bucket(s3, ARCHIVE_BUCKET)
    s3.put_object(
        Bucket=ARCHIVE_BUCKET,
        Key=FLAG_KEY,
        Body=flag.encode(),
        ContentType="text/plain; charset=utf-8",
    )

    archive_arn = f"arn:aws:s3:::{ARCHIVE_BUCKET}"
    clear_public_access_block(s3, ARCHIVE_BUCKET)
    s3.put_bucket_policy(
        Bucket=ARCHIVE_BUCKET,
        Policy=doc([
            {
                "Sid": "PublicFlagObject",
                "Effect": "Allow",
                "Principal": "*",
                "Action": "s3:GetObject",
                "Resource": f"{archive_arn}/{FLAG_KEY}",
            },
            {
                "Sid": "NoListing",
                "Effect": "Deny",
                "Principal": "*",
                "Action": "s3:ListBucket",
                "Resource": archive_arn,
            },
            {
                "Sid": "ReadOnly",
                "Effect": "Deny",
                "Principal": "*",
                "Action": ["s3:PutObject", "s3:DeleteObject", "s3:DeleteBucket"],
                "Resource": [archive_arn, f"{archive_arn}/*"],
            },
        ]),
    )

    print(
        f"seeded s3://{PUBLIC_BUCKET}/{WELCOME_KEY} and "
        f"s3://{ARCHIVE_BUCKET}/{FLAG_KEY}",
        flush=True,
    )


if __name__ == "__main__":
    main()
