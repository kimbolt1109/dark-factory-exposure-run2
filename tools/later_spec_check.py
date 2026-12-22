"""Did a seat see a later stage's specification, tests or simulator before that stage was sent?

Usage: python tools/later_spec_check.py ROOM_JSON KIT
  ROOM_JSON  a full-session download of the room
  KIT        a checkout of github.com/band-ai/starfield-buildathon-2026

Stage N counts as sent when the human's Nth message reached the room. Every message, thought, tool call
and tool result before that is compared, line by line, with stage N's own material: its specification,
its supplied checks and its simulator. Lines shorter than 45 characters, or already in an earlier
stage's material, prove nothing and are left out. Exits with 1 if anything is found.
"""
import json
import pathlib
import re
import sys


def norm(line):
    return re.sub(r"\s+", " ", line).strip()


def material(kit, stage):
    track, lines = pathlib.Path(kit) / "challenges/exposure", {}
    for path in [*track.rglob(f"stage-{stage}.md"), *track.rglob(f"world_{stage}.py"), *track.rglob(f"stage_{stage}/*.py")]:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if len(norm(line)) >= 45:
                lines.setdefault(norm(line), path.name)
    return lines


def text_of(message):
    """The event's text, with tool results unpacked and line numbers printed by cat -n or grep -n removed."""
    text = message["content"] or ""
    if message["messageType"] in ("tool_call", "tool_result"):
        try:
            text = "\n".join(str(v) for v in json.loads(text).values())
        except ValueError:
            pass  # an event cut short by the room: compared as it stands
    text = text.replace("\\n", "\n")
    return {norm(l) for l in text.splitlines()} | {norm(re.sub(r"^\s*\S*?\d+[\t:\-→]", "", l)) for l in text.splitlines()}


def main(room, kit):
    messages = sorted(json.loads(pathlib.Path(room).read_text(encoding="utf-8"))["messages"], key=lambda m: m["insertedAt"])
    sent = [m["insertedAt"] for m in messages if m["senderType"] == "User" and m["messageType"] == "text"]
    mats, seen = {}, set()
    for stage in range(1, len(sent) + 1):
        mats[stage] = {t: f for t, f in material(kit, stage).items() if t not in seen}
        seen |= set(mats[stage])
    print("stages sent:", len(sent), "| events:", len(messages), "| lines compared per stage:", {n: len(m) for n, m in mats.items()})
    found = 0
    for m in messages:
        late = [n for n in mats if n > 1 and m["insertedAt"] < sent[n - 1]]
        lines = text_of(m) if late else ()
        for n in late:
            hits = [l for l in lines if l in mats[n]]
            if hits:
                found += 1
                print(f"{m['insertedAt'][:19]}Z {m['senderName']} {m['messageType']}: {len(hits)} lines of stage {n} ({mats[n][hits[0]]}), e.g. {hits[0][:100]}")
    print("events that showed a later stage's text:", found)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
