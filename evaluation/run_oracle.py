import argparse, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
for p in (ROOT, ROOT / "agent", ROOT / "data_layer"):
    sys.path.insert(0, str(p))

from dotenv import load_dotenv
load_dotenv(ROOT / ".env")
from agent.agent_loop import run_agent


def ev_dict(e):
    if hasattr(e, "model_dump"):
        return e.model_dump()
    return e if isinstance(e, dict) else {"raw": str(e)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="questions per category")
    args = ap.parse_args()

    data = json.load(open(ROOT / "evaluation" / "test_questions.json", encoding="utf-8"))
    name = "oracle_results_test.json" if args.limit else "oracle_results.json"
    path = ROOT / "evaluation" / name
    out = []

    for cat, items in data.items():
        for q in (items[: args.limit] if args.limit else items):
            t0 = time.time()
            rec = {"category": cat, "id": q["id"], "question": q["question"],
                   "expected_answer": q.get("expected_answer"), "error": None}
            try:
                result, downgrades, trace = run_agent(q["question"])
                claims = []
                for c in result.claims:
                    claims.append({
                        "text": c.text,
                        "label": str(getattr(c.label, "value", c.label)),
                        "note": c.note,
                        "evidence": [ev_dict(e) for e in c.evidence],
                    })
                rec.update({
                    "not_found": bool(result.not_found),
                    "note": result.note,
                    "claims": claims,
                    "downgrades": downgrades,
                    "tools_used": [t.get("tool") for t in trace if isinstance(t, dict)],
                })
                status = "NOT_FOUND" if result.not_found else f"{len(claims)} claims"
            except Exception as e:
                rec["error"] = str(e)
                status = f"ERROR {str(e)[:80]}"
            rec["seconds"] = round(time.time() - t0, 1)
            out.append(rec)
            print(f"[{cat} {q['id']}] {status} ({rec['seconds']}s)")
            json.dump(out, open(path, "w", encoding="utf-8"), indent=2,
                      ensure_ascii=False, default=str)

    print(f"saved {len(out)} results to {path}")


main()
