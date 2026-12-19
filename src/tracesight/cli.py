"""Reproducible CLI. Inference and audit commands do not accept root labels."""

import argparse
import json
import platform
import tracemalloc
from pathlib import Path
from time import perf_counter

from . import __version__
from .adapters import file_hash
from .inference import infer
from .model import from_dict


def peak_rss_bytes():
    """Process high-water mark, including native allocations, on Linux and macOS."""
    system = platform.system()
    if system not in {"Darwin", "Linux"}:
        return None
    import resource

    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value if system == "Darwin" else value * 1024


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    solve = commands.add_parser("infer", help="Solve an explicit, provenance-backed state model")
    solve.add_argument("problem", type=Path)
    solve.add_argument("--max-assignments", type=int, default=100_000)
    solve.add_argument("--time-limit", type=float, default=10.0)
    audit_parser = commands.add_parser(
        "audit", help="Audit published logs/traces; enforce semantic gate"
    )
    audit_parser.add_argument("--logs", type=Path, required=True)
    audit_parser.add_argument("--traces", type=Path, required=True)
    diagnosis = commands.add_parser(
        "diagnose", help="Diagnose a case using a reviewed private configuration"
    )
    diagnosis.add_argument(
        "--compare", action="store_true", help="Include matched development controls"
    )
    diagnosis.add_argument(
        "--weight-grid", nargs="+", type=float, help="Development weights including zero"
    )
    diagnosis.add_argument("directory", type=Path)
    diagnosis.add_argument("config", type=Path)
    diagnosis.add_argument("scorer", type=Path)
    diagnosis.add_argument("--max-assignments", type=int, default=100_000)
    diagnosis.add_argument("--time-limit", type=float, default=10.0)
    for command in (solve, audit_parser, diagnosis):
        command.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    start = perf_counter()
    tracemalloc.start()
    inputs = {
        key: file_hash(value)
        for key, value in vars(args).items()
        if key in {"problem", "config", "scorer", "logs", "traces"}
    }
    if args.command == "infer":
        data = json.loads(args.problem.read_text())
        result = infer(from_dict(data), args.max_assignments, args.time_limit)
    elif args.command == "diagnose":
        from .pipeline import diagnose_config

        result = diagnose_config(
            args.directory,
            json.loads(args.config.read_text()),
            json.loads(args.scorer.read_text()),
            compare=args.compare,
            weight_grid=args.weight_grid,
            max_assignments=args.max_assignments,
            time_limit=args.time_limit,
        )
    else:
        from .adapters import audit

        result = audit(args.logs, args.traces)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    result["run"] = {
        "version": __version__,
        "python": platform.python_version(),
        "elapsed_seconds": perf_counter() - start,
        "peak_python_allocated_bytes": peak,
        "peak_process_rss_bytes": peak_rss_bytes(),
        "input_sha256": inputs,
        "memory_note": "Process RSS covers the process lifetime. Python allocation tracking excludes some native memory.",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(f"{result['status']}: {args.out}")


if __name__ == "__main__":
    main()
