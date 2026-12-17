#!/usr/bin/env python3
"""Update EC2 security group to allow Flask ports"""

import os
from pathlib import Path
import boto3

from dotenv import load_dotenv

# AWS credentials come from the project .env (never hardcode them here)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
os.environ.setdefault('AWS_DEFAULT_REGION', os.environ.get('AWS_REGION', 'eu-west-2'))

ec2 = boto3.client('ec2', region_name='eu-west-2')

sg_id = 'sg-0822c767ef28a63d7'

print("🔧 Updating Security Group for Flask...")
print(f"   Security Group ID: {sg_id}")
print()

ports = [80, 5000]

for port in ports:
    try:
        ec2.authorize_security_group_ingress(
            GroupId=sg_id,
            IpPermissions=[{
                'IpProtocol': 'tcp',
                'FromPort': port,
                'ToPort': port,
                'IpRanges': [{'CidrIp': '0.0.0.0/0', 'Description': f'Flask port {port}'}]
            }]
        )
        print(f"✅ Port {port}: Rule added")
    except ec2.exceptions.ClientError as e:
        if 'InvalidPermission.Duplicate' in str(e):
            print(f"ℹ️  Port {port}: Rule already exists")
        else:
            print(f"❌ Port {port}: {e}")
    except Exception as e:
        print(f"❌ Port {port}: {e}")

print()
print("✅ Security group updated!")
print()
print("Next steps:")
print("  1. SSH into EC2 (port 22 is open)")
print("  2. Run deployment commands")
print("  3. Flask will be accessible on port 80")
