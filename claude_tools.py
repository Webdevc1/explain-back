"""The same questions inside a Claude chat. Claude asks, you dictate, Claude marks you.

This speaks MCP: one JSON message per line, in and out. Claude gets the marking sheet only after
your answer is in, so it can't give the answer away. The marks go into the same log as the window's.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cards as C       # noqa: E402
import day              # noqa: E402
import grade            # noqa: E402

KNOWN = ["2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"]
ABOUT = """An explain-it-back coach for the user's own software projects, for interview practice. Use it when they want to be quizzed, coached, or do their questions of the day.
How a round goes: next_question, ask it in your own message and stop. When they have answered, call marking_sheet with their exact words. Mark each point only by what they really said, call save_marks, then tell them.
Be a harsh interviewer about the content: say plainly what was wrong or missing, quote their words, no praise for effort. Never insult the person. Teach only what the sheet says; it was checked against their code.
If a point was missing, ask that point's follow-up question before going on. They dictate, so "cash" may mean cache. One question at a time, and stop whenever they want to."""
TOOLS = [
    {"name": "next_question", "description": "The next question of today's round. Ask it and wait for the answer. Don't hint at what a good answer contains.",
     "inputSchema": {"type": "object", "properties": {"project": {"type": "string", "description": "Only this project, such as servellm. Leave out for today's mix."}}}, "annotations": {"readOnlyHint": True, "openWorldHint": False}},
    {"name": "marking_sheet", "description": "What a good answer contains. Call this only after the user has answered, with what they said.",
     "inputSchema": {"type": "object", "required": ["question_id", "answer"], "properties": {"question_id": {"type": "string"}, "answer": {"type": "string", "description": "The user's answer, word for word"}}},
     "annotations": {"readOnlyHint": True, "openWorldHint": False}},
    {"name": "save_marks", "description": "Save the marks for an answer. Returns the score out of 10.",
     "inputSchema": {"type": "object", "required": ["question_id", "answer", "points"], "properties": {
         "question_id": {"type": "string"}, "answer": {"type": "string"},
         "points": {"type": "array", "items": {"type": "number", "enum": [0, 0.5, 1]}, "description": "One mark per point of the sheet, in order: 1 said it, 0.5 half, 0 not"},
         "wrong_claims": {"type": "array", "items": {"type": "integer"}, "description": "Numbers of the wrong claims from the sheet that the user made"}}},
     "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}},
    {"name": "progress", "description": "How ready the user is per project, the weakest topics and today's count.", "inputSchema": {"type": "object", "properties": {}},
     "annotations": {"readOnlyHint": True, "openWorldHint": False}},
]
handed_out = {}


def _now():
    cards, log = C.load(), day.Log()
    return cards, log, day.replay(log.rows(), cards), grade.settings(), time.time()


def next_question(project=""):
    cards, _, book, cfg, now = _now()
    seen = C.checked()
    if project:
        want = project.lower().replace(" ", "-")
        cards = {k: c for k, c in cards.items() if want in c.folder.lower() or want in c.project.lower().replace(" ", "-")}
        if not cards:
            return "No questions about that project yet."
    gone = {k for k, c in cards.items() if C.state(c, seen) == "gone"}
    done = len(day.done_today(book, now))
    todo = day.pick(cards, book, now, max(cfg.get("a_day", 10), done + 1 if project else 0), cfg.get("main", "servellm"), gone=gone)
    if not todo:
        return f"Today's round is done ({done} answered). Say so, and stop unless they want to go on with one project."
    c = cards[todo[0]]
    s = C.shown(c)
    code = "\n\nShow this code with it:\n```\n" + "\n".join(f"{s[1] + i:4}  {x}" for i, x in enumerate(s[2])) + "\n```" if s else ""
    return f"question_id: {c.key}\n{c.project}, {c.topic}. {done} answered today, {len(todo)} to go.\n\n{c.question}{code}"


def marking_sheet(question_id, answer):
    c = C.load()[question_id]
    if len(answer.split()) < 2:
        return "They haven't answered yet. Wait for the answer first."
    out = [f"Question: {c.question}", "", "Points (** counts double):"]
    out += [f"{i + 1}. {'** ' if p.must else ''}{p.text}\n   If missing, ask: {p.dig}" for i, p in enumerate(c.points)]
    if c.traps:
        out += ["", "Wrong claims (minus 2 each):"] + [f"{i + 1}. {t.text}  Why it's wrong: {t.why}" for i, t in enumerate(c.traps)]
    out += ["", f"A full answer: {c.best}"]
    if c.deeper:
        out += ["", f"If everything was there, go one deeper: {c.deeper}\n   Good answer: {' '.join(p.text for p in c.deeper_points)}"]
    out += ["", f"The code: {c.anchor}" + ("  (it changed since this was written, so be careful)" if C.state(c) == "changed" else "")]
    return "\n".join(out)


def save_marks(question_id, answer, points, wrong_claims=()):
    c = C.load()[question_id]
    marks = [min((0, 0.5, 1), key=lambda v: abs(v - float(p))) for p in points]
    if len(marks) != len(c.points):
        raise ValueError(f"this question has {len(c.points)} points, got {len(marks)} marks")
    traps = [int(i + 1 in {int(w) for w in wrong_claims}) for i in range(len(c.traps))]
    s = grade.score(c.points, marks, traps)
    log = day.Log()
    log.add({"kind": "answer", "card": c.key, "text": str(answer)[:6000], "marks": marks, "given": marks, "traps": traps, "by": "claude", "secs": 0})
    k = day.replay(log.rows(), {c.key: c}).known[c.key]
    n = max(1, round(day.forget.days_until(k.memory)))
    return f"Saved: {s:g} out of 10. It comes back in about {n} day{'s' if n > 1 else ''}."


def progress():
    cards, _, book, cfg, now = _now()
    out = [f"{len(day.done_today(book, now))} answered today, {day.streak(book, now)} days in a row."]
    for f in dict.fromkeys(c.folder for c in cards.values()):
        mine = [c for c in cards.values() if c.folder == f]
        out.append(f"{mine[0].project}: {day.ready(cards, book, now, f) * 100:.0f}% ready, {sum(c.key in book.known for c in mine)} of {len(mine)} questions asked so far")
    out += [f"Weak: {t} ({p}), {s:.1f} out of 10" for s, p, t in day.weak(cards, book, now, 5)]
    return "\n".join(out)


RUN = {f.__name__: f for f in (next_question, marking_sheet, save_marks, progress)}


def answer(msg):
    kind, args = msg.get("method"), msg.get("params") or {}
    if kind == "initialize":
        asked = args.get("protocolVersion")
        return {"protocolVersion": asked if asked in KNOWN else KNOWN[-1], "capabilities": {"tools": {}},
                "serverInfo": {"name": "explain-back-coach", "version": "1.0"}, "instructions": ABOUT}
    if kind == "ping":
        return {}
    if kind == "tools/list":
        return {"tools": TOOLS}
    if kind == "tools/call":
        tool = next((t for t in TOOLS if t["name"] == args.get("name")), None)
        if not tool:
            raise LookupError(f"no tool called {args.get('name')}")
        given = {k: v for k, v in (args.get("arguments") or {}).items() if k in tool["inputSchema"]["properties"] and v is not None}
        missing = [k for k in tool["inputSchema"].get("required", []) if k not in given]
        try:
            if missing:
                raise ValueError("missing: " + ", ".join(missing))
            text, bad = RUN[tool["name"]](**given), False
        except KeyError as e:
            text, bad = f"There is no question {e}. Call next_question.", True
        except Exception as e:
            text, bad = f"That did not work: {type(e).__name__}: {e}", True
        return {"content": [{"type": "text", "text": text}], "isError": bad}
    raise NotImplementedError(kind)


def main():
    out, sys.stdout = sys.stdout.buffer, sys.stderr                 # a stray print must never land between the messages
    for raw in sys.stdin.buffer:
        try:
            msg = json.loads(raw)
        except ValueError:
            out.write(b'{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"not JSON"}}\n')
            out.flush()
            continue
        if not isinstance(msg, dict) or "id" not in msg or "method" not in msg:
            continue
        reply = {"jsonrpc": "2.0", "id": msg["id"]}
        try:
            reply["result"] = answer(msg)
        except (LookupError, NotImplementedError) as e:
            reply["error"] = {"code": -32602 if isinstance(e, LookupError) else -32601, "message": str(e)}
        out.write(json.dumps(reply, ensure_ascii=False).encode("utf-8", "replace") + b"\n")
        out.flush()


if __name__ == "__main__":
    main()
