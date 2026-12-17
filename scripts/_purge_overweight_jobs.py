"""
Purge CargoJob nodes whose weight_kg exceeds the current WEIGHT_RANGES cap
for their cargo_type.  Runs against the live Neo4j instance.
"""
import sys; sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

# Mirrors WEIGHT_RANGES in cargo_job_tool.py — max values only
MAX_WEIGHT_KG = {
    "general_freight":  15_000,
    "express_courier":   8_000,
    "mail_postal":       2_000,
    "perishables":      20_000,
    "pharmaceuticals":   5_000,
    "ecommerce":        12_000,
    "automotive_parts": 20_000,
    "outsize_heavy":    50_000,
    "dangerous_goods":  10_000,
}

gc = GraphClient.get()

# First — count how many violate the rule per type
print("Violations before purge:")
total_violations = 0
for ctype, max_w in MAX_WEIGHT_KG.items():
    rows = gc.query(
        "MATCH (j:CargoJob {cargo_type: $t}) "
        "WHERE j.weight_kg > $max AND j.status IN ['AVAILABLE','ASSIGNED'] "
        "RETURN count(j) AS n",
        {"t": ctype, "max": float(max_w)}
    )
    n = rows[0]["n"] if rows else 0
    if n:
        print(f"  {ctype:<20} > {max_w:>6,} kg : {n} jobs")
        total_violations += n

if total_violations == 0:
    print("  None — graph is clean.")
else:
    print(f"\n  Total: {total_violations} jobs to purge")
    # Delete them (must use write transaction)
    for ctype, max_w in MAX_WEIGHT_KG.items():
        gc.write(
            "MATCH (j:CargoJob {cargo_type: $t}) "
            "WHERE j.weight_kg > $max AND j.status IN ['AVAILABLE','ASSIGNED'] "
            "DETACH DELETE j",
            {"t": ctype, "max": float(max_w)}
        )
    print("\nPurge complete. Remaining AVAILABLE jobs:")
    rows = gc.query(
        "MATCH (j:CargoJob) WHERE j.status = 'AVAILABLE' "
        "RETURN j.cargo_type AS t, count(j) AS n, "
        "max(j.weight_kg) AS max_w ORDER BY n DESC"
    )
    for r in rows:
        print(f"  {r['t']:<20} {r['n']:>4} jobs  max {r['max_w']:>8,.0f} kg")

gc.close()
