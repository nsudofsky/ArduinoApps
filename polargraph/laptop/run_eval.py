"""Compare planners on the test set, using the real model server on the UNO Q.

First forward the board's LLM server to the laptop (the app must be running, it starts the server):
    adb forward tcp:9999 tcp:9999
Then:
    .venv/bin/python ArduinoApps/polargraph/laptop/run_eval.py                      (all planners)
    .venv/bin/python ArduinoApps/polargraph/laptop/run_eval.py --planners regex qwen
    .venv/bin/python ArduinoApps/polargraph/laptop/run_eval.py --report             (table from saved results)

A planner is scored on the robot's FINAL decision, after the same plain-code check the robot runs:
what it would actually do, or that it refused. Results go to laptop/eval_results/<planner>.jsonl,
one line per command, written as it goes (a stopped run keeps what it finished; rerun to continue).
"""
import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))

import llm                                   # noqa: E402
import regex_parser                          # noqa: E402
from skills import check, fill_defaults, vocabulary   # noqa: E402
from eval_set import CASES, REFUSE           # noqa: E402

URL = "http://127.0.0.1:9999/v1/chat/completions"
OWN = ("ME193/q/tasha/cmd", "ME193/q/tasha/status", "ME193/q/tasha/reply")
PLANNERS = {
    "regex": {"kind": "regex"},
    "qwen": {"kind": "llm", "model": "Qwen3.5-0.8B-Q4_0", "grammar": True},
    "gemma": {"kind": "llm", "model": "gemma-3-1b-it-Q4_0", "grammar": True},
    "qwen-nogrammar": {"kind": "llm", "model": "Qwen3.5-0.8B-Q4_0", "grammar": False},
}
OUT = HERE / "eval_results"


def outcome(steps, command, vocab, confidence=None):
    """What the robot would actually do with this plan: REFUSE, or the list of key actions."""
    if not steps or not isinstance(steps, list):
        return REFUSE
    if any(isinstance(s, dict) and s.get("skill") == "cannot_do" for s in steps):
        return REFUSE
    steps = fill_defaults(json.loads(json.dumps(steps)), command)
    ok, _ = check(steps, vocab, own_topics=OWN, command=command, confidence=confidence)
    if not ok:
        return REFUSE
    keys = {"draw": ("subject", "where", "size"), "show_matrix": ("text",), "read_imu": ("what",),
            "publish": ("topic",), "home": ()}
    return [tuple([s["skill"], *[s[k] for k in keys[s["skill"]]]]) for s in steps]


def run(name, vocab):
    cfg = PLANNERS[name]
    OUT.mkdir(exist_ok=True)
    path = OUT / f"{name}.jsonl"
    done = {json.loads(l)["command"] for l in path.read_text().splitlines()} if path.exists() else set()
    with path.open("a") as f:
        for cat, command, want in CASES:
            if command in done:
                continue
            info, steps, valid = {}, None, True
            t0 = time.time()
            if cfg["kind"] == "regex":
                steps = regex_parser.parse(command, vocab)
            else:
                try:
                    steps, info = llm.plan(command, vocab, model=cfg["model"], url=URL, use_grammar=cfg["grammar"])
                except Exception as e:
                    info = {"error": str(e)}
                valid = steps is not None
            got = outcome(steps, command, vocab, info.get("confidence"))
            want_n = want if want == REFUSE else [tuple(w) for w in want]
            row = {"category": cat, "command": command, "correct": got == want_n, "valid_json": valid,
                   "got": got, "want": want, "plan": steps, "seconds": round(time.time() - t0, 2),
                   **{k: info.get(k) for k in ("confidence", "prompt_tokens", "cached_tokens", "gen_tokens", "raw", "error")}}
            f.write(json.dumps(row) + "\n")
            f.flush()
            print(f"{name:>15} {'OK  ' if row['correct'] else 'MISS'} {row['seconds']:5.1f}s  {command[:60]:<60} got {got}", flush=True)


def report():
    """Re-scores the saved plans with the CURRENT checker, so checker changes need no new model runs."""
    rows = {p.stem: [json.loads(l) for l in p.read_text().splitlines()] for p in sorted(OUT.glob("*.jsonl"))}
    vocab = vocabulary()
    for rs in rows.values():
        for r in rs:
            if r["plan"] is not None or r["want"] == REFUSE:
                r["got"] = outcome(r["plan"], r["command"], vocab, r.get("confidence"))
                want = r["want"] if r["want"] == REFUSE else [list(w) for w in r["want"]]
                got = r["got"] if r["got"] == REFUSE else [list(g) for g in r["got"]]
                r["correct"] = got == want
    cats = list(dict.fromkeys(c for c, _, _ in CASES))
    print(f"\n{'':15}" + "".join(f"{c[:11]:>12}" for c in cats) + f"{'ALL':>8}{'refuse ok':>11}{'wrong act':>11}{'json ok':>9}{'s/cmd':>7}")
    for name, rs in rows.items():
        by = defaultdict(list)
        for r in rs:
            by[r["category"]].append(r["correct"])
        refusals = [r for r in rs if r["want"] == REFUSE]
        actions = [r for r in rs if r["want"] != REFUSE]
        # the dangerous mistake: doing something when it should refuse, or doing the wrong thing
        wrong_action = sum(r["got"] != REFUSE and not r["correct"] for r in rs)
        line = f"{name:15}" + "".join(f"{sum(by[c])}/{len(by[c])}".rjust(12) if by[c] else f"{'-':>12}" for c in cats)
        line += f"{sum(r['correct'] for r in rs) / len(rs):8.0%}"
        line += f"{sum(r['correct'] for r in refusals)}/{len(refusals)}".rjust(11)
        line += f"{wrong_action}/{len(rs)}".rjust(11)
        line += f"{sum(r['valid_json'] for r in rs)}/{len(rs)}".rjust(9)
        line += f"{sum(r['seconds'] for r in rs) / len(rs):7.1f}"
        print(line)
    print("\n'wrong act' = it did something, and it was the wrong thing (the bad kind of mistake: a refusal is safe).")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--planners", nargs="*", default=list(PLANNERS))
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    if not a.report:
        V = vocabulary()
        for p in a.planners:
            run(p, V)
    report()
