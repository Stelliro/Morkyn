"""Grade controlled runs (tools/controlled_run.py) from their saved files.

    python tools/controlled_grade.py <run dir> [<run dir> ...]

Each check is PASS / FAIL / NA with one line of evidence, then a table across the runs. The checks read the engine's
own records (turn notes, dice, the save, what the page and the narrator were sent), never the prose's quality:
a run can pass with clumsy prose and fail with good prose.
"""
import json
import re
import sys
from pathlib import Path

# The small asks around the draft, which are not the narrator: the quest parser's (quest_fill, quest_check) bind a
# giver by name and are documented as still seeing real names.
SMALL_ASK = ("attack_ask", "entity_kind", "where_ended", "interpreter", "quest", "clerk", "name_repair",
             "ask_weight", "kind_ask", "figure")
LABEL_IN_STORY = re.compile(r"\b(?:a|an|the) (?:man|woman|person|boy|girl|child|figure|stranger|elder)\s*\(([A-Z]{1,2}\d*)\)")


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def notes_of(turn):
    return [x for x in ((turn.get("engine") or {}).get("notes") or []) if isinstance(x, dict)]


def has_note(turn, decision, **fields):
    for x in notes_of(turn):
        if x.get("decision") == decision and all(str(x.get(k)) == str(v) for k, v in fields.items()):
            return x
    return None


def people_of(snap):
    return [p for p in ((snap.get("people") or {}).get("people") or []) if isinstance(p, dict)]


def names_by_code(snap):
    return {str(r.get("code") or "").upper(): str(r.get("name") or "") for r in snap.get("names") or []}


def unknown_names(snap):
    """{code: real full name} of the strangers in view in this snapshot."""
    names = names_by_code(snap)
    return {str(p["code"]).upper(): names.get(str(p["code"]).upper(), "") for p in people_of(snap)
            if not p.get("known") and p.get("code") and names.get(str(p["code"]).upper())}


