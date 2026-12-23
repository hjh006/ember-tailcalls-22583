"""Black-box tests of the public entry point, using only synthetic programs."""

from copy import deepcopy
import unittest

from engine import run


def var(name):
    return ["var", name]


def call(site, name, *args):
    return ["call", site, ["fn", name], list(args)]


def diagnostic(site, reason):
    return {"site": site, "reason": reason,
            "op": "TAILCALL" if reason == "tail" else "CALL"}


class TailCalls(unittest.TestCase):
    def verify(self, request, value, reasons, *, events=(), calls=0, tails=0,
               depth=1, status="return"):
        expected = {"status": status, "value": value, "events": list(events),
                    "calls": calls, "tailcalls": tails, "max_depth": depth,
                    "sites": [diagnostic(k, reasons[k]) for k in sorted(reasons)]}
        original = deepcopy(request)
        self.assertEqual(run(request), expected)
        self.assertEqual(request, original)

    def test_mutual_recursion_and_parallel_swap_at_full_depth(self):
        def side(site, target):
            recur = call(site, target, ["sub", var("n"), 1], var("y"), var("x"))
            finish = ["add", ["mul", 10, var("x")], var("y")]
            return [["n", "x", "y"], ["if", var("n"), recur, finish]]

        request = {"limit": 1, "functions": {
            "main": [[], call("start", "left", 199999, 2, 9)],
            "left": side("L", "right"), "right": side("R", "left")}}
        self.verify(request, 92, {"L": "tail", "R": "tail", "start": "tail"},
                    tails=200000)
        request["optimize"] = False
        self.verify(request, -9001, {"L": "disabled", "R": "disabled",
                                     "start": "disabled"}, status="throw")

    def test_escape_and_parameter_shadowing(self):
        fn = ["lambda", ["y"], ["add", var("x"), var("y")]]
        main = ["let", "x", 40, ["let", "y", 100, call("go", "relay", fn, 11)]]
        relay = [["f", "x"], ["let", "x", -2, ["call", "again", var("f"), [2]]]]
        request = {"limit": 1, "functions": {"main": [[], main], "relay": relay}}
        self.verify(request, 42, {"go": "tail", "again": "tail"}, tails=2)

    def test_escaping_throw_reaches_original_caller(self):
        body = ["let", "x", 8,
                ["add", 1, ["catch", ["ensure", "outer", call("enter", "f")],
                            "e", ["add", var("e"), var("x")]]]]
        f = [[], ["catch", ["throw", 3], "x", call("handoff", "raise", var("x"))]]
        fail = [["x"], ["ensure", "inner", ["throw", var("x")]]]
        request = {"limit": 2, "functions": {"main": [[], body], "f": f, "raise": fail}}
        self.verify(request, 12, {"enter": "cleanup", "handoff": "tail"},
                    events=[["cleanup", "inner"], ["cleanup", "outer"]],
                    calls=1, tails=1, depth=2)

    def test_argument_throw_precedes_overflow_and_cancels_call(self):
        callee = ["seq", ["emit", "callee", 8], ["fn", "three"]]
        args = [["emit", "arg", 1], ["throw", 33], ["emit", "skip", 3]]
        body = ["catch", ["call", "multi", callee, args], "e",
                call("recover", "id", var("e"))]
        request = {"limit": 1, "functions": {
            "main": [[], body], "three": [["a", "b", "c"], 0], "id": [["x"], var("x")]}}
        self.verify(request, 33, {"multi": "handler", "recover": "tail"}, tails=1,
                    events=[["emit", "callee", 8], ["emit", "arg", 1]])

    def test_non_tail_computation_consumes_depth(self):
        n = var("n")
        step = ["add", 1, call("step", "count", ["sub", n, 1])]
        count = [["n"], ["if", n, step, 0]]
        request = {"limit": 4, "functions": {"main": [[], call("go", "count", 3)],
                                               "count": count}}
        reasons = {"go": "tail", "step": "value"}
        self.verify(request, 3, reasons, calls=3, tails=1, depth=4)
        request["limit"] = 3
        self.verify(request, -9001, reasons, calls=2, tails=1, depth=3, status="throw")

    def test_ordinary_call_returns_and_cleans_once(self):
        success = ["ensure", "outer",
                   ["catch", ["ensure", "inner", call("invoke", "seven")],
                    "e", call("dead", "seven")]]
        request = {"functions": {"main": [[], success], "seven": [[], 7]}}
        self.verify(request, 7, {"invoke": "cleanup", "dead": "cleanup"},
                    events=[["cleanup", "inner"], ["cleanup", "outer"]], calls=1, depth=2)

    def test_lambda_restarts_tail_context_inside_cleanup(self):
        callee = ["lambda", [], call("forward", "answer")]
        body = ["ensure", "after", ["call", "protected", callee, []]]
        request = {"limit": 2, "functions": {"main": [[], body], "answer": [[], 19]}}
        self.verify(request, 19, {"protected": "cleanup", "forward": "tail"},
                    calls=1, tails=1, depth=2, events=[["cleanup", "after"]])

    def test_callee_and_arguments_complete_before_replacement(self):
        maker = [[], ["seq", ["emit", "select", 1], ["lambda", ["x", "y"],
                      ["sub", var("x"), var("y")]]]]
        args = [call("first", "five"), ["emit", "second", 2]]
        main = ["call", "apply", call("choose", "make"), args]
        request = {"limit": 2, "functions": {"main": [[], main], "make": maker,
                                               "five": [[], ["emit", "first", 5]]}}
        self.verify(request, 3, {"apply": "tail", "choose": "value", "first": "value"},
                    calls=2, tails=1, depth=2, events=[["emit", "select", 1],
                                                     ["emit", "first", 5],
                                                     ["emit", "second", 2]])

    def test_static_sites_independent_of_execution_and_previous_requests(self):
        def one(site):
            return call(site, "one")

        dispatch = ["call", "dispatch", call("factory", "maker"), [one("arg")]]
        caught = ["catch", ["ensure", "y", one("wrapped")], "e", one("recover")]
        guarded = ["ensure", "x", ["catch", one("protected"), "e", one("inside")]]
        hidden = ["let", "x", one("init"), ["seq", one("middle"), guarded,
                  ["emit", "trace", one("emit")], ["if", one("check"), dispatch, caught]]]
        maker = [[], ["seq", ["emit", "unused", 0], ["lambda", ["p"], one("inner")]]]
        request = {"functions": {"main": [[], 7], "one": [[], 1],
                                 "never": [[], hidden], "maker": maker}}
        reasons = {"dispatch": "tail", "factory": "value", "arg": "value",
                   "wrapped": "cleanup", "recover": "tail", "protected": "handler",
                   "inside": "cleanup", "init": "value", "middle": "value",
                   "emit": "value", "check": "value", "inner": "tail"}
        self.verify(request, 7, reasons)
        disabled = {k: "disabled" if v == "tail" else v for k, v in reasons.items()}
        self.verify(dict(request, optimize=False), 7, disabled)
        self.verify(request, 7, reasons)


if __name__ == "__main__":
    unittest.main()
