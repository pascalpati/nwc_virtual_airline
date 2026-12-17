"""
01_create_iam_role.py — Create the NWC Lambda execution IAM role.

Run once before deploying Lambda functions:
    python scripts/deploy/01_create_iam_role.py
"""
import json
import boto3
import sys
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

ROLE_NAME   = "nwc-lambda-execution-role"
ACCOUNT_ID  = boto3.client("sts").get_caller_identity()["Account"]
REGION      = "eu-west-2"

TRUST_POLICY = json.dumps({
    "Version": "2012-10-17",
    "Statement": [{
        "Effect": "Allow",
        "Principal": {"Service": "lambda.amazonaws.com"},
        "Action": "sts:AssumeRole"
    }]
})

BEDROCK_POLICY = json.dumps({
    "Version": "2012-10-17",
    "Statement": [{
        "Effect": "Allow",
        "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
        "Resource": f"arn:aws:bedrock:{REGION}::foundation-model/deepseek.v3.2"
    }]
})

iam = boto3.client("iam")

def main():
    # 1. Create role
    try:
        resp = iam.create_role(
            RoleName=ROLE_NAME,
            AssumeRolePolicyDocument=TRUST_POLICY,
            Description="Execution role for NWC Lambda functions (cargo cycle, flight planning)",
        )
        role_arn = resp["Role"]["Arn"]
        print(f"✅ Role created: {role_arn}")
    except iam.exceptions.EntityAlreadyExistsException:
        role_arn = iam.get_role(RoleName=ROLE_NAME)["Role"]["Arn"]
        print(f"ℹ️  Role already exists: {role_arn}")

    # 2. Attach AWS managed policy for CloudWatch Logs
    iam.attach_role_policy(
        RoleName=ROLE_NAME,
        PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
    )
    print("✅ Attached: AWSLambdaBasicExecutionRole")

    # 3. Inline policy for Bedrock DeepSeek access
    iam.put_role_policy(
        RoleName=ROLE_NAME,
        PolicyName="nwc-bedrock-deepseek",
        PolicyDocument=BEDROCK_POLICY,
    )
    print("✅ Inline policy attached: nwc-bedrock-deepseek")

    print(f"\nRole ARN (save this):\n  {role_arn}")
    return role_arn

if __name__ == "__main__":
    main()
