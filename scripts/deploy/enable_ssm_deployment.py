#!/usr/bin/env python3
"""
Enable SSM (Systems Manager) on EC2 instance
This allows running commands without SSH key
"""

import os
from pathlib import Path
import boto3

from dotenv import load_dotenv

# AWS credentials come from the project .env (never hardcode them here)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
os.environ.setdefault('AWS_DEFAULT_REGION', os.environ.get('AWS_REGION', 'eu-west-2'))

ec2 = boto3.client('ec2', region_name='eu-west-2')
iam = boto3.client('iam', region_name='eu-west-2')

instance_id = 'i-0b4388b3b0cc3d0a2'

print("Enabling Systems Manager (SSM) on EC2...")
print(f"Instance: {instance_id}")
print()

# Check current IAM role
response = ec2.describe_instances(InstanceIds=[instance_id])
instance = response['Reservations'][0]['Instances'][0]

iam_profile = instance.get('IamInstanceProfile')
if iam_profile:
    print(f"Current IAM Role: {iam_profile}")
    print("IAM role already attached")
else:
    print("No IAM role attached. Creating one...")
    
    # Create IAM role
    role_name = 'EC2-SSM-Role'
    
    try:
        # Check if role exists
        try:
            role_response = iam.get_role(RoleName=role_name)
            print(f"IAM role '{role_name}' already exists")
        except iam.exceptions.NoSuchEntityException:
            # Create new role
            print(f"Creating IAM role '{role_name}'...")
            
            trust_policy = {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {
                            "Service": "ec2.amazonaws.com"
                        },
                        "Action": "sts:AssumeRole"
                    }
                ]
            }
            
            iam.create_role(
                RoleName=role_name,
                AssumeRolePolicyDocument=str(trust_policy).replace("'", '"')
            )
            
            # Attach SSM policy
            iam.attach_role_policy(
                RoleName=role_name,
                PolicyArn='arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore'
            )
            
            print(f"✅ IAM role created with SSM permissions")
        
        # Create instance profile
        profile_name = 'EC2-SSM-Profile'
        try:
            iam.get_instance_profile(InstanceProfileName=profile_name)
            print(f"Instance profile '{profile_name}' already exists")
        except iam.exceptions.NoSuchEntityException:
            print(f"Creating instance profile...")
            iam.create_instance_profile(InstanceProfileName=profile_name)
            import time
            time.sleep(2)  # Wait for profile to be created
            iam.add_role_to_instance_profile(
                InstanceProfileName=profile_name,
                RoleName=role_name
            )
            time.sleep(2)  # Wait for association
            print(f"✅ Instance profile created")

        # Attach to instance
        print(f"Attaching IAM role to instance...")
        import time
        time.sleep(2)
        ec2.associate_iam_instance_profile(
            IamInstanceProfile={'Name': profile_name},
            InstanceId=instance_id
        )
        
        print(f"✅ IAM role attached to EC2 instance")
        print()
        print("Wait 2-3 minutes for SSM agent to register, then run:")
        print("  python scripts/deploy/deploy_via_ssm.py")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        print()
        print("Fallback: Use EC2 Instance Connect in AWS Console")
