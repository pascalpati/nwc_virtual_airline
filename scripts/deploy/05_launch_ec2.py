"""
05_launch_ec2.py — Launch a t2.micro EC2 instance to host the NWC MCP server.

Creates:
  - A key pair  → scripts/deploy/nwc-ec2.pem  (keep private, never commit)
  - A security group allowing SSH (22) and MCP (8000)
  - A t2.micro instance running Amazon Linux 2023
  - scripts/deploy/ec2_config.json with IP + instance ID for later scripts

Run once:
    python scripts/deploy/05_launch_ec2.py
"""
import boto3, json, os, sys, time
from pathlib import Path

sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

REGION    = os.getenv("BEDROCK_REGION", "eu-west-2")
KEY_NAME  = "nwc-ec2-key"
KEY_FILE  = Path(__file__).parent / "nwc-ec2.pem"
SG_NAME   = "nwc-mcp-server-sg"
CFG_FILE  = Path(__file__).parent / "ec2_config.json"

ec2 = boto3.client("ec2", region_name=REGION)


def get_latest_al2023_ami() -> str:
    resp = ec2.describe_images(
        Owners=["amazon"],
        Filters=[
            {"Name": "name",                "Values": ["al2023-ami-*-x86_64"]},
            {"Name": "state",               "Values": ["available"]},
            {"Name": "architecture",        "Values": ["x86_64"]},
            {"Name": "virtualization-type", "Values": ["hvm"]},
        ],
    )
    images = sorted(resp["Images"], key=lambda x: x["CreationDate"], reverse=True)
    return images[0]["ImageId"]


def create_key_pair() -> str:
    if KEY_FILE.exists():
        print(f"ℹ️  Key pair file already exists: {KEY_FILE}")
        return KEY_NAME
    try:
        kp = ec2.create_key_pair(KeyName=KEY_NAME, KeyType="rsa", KeyFormat="pem")
        KEY_FILE.write_text(kp["KeyMaterial"])
        # Windows: use icacls to restrict permissions (chmod is a no-op on Windows)
        import subprocess, platform
        if platform.system() == "Windows":
            import getpass
            user = subprocess.check_output("whoami", shell=True).decode().strip()
            subprocess.run(["icacls", str(KEY_FILE), "/inheritance:r", f"/grant:r", f"{user}:R"], check=True)
        else:
            KEY_FILE.chmod(0o400)
        print(f"✅ Key pair created → {KEY_FILE}")
    except ec2.exceptions.ClientError as e:
        if "InvalidKeyPair.Duplicate" in str(e):
            print(f"ℹ️  Key pair '{KEY_NAME}' already exists in AWS (no local .pem).")
        else:
            raise
    return KEY_NAME


def create_security_group() -> str:
    try:
        sg = ec2.create_security_group(
            GroupName=SG_NAME,
            Description="NWC MCP server - SSH + MCP port",
        )
        sg_id = sg["GroupId"]
        ec2.authorize_security_group_ingress(
            GroupId=sg_id,
            IpPermissions=[
                {"IpProtocol": "tcp", "FromPort": 22,   "ToPort": 22,   "IpRanges": [{"CidrIp": "0.0.0.0/0", "Description": "SSH"}]},
                {"IpProtocol": "tcp", "FromPort": 8000, "ToPort": 8000, "IpRanges": [{"CidrIp": "0.0.0.0/0", "Description": "MCP server"}]},
            ],
        )
        print(f"✅ Security group created: {sg_id}")
        return sg_id
    except Exception as e:
        if "InvalidGroup.Duplicate" in str(e):
            sgs = ec2.describe_security_groups(Filters=[{"Name": "group-name", "Values": [SG_NAME]}])
            sg_id = sgs["SecurityGroups"][0]["GroupId"]
            print(f"ℹ️  Security group already exists: {sg_id}")
            return sg_id
        raise


def get_free_tier_instance_type() -> str:
    resp = ec2.describe_instance_types(
        Filters=[{"Name": "free-tier-eligible", "Values": ["true"]}]
    )
    types = [i["InstanceType"] for i in resp["InstanceTypes"]]
    # Prefer t2.micro → t3.micro → whatever is available
    for preferred in ("t2.micro", "t3.micro"):
        if preferred in types:
            return preferred
    return types[0] if types else "t3.micro"


def launch_instance(ami_id: str, sg_id: str) -> dict:
    instance_type = get_free_tier_instance_type()
    print(f"Instance type: {instance_type} (free-tier eligible)")
    user_data = """#!/bin/bash
yum update -y
yum install -y python3 python3-pip
pip3 install neo4j python-dotenv fastmcp uvicorn mcp
mkdir -p /opt/nwc
chown ec2-user:ec2-user /opt/nwc
echo "Bootstrap complete" >> /var/log/nwc-setup.log
"""
    resp = ec2.run_instances(
        ImageId=ami_id,
        InstanceType=instance_type,
        KeyName=KEY_NAME,
        SecurityGroupIds=[sg_id],
        MinCount=1, MaxCount=1,
        UserData=user_data,
        TagSpecifications=[{"ResourceType": "instance", "Tags": [{"Key": "Name", "Value": "nwc-mcp-server"}]}],
    )
    instance = resp["Instances"][0]
    instance_id = instance["InstanceId"]
    print(f"✅ Instance launched: {instance_id} — waiting for public IP...")

    waiter = ec2.get_waiter("instance_running")
    waiter.wait(InstanceIds=[instance_id])
    desc = ec2.describe_instances(InstanceIds=[instance_id])
    public_ip = desc["Reservations"][0]["Instances"][0]["PublicIpAddress"]
    return {"instance_id": instance_id, "public_ip": public_ip, "region": REGION}


def main():
    ami_id = get_latest_al2023_ami()
    print(f"AMI: {ami_id}")
    create_key_pair()
    sg_id = create_security_group()
    cfg = launch_instance(ami_id, sg_id)
    CFG_FILE.write_text(json.dumps(cfg, indent=2))
    print(f"\n✅ EC2 ready — {cfg['public_ip']}")
    print(f"   Config saved → {CFG_FILE}")
    print(f"\nNext: python scripts/deploy/06_deploy_mcp_to_ec2.py")
    print(f"\nSSH:  ssh -i scripts/deploy/nwc-ec2.pem ec2-user@{cfg['public_ip']}")


if __name__ == "__main__":
    main()
