import boto3
from moto import mock_aws

from jobagents.integrations.aws import get_param


@mock_aws
def test_get_param_decrypts_secure_strings_and_caches_per_name():
    get_param.cache_clear()
    ssm = boto3.client("ssm", region_name="ap-south-1")
    ssm.put_parameter(Name="/t/token", Value="secret-1", Type="SecureString")
    assert get_param("/t/token") == "secret-1"

    # A warm Lambda keeps the first value instead of calling SSM on every invocation.
    ssm.put_parameter(Name="/t/token", Value="secret-2", Type="SecureString", Overwrite=True)
    assert get_param("/t/token") == "secret-1"
