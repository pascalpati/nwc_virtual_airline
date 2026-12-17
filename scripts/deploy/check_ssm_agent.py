#!/usr/bin/env python3
"""
Check if SSM agent is running on EC2
"""

import os
from pathlib import Path
import boto3

from dotenv import load_dotenv

# AWS credentials come from the project .env (never hardcode them here)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
os.environ.setdefault('AWS_DEFAULT_REGION', os.environ.get('AWS_REGION', 'eu-west-2'))

ssm = boto3.client('ssm', region_name='eu-west-2')

instance_id = 'i-0b4388b3b0cc3d0a2'

print("Checking SSM agent status...")
print()

try:
    # Get instance information
    response = ssm.describe_instance_information(
        Filters=[
            {
                'Key': 'InstanceIds',
                'Values': [instance_id]
            }
        ]
    )
    
    if response['InstanceInformationList']:
        instance = response['InstanceInformationList'][0]
        print(f"Instance ID: {instance['InstanceId']}")
        print(f"Ping Status: {instance['PingStatus']}")
        print(f"Agent Version: {instance.get('AgentVersion', 'Unknown')}")
        print()
        
        if instance['PingStatus'] == 'Online':
            print("✅ SSM Agent is ONLINE and ready!")
            print()
            print("You can now run:")
            print("  .venv\\Scripts\\python scripts/deploy/deploy_via_ssm.py")
        else:
            print(f"⚠️  SSM Agent status: {instance['PingStatus']}")
            print("Waiting for agent to come online...")
    else:
        print("❌ Instance not found in SSM")
        print()
        print("Possible reasons:")
        print("  1. IAM role not yet attached (wait 2-3 minutes)")
        print("  2. SSM agent not running on EC2")
        print("  3. Instance doesn't have internet access")
        print()
        print("Alternative: Use EC2 Instance Connect in AWS Console")
        
except Exception as e:
    print(f"❌ Error: {e}")
