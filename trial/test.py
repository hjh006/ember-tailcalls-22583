"""Extra Ember regressions. Run with python3 -B test.py."""

import unittest
from copy import deepcopy

from engine import run


def call(site, name="f", *args):
    return ["call", site, ["fn", name], list(args)]


def program(body, **functions):
    return {"functions": {"main": [[], body], **functions}}


class TailCalls(unittest.TestCase):
    def check(self, request, reasons, value, *, status="return", calls=0,
              tailcalls=0, depth=1, events=()):
        sites = [{"site": s, "op": "TAILCALL" if r == "tail" else "CALL",
                  "reason": r} for s, r in sorted(reasons.items())]
        self.assertEqual(run(request), dict(status=status, value=value,
                         calls=calls, tailcalls=tailcalls, max_depth=depth,
                         sites=sites, events=list(events)))

    def test_default_disabled_and_isolation(self):
        req = dict(program(call("init", "id", 7), id=[["x"], ["var", "x"]]),
                   limit=1)
        original = deepcopy(req)
        self.check(req, {"init": "tail"}, 7, tailcalls=1)
        self.check(dict(req, optimize=False), {"init": "disabled"},
                   -9001, status="throw")
        self.check(program(8), {}, 8)
        self.check(req, {"init": "tail"}, 7, tailcalls=1)
        self.assertEqual(req, original)

    def test_dead_sites_and_context_precedence(self):
        # All these sites are compiled even though main returns immediately.
        hidden = ["seq", ["emit", "out", call("emit")],
                  ["throw", call("payload")],
                  ["ensure", "A", ["catch", call("inner"), "e", call("H")]],
                  ["catch", ["ensure", "B", call("nested")], "x", call("mid")],
                  ["let", "x", call("bind"),
                   ["if", call("cond"),
                    ["call", "apply", call("F", "maker"), [call("arg")]],
                    ["catch", call("guard"), "e", call("last")]]]]
        req = program(["if", 1, 5, call("dead")], f=[[], 0], unused=[[], hidden],
                      maker=[[], ["fn", "id"]], id=[["z"], ["var", "z"]],
                      factory=[[], ["ensure", "C", ["lambda", [], call("lambda")]]])
        reasons = dict.fromkeys(["emit", "payload", "mid", "bind", "cond",
                                 "F", "arg"], "value")
        reasons.update(inner="handler", H="cleanup", nested="cleanup", guard="handler")
        for flag in (True, False):
            reasons.update(dict.fromkeys(["dead", "apply", "last", "lambda"],
                                         "tail" if flag else "disabled"))
            self.check(dict(req, optimize=flag), reasons, 5)

    def test_mutual_recursion_at_one_frame(self):
        n = ["var", "n"]
        def step(site, other, done):
            return [["n"], ["if", n, call(site, other, ["sub", n, 1]), done]]
        req = program(call("begin", "even", 199999),
                      even=step("A", "odd", 1), odd=step("B", "even", 0))
        self.check(dict(req, limit=1), dict.fromkeys(["A", "B", "begin"], "tail"),
                   0, tailcalls=200000)

    def test_non_tail_recursion_still_overflows(self):
        n = ["var", "n"]
        rec = [["n"], ["if", n, ["add", 1, call("grow", "rec", ["sub", n, 1])], 12]]
        req = program(call("first", "rec", 6), rec=rec)
        why = {"first": "tail", "grow": "value"}
        self.check(dict(req, limit=7), why, 18, calls=6, tailcalls=1, depth=7)
        self.check(dict(req, limit=6), why, -9001, status="throw",
                   calls=5, tailcalls=1, depth=6)

    def test_simultaneous_arguments_and_order(self):
        x, y = ["var", "x"], ["var", "y"]
        forward = [["x", "y"], ["call", "swap",
                   ["seq", ["emit", "callee", 0], ["fn", "digits"]],
                   [["emit", "a", y], ["emit", "b", x]]]]
        digits = [["x", "y"], ["add", ["mul", 10, x], y]]
        req = program(call("start", "flip", 2, 7), flip=forward, digits=digits)
        self.check(dict(req, limit=1), {"start": "tail", "swap": "tail"},
                   72, tailcalls=2, events=[["emit", "callee", 0],
                                           ["emit", "a", 7], ["emit", "b", 2]])

    def test_closure_crosses_two_replacements(self):
        # The saved x is still 31 even after two bindings of x have changed.
        x = ["var", "x"]
        add = ["lambda", ["y"], ["add", x, ["var", "y"]]]
        body = ["let", "x", 31, ["let", "saved", add,
                ["let", "x", 40, call("pass", "apply", ["var", "saved"], 11)]]]
        apply = [["func", "x"], ["call", "use", ["var", "func"], [x]]]
        req = program(body, apply=apply)
        self.check(dict(req, limit=1), {"pass": "tail", "use": "tail"},
                   42, tailcalls=2)

    def test_aborted_tailcall_never_counted(self):
        body = ["call", "pending", ["seq", ["emit", "target", 1], ["fn", "sum"]],
                [["emit", "left", 2], ["ensure", "arg", ["throw", 15]],
                 ["emit", "never", 3]]]
        req = program(body, sum=[["a", "b", "c"], 1])
        self.check(dict(req, limit=1), {"pending": "tail"}, 15, status="throw",
                   events=[["emit", "target", 1], ["emit", "left", 2],
                           ["cleanup", "arg"]])

    def test_tail_throw_reaches_outer_frame(self):
        body = ["let", "x", 5, ["add", 100, ["catch",
                ["ensure", "outer", ["let", "x", 999, call("enter", "a")]],
                "err", ["add", ["var", "x"], ["var", "err"]]]]]
        a = [[], ["catch", ["throw", 7], "err", call("relay", "b", ["var", "err"])]]
        b = [["x"], ["ensure", "inner", ["throw", ["var", "x"]]]]
        req = program(body, a=a, b=b)
        self.check(dict(req, limit=2), {"enter": "cleanup", "relay": "tail"},
                   112, calls=1, tailcalls=1, depth=2,
                   events=[["cleanup", "inner"], ["cleanup", "outer"]])

    def test_full_stack_catch_then_tailcall(self):
        body = ["catch", ["ensure", "done", call("no", "f", ["emit", "arg", 6])],
                "err", call("yes", "f", ["var", "err"])]
        req = program(body, f=[["x"], ["sub", 0, ["var", "x"]]])
        self.check(dict(req, limit=1), {"no": "cleanup", "yes": "tail"}, 9001,
                   tailcalls=1, events=[["emit", "arg", 6], ["cleanup", "done"]])

    def test_successful_handler_protected_return(self):
        body = ["ensure", "done", ["catch", call("enter", "a"), "e", ["throw", 0]]]
        req = program(body, a=[[], call("step", "b")], b=[[], 12])
        self.check(dict(req, limit=2), {"enter": "handler", "step": "tail"}, 12,
                   calls=1, tailcalls=1, depth=2, events=[["cleanup", "done"]])


if __name__ == "__main__":
    unittest.main()
