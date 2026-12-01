"""Delete-function sync test.
Runs entirely in a temp folder (temp git repo, temp Chroma, temp SQLite).
It never touches repos/requests, chroma_db or oracle.db."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "data_layer"))

tmp = Path(tempfile.mkdtemp(prefix="oracle_sync_test_"))
os.environ["ORACLE_DB"] = str(tmp / "test_oracle.db")

from git import Repo  # noqa: E402
import agent.indexer as indexer  # noqa: E402
import sync  # noqa: E402
from db import init_db  # noqa: E402

indexer.DB_PATH = str(tmp / "chroma")
# Safety guard: refuse to run if anything points outside the temp folder
assert indexer.DB_PATH.startswith(str(tmp))
assert os.environ["ORACLE_DB"].startswith(str(tmp))

SHAPES_V1 = '''def zebra_quartz_handler(value):
    """Turn a value into a zebra quartz token."""
    prefix = "zebra-quartz-"
    token = prefix + str(value)
    return token.lower()


def walrus_ember_parser(text):
    """Split text on ember marks."""
    parts = text.split("ember")
    cleaned = [p.strip() for p in parts]
    return [p for p in cleaned if p]
'''

SHAPES_V2 = '''def walrus_ember_parser(text):
    """Split text on ember marks."""
    parts = text.split("ember")
    cleaned = [p.strip() for p in parts]
    return [p for p in cleaned if p]
'''

OTHER = '''def otter_vector_cache(key):
    """Look up a key in the otter vector cache."""
    cache = {}
    cache["otter"] = key
    return cache.get("otter")
'''


def in_index(name):
    docs = indexer.get_collection().get(include=["documents"])["documents"]
    return any(name in d for d in docs)


def in_search(name):
    res = indexer.search_code(name, k=10)["results"]
    return any(name in r["symbol"] or name in r["text"] for r in res)


def commit(repo, msg):
    repo.git.add("-A")
    repo.git.commit("-m", msg)


try:
    repo_dir = tmp / "repo"
    (repo_dir / "pkg").mkdir(parents=True)
    repo = Repo.init(repo_dir)
    with repo.config_writer() as cw:
        cw.set_value("user", "name", "test")
        cw.set_value("user", "email", "test@example.com")

    (repo_dir / "pkg" / "shapes.py").write_text(SHAPES_V1, encoding="utf-8")
    (repo_dir / "pkg" / "other.py").write_text(OTHER, encoding="utf-8")
    commit(repo, "v1")

    # 1. First sync indexes everything
    sync.run_sync(repo_path=str(repo_dir))
    for name in ("zebra_quartz_handler", "walrus_ember_parser", "otter_vector_cache"):
        assert in_index(name), f"{name} should be indexed after the first sync"
    assert in_search("zebra_quartz_handler"), "search should find the function before deletion"
    print("Step 1 passed: all functions indexed and searchable")

    # 2. Delete one function from a file, sync
    (repo_dir / "pkg" / "shapes.py").write_text(SHAPES_V2, encoding="utf-8")
    commit(repo, "delete zebra_quartz_handler")
    r = sync.run_sync(repo_path=str(repo_dir))
    assert "pkg/shapes.py" in r["modified"], r
    assert not in_index("zebra_quartz_handler"), "deleted function is still in the index"
    assert not in_search("zebra_quartz_handler"), "search_code still returns the deleted function"
    assert in_index("walrus_ember_parser"), "the other function in the same file was lost"
    print("Step 2 passed: deleted function is gone from index and search")

    # 3. Delete a whole file, sync
    repo.git.rm("pkg/other.py")
    repo.git.commit("-m", "delete other.py")
    r = sync.run_sync(repo_path=str(repo_dir))
    assert "pkg/other.py" in r["deleted"], r
    assert not in_index("otter_vector_cache"), "deleted file's chunks are still in the index"
    assert not in_search("otter_vector_cache"), "search_code still returns the deleted file's code"
    assert in_index("walrus_ember_parser"), "an unrelated file was lost"
    print("Step 3 passed: deleted file's chunks are gone")

    # 4. last_indexed_sha now matches HEAD
    assert sync.get_last_sha(init_db()) == repo.head.commit.hexsha
    print("Step 4 passed: last_indexed_sha updated to HEAD")

    print("All sync tests passed")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
