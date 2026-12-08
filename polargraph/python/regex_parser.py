"""Model 0: no LLM, just keywords and regular expressions.

This is the honest baseline for the model comparison. It handles commands phrased the way it
expects ("draw a cat in the top left", "write Hi on the LED matrix", "send me your yaw on topic
fred") and fails on anything else: synonyms ("kitty"), unusual word order, or several drawings in
one sentence. Those failures are why the robot needs a language model.
"""
import re

from skills import WHERE

WHERE_WORDS = {w.replace("_", " "): w for w in WHERE} | {"middle": "center", "upper left": "top_left",
                                                         "upper right": "top_right", "lower left": "bottom_left",
                                                         "lower right": "bottom_right"}
SIZE_WORDS = {"small": "small", "little": "small", "tiny": "small", "medium": "medium",
              "big": "large", "large": "large", "huge": "large"}


def parse(command, vocab):
    text = command.strip()
    low = text.lower()
    plan = []

    m = re.search(r"(?:write|type|show|display|put)\s+[\"']?(.+?)[\"']?\s+on\s+the\s+(?:led\s+)?matrix", text, re.I)
    if m:
        plan.append({"skill": "show_matrix", "text": m.group(1)[:40]})

    m = re.search(r"\bdraw\s+(?:a|an|the)?\s*([a-z ]+?)(?:\s+(?:in|at|on)\b|,|\.|\s+and\b|\s+then\b|$)", low)
    if m:
        subject = m.group(1).strip()
        for size in SIZE_WORDS:
            subject = subject.removeprefix(size + " ")
        if subject in vocab:
            where = next((v for k, v in sorted(WHERE_WORDS.items(), key=lambda kv: -len(kv[0])) if re.search(rf"\b{k}\b", low)), "center")
            size = next((v for k, v in SIZE_WORDS.items() if re.search(rf"\b{k}\b", low)), "medium")
            plan.append({"skill": "draw", "asked": subject, "subject": subject, "where": where, "size": size})
        else:
            return [{"skill": "cannot_do", "reason": f"I don't know how to draw {subject!r}"}]

    for what, pat in (("yaw", "yaw"), ("tilt", "tilt"), ("pen", "pen"), ("angles", "angles?")):
        if re.search(rf"\b{pat}\b", low):
            plan.append({"skill": "read_imu", "what": what})

    if re.search(r"\b(go home|home yourself|return home)\b", low):
        plan.append({"skill": "home"})

    m = re.search(r"\btopic\s+[\"']?([\w/\-]+)", text, re.I)
    if m:
        said = re.search(r"\bmessage\s+[\"'](.+?)[\"']", text, re.I)
        results = [s["what"] for s in plan if s["skill"] == "read_imu"]
        if said:
            msg = said.group(1)
        elif results:
            msg = ", ".join(f"{r} {{{r}}}" for r in results)
        else:
            msg = "done"
        plan.append({"skill": "publish", "topic": m.group(1), "msg": msg})

    return plan or [{"skill": "cannot_do", "reason": "I didn't understand that command"}]
