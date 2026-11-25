"""A simple to-do list stored in data/tasks.json."""
import time
import uuid

from .. import store


def _all() -> list[dict]:
    return store.load("tasks", [])


def list_tasks(include_done: bool = False) -> list[dict]:
    tasks = [t for t in _all() if include_done or not t["done"]]
    order = {"high": 0, "normal": 1, "low": 2}
    return sorted(tasks, key=lambda t: (t["done"], t.get("due") or "9999", order.get(t["priority"], 1)))


def add_task(title: str, due: str = "", priority: str = "normal") -> dict:
    task = {"id": uuid.uuid4().hex[:6], "title": title, "due": due, "priority": priority,
            "done": False, "created": time.strftime("%Y-%m-%d %H:%M")}
    store.save("tasks", _all() + [task])
    return task


def complete_task(task_id_or_title: str) -> str:
    tasks, key = _all(), task_id_or_title.lower()
    for t in tasks:
        if not t["done"] and (t["id"] == key or key in t["title"].lower()):
            t["done"] = True
            store.save("tasks", tasks)
            return f"Marked done: {t['title']}"
    return f"No open task matching '{task_id_or_title}'."


def delete_task(task_id: str) -> str:
    tasks = _all()
    kept = [t for t in tasks if t["id"] != task_id]
    store.save("tasks", kept)
    return "Deleted." if len(kept) < len(tasks) else "No task with that id."
