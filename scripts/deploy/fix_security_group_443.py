#!/usr/bin/env python3
"""
Add port 443 (HTTPS) to EC2 security group
"""

import os
from pathlib import Path
import boto3

from dotenv import load_dotenv

# AWS credentials come from the project .env (never hardcode them here)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
os.environ.setdefault('AWS_DEFAULT_REGION', os.environ.get('AWS_REGION', 'eu-west-2'))

ec2 = boto3.client('ec2', region_name='eu-west-2')

instance_id = 'i-072938a6ad9688937'

print("=" * 70)
print("Adding port 443 (HTTPS) to EC2 Security Group")
print("=" * 70)
print()

# Get instance details
response = ec2.describe_instances(InstanceIds=[instance_id])
instance = response['Reservations'][0]['Instances'][0]
sg_id = instance['SecurityGroups'][0]['GroupId']

print(f"Instance: {instance_id}")
print(f"Security Group: {sg_id}")
print()

# Check current rules
print("Current inbound rules:")
sg_response = ec2.describe_security_groups(GroupIds=[sg_id])
sg = sg_response['SecurityGroups'][0]

for rule in sg['IpPermissions']:
    from_port = rule.get('FromPort', 'N/A')
    to_port = rule.get('ToPort', 'N/A')
    protocol = rule.get('IpProtocol', 'N/A')
    print(f"  {protocol}: {from_port}-{to_port}")

print()

# Add port 443 if not already present
port_443_exists = any(
    rule.get('FromPort') == 443 and rule.get('ToPort') == 443
    for rule in sg['IpPermissions']
)

if port_443_exists:
    print("✅ Port 443 already open")
else:
    print("Adding port 443...")
    try:
        ec2.authorize_security_group_ingress(
            GroupId=sg_id,
            IpPermissions=[
                {
                    'IpProtocol': 'tcp',
                    'FromPort': 443,
                    'ToPort': 443,
                    'IpRanges': [{'CidrIp': '0.0.0.0/0', 'Description': 'HTTPS from anywhere'}]
                }
            ]
        )
        print("✅ Port 443 added to security group")
    except Exception as e:
        print(f"Error: {e}")

print()
print("=" * 70)
print("Testing HTTPS connectivity from external IP...")
print("=" * 70)
print()

import subprocess
ip = '18.175.59.15'
print(f"Testing: curl -k https://{ip}/api/health")
result = subprocess.run([
    'curl', '-k', '-s', '-m', '5',
    f'https://{ip}/api/health'
], capture_output=True, text=True)

if result.returncode == 0:
    print("✅ HTTPS is accessible!")
    print(f"Response: {result.stdout}")
else:
    print(f"⏳ Still connecting... {result.stderr}")

print()
print("Cloudflare should now be able to reach your origin server on port 443!")
