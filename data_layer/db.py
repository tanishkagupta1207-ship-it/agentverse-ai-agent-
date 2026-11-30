import os
import sqlite3
from pathlib import Path

DEFAULT_DB = str(Path(__file__).resolve().parent.parent / "oracle.db")

def init_db(path=None):
    # ORACLE_DB lets tests use a temporary database
    conn = sqlite3.connect(path or os.getenv("ORACLE_DB") or DEFAULT_DB)
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS commits(
        sha TEXT PRIMARY KEY,
        author TEXT,
        date TEXT,
        message TEXT
    );
    CREATE TABLE IF NOT EXISTS issues(
        number INTEGER PRIMARY KEY,
        title TEXT,
        body TEXT,
        state TEXT,
        labels TEXT,
        created_at TEXT,
        updated_at TEXT,
        is_pr INTEGER
    );
    CREATE TABLE IF NOT EXISTS commit_refs(
        sha TEXT,
        issue_number INTEGER
    );
    CREATE TABLE IF NOT EXISTS meta(
        key TEXT PRIMARY KEY,
        value TEXT
    );
    CREATE TABLE IF NOT EXISTS file_hashes(
        path TEXT PRIMARY KEY,
        hash TEXT
    );
    CREATE TABLE IF NOT EXISTS proposals(
        id TEXT PRIMARY KEY,
        title TEXT,
        body TEXT,
        citations TEXT,
        content_hash TEXT,
        status TEXT,
        result_url TEXT,
        created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS approval_tokens(
        token_hash TEXT PRIMARY KEY,
        proposal_id TEXT,
        content_hash TEXT,
        session_id TEXT,
        expires_at TEXT,
        used INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS approval_log(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        proposal_id TEXT,
        event TEXT,
        detail TEXT,
        created_at TEXT
    );
    """)
    conn.commit()
    return conn


if __name__ == "__main__":
    init_db()
    print("Database ready")