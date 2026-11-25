"""Long-term memory: little facts about you that Lyra keeps between conversations."""
import time

from .. import store


def remember(fact: str) -> str:
    facts = store.load("memory", [])
    facts.append({"fact": fact, "at": time.strftime("%Y-%m-%d")})
    store.save("memory", facts[-200:])
    return "Got it, I'll remember that."


def forget(text: str) -> str:
    facts = store.load("memory", [])
    kept = [f for f in facts if text.lower() not in f["fact"].lower()]
    store.save("memory", kept)
    return f"Forgot {len(facts) - len(kept)} item(s)."


def as_text() -> str:
    facts = store.load("memory", [])
    return "\n".join(f"- {f['fact']} (noted {f['at']})" for f in facts) or "(nothing yet)"
