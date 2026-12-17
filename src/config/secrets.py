"""
secrets.py — Unified secrets loader for Virtual Airline.

Strategy:
  - APP_ENV=development  → load from .env file via python-dotenv
  - APP_ENV=production   → load from AWS Secrets Manager (single JSON secret)
  - APP_ENV=staging      → load from AWS SSM Parameter Store (individual params)

Usage:
    from src.config.secrets import secrets
    key = secrets.ANTHROPIC_API_KEY
"""

import json
import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv


@dataclass(frozen=True)
class SecretsConfig:
    # Neo4j AuraDB Free
    NEO4J_URI: str
    NEO4J_USER: str
    NEO4J_PASSWORD: str
    NEO4J_DATABASE: str
    NEO4J_QUERY_API: str

    # AWS Bedrock
    BEDROCK_REGION: str
    BEDROCK_MODEL_ID: str

    # Navigraph / SimBrief — OAuth2 Device Flow
    # client_id and client_secret are permanent; refresh_token is written by
    # scripts/_navigraph_device_auth.py after the first interactive login.
    NAVIGRAPH_CLIENT_ID: str
    NAVIGRAPH_CLIENT_SECRET: str
    NAVIGRAPH_REFRESH_TOKEN: str  # empty until device auth has been run

    # NewSky Airline Manager (API key is already tied to your airline account)
    NEWSKY_API_KEY: str
    NEWSKY_API_BASE_URL: str

    # Weather — OpenWeatherMap (live monitoring)
    # SimBrief OFP embeds pre-flight weather; OWM handles continuous polling.
    OPENWEATHERMAP_API_KEY: str

    # AWS
    AWS_ACCESS_KEY_ID: str
    AWS_SECRET_ACCESS_KEY: str
    AWS_REGION: str
    AWS_S3_BUCKET: str
    AWS_DYNAMODB_TABLE: str
    AWS_SNS_TOPIC_MAINTENANCE: str
    AWS_SNS_TOPIC_CREW: str
    AWS_SES_SENDER_EMAIL: str


def _load_from_env() -> SecretsConfig:
    """Load secrets from .env file (development)."""
    load_dotenv()
    return SecretsConfig(
        NEO4J_URI=os.environ["NEO4J_URI"],
        NEO4J_USER=os.environ["NEO4J_USER"],
        NEO4J_PASSWORD=os.environ["NEO4J_PASSWORD"],
        NEO4J_DATABASE=os.environ.get("NEO4J_DATABASE", "neo4j"),
        NEO4J_QUERY_API=os.environ.get("NEO4J_QUERY_API", ""),
        BEDROCK_REGION=os.environ.get("BEDROCK_REGION", "eu-west-2"),
        BEDROCK_MODEL_ID=os.environ.get("BEDROCK_MODEL_ID", "deepseek.v3.2"),
        NAVIGRAPH_CLIENT_ID=os.environ.get("NAVIGRAPH_CLIENT_ID", ""),
        NAVIGRAPH_CLIENT_SECRET=os.environ.get("NAVIGRAPH_CLIENT_SECRET", ""),
        NAVIGRAPH_REFRESH_TOKEN=os.environ.get("NAVIGRAPH_REFRESH_TOKEN", ""),
        NEWSKY_API_KEY=os.environ.get("NEWSKY_API_KEY", ""),
        NEWSKY_API_BASE_URL=os.environ.get("NEWSKY_API_BASE_URL", "https://newsky.app/api/airline"),
        OPENWEATHERMAP_API_KEY=os.environ.get("OPENWEATHERMAP_API_KEY", ""),
        AWS_ACCESS_KEY_ID=os.environ.get("AWS_ACCESS_KEY_ID", ""),
        AWS_SECRET_ACCESS_KEY=os.environ.get("AWS_SECRET_ACCESS_KEY", ""),
        AWS_REGION=os.environ.get("AWS_REGION", "eu-west-2"),
        AWS_S3_BUCKET=os.environ.get("AWS_S3_BUCKET", "virtual-airline-data"),
        AWS_DYNAMODB_TABLE=os.environ.get("AWS_DYNAMODB_TABLE", "virtual-airline-sessions"),
        AWS_SNS_TOPIC_MAINTENANCE=os.environ.get("AWS_SNS_TOPIC_MAINTENANCE", ""),
        AWS_SNS_TOPIC_CREW=os.environ.get("AWS_SNS_TOPIC_CREW", ""),
        AWS_SES_SENDER_EMAIL=os.environ.get("AWS_SES_SENDER_EMAIL", ""),
    )


