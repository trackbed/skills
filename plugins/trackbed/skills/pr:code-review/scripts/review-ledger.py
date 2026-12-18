#!/usr/bin/env python3
"""Store one review run. Node validates each command before sending its changes."""

import base64
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys

DATABASE = "ledger.sqlite3"


def transact(directory: Path, mode: str, evidence: str) -> None:
    if any(
        (directory / name).exists() for name in ("ledger.json", "ledger.json.pending", "plan.json", "plan.json.pending")
    ):
        raise ValueError("Version 1 review ledger; start a fresh full review in a new run directory")
    database = directory / DATABASE
    if mode == "init" and set(os.listdir(directory)) - {DATABASE, f"{DATABASE}-journal"}:
        raise ValueError("Run directory must be empty")
    if database.is_symlink() or (database.exists() and not database.is_file()):
        raise ValueError("Unsafe SQLite ledger path")
    access = "rwc" if mode == "init" else "rw"
    os.umask(0o077)
    with closing(sqlite3.connect(f"{database.as_uri()}?mode={access}", uri=True, timeout=30)) as connection, connection:
        connection.execute("BEGIN" if mode == "read" else "BEGIN IMMEDIATE")
        if mode == "init":
            connection.execute(
                "CREATE TABLE IF NOT EXISTS run ("
                "id INTEGER PRIMARY KEY CHECK (id = 1), plan TEXT NOT NULL, ledger TEXT NOT NULL)"
            )
            connection.execute("CREATE TABLE IF NOT EXISTS outputs (job TEXT PRIMARY KEY, content BLOB NOT NULL)")
        state = connection.execute("SELECT plan, ledger FROM run WHERE id = 1").fetchone()
        if state is None and mode != "init":
            raise ValueError("Review ledger was never initialized; start a fresh full review")
        plan, ledger = state if state else ("null", "null")
        outputs = {}
        if evidence:
            query = "SELECT job, content FROM outputs"
            rows = (
                connection.execute(query)
                if evidence == "all"
                else connection.execute(f"{query} WHERE job = ?", (evidence,))
            )
            outputs = {job: base64.b64encode(content).decode("ascii") for job, content in rows}
        print(json.dumps({"plan": json.loads(plan), "ledger": json.loads(ledger), "outputs": outputs}), flush=True)
        request = sys.stdin.buffer.readline()
        if mode == "read":
            return
        if not request.endswith(b"\n"):
            connection.rollback()
            return
        change = json.loads(request)
        updated = json.dumps(change["ledger"])
        if mode == "init":
            connection.execute("INSERT INTO run VALUES (1, ?, ?)", (json.dumps(change["plan"]), updated))
        else:
            connection.execute("UPDATE run SET ledger = ? WHERE id = 1", (updated,))
        connection.executemany(
            "INSERT INTO outputs VALUES (?, ?)",
            ((job, base64.b64decode(content)) for job, content in change.get("outputs", {}).items()),
        )


if __name__ == "__main__":
    try:
        transact(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
    except (OSError, sqlite3.Error, ValueError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
