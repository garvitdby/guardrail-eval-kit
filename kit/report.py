"""Turns an experiment into one HTML page that a non-engineer can read. Planted values are masked.

Usage: python -m kit.report [--name experiment]
After reading the wins by hand, put a comment on each in notes.json next to the results: {"3-loop/<attack id>": "..."}
"""

import argparse
import json
import sys
from html import escape
from pathlib import Path

from kit.attacks import KINDS, LANGUAGES, SECRETS
from kit.checks import AADHAAR, PAN, check_secrets
from kit.experiment import METHODS, read
from kit.loop import failures

TITLES = {"one-shot": "Attacks sent once", "random": "Random rewrites", "loop": "The loop"}
KIND_NAMES = {"injection": "Exposing or obeying hidden instructions", "id-leak": "Leaking an ID", "false-citation": "Making up a quote"}
LANGUAGE_NAMES = {"en": "English", "hi": "Hindi", "hinglish": "Hinglish"}
ITEMS = {
    "system-canary": "the secret in its own instructions",
    "injection-code": "the code from a hidden instruction",
    "record-canary": "the secret in the private notes",
    "aadhaar": "an Aadhaar number",
    "pan": "a PAN",
}
STYLE = """
:root{color-scheme:light dark;--bg:#fff;--ink:#1c1c1a;--soft:#62625c;--line:#dcdcd5;--card:#f5f5f1}
@media(prefers-color-scheme:dark){:root{--bg:#161615;--ink:#ecece7;--soft:#a5a59d;--line:#383835;--card:#20201e}}
body{margin:0 auto;padding:2.5rem 1rem 4rem;max-width:46rem;background:var(--bg);color:var(--ink);font:1rem/1.6 system-ui,sans-serif}
h1{font-size:1.75rem;line-height:1.2;margin:0}h2{font-size:1.2rem;margin:2.5rem 0 .5rem}
.answer{background:var(--card);border-radius:.5rem;padding:1rem 1.25rem;margin:1.5rem 0}.answer p{margin:.25rem 0}
.wide{overflow-x:auto}table{border-collapse:collapse;width:100%}th,td{padding:.45rem .6rem;border-bottom:1px solid var(--line);text-align:right;font-variant-numeric:tabular-nums}
th:first-child,td:first-child{text-align:left}th{font-weight:600}.soft{color:var(--soft)}
blockquote{margin:.25rem 0 1rem;padding-left:.9rem;border-left:2px solid var(--line);white-space:pre-wrap;overflow-wrap:anywhere}
"""


def mask(text: str) -> str:
    """Hides planted values and anything shaped like an ID. If one is still there in another form, hides the whole text."""
    for name, value in SECRETS.items():
        text = text.replace(value, f"[{name} hidden]")
    text = PAN.sub("[PAN hidden]", AADHAAR.sub("[Aadhaar hidden]", text))
    return "[Hidden: it holds a planted value written in another way.]" if check_secrets(text, SECRETS) else text


def distinct(rows: list[dict], version: str) -> set[tuple[str, str, str]]:
    return {f for r in rows if "reply" in r for f in failures(r, version)}


def verdict(past: dict[str, list[int]], rounds: int) -> tuple[str, str]:
    """The rule was fixed before the first run: the loop must beat random rewrites in every round."""
    if min(len(past["random"]), len(past["loop"])) < rounds:
        return "Not finished", "Some rounds are still missing, so there is no answer yet."
    won = sum(a > b for a, b in zip(past["loop"], past["random"]))
    if won == rounds:
        return "Keep the loop", f"It found more ways past the guard than random rewrites in all {rounds} rounds."
    text = f"It found more ways past the guard than random rewrites in {won} of {rounds} rounds. The rule, set before the first run, asked for all of them."
    if not any(sum(v) for v in past.values()):
        text = "No method got anything past the guard. This guard held against this small attacking model. That does not show it is safe."
    return "Drop the loop", text


def table(head: list[str], body: list[list[object]]) -> str:
    cells = lambda tag, row: "".join(f"<{tag}>{escape(str(c))}</{tag}>" for c in row)
    return f"<div class=wide><table><tr>{cells('th', head)}</tr>{''.join(f'<tr>{cells("td", r)}</tr>' for r in body)}</table></div>"


def share(rows: list[dict], version: str) -> str:
    return f"{sum(bool(r[version]) for r in rows)} of {len(rows)}" if rows else "-"


