#!/usr/bin/env python3
"""
Authorize SSH key on EC2 using EC2 User Data
"""

import os
import boto3
from pathlib import Path

from dotenv import load_dotenv

# AWS credentials come from the project .env (never hardcode them here)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
os.environ.setdefault('AWS_DEFAULT_REGION', os.environ.get('AWS_REGION', 'eu-west-2'))

# Read the public key
key_path = Path('nwc-ec2-deploy-key.pem')

# Get the private key
with open(key_path, 'r') as f:
    private_key = f.read()

# Extract public key from private key
print("Extracting public key from private key...")

import subprocess
result = subprocess.run(
    ['ssh-keygen', '-y', '-f', str(key_path)],
    capture_output=True,
    text=True
)

if result.returncode != 0:
    print(f"Error extracting public key: {result.stderr}")
    print("\nInstall openssh-client to extract public key from .pem file")
    print("Or manually add the public key to EC2 authorized_keys")
    exit(1)

public_key = result.stdout.strip()

print(f"Public key extracted")
print(f"Key fingerprint: {public_key[:50]}...")
print()

# Create SSH command to add key to authorized_keys
# This would need to be run via SSM or EC2 User Data

print("To authorize this key on EC2, run:")
print()
print(f"ssh -i nwc-ec2-deploy-key.pem ec2-user@13.40.52.75 << 'EOF'")
print(f"echo '{public_key}' >> ~/.ssh/authorized_keys")
print(f"chmod 600 ~/.ssh/authorized_keys")
print(f"EOF")
print()

# Try using EC2 Systems Manager to run the command
print("Attempting to authorize via EC2 Systems Manager...")

ec2 = boto3.client('ec2', region_name='eu-west-2')
ssm = boto3.client('ssm', region_name='eu-west-2')

# Get instance
response = ec2.describe_instances(InstanceIds=['i-0b4388b3b0cc3d0a2'])
instance = response['Reservations'][0]['Instances'][0]

instance_id = instance['InstanceId']
print(f"Instance ID: {instance_id}")

# Check if SSM is available
iam_profile = instance.get('IamInstanceProfile')
if not iam_profile:
    print("⚠️  Instance does not have an IAM role for SSM")
    print("SSM deployment will not work")
else:
    print(f"IAM Role: {iam_profile}")
    
print()
print("Run the manual SSH command above if SSM is not available")
