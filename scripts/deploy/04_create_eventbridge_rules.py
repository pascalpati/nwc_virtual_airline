"""
04_create_eventbridge_rules.py — Create EventBridge rules for NWC.

Schedules:
  - nwc-cargo-cycle-schedule   : every 6 hours (00:00, 06:00, 12:00, 18:00 UTC)
  - nwc-job-expiry-schedule    : daily at 00:05 UTC
  - nwc-cargo-agent-schedule   : every 6 hours (00:02 UTC offset)
                                  5 targets → same Lambda, different region payload
                                  EventBridge fires all 5 asynchronously in parallel.
                                  (EventBridge allows at most 5 targets per rule, so
                                  the smaller regions share one target.)

Run:
    python scripts/deploy/04_create_eventbridge_rules.py
"""
import sys, json, os
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

import boto3

REGION     = os.getenv("BEDROCK_REGION", "eu-west-2")
ACCOUNT_ID = boto3.client("sts").get_caller_identity()["Account"]

events = boto3.client("events", region_name=REGION)
lmb    = boto3.client("lambda", region_name=REGION)

# ── Simple rules: one rule → one Lambda target ────────────────────────────────
SIMPLE_RULES = [
    {
        "name":        "nwc-cargo-cycle-schedule",
        "schedule":    "rate(3 days)",
        "description": "Trigger NWC cargo cycle every 3 days",
        "function":    "nwc-cargo-cycle",
    },
    {
        "name":        "nwc-job-expiry-schedule",
        "schedule":    "cron(5 0 * * ? *)",
        "description": "Trigger NWC daily job expiry at 00:05 UTC",
        "function":    "nwc-job-expiry",
    },
]

# ── Agent rule: one rule → 5 parallel regional Lambda targets ─────────────────
# EventBridge invokes Lambda asynchronously (InvocationType=Event) — all 5
# targets fire simultaneously.  Each target's "Input" completely replaces the
# event payload received by the Lambda, injecting the region to process.
AGENT_RULE = {
    "name":        "nwc-cargo-agent-schedule",
    "schedule":    "cron(2 0,6,12,18 * * ? *)",   # 2 min after the cycle rule
    "description": "Trigger NWC cargo agent — 5 regional invocations in parallel",
    "function":    "nwc-cargo-agent",
    "targets": [
        {"id": "agent-europe",        "region": "Europe"},
        {"id": "agent-north-america", "region": "North America"},
        {"id": "agent-asia",          "region": "Asia"},
        {"id": "agent-oceania",       "region": "Oceania"},
        {"id": "agent-me-af-sa",      "region": "Middle East,Africa,South America"},
    ],
}

# Flight agent fires 10 min after the cargo agent — job pool is fully populated by then
FLIGHT_AGENT_RULE = {
    "name":        "nwc-flight-agent-schedule",
    "schedule":    "cron(10 0,6,12,18 * * ? *)",
    "description": "Trigger NWC flight planning agent — 5 regional invocations in parallel",
    "function":    "nwc-flight-agent",
    "targets": [
        {"id": "flight-europe",        "region": "Europe"},
        {"id": "flight-north-america", "region": "North America"},
        {"id": "flight-asia",          "region": "Asia"},
        {"id": "flight-oceania",       "region": "Oceania"},
        {"id": "flight-me-af-sa",      "region": "Middle East,Africa,South America"},
    ],
}


def _fn_arn(fn_name: str) -> str:
    return f"arn:aws:lambda:{REGION}:{ACCOUNT_ID}:function:{fn_name}"


def _grant_invoke(fn_name: str, statement_id: str, rule_arn: str):
    """Add Lambda resource-based permission for EventBridge; no-op if exists."""
    try:
        lmb.add_permission(
            FunctionName=fn_name,
            StatementId=statement_id,
            Action="lambda:InvokeFunction",
            Principal="events.amazonaws.com",
            SourceArn=rule_arn,
        )
    except lmb.exceptions.ResourceConflictException:
        pass  # permission already exists


def create_simple_rule(rule: dict):
    """One rule → one Lambda target (no custom input)."""
    name    = rule["name"]
    fn_name = rule["function"]
    fn_arn  = _fn_arn(fn_name)

    rule_arn = events.put_rule(
        Name=name,
        ScheduleExpression=rule["schedule"],
        State="ENABLED",
        Description=rule["description"],
    )["RuleArn"]
    print(f"✅ Rule    : {name}  ({rule['schedule']})")

    _grant_invoke(fn_name, f"{name}-invoke", rule_arn)

    events.put_targets(Rule=name, Targets=[{"Id": "1", "Arn": fn_arn}])
    print(f"   Target : {fn_name}")


def create_agent_rule(rule: dict):
    """One rule → N parallel Lambda targets, each with a static region payload."""
    name    = rule["name"]
    fn_name = rule["function"]
    fn_arn  = _fn_arn(fn_name)

    rule_arn = events.put_rule(
        Name=name,
        ScheduleExpression=rule["schedule"],
        State="ENABLED",
        Description=rule["description"],
    )["RuleArn"]
    print(f"✅ Rule    : {name}  ({rule['schedule']})")

    # One permission statement covers all targets on this rule
    _grant_invoke(fn_name, f"{name}-invoke", rule_arn)

    # Build one target per region; Input replaces the entire Lambda event
    targets = []
    for t in rule["targets"]:
        payload = json.dumps({"detail": {"region": t["region"]}})
        targets.append({"Id": t["id"], "Arn": fn_arn, "Input": payload})

    events.put_targets(Rule=name, Targets=targets)

    for t in rule["targets"]:
        print(f"   Target : {fn_name}  region={t['region']}")


if __name__ == "__main__":
    print(f"Creating EventBridge rules in {REGION}\n")

    for rule in SIMPLE_RULES:
        create_simple_rule(rule)
        print()

    create_agent_rule(AGENT_RULE)
    print()

    create_agent_rule(FLIGHT_AGENT_RULE)
    print()

    print("All schedules active.")
    print()
    print(":00  nwc-cargo-cycle      rule-based job generation")
    print(":02  nwc-cargo-agent      LLM generates additional jobs  (5 region groups, ~90s each)")
    print(":10  nwc-flight-agent     LLM plans flights from job pool (5 region groups, ~90s each)")