def _load_from_aws_secrets_manager() -> SecretsConfig:
    """Load secrets from AWS Secrets Manager (production).
    All secrets are stored as a single JSON object under AWS_SECRET_NAME.
    """
    import boto3

    secret_name = os.environ["AWS_SECRET_NAME"]
    region = os.environ.get("AWS_REGION", "eu-west-2")

    client = boto3.client("secretsmanager", region_name=region)
    response = client.get_secret_value(SecretId=secret_name)
    data = json.loads(response["SecretString"])

    return SecretsConfig(**data)


def _load_from_ssm() -> SecretsConfig:
    """Load secrets from AWS SSM Parameter Store (staging).
    Each secret is stored as a SecureString under /virtual-airline/<name>.
    """
    import boto3

    ssm = boto3.client("ssm", region_name=os.environ.get("AWS_REGION", "eu-west-2"))

    def get(name: str, default: str = "") -> str:
        try:
            resp = ssm.get_parameter(Name=f"/virtual-airline/{name}", WithDecryption=True)
            return resp["Parameter"]["Value"]
        except ssm.exceptions.ParameterNotFound:
            return default

    return SecretsConfig(
        NEO4J_URI=get("NEO4J_URI"),
        NEO4J_USER=get("NEO4J_USER"),
        NEO4J_PASSWORD=get("NEO4J_PASSWORD"),
        NEO4J_DATABASE=get("NEO4J_DATABASE", "neo4j"),
        NEO4J_QUERY_API=get("NEO4J_QUERY_API", ""),
        BEDROCK_REGION=get("BEDROCK_REGION", "eu-west-2"),
        BEDROCK_MODEL_ID=get("BEDROCK_MODEL_ID", "deepseek.v3.2"),
        NAVIGRAPH_CLIENT_ID=get("NAVIGRAPH_CLIENT_ID"),
        NAVIGRAPH_CLIENT_SECRET=get("NAVIGRAPH_CLIENT_SECRET"),
        NAVIGRAPH_REFRESH_TOKEN=get("NAVIGRAPH_REFRESH_TOKEN"),
        NEWSKY_API_KEY=get("NEWSKY_API_KEY"),
        NEWSKY_API_BASE_URL=get("NEWSKY_API_BASE_URL", "https://newsky.app/api/airline"),
        OPENWEATHERMAP_API_KEY=get("OPENWEATHERMAP_API_KEY"),
        AWS_ACCESS_KEY_ID=get("AWS_ACCESS_KEY_ID"),
        AWS_SECRET_ACCESS_KEY=get("AWS_SECRET_ACCESS_KEY"),
        AWS_REGION=get("AWS_REGION", "eu-west-2"),
        AWS_S3_BUCKET=get("AWS_S3_BUCKET", "virtual-airline-data"),
        AWS_DYNAMODB_TABLE=get("AWS_DYNAMODB_TABLE", "virtual-airline-sessions"),
        AWS_SNS_TOPIC_MAINTENANCE=get("AWS_SNS_TOPIC_MAINTENANCE"),
        AWS_SNS_TOPIC_CREW=get("AWS_SNS_TOPIC_CREW"),
        AWS_SES_SENDER_EMAIL=get("AWS_SES_SENDER_EMAIL"),
    )


@lru_cache(maxsize=1)
def _load_secrets() -> SecretsConfig:
    env = os.environ.get("APP_ENV", "development")
    if env == "production":
        return _load_from_aws_secrets_manager()
    elif env == "staging":
        return _load_from_ssm()
    else:
        return _load_from_env()


# Singleton — import and use directly:  from src.config.secrets import secrets
secrets: SecretsConfig = _load_secrets()
