"""Controlled run: fixed, scripted player lines on the local model, to check that features hold before a push.

Stell, 2026-12-15: "we should run some controlled tests before we push to test if features were fixed and
consistant." This is not an agent-played playtest: the lines are fixed (a look around, an unmet name, a wave, a
greeting, a study, asking a name, using it, a bribed direction, a wait, a second name), aimed at whoever the run
finds in view, and the result is graded from the engine's own records by tools/controlled_grade.py.

Start the game in a throwaway folder with the local model as narrator (the harness isolates every data path), then
drive it, once per map seed (three seeds show whether a result repeats):

    .venv/bin/python tools/harness_with_packs.py <repo> --dir <ABSOLUTE run dir> \
        --setup <setup.json> --local-model <model.gguf> --viewer-port 8790 --map-seed 101 &
    .venv/bin/python tools/controlled_run.py <ABSOLUTE run dir> 8790
    .venv/bin/python tools/controlled_grade.py <run dir> [<run dir> ...]

The setup JSON decides what is on (the pre-made people: ``playthrough_options.census_enabled``); pass no
AI_RPG_CENSUS / AI_RPG_CLERK to test the game as a player starts it. After every turn this script saves what the
page was sent (/api/state, /api/town/people) and the save's own names to <run dir>/snap/NNN.json, and its plan to
<run dir>/plan.json. Watch live at http://127.0.0.1:<viewer port>/.
"""
import json
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path

RUN = Path(sys.argv[1])
PORT = int(sys.argv[2])
SNAP = RUN / "snap"
SNAP.mkdir(parents=True, exist_ok=True)
BASE = f"http://127.0.0.1:{PORT}"


def status() -> str:
    try:
        return (RUN / "status.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def wait_for(target: str, limit: float = 1800.0) -> str:
    t0 = time.time()
    while time.time() - t0 < limit:
        s = status()
        if s == target or s in ("done", "error"):
            return s
        time.sleep(0.5)
    return "timeout"


def get(path: str):
    for _ in range(20):
        try:
            with urllib.request.urlopen(BASE + path, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as exc:  # the viewer may be busy for a moment
            err = f"{type(exc).__name__}: {exc}"
            time.sleep(1.0)
    return {"_error": err}


def names() -> list[dict]:
    """Every npcs row's real name, from the run's own database (read-only)."""
    db = RUN / "data" / "world.db"
    for _ in range(10):
        try:
            conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=10)
            try:
                conn.row_factory = sqlite3.Row
                cols = [r[1] for r in conn.execute("PRAGMA table_info(npcs)")]
                want = [c for c in ("id", "code", "name", "public_name", "alias", "location_id", "dead", "role") if c in cols]
                return [dict(r) for r in conn.execute(f"SELECT {', '.join(want)} FROM npcs")]
            finally:
                conn.close()
        except sqlite3.Error:
            time.sleep(0.5)
    return []


def snapshot(n: int) -> dict:
    snap = {"n": n, "people": get("/api/town/people"), "state": get("/api/state"), "names": names()}
    (SNAP / f"{n:03d}.json").write_text(json.dumps(snap, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return snap


def strangers(snap: dict) -> list[dict]:
    people = (snap.get("people") or {}).get("people") or []
    return [p for p in people if isinstance(p, dict) and not p.get("known") and not p.get("foe") and p.get("code")]


def real_name(snap: dict, code: str) -> str:
    for row in snap.get("names") or []:
        if str(row.get("code") or "").upper() == str(code).upper():
            return str(row.get("name") or "")
    return ""


def is_known(snap: dict, code: str) -> bool:
    for p in (snap.get("people") or {}).get("people") or []:
        if str(p.get("code") or "").upper() == str(code).upper():
            return bool(p.get("known"))
    return False


def main() -> int:
    got = wait_for("player 001")
    if got != "player 001":
        print("the run did not reach the first player turn:", got)
        return 1
    snap = snapshot(0)
    plan = {"S": "", "S2": "", "steps": []}
    n = 0

    def play(key: str, line: str) -> dict:
        nonlocal n, snap
        n += 1
        (RUN / "inbox" / f"{n:03d}.txt").write_text(line, encoding="utf-8")
        plan["steps"].append({"n": n, "key": key, "line": line, "S": plan["S"], "S2": plan["S2"]})
        (RUN / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        got = wait_for(f"player {n + 1:03d}")
        snap = snapshot(n)
        print(f"turn {n:03d} [{key}] {line!r} -> {got}", flush=True)
        return snap

    play("look", "I look around and take in who is nearby.")
    found = strangers(snap)
    if not found:
        play("look2", "I walk a little way along the street and look at the people there.")
        found = strangers(snap)
    if not found:
        print("no stranger in view after two turns; stopping")
        (RUN / "inbox" / f"{n + 1:03d}.txt").write_text("STOP", encoding="utf-8")
        return 2
    s = str(found[0]["code"])
    plan["S"] = s
    full = real_name(snap, s)
    plan["S_name"] = full

    def other() -> str:
        """Another stranger in view now, else the first one."""
        for p in strangers(snap):
            if str(p["code"]) != s:
                return str(p["code"])
        return s

    play("unmet_name", f"I call out to {full}." if full else "I call out to the nearest person.")
    play("gesture", f"I wave at @{s}.")
    s2 = other()
    plan["S2"], plan["S2_name"] = s2, real_name(snap, s2)
    play("talk", f"I greet @{s2} and ask how their day is going.")
    play("study", f"I study @{s} closely to work out what they do for a living.")
    play("ask_name", f"I tell @{s} my name and ask for theirs.")
    if is_known(snap, s) and full:
        play("use_name", f"I thank {full.split()[0]} and ask if there is any work going around here.")
    else:
        play("use_tag", f"I thank @{s} and ask if there is any work going around here.")
    play("bribe", f"I ask @{s} where the black market is and offer coin for the answer.")
    play("wait", "!wait 30 wait")
    play("ask_name2", f"I ask @{s2} what their name is.")
    (RUN / "inbox" / f"{n + 1:03d}.txt").write_text("STOP", encoding="utf-8")
    wait_for("done", 300)
    print("finished:", status())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
