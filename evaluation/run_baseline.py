import argparse, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "agent"))
sys.path.insert(0, str(ROOT / "data_layer"))

from dotenv import load_dotenv
load_dotenv(ROOT / ".env")
from indexer import search_code
from agent_loop import make_client

SYSTEM = (
    "You answer questions about a code repository using ONLY the code excerpts provided. "
    "Cite sources as path:start-end. If the excerpts do not contain the answer, "
    "reply exactly: Not found in this repository."
)

def answer(client, model, question, results):
    ctx = "\n\n".join(
        f"[{r['path']}:{r['start_line']}-{r['end_line']} {r['symbol']}]\n{r['text']}"
        for r in results
    )
    resp = client.chat.completions.create(
        model=model,
        temperature=0,
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Excerpts:\n{ctx}\n\nQuestion: {question}"},
        ],
    )
    return resp.choices[0].message.content.strip()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="questions per category")
    args = ap.parse_args()

    data = json.load(open(ROOT / "evaluation" / "test_questions.json", encoding="utf-8"))
    client = make_client()
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    out = []
    for cat, items in data.items():
        for q in (items[: args.limit] if args.limit else items):
            res = search_code(q["question"], k=5).get("results", [])
            ans = answer(client, model, q["question"], res)
            out.append({
                "category": cat,
                "id": q["id"],
                "question": q["question"],
                "expected_answer": q.get("expected_answer"),
                "retrieved": [f"{r['path']}:{r['start_line']}-{r['end_line']}" for r in res],
                "baseline_answer": ans,
            })
            top = out[-1]["retrieved"][:1]
            print(f"[{cat} {q['id']}] top={top} -> {ans[:90]!r}")

    name = "baseline_results_test.json" if args.limit else "baseline_results.json"
    path = ROOT / "evaluation" / name
    json.dump(out, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print(f"saved {len(out)} results to {path}")

main()