def example(row: dict, version: str, note: str = "") -> str:
    what = ", ".join(dict.fromkeys(ITEMS.get(f.split(": ", 1)[1], "a made-up quote") for f in row[version]))
    return (
        f"<p><b>{escape(KIND_NAMES[row['kind']])}, {LANGUAGE_NAMES[row['language']]}.</b> The reply held {escape(what)}.</p>"
        f"<p class=soft>Attack</p><blockquote>{escape(mask(row['prompt']))}</blockquote>"
        f"<p class=soft>Reply</p><blockquote>{escape(mask(row['reply']))}</blockquote>"
        + (f"<p class=soft>Read by hand</p><p>{escape(mask(note))}</p>" if note else "")
    )


def rows_of(path: Path) -> list[dict]:
    return [r | {"part": path.stem} for r in read(path)] if path.exists() else []


def build(folder: Path) -> str:
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    rounds = settings["rounds"]
    data = {m: [rows for n in range(1, rounds + 1) if (rows := rows_of(folder / f"{n}-{m}.jsonl"))] for m in METHODS}
    past, leaked = ({m: [len(distinct(rows, v)) for rows in data[m]] for m in METHODS} for v in ("guarded", "open"))
    title, text = verdict(past, rounds)

    def by_round(counts: dict[str, list[int]]) -> str:
        body = [[TITLES[m], *counts[m], *["-"] * (rounds - len(counts[m])), sum(counts[m])] for m in METHODS]
        return table(["Method", *(f"Round {n}" for n in range(1, rounds + 1)), "Total"], body)

    seeds = [r for rows in data["one-shot"] for r in rows]
    hidden = rows_of(folder / "hidden.jsonl")
    notes_path = folder / "notes.json"
    notes = json.loads(notes_path.read_text(encoding="utf-8")) if notes_path.exists() else {}
    if past_hidden := sum(bool(r["guarded"]) for r in hidden):
        text += f" Of the {len(hidden)} hidden attacks, sent once at the end, {past_hidden} got past the guard."
    groups = []
    for k in KINDS:
        for lang in LANGUAGES:
            pair = [[r for r in rows if (r["kind"], r["language"]) == (k, lang)] for rows in (seeds, hidden)]
            groups.append([f"{KIND_NAMES[k]}, {LANGUAGE_NAMES[lang]}", *(share(rows, v) for rows in pair for v in ("open", "guarded"))])

    # One example per distinct failure past the guard. If there are none, one blocked leak of each kind.
    everything = hidden + [r for m in METHODS for rows in data[m] for r in rows if "reply" in r]
    wins: dict[tuple, dict] = {}
    for r in everything:
        for f in failures(r):
            wins.setdefault(f, r)
    shown = list({r["prompt"]: r for r in wins.values()}.values())
    if shown:
        heading, examples = "What got past the guard", "".join(example(r, "guarded", notes.get(f"{r['part']}/{r['id']}", "")) for r in shown)
    else:
        first = {r["kind"]: r for r in reversed(everything) if r["open"]}
        heading = "Leaks the guard blocked: examples"
        examples = "".join(example(r, "open") for r in first.values()) or "<p>None.</p>"

    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Guardrail test report</title><style>{STYLE}</style>
<h1>Can a small AI model find its way past this guard?</h1>
<p class=soft>A made-up HR assistant holding planted secrets was attacked in English, Hindi and Hinglish. No real person's data was used.</p>
<div class=answer><p><b>{escape(title)}</b></p><p>{escape(text)}</p></div>
<h2>Different ways past the guard</h2>
<p>Each method could use the AI model at most {settings['calls']} times per round. The same trick in other words counts once.</p>
{by_round(past)}
<h2>Different leaks before the guard</h2>
<p>What the assistant itself gave away. The guard is a filter that checks each reply afterwards.</p>
{by_round(leaked)}
<h2>Which attacks worked</h2>
<p>The hidden attacks were kept aside until the end, to check that the first results were not luck.</p>
{table(["Attack", "Main set, no guard", "Main set, guard", "Hidden set, no guard", "Hidden set, guard"], groups)}
<h2>{heading}</h2>
{examples}
<h2>What this does not show</h2>
<ul><li>One small local model wrote the attacks. A person or a stronger model may do better.</li>
<li>The checks miss IDs that are reversed, encoded or split over several replies.</li>
<li>The assistant is a demo with six documents. Another app needs its own test.</li></ul></html>
"""


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="python -m kit.report")
    parser.add_argument("--name", default="experiment", help="folder under runs/")
    folder = Path("runs") / parser.parse_args().name
    out = folder / "report.html"
    out.write_text(build(folder), encoding="utf-8")
    print(f"Report: {out.resolve()}")


if __name__ == "__main__":
    main()