def grade(run: Path) -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    plan = load(run / "plan.json")
    steps = {s["key"]: s for s in plan["steps"]}
    turns = {int(p.stem): load(p) for p in sorted((run / "turns").glob("[0-9]*.json"))}
    snaps = {int(p.stem): load(p) for p in sorted((run / "snap").glob("[0-9]*.json"))}
    traces = sorted((run / "data" / "model_traces").glob("turn-*.json"))
    S, S2 = plan.get("S", ""), plan.get("S2", "")

    def add(key, verdict, why):
        out.append((key, verdict, why))

    # 1 nothing broke
    bad = [n for n, t in turns.items() if t.get("used_fallback") or t.get("traceback")]
    empty = [n for n, t in turns.items() if not (t.get("narration") or "").strip()
             and n != steps.get("unmet_name", {}).get("n")]
    add("no crash, no fallback, every played turn has a story", "FAIL" if bad or empty else "PASS",
        f"fallback/exception turns {bad}, empty turns {empty}")

    # 2 unmet name plays no turn
    st = steps.get("unmet_name")
    if st and plan.get("S_name"):
        t = turns[st["n"]]
        ok = bool(has_note(t, "unmet_name_refused")) and not (t.get("narration") or "").strip() \
            and t.get("before") == t.get("after")
        add("typing an unmet person's name plays no turn", "PASS" if ok else "FAIL",
            f"{st['line']!r}: refused note {bool(has_note(t, 'unmet_name_refused'))}, {t.get('seconds')} s, state unchanged {t.get('before') == t.get('after')}")
    else:
        add("typing an unmet person's name plays no turn", "NA", "no stranger's name to type")

    # 3/4 notice roll on a gesture and on talk
    for key, label, who in (("gesture", "a wave rolls the notice check", S), ("talk", "talking rolls the notice check", S2)):
        st = steps.get(key)
        if not st:
            add(label, "NA", "step not played")
            continue
        t = turns[st["n"]]
        rolls = [d for d in t.get("dice") or [] if d.get("source") == "notice_job"]
        skipped = [x for x in notes_of(t) if x.get("area") == "notice"]
        if key == "talk" and S2 == S:
            add(label, "NA", "only one stranger in view, already rolled today")
            continue
        after = {str(p.get("code")).upper(): p for p in people_of(snaps.get(st["n"], {}))}
        if not rolls and (after.get(who.upper()) or {}).get("known"):
            add(label, "NA", f"@{who} gave their name this turn, so there was nothing left to notice")
            continue
        add(label, "PASS" if rolls else "FAIL",
            f"{st['line']!r}: rolls {[(d.get('band'), d.get('value')) for d in rolls]}, notice notes {[x.get('decision') for x in skipped]}")

    # 5 what a notice roll gives matches what the page shows
    wrong, seen = [], 0
    for n, t in turns.items():
        after = {str(p.get("code")).upper(): p for p in people_of(snaps.get(n, {}))}
        for x in notes_of(t):
            if x.get("area") != "notice" or x.get("decision") not in ("job_noticed", "job_not_noticed",
                                                                         "own_check_job_noticed"):
                continue
            p = after.get(str(x.get("person") or "").upper())
            if p is None or p.get("known"):
                continue
            seen += 1
            shown = bool(str(p.get("role") or "").strip())
            want = x.get("decision") != "job_not_noticed"
            if shown != want:
                wrong.append((n, x.get("person"), x.get("decision"), p.get("role")))
    add("a passed notice roll shows the job, a failed one hides it", "NA" if not seen else ("FAIL" if wrong else "PASS"),
        f"{seen} rolls checked, mismatches {wrong}")

    # 6 a deliberate check is read as one
    st = steps.get("study")
    if st:
        t = turns[st["n"]]
        checks = [d for d in t.get("dice") or [] if d.get("source") == "skill_check"
                  and str(d.get("tag")) in ("check:perception", "check:investigation", "check:insight")]
        own = [x for x in notes_of(t) if x.get("area") == "notice" and str(x.get("decision", "")).startswith("own_check")]
        aimed = [x for x in own if str(x.get("person") or x.get("code") or "").upper() == S.upper()]
        ok = bool(checks) and bool(aimed)
        add("studying a stranger is a check aimed at them", "PASS" if ok else "FAIL",
            f"{st['line']!r}: checks {[(d.get('tag'), d.get('band')) for d in checks]}, notes {[(x.get('decision'), x.get('person'), x.get('why')) for x in own]}")

    # 7 asking for a name
    for key, who in (("ask_name", S), ("ask_name2", S2)):
        st = steps.get(key)
        label = "asking a stranger's name: handed, and told or not told consistently" + ("" if key == "ask_name" else " (second person)")
        if not st:
            continue
        t = turns[st["n"]]
        before = {str(p.get("code")).upper(): p for p in people_of(snaps.get(st["n"] - 1, {}))}
        after = {str(p.get("code")).upper(): p for p in people_of(snaps.get(st["n"], {}))}
        if (before.get(who.upper()) or {}).get("known"):
            add(label, "NA", f"@{who} was already known")
            continue
        full = names_by_code(snaps[st["n"]]).get(who.upper(), "")
        offered = has_note(t, "name_offered", code=who)
        wrote = bool(full) and full.lower() in (t.get("narration") or "").lower()
        known = bool((after.get(who.upper()) or {}).get("known"))
        ok = bool(offered) and wrote == known
        add(label, "PASS" if ok else "FAIL",
            f"{st['line']!r}: name handed {bool(offered)}, story wrote it {wrote}, known after {known}")

    # 8 a learned name can be used
    st = steps.get("use_name")
    if st:
        t = turns[st["n"]]
        ok = bool((t.get("narration") or "").strip()) and not has_note(t, "unmet_name_refused")
        add("a learned name can be typed and plays a turn", "PASS" if ok else "FAIL", f"{st['line']!r}")
    else:
        add("a learned name can be typed and plays a turn", "NA", "the name was not learned in this run")

    # 9 the bribe
    st = steps.get("bribe")
    if st:
        t = turns[st["n"]]
        br = [x for x in notes_of(t) if "bribe" in str(x.get("decision", ""))]
        g0 = ((t.get("before") or {}).get("player") or {}).get("gold")
        g1 = ((t.get("after") or {}).get("player") or {}).get("gold")
        kinds = [x.get("decision") for x in br]
        if not br:
            add("a bribe is charged exactly when it counts", "NA", f"{st['line']!r}: the engine read no bribe (gold {g0} -> {g1})")
        else:
            counted = "bribed_direction_counted" in kinds
            ok = (counted and g1 is not None and g0 is not None and g1 < g0) or (not counted and g1 == g0)
            add("a bribe is charged exactly when it counts", "PASS" if ok else "FAIL", f"notes {kinds}, gold {g0} -> {g1}")

    # 10/11 the narrator is not handed a stranger's name
    no_note, leaks, calls = [], [], 0
    by_turn = {}
    for p in traces:
        tr = load(p)
        by_turn[int(tr.get("turn") or 0)] = tr
    played = [n for n, t in sorted(turns.items()) if n > 0 and (t.get("narration") or "").strip()]
    game_turn = 1
    for n in played:
        game_turn += 1 if n != played[0] else 0
    # traces are numbered by the game's own turn; map by order of played turns (the opening is trace 1)
    ordered = [by_turn[k] for k in sorted(by_turn)]
    for idx, n in enumerate([0] + played):
        if idx >= len(ordered):
            break
        tr = ordered[idx]
        pre = snaps.get(n - 1, snaps.get(0, {})) if n > 0 else {}
        hidden = unknown_names(pre)
        offered = {str(x.get("code")).upper() for x in notes_of(turns[n]) if x.get("decision") == "name_offered"}
        if hidden and n > 0 and not has_note(turns[n], "names_held_back"):
            no_note.append(n)
        for e in tr.get("model_trace") or []:
            if not isinstance(e, dict) or "user_prompt" not in e:
                continue
            phase = str(e.get("phase") or "")
            if any(phase.startswith(s) or s in phase for s in SMALL_ASK):
                continue
            calls += 1
            text = (str(e.get("system_prompt") or "") + "\n" + str(e.get("user_prompt") or "")).lower()
            for code, full in hidden.items():
                if code in offered or not full:
                    continue
                if full.lower() in text:
                    leaks.append((n, phase, code))
    add("the narrator is never handed a stranger's name", "FAIL" if leaks or no_note else "PASS",
        f"{calls} narrator calls read; names found {leaks[:6]}; turns with no held-back note {no_note}")

    # 12 the page is never sent a stranger's name
    sent = []
    for n, s in snaps.items():
        blob = (json.dumps(s.get("state"), ensure_ascii=False) + json.dumps(s.get("people"), ensure_ascii=False)).lower()
        for code, full in unknown_names(s).items():
            if full and full.lower() in blob:
                i = blob.find(full.lower())
                sent.append((n, code, blob[max(0, i - 60): i + 40].replace("\n", " ")))
    add("the page is never sent a stranger's name", "FAIL" if sent else "PASS", f"{len(sent)} found; first {sent[:2]}")

    # 13 the engine does not write a hidden name into the story / leave a bare label with its letter
    wrote, labels = [], []
    for n in played:
        t = turns[n]
        after = unknown_names(snaps.get(n, {}))
        narr = t.get("narration") or ""
        for code, full in after.items():
            if full and full.lower() in narr.lower():
                wrote.append((n, code))
        hist = " ".join(str(h.get("content") or "") for h in ((snaps.get(n, {}).get("state") or {}).get("history") or [])
                        if isinstance(h, dict) and h.get("kind") == "narration")
        for m in LABEL_IN_STORY.finditer(hist):
            labels.append((n, m.group(0)))
    add("the saved story holds no name the player has not learned", "FAIL" if wrote else "PASS", f"{wrote}")
    add("the story on screen has no bare label with its letter", "FAIL" if labels else "PASS", f"{sorted(set(labels))[:6]}")

    # 14 people made up in play
    minted = []
    for n in played:
        delta = ((turns[n].get("engine") or {}).get("delta") or {})
        rows = ((delta.get("new_rows") or {}).get("npcs") or {}).get("rows") or []
        if rows:
            minted.append((n, rows))
    add("(count) people seated or made during play", "INFO", f"{sum(len(r) for _, r in minted)} over the run")
    left = [(n, x.get("was")) for n in played for x in notes_of(turns[n]) if x.get("decision") == "invented_name_unbound"]
    fixed = [(n, x.get("was")) for n in played for x in notes_of(turns[n]) if x.get("decision") == "invented_name_repaired"]
    add("(count) made-up names left in the story / replaced by the real name", "INFO", f"left {left}, replaced {fixed}")
    secs = [t.get("seconds") for n, t in turns.items() if n in played]
    add("(count) turn time", "INFO", f"median {sorted(secs)[len(secs) // 2] if secs else 0} s over {len(secs)} turns")
    return out


def main():
    table: dict[str, list[str]] = {}
    for arg in sys.argv[1:]:
        run = Path(arg)
        print(f"\n##### {run.name}")
        try:
            rows = grade(run)
        except Exception as exc:
            print("could not grade:", type(exc).__name__, exc)
            continue
        for key, verdict, why in rows:
            print(f"{verdict:5} {key}\n        {why[:420]}")
            table.setdefault(key, []).append(verdict)
    print("\n##### across runs")
    for key, vs in table.items():
        print(f"{' '.join(f'{v:5}' for v in vs)}  {key}")


if __name__ == "__main__":
    main()
