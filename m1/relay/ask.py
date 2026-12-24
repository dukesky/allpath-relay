"""Decision cards (D50): how an executor stops to ask the owner something, and what a question must contain.

An executor that is told it may ask ends its answer with MARK and one JSON object. Everything in it was written by
an executor: it is data, shown to the owner as a quote. His answer steers the work; it grants no permission."""
from __future__ import annotations

import json

MARK = "DECISION NEEDED"
OTHER = "other"
MAX_ASKS = 2          # per task; after that the executor has to finish with what it knows
LIMITS = {"question": 300, "recommend": 80, "why": 400, "context": 1200}

HOW = (" If going on needs a choice that only the owner can make (his taste, his priorities, or two readings of the "
       "request that lead to different work), stop and ask instead of guessing. Do not ask what the files, the memory "
       "or his rules already answer, and do not ask for permission to use a tool. To ask, change no files (changes "
       "are thrown away when you ask) and end your answer with a line that says only " + MARK + " followed by one JSON "
       "object: {\"question\": \"...\", \"options\": [{\"name\": \"short\", \"means\": \"what happens if he picks it\"}], "
       "\"recommend\": \"one option's name\", \"why\": \"...\", \"context\": \"what he must know to decide, for someone who "
       "has not followed the work\"}. Give 2 to 4 options, in the language of owner_words. Above that line write what "
       "you found out so far, since you will start afresh once he has answered.")


def clean(q):
    """The question with known fields only, cut to size, or None if it is not one."""
    if not isinstance(q, dict) or not isinstance(q.get("question"), str) or not q["question"].strip():
        return None
    out = {}
    for k, limit in LIMITS.items():
        v = q.get(k) or ""
        if not isinstance(v, str):
            return None
        out[k] = " ".join(v.split())[:limit]
    options = q.get("options")
    if not isinstance(options, list) or not 2 <= len(options) <= 4:
        return None
    out["options"] = []
    for o in options:
        if not isinstance(o, dict) or not isinstance(o.get("name"), str) or not isinstance(o.get("means", ""), str):
            return None
        out["options"].append({"name": " ".join(o["name"].split())[:80], "means": " ".join(o.get("means", "").split())[:300]})
    names = [o["name"] for o in out["options"]]
    if len(set(names)) != len(names) or not all(names) or OTHER in names or any(n.isdigit() for n in names):
        return None
    if out["recommend"] not in names:
        out["recommend"] = ""
    return out


def extract(answer: str) -> tuple:
    """(answer without the question, question), or (answer, None) when it does not end in a well-formed one."""
    at = (answer or "").rfind(MARK)
    if at < 0:
        return answer, None
    tail = answer[at + len(MARK):]
    a, b = tail.find("{"), tail.rfind("}")
    if a < 0 or b < a:
        return answer, None
    try:
        q = clean(json.loads(tail[a:b + 1]))
    except ValueError:
        return answer, None
    return (answer[:at].rstrip(" \n*#`"), q) if q else (answer, None)
