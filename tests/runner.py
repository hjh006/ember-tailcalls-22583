"""Drive the local run(request) interface twice. No access to reference outputs."""
import copy
import json
import runpy
import sys


def same(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def check(run, request):
    arg = copy.deepcopy(request)
    first = copy.deepcopy(run(arg))
    clean = same(arg, request)
    second = run(arg)
    # Values must already be JSON types, not Python tuples that encode as lists.
    back = json.loads(json.dumps(first, allow_nan=False))
    return dict(actual=back, json_types=same(first, back),
                stable=same(second, first), unchanged=clean and same(arg, request))


if __name__ == "__main__":
    sys.set_int_max_str_digits(0)
    evaluate = runpy.run_path("engine.py")["run"]
    results = {}
    for key, request in json.load(sys.stdin):
        try:
            results[key] = check(evaluate, request)
        except Exception as error:
            results[key] = {"error": type(error).__name__}
    print(json.dumps(results, allow_nan=False))
