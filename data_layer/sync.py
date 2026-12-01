import hashlib
import sys
from pathlib import Path

from git import Repo
from db import init_db

# Make A's indexer importable (it lives in ../agent)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent.indexer import delete_file_chunks, index_file  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REPO_PATH = str(ROOT / "repos" / "requests")

def get_last_sha(conn):
    row = conn.execute("SELECT value FROM meta WHERE key = 'last_indexed_sha'").fetchone()
    return row[0] if row else None


def set_last_sha(conn, sha):
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('last_indexed_sha', ?)", (sha,))
    conn.commit()


def hash_file(repo_path, rel_path):
    data = (Path(repo_path) / rel_path).read_bytes()
    return hashlib.sha256(data).hexdigest()


def _unchanged(conn, repo_path, rel_path):
    """True if the stored hash equals the current file hash (nothing to re-index)."""
    row = conn.execute("SELECT hash FROM file_hashes WHERE path = ?", (rel_path,)).fetchone()
    try:
        return row is not None and row[0] == hash_file(repo_path, rel_path)
    except FileNotFoundError:
        return False


def detect_changes(repo_path=REPO_PATH, base_sha=None):
    """Compare last_indexed_sha (or base_sha) with HEAD. Only .py files are considered."""
    conn = init_db()
    repo = Repo(repo_path)
    head = repo.head.commit.hexsha
    base = base_sha or get_last_sha(conn)
    result = {"added": [], "modified": [], "deleted": [], "renamed": [], "head": head, "base": base}

    if base is None:
        # First run: every Python file counts as new
        for item in repo.head.commit.tree.traverse():
            if item.type == "blob" and item.path.endswith(".py"):
                result["added"].append(item.path)
        return result

    out = repo.git.diff("--name-status", "-M", f"{base}..{head}")
    for line in out.splitlines():
        parts = line.split("\t")
        status = parts[0][0]
        if status == "R":
            old, new = parts[1], parts[2]
            if new.endswith(".py") or old.endswith(".py"):
                result["renamed"].append((old, new))
            continue
        path = parts[1]
        if not path.endswith(".py"):
            continue
        if status == "A":
            result["added"].append(path)
        elif status == "M":
            # Skip files whose content hash did not change
            if not _unchanged(conn, repo_path, path):
                result["modified"].append(path)
        elif status == "D":
            result["deleted"].append(path)
    return result


def run_sync(repo_path=REPO_PATH, base_sha=None):
    """Apply detected changes to the index, then record the new state.
    last_indexed_sha is updated only if every step succeeds."""
    conn = init_db()
    changes = detect_changes(repo_path, base_sha)
    updated, removed = 0, 0

    try:
        for path in changes["added"] + changes["modified"]:
            index_file(repo_path, path)  # drops old chunks, adds fresh ones
            conn.execute(
                "INSERT OR REPLACE INTO file_hashes VALUES (?, ?)",
                (path, hash_file(repo_path, path)),
            )
            updated += 1

        for path in changes["deleted"]:
            delete_file_chunks(path)
            conn.execute("DELETE FROM file_hashes WHERE path = ?", (path,))
            removed += 1

        for old, new in changes["renamed"]:
            delete_file_chunks(old)
            conn.execute("DELETE FROM file_hashes WHERE path = ?", (old,))
            index_file(repo_path, new)
            conn.execute(
                "INSERT OR REPLACE INTO file_hashes VALUES (?, ?)",
                (new, hash_file(repo_path, new)),
            )
            updated += 1
            removed += 1
    except Exception as e:
        conn.rollback()
        print("Sync failed, last_indexed_sha NOT updated:", e)
        raise

    conn.commit()
    set_last_sha(conn, changes["head"])
    summary = f"{updated} files updated, {removed} removed"
    print(summary)
    return {"updated": updated, "removed": removed, "summary": summary, **changes}


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "run":
        run_sync()
    else:
        base = args[0] if args else None
        r = detect_changes(base_sha=base)
        print("base:", (r["base"] or "none (first run)")[:7], "-> head:", r["head"][:7])
        for key in ("added", "modified", "deleted", "renamed"):
            print(f"{key}: {len(r[key])}")
            for item in r[key][:10]:
                print("   ", item)