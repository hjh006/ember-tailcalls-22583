"""Regression checks for the unoptimized language. Run beside engine.py."""

from copy import deepcopy
import unittest

from engine import run


def program(body, *, limit=64, **functions):
    return {"functions": {"main": [[], body], **functions},
            "limit": limit, "optimize": False}


class Baseline(unittest.TestCase):
    def check(self, request, value, *, status="return", calls=0, depth=1, events=()):
        original = deepcopy(request)
        first = run(request)
        self.assertEqual(request, original)
        self.assertEqual(run(request), first)
        self.assertEqual(request, original)
        self.assertEqual(set(first), {"status", "value", "events", "max_depth",
                                      "calls", "tailcalls", "sites"})
        self.assertIsInstance(first["sites"], list)
        self.assertEqual({k: v for k, v in first.items() if k != "sites"},
                         dict(status=status, value=value, calls=calls, tailcalls=0,
                              max_depth=depth, events=list(events)))

    def test_capture_and_shadowing(self):
        body = ["let", "x", 100,
                ["let", "f", ["call", "factory", ["fn", "factory"], [41]],
                 ["add", ["var", "x"], ["call", "use", ["var", "f"], [1]]]]]
        factory = [["x"], ["lambda", ["y"], ["add", ["var", "x"], ["var", "y"]]]]
        self.check(program(body, factory=factory), 142, calls=2, depth=2)

    def test_overflow_after_operands(self):
        body = ["catch", ["ensure", "end",
                          ["call", "blocked", ["seq", ["emit", "callee", 0], ["fn", "f"]],
                           [["emit", "left", 1], ["emit", "right", 2]]]],
                "n", ["var", "n"]]
        self.check(program(body, f=[["x", "y"], 9], limit=1), -9001,
                   events=[["emit", "callee", 0], ["emit", "left", 1],
                           ["emit", "right", 2], ["cleanup", "end"]])

    def test_throw_skips_operands_and_restores_scope(self):
        protected = ["let", "x", 99,
                     ["add", 300, ["call", "first", ["fn", "fail"], []]]]
        handler = ["add", ["var", "x"], ["var", "error"]]
        body = ["let", "x", 4, ["add", 7, ["catch", protected, "error", handler]]]
        fail = [[], ["ensure", "outer", ["ensure", "inner",
                     ["mul", ["throw", 21], ["emit", "skipped", 0]]]]]
        self.check(program(body, fail=fail), 32, calls=1, depth=2,
                   events=[["cleanup", "inner"], ["cleanup", "outer"]])

    def test_handler_does_not_recapture_itself(self):
        body = ["ensure", "outer", ["catch", ["throw", 6], "e",
                                   ["throw", ["mul", ["var", "e"], -2]]]]
        self.check(program(body), -12, status="throw", events=[["cleanup", "outer"]])

    def test_success_path(self):
        body = ["catch", ["ensure", "ok",
                          ["if", ["lt", 3, 9], ["emit", "ok", 8], ["throw", 5]]],
                "unused", ["throw", 11]]
        self.check(program(body), 8, events=[["emit", "ok", 8], ["cleanup", "ok"]])

    def test_iterative_calls_at_limit(self):
        n = ["var", "n"]
        loop = [["n"], ["if", ["eq", n, 0], 17,
                         ["call", "step", ["fn", "loop"], [["sub", n, 1]]]]]
        body = ["call", "start", ["fn", "loop"], [2000]]
        self.check(program(body, loop=loop, limit=2002), 17, calls=2001, depth=2002)
        self.check(program(body, loop=loop, limit=2001), -9001,
                   status="throw", calls=2000, depth=2001)


if __name__ == "__main__":
    unittest.main()
