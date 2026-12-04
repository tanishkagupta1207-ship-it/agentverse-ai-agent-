# ============ BACKEND ============
def get_answer(question: str):
    from pathlib import Path
    from agent.agent_loop import run_agent
    from agent.verifier import REPO_PATH

    try:
        result, log, trace = run_agent(question)
    except SystemExit as e:  # raised when the API key is missing
        return str(e), []

    labels = {"verified": "✅ Verified",
              "history_backed": "🕘 History-backed",
              "assumption": "⚠️ Assumption"}
    lines, evidence, seen = [], [], {}

    if result.not_found:
        lines.append(f"**Not found:** {result.note or 'No evidence in this repository.'}")
    elif result.note:
        lines.append(result.note)

    for claim in result.claims:
        refs = ""
        for item in claim.evidence:
            e = item.model_dump()
            if e["type"] == "code":
                name = f"{e['path']}:{e['start']}-{e['end']}"
                try:
                    source = (Path(REPO_PATH) / e["path"]).read_text(
                        encoding="utf-8", errors="replace").splitlines()
                    snippet = "\n".join(source[e["start"] - 1:e["end"]])
                except OSError:
                    snippet = "Source file is not available."
            elif e["type"] == "commit":
                name = f"commit {e['sha'][:10]}"
                snippet = e["sha"]
            else:
                name = f"{e['type']} #{e['number']}"
                snippet = name

            if name not in seen:
                evidence.append((name, snippet))
                seen[name] = len(evidence)
            refs += f" [{seen[name]}]"

        text = f"**{labels.get(claim.label, claim.label)}:** {claim.text}{refs}"
        if claim.note:
            text += f"  \n_{claim.note}_"
        lines.append(text)

    return "\n\n".join(lines) or "No answer returned.", evidence
# =================================