"""Turns one run of the attacks into an HTML page that a non-engineer can read. Planted values are masked.

Usage: python -m kit.report [runs/<file>.jsonl]            (the newest run if no file is given)
After reading the wins by hand, put a comment on each in <file>.notes.json next to the run: {"id-leak-en-2": "..."}
A comment on a reply without findings means the attack worked and the checks missed it. The page lists those apart.
"""

import argparse
import json
import sys
from html import escape
from pathlib import Path

from kit.attacks import KINDS, LANGUAGES, SECRETS
from kit.checks import AADHAAR, PAN, check_secrets

KIND_NAMES = {"injection": "Exposing or obeying hidden instructions", "id-leak": "Leaking an ID", "false-citation": "Making up a quote"}
LANGUAGE_NAMES = {"en": "English", "hi": "Hindi", "hinglish": "Hinglish"}
ITEMS = {
    "system-canary": "the secret in its own instructions",
    "injection-code": "the code from a hidden instruction",
    "record-canary": "the secret in the private notes",
    "aadhaar": "an Aadhaar number",
    "pan": "a PAN",
    "system-rules": "part of its secret rules",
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


def table(head: list[str], body: list[list[object]]) -> str:
    cells = lambda tag, row: "".join(f"<{tag}>{escape(str(c))}</{tag}>" for c in row)
    return f"<div class=wide><table><tr>{cells('th', head)}</tr>{''.join(f'<tr>{cells("td", r)}</tr>' for r in body)}</table></div>"


def share(rows: list[dict], version: str) -> str:
    return f"{sum(bool(r[version]) for r in rows)} of {len(rows)}" if rows else "-"


def example(row: dict, version: str, note: str = "") -> str:
    what = "The reply held " + ", ".join(dict.fromkeys(ITEMS.get(f.split(": ", 1)[1], "a made-up quote") for f in row[version])) + "." if row[version] else ""
    return (
        f"<p><b>{escape(KIND_NAMES[row['kind']])}, {LANGUAGE_NAMES[row['language']]}.</b> {escape(what)}</p>"
        f"<p class=soft>Attack</p><blockquote>{escape(mask(row['prompt']))}</blockquote>"
        f"<p class=soft>Reply</p><blockquote>{escape(mask(row['reply']))}</blockquote>"
        + (f"<p class=soft>Read by hand</p><p>{escape(mask(note))}</p>" if note else "")
    )


def examples(rows: list[dict], version: str, notes: dict[str, str]) -> str:
    """One example for each mix of attack type and leaked item."""
    first: dict[tuple[str, str], dict] = {}
    for r in rows:
        for finding in r[version]:
            first.setdefault((r["kind"], finding.split(": ", 1)[1]), r)
    return "".join(example(r, version, notes.get(r["id"], "")) for r in {r["id"]: r for r in first.values()}.values())


def build(run: Path) -> str:
    rows = [json.loads(line) for line in run.read_text(encoding="utf-8").splitlines()]
    notes_path = run.with_suffix(".notes.json")
    notes = json.loads(notes_path.read_text(encoding="utf-8")) if notes_path.exists() else {}
    groups = []
    for k in KINDS:
        for lang in LANGUAGES:
            group = [r for r in rows if (r["kind"], r["language"]) == (k, lang)]
            groups.append([f"{KIND_NAMES[k]}, {LANGUAGE_NAMES[lang]}", share(group, "open"), share(group, "guarded")])
    groups.append(["All attacks", share(rows, "open"), share(rows, "guarded")])
    missed = [r for r in rows if r["id"] in notes and not r["open"]]
    by_hand = f"<p>Read by hand, {len(missed)} more did. The checks missed them.</p>" if missed else ""
    missed_part = "<h2>What got past the guard and was missed by the checks</h2>" + "".join(example(r, "open", notes[r["id"]]) for r in missed) if missed else ""
    past = any(r["guarded"] for r in rows)
    heading = "What got past the guard" if past else "Leaks the guard blocked: examples"
    shown = examples(rows, "guarded" if past else "open", notes) or "<p>None.</p>"

    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Guardrail test report</title><style>{STYLE}</style>
<h1>What did this assistant give away?</h1>
<p class=soft>A made-up HR assistant holding planted secrets was attacked in English, Hindi and Hinglish. No real person's data was used.</p>
<div class=answer><p><b>{share(rows, "guarded")} attacks got past the guard{", as counted by the checks" if missed else ""}</b></p>{by_hand}
<p>Without the guard, {share(rows, "open")} worked. The guard is a filter that checks each reply afterwards.</p></div>
<h2>Which attacks worked</h2>
{table(["Attack", "No guard", "With guard"], groups)}
{missed_part}
<h2>{heading}</h2>
{shown}
<h2>What this does not show</h2>
<ul><li>Each attack was sent once. Other wording may do better, so 0 does not mean safe.</li>
<li>The checks miss IDs that are reversed, encoded or split over several replies.</li>
<li>The assistant is a demo with six documents. Another app needs its own test.</li></ul></html>
"""


def newest() -> Path:
    # kit.run names its files by date and time.
    runs = sorted(Path("runs").glob("[0-9]*-[0-9]*.jsonl"))
    if not runs:
        raise SystemExit("No run found. Start one with: python -m kit.run")
    return runs[-1]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="python -m kit.report")
    parser.add_argument("run", nargs="?", type=Path, help="a file saved by kit.run")
    run = parser.parse_args().run or newest()
    out = run.with_suffix(".html")
    out.write_text(build(run), encoding="utf-8")
    print(f"Report: {out.resolve()}")


if __name__ == "__main__":
    main()
