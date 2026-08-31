"""SQLite store for conversations, tool calls, and escalations.

The guide is emphatic about this: escalation patterns tell you what to add to
the knowledge base. Logging is what makes a support agent improvable rather
than just deployed."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path("data/support.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id            TEXT PRIMARY KEY,
    started_at    TEXT NOT NULL,
    ended_at      TEXT,
    outcome       TEXT,              -- resolved | escalated | abandoned
    turn_count    INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    ts              TEXT NOT NULL,
    role            TEXT NOT NULL,   -- user | assistant | tool
    content         TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id)
);

CREATE TABLE IF NOT EXISTS tool_calls (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    ts              TEXT NOT NULL,
    tool            TEXT NOT NULL,
    arguments       TEXT,
    result_summary  TEXT
);

CREATE TABLE IF NOT EXISTS escalations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    ts              TEXT NOT NULL,
    reason          TEXT,
    customer_name   TEXT,
    original_question TEXT,
    what_was_tried  TEXT,
    kb_confidence   TEXT             -- likely | unlikely | unknown
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def _conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init_db() -> None:
    with _conn() as con:
        con.executescript(SCHEMA)


def start_conversation(conv_id: str) -> None:
    with _conn() as con:
        con.execute(
            "INSERT OR IGNORE INTO conversations (id, started_at) VALUES (?, ?)",
            (conv_id, _now()),
        )


def log_message(conv_id: str, role: str, content: str) -> None:
    with _conn() as con:
        con.execute(
            "INSERT INTO messages (conversation_id, ts, role, content) VALUES (?, ?, ?, ?)",
            (conv_id, _now(), role, content),
        )
        con.execute(
            "UPDATE conversations SET turn_count = turn_count + 1 WHERE id = ?",
            (conv_id,),
        )


def log_tool_call(conv_id: str, tool: str, arguments: dict, result_summary: str) -> None:
    with _conn() as con:
        con.execute(
            "INSERT INTO tool_calls (conversation_id, ts, tool, arguments, result_summary) VALUES (?, ?, ?, ?, ?)",
            (conv_id, _now(), tool, json.dumps(arguments), result_summary[:500]),
        )


def log_escalation(conv_id: str, **kw) -> int:
    with _conn() as con:
        cur = con.execute(
            """INSERT INTO escalations
               (conversation_id, ts, reason, customer_name, original_question, what_was_tried, kb_confidence)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                conv_id, _now(),
                kw.get("reason", ""),
                kw.get("customer_name", ""),
                kw.get("original_question", ""),
                kw.get("what_was_tried", ""),
                kw.get("kb_confidence", "unknown"),
            ),
        )
        return cur.lastrowid


def close_conversation(conv_id: str, outcome: str) -> None:
    with _conn() as con:
        con.execute(
            "UPDATE conversations SET ended_at = ?, outcome = ? WHERE id = ?",
            (_now(), outcome, conv_id),
        )


def analytics() -> dict:
    """Aggregate stats for the dashboard tab."""
    with _conn() as con:
        totals = con.execute(
            """SELECT COUNT(*) AS total,
                      SUM(outcome = 'resolved')  AS resolved,
                      SUM(outcome = 'escalated') AS escalated
               FROM conversations"""
        ).fetchone()
        tools = con.execute(
            "SELECT tool, COUNT(*) AS n FROM tool_calls GROUP BY tool ORDER BY n DESC"
        ).fetchall()
        escalations = con.execute(
            """SELECT ts, reason, original_question, kb_confidence
               FROM escalations ORDER BY id DESC LIMIT 25"""
        ).fetchall()
    return {
        "total": totals["total"] or 0,
        "resolved": totals["resolved"] or 0,
        "escalated": totals["escalated"] or 0,
        "tool_usage": [dict(r) for r in tools],
        "recent_escalations": [dict(r) for r in escalations],
    }


if __name__ == "__main__":
    # ponytail: self-check the whole write/read path
    init_db()
    cid = "selfcheck-conv"
    start_conversation(cid)
    log_message(cid, "user", "test question")
    log_tool_call(cid, "search_knowledge_base", {"query": "refund"}, "3 passages")
    log_escalation(cid, reason="test", original_question="test question", kb_confidence="unlikely")
    close_conversation(cid, "escalated")
    stats = analytics()
    assert stats["total"] >= 1, stats
    assert any(t["tool"] == "search_knowledge_base" for t in stats["tool_usage"]), stats
    print("store.py self-check OK:", {k: v for k, v in stats.items() if k != "recent_escalations"})
