import json
from pathlib import Path

results = json.loads(Path("evaluation/baseline_results.json").read_text(encoding="utf-8"))

answerable = [r for r in results if r["category"] in ("architecture_questions", "why_questions")]
unanswerable = [r for r in results if r["category"] == "unanswerable_questions"]

def abstained(r):
    return "not found in this repository" in r["baseline_answer"].lower()

false_abstentions = sum(abstained(r) for r in answerable)
correct_abstentions = sum(abstained(r) for r in unanswerable)

report = {
    "total_questions": len(results),
    "answerable_questions": len(answerable),
    "unanswerable_questions": len(unanswerable),
    "false_abstentions": false_abstentions,
    "false_abstention_rate_percent": round(false_abstentions / len(answerable) * 100, 1),
    "correct_abstentions": correct_abstentions,
    "correct_abstention_rate_percent": round(correct_abstentions / len(unanswerable) * 100, 1),
    "note": "These are abstention metrics only. Non-abstaining answers have not yet been judged for correctness."
}

Path("evaluation/baseline_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
