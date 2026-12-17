"""
03_deploy_lambdas.py — Create or update NWC Lambda functions.

Run after 01_create_iam_role.py and 02_build_package.py:
    python scripts/deploy/03_deploy_lambdas.py
"""
import sys, time
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

import boto3, os
from pathlib import Path

REGION   = os.getenv("BEDROCK_REGION", "eu-west-2")
ZIP_PATH = Path(__file__).resolve().parents[2] / "build" / "lambda.zip"
ROLE_ARN = f"arn:aws:iam::{boto3.client('sts').get_caller_identity()['Account']}:role/nwc-lambda-execution-role"

ENV_VARS = {
    "NEO4J_URI":        os.getenv("NEO4J_URI", ""),
    "NEO4J_USER":       os.getenv("NEO4J_USER", ""),
    "NEO4J_PASSWORD":   os.getenv("NEO4J_PASSWORD", ""),
    "NEO4J_DATABASE":   os.getenv("NEO4J_DATABASE", "neo4j"),
    "BEDROCK_REGION":   REGION,
    "BEDROCK_MODEL_ID": os.getenv("BEDROCK_MODEL_ID", "deepseek.v3.2"),
    "APP_ENV":          "lambda",   # uses _load_from_env() → reads os.environ directly
}

# MCP_URL is only needed for the agent Lambda — set after EC2 is running
MCP_URL = os.getenv("MCP_URL", "")

FUNCTIONS = [
    {
        "name":        "nwc-cargo-cycle",
        "handler":     "src.lambda.cargo_cycle_handler.handler",
        "description": "NWC 6-hour cargo job generation cycle (rule-based, no LLM)",
        "timeout":     300,
        "memory":      512,
        "extra_env":   {},
    },
    {
        "name":        "nwc-job-expiry",
        "handler":     "src.lambda.expiry_handler.handler",
        "description": "NWC daily cargo job expiry and purge",
        "timeout":     60,
        "memory":      256,
        "extra_env":   {},
    },
    {
        "name":        "nwc-cargo-agent",
        "handler":     "src.lambda.cargo_agent_handler.handler",
        "description": "NWC LLM-driven cargo agent (DeepSeek + MCP on EC2)",
        "timeout":     300,   # 5 min — one region per invocation fits comfortably
        "memory":      512,
        "extra_env":   {"MCP_URL": MCP_URL},
    },
    {
        "name":        "nwc-flight-agent",
        "handler":     "src.lambda.flight_agent_handler.handler",
        "description": "NWC LLM-driven flight planning agent (DeepSeek + MCP on EC2)",
        "timeout":     300,   # 5 min — one region per invocation fits comfortably
        "memory":      512,
        "extra_env":   {"MCP_URL": MCP_URL},
    },
]

lmb = boto3.client("lambda", region_name=REGION)
zip_bytes = ZIP_PATH.read_bytes()


def deploy(fn: dict):
    name    = fn["name"]
    env     = {**ENV_VARS, **fn.get("extra_env", {})}
    try:
        lmb.get_function(FunctionName=name)
        exists = True
    except lmb.exceptions.ResourceNotFoundException:
        exists = False

    if exists:
        lmb.update_function_code(FunctionName=name, ZipFile=zip_bytes)
        time.sleep(3)
        lmb.update_function_configuration(
            FunctionName=name,
            Handler=fn["handler"],
            Timeout=fn["timeout"],
            MemorySize=fn["memory"],
            Environment={"Variables": env},
        )
        print(f"✅ Updated : {name}")
    else:
        lmb.create_function(
            FunctionName=name,
            Runtime="python3.12",
            Role=ROLE_ARN,
            Handler=fn["handler"],
            Code={"ZipFile": zip_bytes},
            Description=fn["description"],
            Timeout=fn["timeout"],
            MemorySize=fn["memory"],
            Environment={"Variables": env},
        )
        print(f"✅ Created : {name}")


if __name__ == "__main__":
    print(f"Deploying to region: {REGION}\n")
    for fn in FUNCTIONS:
        deploy(fn)
    print("\nAll functions deployed.")
