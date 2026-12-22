"""Turn a Band room download and the repository log into the small data file the replay draws.

  python extract.py room.json <result repo> replay.json

Everything in replay.json is copied or counted from those two inputs; nothing is typed in by hand.
"""
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone

SEATS = ["lead", "builder", "verifier", "metrics"]
HASH = re.compile(r"\b[0-9a-f]{7,40}\b")
KINDS = [  # first match on the opening of the message wins
    ("block", r"VERDICT:?\s+BLOCK"), ("pass", r"VERDICT:?\s+PASS"),
    ("accept", r"ACCEPT(ED)?\b(?!\s*(it|the))"), ("measure", r"MEASURE\b"),
    ("candidate", r"CANDIDATE\b"), ("revision", r"REVISION\b"),
    ("handoff", r"HANDOFF\b"), ("report", r"(FINAL|STAGE)[^.\n]{0,24}REPORT"),
    ("start", r"START\b"), ("end", r"END\b"), ("ack", r"ACK\b"), ("ruling", r"(RULING|RULE)\b"),
]


def when(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def main(room_path, repo, out_path):
    room = json.load(open(room_path, encoding="utf-8"))
    messages = sorted(room["messages"], key=lambda m: m["insertedAt"])
    ids = {m["senderId"]: m["senderName"] for m in messages if m["senderType"] == "Agent"}
    seat_msgs = [m for m in messages if m["senderType"] == "Agent"]
    human = [m for m in messages if m["senderType"] == "User" and m["messageType"] == "text"]
    zero = when(human[0]["insertedAt"])

    def clean(text):
        text = re.sub(r"@\[\[([0-9a-f-]{36})\]\]", lambda k: "@" + ids.get(k.group(1), "human"), text)
        return re.sub(r"@kimbolt1109/", "@", text)

    ticks, texts = {s: [] for s in SEATS}, []
    for m in seat_msgs:
        t = round(when(m["insertedAt"]) - zero, 1)
        if m["messageType"] == "tool_call":
            ticks[m["senderName"]].append(t)
        elif m["messageType"] == "text":
            body = clean(m["content"])
            to = [s for s in SEATS if f"@{s}" in body and s != m["senderName"]]
            head = re.sub(r"@\w+[,:]?\s*", "", body).strip()
            opening = re.sub(r"^(lead|builder|verifier|metrics)?\s*(`?date`?\s*)?[\d:x]*\s*(\(`?date`?\))?:?\s*", "", head)
            kind = (next((k for k, p in KINDS if re.match(p, opening)), None)
                    or next((k for k, p in KINDS if re.search(p, head[:90])), "note"))
            if (kind in ("block", "pass") and m["senderName"] != "verifier") or (kind == "accept" and m["senderName"] != "lead"):
                kind = "note"  # a seat quoting another seat's verdict is not a verdict
            rev = HASH.search(head)
            texts.append({"t": t, "from": m["senderName"], "to": to, "kind": kind,
                          "rev": rev.group(0)[:7] if rev else None, "id": m["id"], "text": body})
    log = subprocess.run(["git", "-C", repo, "log", "--reverse", "--format=%h%x09%at%x09%an%x09%s"],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    commits = []
    for line in log.splitlines():
        rev, at, who, subject = line.split("\t", 3)
        commits.append({"t": round(int(at) - zero, 1), "rev": rev, "by": who, "subject": subject})
    end = round(when(seat_msgs[-1]["insertedAt"]) - zero, 1)
    out = {
        "zero": datetime.fromtimestamp(zero, timezone.utc).isoformat(),
        "zeroSec": (int(zero) + 9 * 3600) % 86400,  # seconds after midnight, KST
        "seconds": end,
        "seats": SEATS,
        "counts": {"events": len(messages), "byType": Counter(m["messageType"] for m in messages),
                   "toolCalls": {s: len(v) for s, v in ticks.items()},
                   "texts": Counter(x["from"] for x in texts), "kinds": Counter(x["kind"] for x in texts)},
        "human": [{"t": round(when(m["insertedAt"]) - zero, 1), "text": clean(m["content"])} for m in human],
        "ticks": ticks, "texts": texts, "commits": commits,
    }
    json.dump(out, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(json.dumps({"seconds": end, "hours": round(end / 3600, 2), **out["counts"], "human": len(human),
                      "commits": len(commits)}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
