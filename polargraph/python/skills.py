"""The robot's skills: the one list that the LLM grammar, the prompt, the checker and the regex
baseline are all built from. Add a skill here and everything else picks it up.

A plan is a JSON list of steps, run in order:
    [{"skill": "draw", "subject": "cat", "where": "top_left", "size": "medium"},
     {"skill": "publish", "topic": "tasha", "msg": "done"}]

publish messages can include results from earlier steps: {yaw}, {tilt}, {pen}, {angles}, {drawn}.
"""
import json
import re
from pathlib import Path

DRAWINGS = Path(__file__).with_name("drawings")


def vocabulary():
    """The things the robot can draw = the files in drawings/ (made by laptop/get_drawings.py)."""
    return sorted(json.loads(p.read_text())["word"] for p in DRAWINGS.glob("*.json"))


WHERE = ["center", "top_left", "top", "top_right", "left", "right", "bottom_left", "bottom", "bottom_right"]
SIZE = ["small", "medium", "large"]
IMU = ["yaw", "tilt", "pen", "angles"]   # read_imu values: yaw/tilt from the MPU-6050; pen = pen position,
                                        # angles = arm servo angles (both COMMANDED: no encoders)
RESULTS = ["yaw", "tilt", "pen", "angles", "drawn"]      # what {placeholders} a publish message may use

MAX_TEXT = 40       # LED matrix text (it scrolls)
MAX_MSG = 120       # MQTT reply text
MAX_STEPS = 8       # longest plan we will run
CONFIDENT = 0.85     # below this probability for a draw subject, the robot says it isn't sure
MAX_ASKED = 40      # draw.asked: the user's own words for the thing, copied before choosing a subject


def skills(vocab):
    """name -> {arg: allowed values (list) or a max length (int) for free text}."""
    return {
        "show_matrix": {"text": MAX_TEXT},
        "draw": {"asked": MAX_ASKED, "subject": vocab, "where": WHERE, "size": SIZE},
        "read_imu": {"what": IMU},
        "home": {},
        "publish": {"topic": 60, "msg": MAX_MSG},
        "cannot_do": {"reason": MAX_MSG},
    }


# ---------- GBNF grammar: the LLM can only ever write a plan made of these skills ----------

def _lit(s):
    return '"\\"' + s + '\\""'


def grammar(vocab):
    """A llama.cpp GBNF grammar for a JSON plan. Free text is limited to plain characters (no
    quotes or backslashes), so the output always parses."""
    rules, names = [], []
    for name, args in skills(vocab).items():
        parts = [f'"{{" ws {_lit("skill")} ws ":" ws {_lit(name)}']
        for arg, allowed in args.items():
            value = "text" if isinstance(allowed, int) else "(" + " | ".join(_lit(v) for v in allowed) + ")"
            parts.append(f'"," ws {_lit(arg)} ws ":" ws {value}')
        rule = name.replace("_", "-") + "-step"      # GBNF rule names: letters, digits, dashes
        rules.append(f"{rule} ::= " + " ws ".join(parts) + ' ws "}"')
        names.append(rule)
    return "\n".join([
        'root ::= "[" ws step ("," ws step){0,%d} ws "]"' % (MAX_STEPS - 1),
        "step ::= " + " | ".join(names),
        *rules,
        'text ::= "\\"" [^"\\\\\\n]{0,120} "\\""',
        'ws ::= [ ]?',
    ])


# ---------- the checker: plain code decides whether a plan is allowed to run ----------

TOPIC_OK = re.compile(r"^[A-Za-z0-9_\-/]{1,60}$")


def _words(text):
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def grounded(asked, command):
    """True if the words the model says the user asked for really are in the command. Catches the
    model inventing a request (e.g. copying one of its examples)."""
    words = _words(asked) - {"a", "an", "the", "some", "of"}
    return bool(words) and words <= _words(command)


PLACE_WORDS = {"left", "right", "top", "bottom", "center", "centre", "middle", "upper", "lower", "corner", "up", "down", "above", "below"}
SIZE_WORDS = {"small", "little", "tiny", "mini", "medium", "big", "large", "huge", "giant", "biggest", "smallest"}


def fill_defaults(plan, command):
    """The model copies placements and sizes from its examples ("draw a cat" came out top_left,
    small). It may only choose them if the user said one: otherwise center / medium."""
    words = _words(command)
    for s in plan or []:
        if isinstance(s, dict) and s.get("skill") == "draw":
            if not words & PLACE_WORDS:
                s["where"] = "center"
            if not words & SIZE_WORDS:
                s["size"] = "medium"
    return plan


def check(plan, vocab, own_topics=(), command=None, confidence=None):
    """Return (ok, reason). Nothing physical runs unless this says ok.
    With the command: every drawing, IMU reading and reply topic must come from the user's words.
    With confidence (one probability per draw step, from llm.plan): unsure guesses are refused."""
    if not isinstance(plan, list) or not plan:
        return False, "empty plan"
    if len(plan) > MAX_STEPS:
        return False, f"too many steps ({len(plan)} > {MAX_STEPS})"
    table = skills(vocab)
    draws = [s for s in plan if isinstance(s, dict) and s.get("skill") == "draw"]
    for step, p in zip(draws, confidence or []):          # the most useful reason goes first
        said = str(step.get("asked", "")).lower().strip().removesuffix("s")
        subject = str(step.get("subject", ""))
        if said == subject or set(subject.split()) <= {w.removesuffix("s") for w in _words(said)}:
            continue                                       # the user said the word itself ("ice cream cone"): nothing to guess
        if p is not None and p < CONFIDENT:
            article = "an" if subject[:1] in "aeiou" else "a"
            return False, f"I'm not sure what you mean by {step.get('asked')!r} ({p:.0%} sure it's {article} {subject})"
    for i, step in enumerate(plan, 1):
        name = step.get("skill") if isinstance(step, dict) else None
        if name not in table:
            return False, f"step {i}: unknown skill {name!r}"
        args = table[name]
        extra = set(step) - {"skill"} - set(args)
        if extra:
            return False, f"step {i}: unexpected {sorted(extra)}"
        for arg, allowed in args.items():
            v = step.get(arg)
            if not isinstance(v, str):
                return False, f"step {i}: {name} needs {arg}"
            if isinstance(allowed, int):
                if len(v) > allowed:
                    return False, f"step {i}: {arg} too long"
            elif v not in allowed:
                return False, f"step {i}: {arg}={v!r} not allowed"
        if command is not None:
            if name == "draw" and not grounded(step["asked"], command):
                return False, f"step {i}: you never asked for {step['asked']!r}"
            said = {w.removesuffix("s") for w in _words(command)}
            if name == "read_imu" and step["what"].removesuffix("s") not in said:
                return False, f"step {i}: you never asked for my {step['what']}"
            if name == "publish" and step["topic"].lower() not in command.lower():
                return False, f"step {i}: you never asked for a reply on {step['topic']!r}"
        if name == "publish":
            if not TOPIC_OK.match(step["topic"]) or step["topic"] in own_topics:
                return False, f"step {i}: can't publish to topic {step['topic']!r}"
            for ph in re.findall(r"{(\w*)}", step["msg"]):
                if ph not in RESULTS:
                    return False, f"step {i}: unknown placeholder {{{ph}}}"
    return True, "ok"
