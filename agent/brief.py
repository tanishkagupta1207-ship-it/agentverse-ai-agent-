import ast
import json
import sys
from pathlib import Path

try:
    from agent.chunker import SKIP_DIRS
    from agent.claims import Claim
    from agent.issue_ranker import rank_issues
except ImportError:
    from chunker import SKIP_DIRS
    from claims import Claim
    from issue_ranker import rank_issues

REPO_PATH = "repos/requests"
DB_PATH = "oracle.db"


def _is_test(rel):
    p = rel.as_posix()
    return (p.startswith("tests/") or "/tests/" in p or rel.name.startswith("test_")
            or rel.name in ("setup.py", "conftest.py"))


def _src_modules(repo_root):
    """path -> {tree, lines} for the library's own source files."""
    root, mods = Path(repo_root), {}
    for f in sorted(root.rglob("*.py")):
        rel = f.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts) or _is_test(rel):
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        try:
            mods[rel.as_posix()] = {"tree": ast.parse(text), "lines": len(text.splitlines())}
        except SyntaxError:
            continue
    if any(p.startswith("src/") for p in mods):      # prefer the src/ layout
        mods = {p: m for p, m in mods.items() if p.startswith("src/")}
    return mods


def _import_graph(mods):
    """target path -> list of (importer path, line) for imports inside the repo."""
    stems = {Path(p).stem: p for p in mods if Path(p).stem != "__init__"}
    imported_by = {}
    for path, m in mods.items():
        for node in ast.walk(m["tree"]):
            names = []
            if isinstance(node, ast.ImportFrom):
                if node.module:
                    names.append(node.module.split(".")[-1])
                names += [a.name for a in node.names] if node.level else []
            elif isinstance(node, ast.Import):
                names += [a.name.split(".")[-1] for a in node.names]
            for n in names:
                target = stems.get(n)
                if target and target != path:
                    imported_by.setdefault(target, []).append((path, node.lineno))
    return imported_by


