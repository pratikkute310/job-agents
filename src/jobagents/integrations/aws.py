"""Small AWS helpers. Clients use the ambient region (AWS_REGION in Lambda)."""

from functools import cache
from pathlib import Path
from urllib.parse import urlparse

import boto3


def read_text(uri: str) -> str:
    """Read a UTF-8 file from a local path or an `s3://bucket/key` URI."""
    if uri.startswith("s3://"):
        parsed = urlparse(uri)
        body = boto3.client("s3").get_object(Bucket=parsed.netloc, Key=parsed.path.lstrip("/"))
        data: bytes = body["Body"].read()
        return data.decode("utf-8")
    return Path(uri).read_text(encoding="utf-8")


@cache
def get_param(name: str) -> str:
    """A decrypted SSM parameter, cached for the life of the (warm) Lambda container."""
    response = boto3.client("ssm").get_parameter(Name=name, WithDecryption=True)
    value: str = response["Parameter"]["Value"]
    return value
