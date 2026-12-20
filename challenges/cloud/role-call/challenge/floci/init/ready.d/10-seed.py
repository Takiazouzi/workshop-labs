#!/usr/bin/env python3
"""Seed the Role Call challenge."""

import json
import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

ENDPOINT = "http://127.0.0.1:4566"

PUBLIC_BUCKET = "role-call"
HANDOFF_KEY = "handoff.txt"

PRIVATE_BUCKET = "role-call-vault"
FLAG_KEY = "flag.txt"

USER_NAME = "contractor"
ROLE_NAME = "role-call-reader"

HANDOFF = """\
Contractor handoff

The previous contractor left this temporary account behind. It cannot read
the vault directly, but it can look up one role and assume it.

The role is named `{role}`. Look it up to get its ARN, then assume it.

The vault bucket is `{bucket}` and the object is `{key}`.

AWS_ACCESS_KEY_ID     = {access_key}
AWS_SECRET_ACCESS_KEY = {secret_key}
"""

DECOYS = {
    "notes/old-handoff.txt": "This account was rotated. Ignore it.\n",
    "notes/contact.txt": "Facilities desk, extension 4102.\n",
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


def iam_client():
    return boto3.client(
        "iam",
        endpoint_url=ENDPOINT,
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
        config=Config(
            signature_version="v4",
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


def issue_credentials(iam):
    try:
        iam.create_user(UserName=USER_NAME)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code", "") != "EntityAlreadyExists":
            raise

    for key in iam.list_access_keys(UserName=USER_NAME)["AccessKeyMetadata"]:
        iam.delete_access_key(UserName=USER_NAME, AccessKeyId=key["AccessKeyId"])

    created = iam.create_access_key(UserName=USER_NAME)["AccessKey"]
    return created["AccessKeyId"], created["SecretAccessKey"]


def trust_policy(principal_arn: str) -> str:
    return doc([{
        "Effect": "Allow",
        "Principal": {"AWS": principal_arn},
        "Action": "sts:AssumeRole",
    }])


def main() -> None:
    flag = os.environ.get("FLAG") or os.environ.get("RCTF_FLAG")
    if not flag:
        raise SystemExit("FLAG is not set")

    account = os.environ.get("FLOCI_DEFAULT_ACCOUNT_ID", "000000000000")
    user_arn = f"arn:aws:iam::{account}:user/{USER_NAME}"
    role_arn = f"arn:aws:iam::{account}:role/{ROLE_NAME}"

    s3 = s3_client()
    iam = iam_client()

    access_key, secret_key = issue_credentials(iam)

    # The contractor can inspect one role and assume it. There is no direct
    # path to the vault from the user itself.
    iam.put_user_policy(
        UserName=USER_NAME,
        PolicyName="ContractorLimited",
        PolicyDocument=doc([
            {
                "Effect": "Allow",
                "Action": "iam:GetRole",
                "Resource": role_arn,
            },
            {
                "Effect": "Allow",
                "Action": "sts:AssumeRole",
                "Resource": role_arn,
            },
        ]),
    )

    try:
        iam.create_role(
            RoleName=ROLE_NAME,
            AssumeRolePolicyDocument=trust_policy(user_arn),
            Description="Role that can read the vault object",
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code", "") != "EntityAlreadyExists":
            raise

    iam.put_role_policy(
        RoleName=ROLE_NAME,
        PolicyName="ReadVault",
        PolicyDocument=doc([{
            "Effect": "Allow",
            "Action": "s3:GetObject",
            "Resource": f"arn:aws:s3:::{PRIVATE_BUCKET}/{FLAG_KEY}",
        }]),
    )

    ensure_bucket(s3, PUBLIC_BUCKET)
    s3.put_object(
        Bucket=PUBLIC_BUCKET,
        Key=HANDOFF_KEY,
        Body=HANDOFF.format(
            role=ROLE_NAME,
            bucket=PRIVATE_BUCKET,
            key=FLAG_KEY,
            access_key=access_key,
            secret_key=secret_key,
        ).encode(),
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

    # Seed the vault before locking it down. Only the role policy grants
    # GetObject; this bucket policy blocks listing and every write.
    ensure_bucket(s3, PRIVATE_BUCKET)
    s3.put_object(
        Bucket=PRIVATE_BUCKET,
        Key=FLAG_KEY,
        Body=flag.encode(),
        ContentType="text/plain; charset=utf-8",
    )

    vault_arn = f"arn:aws:s3:::{PRIVATE_BUCKET}"
    clear_public_access_block(s3, PRIVATE_BUCKET)
    s3.put_bucket_policy(
        Bucket=PRIVATE_BUCKET,
        Policy=doc([
            {
                "Sid": "NoListing",
                "Effect": "Deny",
                "Principal": "*",
                "Action": "s3:ListBucket",
                "Resource": vault_arn,
            },
            {
                "Sid": "ReadOnly",
                "Effect": "Deny",
                "Principal": "*",
                "Action": ["s3:PutObject", "s3:DeleteObject", "s3:DeleteBucket"],
                "Resource": [vault_arn, f"{vault_arn}/*"],
            },
        ]),
    )

    print(
        f"seeded s3://{PUBLIC_BUCKET}/{HANDOFF_KEY}, role {ROLE_NAME}, "
        f"and s3://{PRIVATE_BUCKET}/{FLAG_KEY}",
        flush=True,
    )


if __name__ == "__main__":
    main()
