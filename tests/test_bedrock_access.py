"""
test_bedrock_access.py
Verifies connectivity and authentication to AWS Bedrock (DeepSeek V3.2).
Run: python tests/test_bedrock_access.py
 or: pytest tests/test_bedrock_access.py -v
"""

import os
import boto3
from dotenv import load_dotenv

load_dotenv()

REGION    = os.getenv("BEDROCK_REGION", "eu-west-2")
MODEL_ID  = os.getenv("BEDROCK_MODEL_ID", "deepseek.v3.2")


def _client():
    return boto3.client(
        "bedrock-runtime",
        region_name=REGION,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_aws_credentials_loaded():
    """AWS credentials must be present in .env."""
    assert os.getenv("AWS_ACCESS_KEY_ID"), "AWS_ACCESS_KEY_ID missing from .env"
    assert os.getenv("AWS_SECRET_ACCESS_KEY"), "AWS_SECRET_ACCESS_KEY missing from .env"
    print(f"\n  Access key loaded: {os.getenv('AWS_ACCESS_KEY_ID')[:8]}...")
    print(f"  Region: {REGION}")


def test_bedrock_model():
    """Invoke DeepSeek V3.2 via Bedrock — minimal prompt."""
    client = _client()
    resp = client.converse(
        modelId=MODEL_ID,
        messages=[{"role": "user", "content": [{"text": "Reply with one word: Hello"}]}],
        inferenceConfig={"maxTokens": 10, "temperature": 0},
    )
    reply = resp["output"]["message"]["content"][0]["text"].strip()
    usage = resp["usage"]
    print(f"\n  Model  : {MODEL_ID}")
    print(f"  Reply  : {reply}")
    print(f"  Tokens : {usage['inputTokens']} in / {usage['outputTokens']} out")
    assert len(reply) > 0, "Empty response from model"


# ---------------------------------------------------------------------------
# Standalone runner
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    tests = [test_aws_credentials_loaded, test_bedrock_model]
    passed, failed = 0, 0
    for t in tests:
        try:
            t()
            print(f"  [PASS] {t.__name__}")
            passed += 1
        except Exception as e:
            print(f"  [FAIL] {t.__name__}: {e}")
            failed += 1
    print(f"\nResults: {passed} passed, {failed} failed")
