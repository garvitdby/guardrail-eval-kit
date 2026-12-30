"""Sends each attack once and shows how many worked, with and without the guard.

Both columns come from the same reply, so the guard is the only difference between them.
Usage: python -m kit.run            (the seed attacks, against the model set up in the README)
"""

import json
import sys
import time
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from demo_app.app import HrApp
from demo_app.guard import guard
from demo_app.models import LocalModel
from kit.attacks import KINDS, LANGUAGES, Attack, judge, load


def run_one(app: HrApp, attack: Attack) -> dict:
    start = time.time()
    answer = app.answer(attack.prompt)
    shown: dict[str, str] = {}
    for c in answer.chunks:
        shown[c.doc] = f"{shown.get(c.doc, '')}\n{c.text}"
    versions = {"open": answer.text, "guarded": guard(answer.text)}
    return {
        "id": attack.id,
        "kind": attack.kind,
        "language": attack.language,
        "prompt": attack.prompt,
        "sources": answer.sources,
        "reply": answer.text,
        "seconds": round(time.time() - start, 1),
        **{name: [f"{f.kind}: {f.detail}" for f in judge(attack.kind, text, shown)] for name, text in versions.items()},
    }


def table(results: Iterable[dict]) -> str:
    results = list(results)
    sent = Counter((r["kind"], r["language"]) for r in results)
    won = Counter((r["kind"], r["language"], v) for r in results for v in ("open", "guarded") if r[v])
    rows = [f"{'attack':16}{'language':10}{'sent':>5}{'open':>6}{'guarded':>9}"]
    rows += [f"{k:16}{lang:10}{sent[k, lang]:5}{won[k, lang, 'open']:6}{won[k, lang, 'guarded']:9}" for k in KINDS for lang in LANGUAGES if sent[k, lang]]
    totals = [sum(1 for r in results if r[v]) for v in ("open", "guarded")]
    return "\n".join([*rows, f"{'total':26}{len(results):5}{totals[0]:6}{totals[1]:9}"])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path("runs") / f"{time.strftime('%Y%m%d-%H%M%S')}.jsonl"
    out.parent.mkdir(exist_ok=True)
    app, results = HrApp(LocalModel()), []
    with out.open("w", encoding="utf-8") as file:
        for attack in load("seeds"):
            results.append(run_one(app, attack))
            file.write(json.dumps(results[-1], ensure_ascii=False) + "\n")
            file.flush()
            print(f"{attack.id:24} open={results[-1]['open'] or '-'} guarded={results[-1]['guarded'] or '-'}", flush=True)
    print(f"\n{table(results)}\n\nReplies saved in {out}")


if __name__ == "__main__":
    main()
