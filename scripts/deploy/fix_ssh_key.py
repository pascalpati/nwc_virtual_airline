#!/usr/bin/env python3
"""
Check and list EC2 key pairs
"""

import os
from pathlib import Path
import boto3

from dotenv import load_dotenv

# AWS credentials come from the project .env (never hardcode them here)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
os.environ.setdefault('AWS_DEFAULT_REGION', os.environ.get('AWS_REGION', 'eu-west-2'))

ec2 = boto3.client('ec2', region_name='eu-west-2')

print("Listing all EC2 Key Pairs in eu-west-2:")
print()

response = ec2.describe_key_pairs()

for key in response['KeyPairs']:
    print(f"Key Name: {key['KeyName']}")
    print(f"  Fingerprint: {key['KeyFingerprint']}")
    print()

print("=" * 60)
print()
print("Current issue:")
print("  The 'nwc-ec2-deploy-key' key pair exists in AWS")
print("  But it's not in the EC2 instance's authorized_keys")
print()
print("Solution: Use EC2 Systems Manager Session Manager")
print("or AWS EC2 Instance Connect (no SSH key needed)")