def _definitions(tree):
    defs = [n for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    public = [n for n in defs if not n.name.startswith("_")]
    return public or defs


def _module_claim(cid, path, m):
    doc = ast.get_docstring(m["tree"])
    first = m["tree"].body[0] if m["tree"].body else None
    evidence = []
    if doc and isinstance(first, ast.Expr):
        evidence.append({"type": "code", "path": path, "start": first.lineno,
                         "end": first.end_lineno})
    defs = _definitions(m["tree"])[:3]
    evidence += [{"type": "code", "path": path, "start": d.lineno, "end": d.end_lineno}
                 for d in defs]
    name = Path(path).name
    text = f"{name} defines {', '.join(d.name for d in defs)}" if defs else f"{name} has no top-level definitions"
    if doc:
        text += f" ({doc.strip().splitlines()[0][:80]})"
    return Claim(id=cid, text=text, label="verified" if evidence else "assumption",
                 evidence=evidence)


def _public_api(mods, imported_by):
    """Modules the package __init__ re-exports (its public surface)."""
    return {t for t, lst in imported_by.items()
            if any(Path(i).name == "__init__.py" for i, _ in lst)}


def _eligible(mods):
    """Modules worth reading: not private, not a compat shim, with public definitions."""
    out = []
    for p, m in mods.items():
        stem = Path(p).stem
        if stem.startswith("_") or stem == "compat":
            continue
        if not [d for d in m["tree"].body
                if isinstance(d, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and not d.name.startswith("_")]:
            continue
        out.append(p)
    return out


def key_modules(mods, imported_by, n=8):
    public = _public_api(mods, imported_by)
    ranked = sorted(_eligible(mods), key=lambda p: (
        p not in public, -len({i for i, _ in imported_by.get(p, [])}), -mods[p]["lines"]))[:n]
    return [_module_claim(f"m{i + 1}", p, mods[p]) for i, p in enumerate(ranked)]


def read_first(mods, imported_by, level, n=5):
    public = _public_api(mods, imported_by)

    def importers(p):  # package __init__ first, then the rest
        return sorted({i for i, _ in imported_by.get(p, [])},
                      key=lambda i: (Path(i).name != "__init__.py", i))

    cands = [p for p in _eligible(mods) if importers(p)]
    if level == "beginner":        # public API first, smallest first
        cands = [p for p in cands if p in public] or cands
        cands.sort(key=lambda p: mods[p]["lines"])
    elif level == "intermediate":  # most widely used first
        cands.sort(key=lambda p: (-len(importers(p)), -mods[p]["lines"]))
    else:                          # biggest modules first
        cands.sort(key=lambda p: -mods[p]["lines"])
    out = []
    for i, p in enumerate(cands[:n], 1):
        imps = importers(p)
        first_line = {}
        for imp, ln in imported_by[p]:
            first_line.setdefault(imp, ln)
        evidence = [{"type": "code", "path": imp, "start": first_line[imp], "end": first_line[imp]}
                    for imp in imps[:5]]
        why = f"imported by {len(imps)} other module(s)"
        if p in public:
            why += "; part of the package's public API"
        out.append(Claim(id=f"r{i}", text=f"{i}. Read {p} ({mods[p]['lines']} lines): {why}",
                         label="verified", evidence=evidence))
    return out


def build_brief(level="beginner", repo_root=REPO_PATH, db_path=DB_PATH,
                n_issues=4, run_agent_fn=None, with_llm=True):
    mods = _src_modules(repo_root)
    graph = _import_graph(mods)
    brief = {
        "level": level,
        "key_modules": [c.model_dump() for c in key_modules(mods, graph)],
        "read_first": [c.model_dump() for c in read_first(mods, graph, level)],
        "issues": rank_issues(level, n=n_issues, db_path=db_path, repo_root=repo_root),
        "architecture": None,
        "verifier_log": [],
    }
    if with_llm:
        names = ", ".join(dict.fromkeys(
            Path(c["evidence"][0]["path"]).name for c in brief["key_modules"] if c["evidence"]))
        question = (
            f"Explain how a request flows through this repository, for a {level} developer, "
            f"in 4 to 5 short claims. Cover how these modules connect: {names}. "
            "Use get_callers or get_symbol to find which module calls which, and cite those "
            "lines. Ignore help.py, compat.py and test files.")
        try:
            if run_agent_fn is None:
                try:
                    from agent.agent_loop import run_agent as run_agent_fn
                except ImportError:
                    from agent_loop import run_agent as run_agent_fn
            answer, log, _ = run_agent_fn(question)
            brief["architecture"] = answer.model_dump()
            brief["verifier_log"] = log
        except (Exception, SystemExit) as e:
            brief["architecture"] = {"claims": [], "not_found": True,
                                     "note": f"Architecture summary unavailable: {e}"}
    return brief


def print_brief(b):
    print(f"ONBOARDING BRIEF ({b['level']})\n")
    print("Key modules")
    for c in b["key_modules"]:
        print(f"  [{c['label']}] {c['text']}")
    print("\nRead these first")
    for c in b["read_first"]:
        print(f"  [{c['label']}] {c['text']}")
    arch = b["architecture"]
    if arch:
        print("\nArchitecture summary")
        if arch.get("not_found"):
            print("  NOT FOUND:", arch.get("note") or "")
        for c in arch["claims"]:
            print(f"  [{c['label']}] {c['text']}")
    print("\nSuggested first issues")
    for r in b["issues"]:
        print(f"  #{r['number']} (score {r['total']}) {r['title'][:70]}")
        print("     " + " | ".join(f"{k} {v['score']}" for k, v in r["breakdown"].items()))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    level = args[0] if args else "beginner"
    brief = build_brief(level, with_llm="--no-llm" not in sys.argv)
    if "--json" in sys.argv:
        print(json.dumps(brief, indent=2, default=str))
    else:
        print_brief(brief)