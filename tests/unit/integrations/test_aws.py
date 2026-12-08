import boto3
import pytest
from moto import mock_aws

from jobagents.integrations.aws import get_param, read_text


@mock_aws
def test_get_param_decrypts_secure_strings_and_caches_per_name():
    get_param.cache_clear()
    ssm = boto3.client("ssm", region_name="ap-south-1")
    ssm.put_parameter(Name="/t/token", Value="secret-1", Type="SecureString")
    assert get_param("/t/token") == "secret-1"

    # A warm Lambda keeps the first value instead of calling SSM on every invocation.
    ssm.put_parameter(Name="/t/token", Value="secret-2", Type="SecureString", Overwrite=True)
    assert get_param("/t/token") == "secret-1"


@mock_aws
def test_read_text_of_a_missing_s3_file_is_file_not_found():
    boto3.client("s3").create_bucket(
        Bucket="cfg", CreateBucketConfiguration={"LocationConstraint": "ap-south-1"}
    )
    with pytest.raises(FileNotFoundError):
        read_text("s3://cfg/config/companies.csv")
