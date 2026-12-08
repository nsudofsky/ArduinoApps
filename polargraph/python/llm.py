"""The LLM: turns one plain-English command into a plan (a JSON list of skills).

It runs on the UNO Q through Arduino's LLM brick, which is llama.cpp's llama-server. We talk to
the server directly (OpenAI-style /v1/chat/completions) because we need two things the brick's
Python wrapper doesn't expose:
  * grammar: a GBNF grammar built from skills.py. While the model picks each next token, any
    token that would break the grammar is masked out, so the output is always a valid plan made of
    real skills and real drawable things. It can still choose the WRONG plan, which is what the
    eval measures.
  * cache_prompt: the long fixed part (rules + examples) is processed once and its attention
    keys/values (the KV cache) are reused, so each command only pays for its own few tokens.

The LLM decides WHAT to do. It never sees coordinates, belt lengths or motors.
"""
import json
import math
import os
import re
import time
import urllib.request

from skills import WHERE, grammar

URL = os.environ.get("LLM_URL", "http://llamacpp-models-runner:9999/v1/chat/completions")
MODEL = os.environ.get("LLM_MODEL", "Qwen3.5-0.8B-Q4_0")


def system_prompt(vocab):
    return f"""You control a robot that draws on a whiteboard and has a small LED matrix.
Turn the user's command into a JSON list of steps, in the order they should happen.

Skills:
- show_matrix(text): show text on the LED matrix.
- draw(asked, subject, where, size): draw one thing on the whiteboard. asked: the user's exact words for the thing. subject: which drawable thing that is. where: {", ".join(WHERE)}. size: small, medium, large (default medium, center).
- read_imu(what): read a value. what: yaw or tilt (the arm's motion sensor), pen (where the pen is), angles (the two arm servo angles).
- home(): move the pen back to its home position.
- publish(topic, msg): send an MQTT message. msg can include {{yaw}}, {{tilt}}, {{pen}}, {{angles}} or {{drawn}} to report earlier results.
- cannot_do(reason): use when the command asks for something the robot cannot do.

The robot can ONLY draw these things: {", ".join(vocab)}.
A different word for the same thing is fine (kitty means cat, automobile means car).
Anything else, even something similar (a lion is not a cat), is cannot_do.
The robot cannot move anywhere, see, hear, look things up, or answer questions.
If any part of the command is impossible, the whole plan is cannot_do, plus a publish step if the user asked for a reply.
Only add publish when the user asks for a message back. Use the topic name they give."""


# Worked examples, sent as earlier chat turns. They never change, so they are cached too.
EXAMPLES = [
    ('Type "Hi" on the LED matrix and then send back on MQTT on topic fred message "I am done"',
     [{"skill": "show_matrix", "text": "Hi"}, {"skill": "publish", "topic": "fred", "msg": "I am done"}]),
    ("draw a little kitty in the top left corner",
     [{"skill": "draw", "asked": "kitty", "subject": "cat", "where": "top_left", "size": "small"}]),
    ("put a big sun above a house and tell me your yaw on topic tasha when you're finished",
     [{"skill": "draw", "asked": "house", "subject": "house", "where": "bottom", "size": "medium"},
      {"skill": "draw", "asked": "sun", "subject": "sun", "where": "top", "size": "large"},
      {"skill": "read_imu", "what": "yaw"},
      {"skill": "publish", "topic": "tasha", "msg": "drew {drawn}, yaw is {yaw}"}]),
    ("where is the pen? send the arm angles too, on topic fred",
     [{"skill": "read_imu", "what": "pen"},
      {"skill": "read_imu", "what": "angles"},
      {"skill": "publish", "topic": "fred", "msg": "pen {pen}, arm angles {angles}"}]),
    ("draw my friend Sam",
     [{"skill": "cannot_do", "reason": "I can't draw people"}]),
    ("draw a dragon and let me know on topic fred",
     [{"skill": "cannot_do", "reason": "I can't draw a dragon"},
      {"skill": "publish", "topic": "fred", "msg": "Sorry, I can't draw a dragon"}]),
    ("drive over to the kitchen",
     [{"skill": "cannot_do", "reason": "I can't move around, I can only draw on my whiteboard"}]),
]


def messages(command, vocab):
    msgs = [{"role": "system", "content": system_prompt(vocab)}]
    for cmd, plan in EXAMPLES:
        msgs += [{"role": "user", "content": cmd}, {"role": "assistant", "content": json.dumps(plan, separators=(",", ":"))}]
    return msgs + [{"role": "user", "content": command}]


def plan(command, vocab, model=MODEL, url=URL, use_grammar=True, timeout=180):
    """Return (plan or None, info). info has the raw text and timings for the eval and /status."""
    body = {
        "model": model,
        "messages": messages(command, vocab),
        "temperature": 0,
        "max_tokens": 300,
        "cache_prompt": True,
        "chat_template_kwargs": {"enable_thinking": False},
        "logprobs": True,
    }
    if use_grammar:
        body["grammar"] = grammar(vocab)
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.loads(r.read())
    text = out["choices"][0]["message"]["content"]
    t = out.get("timings", {})
    info = {"raw": text, "seconds": round(time.time() - t0, 2), "model": model,
            "prompt_tokens": t.get("prompt_n"), "cached_tokens": t.get("cache_n"),
            "prompt_ms": t.get("prompt_ms"), "gen_tokens": t.get("predicted_n"), "gen_ms": t.get("predicted_ms")}
    try:
        steps = json.loads(text)
    except ValueError:
        return None, info
    info["confidence"] = subject_confidence(text, out["choices"][0].get("logprobs") or {})
    return steps, info


def subject_confidence(text, logprobs):
    """How sure the model was of each draw subject: the probability (softmax output) of the token
    where it started writing the subject. A synonym it knows ("kitty" -> cat) comes out high, a
    wild guess ("portrait" -> cat) low. The probability is the model's own, before the grammar
    removed the options that weren't allowed, so it also drops when the model wanted to say
    something that isn't on the list (it wanted "rose", not "flower")."""
    tokens = logprobs.get("content") or []
    starts, pos = [], 0
    for t in tokens:
        starts.append(pos)
        pos += len(t["token"])
    out = []
    for m in re.finditer(r'"subject":\s*"', text):
        at = m.end()                                   # first character of the subject's value
        i = max(j for j, st in enumerate(starts) if st <= at) if starts else None
        if i is not None and starts[i] + len(tokens[i]["token"]) <= at and i + 1 < len(tokens):
            i += 1                                     # that token ended right before the value
        out.append(round(math.exp(tokens[i]["logprob"]), 3) if i is not None else None)
    return out

