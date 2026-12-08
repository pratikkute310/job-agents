"""Small AWS helpers. Clients use the ambient region (AWS_REGION in Lambda)."""

from functools import cache
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import boto3
from botocore.exceptions import ClientError


def read_text(uri: str) -> str:
    """Read a UTF-8 file (with or without the BOM Excel adds) from a local path or `s3://bucket/key`.

    A missing file raises FileNotFoundError in both cases.
    """
    if uri.startswith("s3://"):
        parsed = urlparse(uri)
        try:
            body = boto3.client("s3").get_object(Bucket=parsed.netloc, Key=parsed.path.lstrip("/"))
        except ClientError as error:
            if error.response["Error"]["Code"] == "NoSuchKey":
                raise FileNotFoundError(uri) from error  # same error as a missing local file
            raise
        data: bytes = body["Body"].read()
        return data.decode("utf-8-sig")
    return Path(uri).read_text(encoding="utf-8-sig")


@cache
def get_param(name: str) -> str:
    """A decrypted SSM parameter, cached for the life of the (warm) Lambda container."""
    response = boto3.client("ssm").get_parameter(Name=name, WithDecryption=True)
    value: str = response["Parameter"]["Value"]
    return value


def dynamo_table(name: str) -> Any:
    """A DynamoDB table resource (boto3 is untyped here, hence Any)."""
    return boto3.resource("dynamodb").Table(name)


def sqs_client() -> Any:
    """An SQS client (boto3 is untyped here, hence Any)."""
    return boto3.client("sqs")
