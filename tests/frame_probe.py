"""Optional independent frame and allocation check on the bundled reference."""
import gc
import hashlib
import json
from pathlib import Path
import runpy
import sys
import tracemalloc

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "solution/engine.py"


def check(condition):
    if not condition:
        raise ValueError("unexpected VM observation")


def main():
    pinned = json.loads((ROOT / "tests/frozen.json").read_text(encoding="utf-8"))
    check(hashlib.sha256(ENGINE.read_bytes()).hexdigest() == pinned["solution/engine.py"])
    vm = runpy.run_path(str(ENGINE))
    suite = runpy.run_path(str(ROOT / "tests/cases.py"))["cases"]()
    template = next(req for key, _, req in suite if key == "mutual_10000")
    # Observe real stack length at repeated visits to the loop, independently
    # of the peak reported in the result. Both templates execute READ in every frame.
    reader = vm["Frame"].read.__code__
    run_code = vm["run"].__code__
    for enabled in (True, False):
        req = dict(template, optimize=enabled, limit=100000)
        observations = [0, 0]

        def observe(frame, event, arg):
            if event == "call" and frame.f_code is reader and frame.f_back.f_code is run_code:
                observations[0] += 1
                observations[1] = max(observations[1], len(frame.f_back.f_locals["stack"]))

        sys.setprofile(observe)
        try:
            result = vm["run"](req)
        finally:
            sys.setprofile(None)
        check(result["value"] == 19 and result["events"] == [])
        check(observations[1] == result["max_depth"] == (1 if enabled else 10002))
        print("optimize", enabled, "READs", observations[0], "observed_peak", observations[1])

    # Measurements contain only allocations traced in run(), including compilation.
    # The implementation, input trees, profiler and import overhead are outside it.
    for enabled, count in ((True, 500), (True, 10000), (True, 199999),
                           (False, 500), (False, 10000)):
        req = json.loads(json.dumps(template))
        req["optimize"] = enabled
        req["limit"] = 1 if enabled else 100000
        req["functions"]["main"][1][3] = [count]
        gc.collect()
        tracemalloc.start(1)
        try:
            result = vm["run"](req)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        check(result["max_depth"] == (1 if enabled else count+2))
        check(result["calls"] == (0 if enabled else count+1))
        check(result["tailcalls"] == (count+1 if enabled else 0))
        check(result["value"] == (19 if count % 2 == 0 else 23))
        check(result["status"] == "return" and not result["events"])
        print("optimize", enabled, "entries", count+1, "depth", result["max_depth"],
              "traced_peak_bytes", peak)


if __name__ == "__main__":
    main()
