#!/usr/bin/env python3
"""Get EC2 instance info for deployment"""

import os
from pathlib import Path
import boto3

from dotenv import load_dotenv

# AWS credentials come from the project .env (never hardcode them here)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
os.environ.setdefault('AWS_DEFAULT_REGION', os.environ.get('AWS_REGION', 'eu-west-2'))

ec2 = boto3.client('ec2', region_name='eu-west-2')

# Get running instances
response = ec2.describe_instances(
    Filters=[{'Name': 'instance-state-name', 'Values': ['running']}]
)

print("╔════════════════════════════════════════════════════════════════╗")
print("║              EC2 Instance Information (13.40.52.75)            ║")
print("╚════════════════════════════════════════════════════════════════╝")
print()

for reservation in response['Reservations']:
    for instance in reservation['Instances']:
        ip = instance.get('PublicIpAddress', '')
        if ip == '13.40.52.75':
            instance_id = instance['InstanceId']
            dns_name = instance.get('PublicDnsName', 'N/A')
            state = instance.get('State', {}).get('Name', 'N/A')
            
            print(f"Instance ID:     {instance_id}")
            print(f"Public IP:       {ip}")
            print(f"Public DNS:      {dns_name}")
            print(f"State:           {state}")
            print()
            
            # Check IAM instance profile
            iam_profile = instance.get('IamInstanceProfile')
            if iam_profile:
                print(f"IAM Role:        {iam_profile.get('Arn', 'N/A')}")
            else:
                print("⚠️  WARNING: No IAM instance profile attached")
                print("   SSM may not work without IAM role with SSM permissions")
            
            print()
            print("Use Instance ID for AWS SSM deployments:")
            print(f"  {instance_id}")
            print()
            break
