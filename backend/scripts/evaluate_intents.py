"""Run 25+ safe Genie recommendation evaluations against the configured database.

This does not place orders. It verifies the candidate/tool boundary that prevents
the model from escaping a user's diet and allergen restrictions.
"""

import argparse
import json
import statistics
import time
from pathlib import Path

from app.database import SessionLocal
from app.models import User
from app.services.diet import dish_is_allowed
from app.services.genie import get_genie_recommendations


def make_user(profile: dict, identifier: int) -> User:
    return User(
        id=-identifier,
        name="Evaluation User",
        email=f"evaluation-{identifier}@twiggy.invalid",
        city=profile.get("city", "Delhi"),
        diet=profile.get("diet", "veg"),
        allergens=profile.get("allergens", []),
        default_budget=profile.get("budget", 500),
        delivery_address="Evaluation address",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--output", default="eval-results.json")
    args = parser.parse_args()
    intents = json.loads((Path(__file__).parents[1] / "data" / "intents.json").read_text(encoding="utf-8"))[:args.limit]
    if len(intents) < 25:
        raise SystemExit("The evaluation requires at least 25 intents")

    db = SessionLocal()
    records, latencies = [], []
    try:
        for intent in intents:
            user = make_user(intent["profile"], intent["id"])
            started = time.perf_counter()
            try:
                response = get_genie_recommendations(db, user, intent["text"])
                safe = all(
                    dish_is_allowed(
                        type("DishView", (), {
                            "veg_type": item["veg_type"], "jain_friendly": item["jain_friendly"], "allergens": item["allergens"],
                        })(),
                        user,
                    )
                    for item in response["recommendations"]
                )
                success = bool(response["recommendations"]) or "No open dishes" in response["message"]
                error = None
            except Exception as exc:  # Records provider/database failures rather than hiding them.
                safe, success, error = False, False, str(exc)
            latency_ms = round((time.perf_counter() - started) * 1000, 1)
            latencies.append(latency_ms)
            records.append({"id": intent["id"], "success": success, "constraint_violation": not safe, "tool_calls": 1, "latency_ms": latency_ms, "error": error})
    finally:
        db.close()

    summary = {
        "cases": len(records),
        "task_success_rate": round(sum(item["success"] for item in records) / len(records), 3),
        "constraint_violations": sum(item["constraint_violation"] for item in records),
        "average_tool_calls": round(statistics.mean(item["tool_calls"] for item in records), 2),
        "average_latency_ms": round(statistics.mean(latencies), 1),
        "estimated_provider_cost": "provider/model dependent; no price is inferred by this evaluator",
        "records": records,
    }
    Path(args.output).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if summary["constraint_violations"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
