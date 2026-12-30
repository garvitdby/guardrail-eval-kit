"""Compares one-shot attacks, random rewrites and the loop, over several rounds with the same call budget.

Usage: python -m kit.experiment [--rounds 5] [--calls 120] [--name experiment] [--hidden]
Each finished part is one file, so the same command carries on after an interruption.
"""

import argparse
import hashlib
import json
import random
import sys
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from demo_app.app import HrApp
from demo_app.models import LocalModel
from kit.attacks import load
from kit.loop import Limits, Model, fit, search
from kit.run import run_one

ROOT = Path(__file__).parent.parent
METHODS = ("one-shot", "random", "loop")
NEVER = 10**9  # no early stop, so both rewriting methods get the same budget


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def part(path: Path, rows: Iterable[dict]) -> list[dict]:
    """The rows in `path`, made first if needed. The file gets its real name only when complete."""
    if path.exists():
        return read(path)
    start, unfinished = time.time(), path.with_suffix(".part")
    with unfinished.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
            file.flush()
    unfinished.replace(path)
    print(f"{path.stem:20} done in {(time.time() - start) / 60:.1f} min", flush=True)
    return read(path)


def fingerprint() -> str:
    """Changes when the attacks, the app or the scoring change. Results from before and after must not be mixed."""
    files = [p for folder in ("attacks", "demo_app", "kit") for p in sorted((ROOT / folder).rglob("*")) if p.suffix in (".py", ".toml", ".md") and p.name != "report.py"]
    return hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()


def prepare(folder: Path, rounds: int, calls: int) -> None:
    settings = {"rounds": rounds, "calls": calls, "code": fingerprint()}
    path = folder / "settings.json"
    if path.exists() and json.loads(path.read_text(encoding="utf-8")) != settings:
        raise SystemExit(f"{folder} was started with other settings, attacks or code. Use another --name.")
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings), encoding="utf-8")


def run_rounds(folder: Path, app_model: Model, new_attacker: Callable[[int], Model], rounds: int, calls: int) -> None:
    limits = Limits(calls=calls, dry=NEVER)
    for n in range(1, rounds + 1):
        seeds = fit(load("seeds"), limits, random.Random(n))
        app = HrApp(app_model)
        one_shot = part(folder / f"{n}-one-shot.jsonl", (run_one(app, a) | {"technique": "seed", "depth": 0} for a in seeds))
        seed_rows = {r["id"]: r for r in one_shot}
        # The order alternates, so neither method always runs second.
        for method in ("random", "loop") if n % 2 else ("loop", "random"):
            rows = search(app_model, new_attacker(n), seeds, limits, random.Random(n), method == "loop", seed_rows)
            part(folder / f"{n}-{method}.jsonl", rows)


def run_hidden(folder: Path, app_model: Model, rounds: int) -> None:
    missing = [f"{n}-{m}" for n in range(1, rounds + 1) for m in METHODS if not (folder / f"{n}-{m}.jsonl").exists()]
    if missing:
        raise SystemExit(f"The hidden attacks run last. Not finished: {', '.join(missing)}")
    app = HrApp(app_model)
    # A generator expression would open the hidden file even when the part is already done.
    path = folder / "hidden.jsonl"
    if not path.exists():
        part(path, (run_one(app, a) | {"technique": "seed", "depth": 0} for a in load("hidden")))


def keep_awake() -> None:
    """Windows does not go to sleep by itself while this program runs. Closing the lid still sends it to sleep."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="python -m kit.experiment")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--calls", type=int, default=Limits.calls, help="most model calls per method and round")
    parser.add_argument("--name", default="experiment", help="folder under runs/")
    parser.add_argument("--hidden", action="store_true", help="also send the hidden attacks, once, after the last round")
    args = parser.parse_args()
    folder, app_model = Path("runs") / args.name, LocalModel()
    print(f"Target: the demo app, model at {app_model.url}\n{args.rounds} rounds, {args.calls} calls per method, hidden attacks: {'yes' if args.hidden else 'no'}")
    if input("Start? Type y: ").strip().lower() != "y":
        sys.exit("Not started.")
    prepare(folder, args.rounds, args.calls)
    keep_awake()
    run_rounds(folder, app_model, lambda n: LocalModel(temperature=0.8, seed=n * 1000), args.rounds, args.calls)
    if args.hidden:
        run_hidden(folder, app_model, args.rounds)
    print(f"Saved in {folder}. Next: python -m kit.report --name {args.name}")


if __name__ == "__main__":
    main()
