"""Deterministic, valid Ember inputs. Helpers construct syntax, never results."""

from copy import deepcopy
from random import Random


def var(name):
    return ["var", name]


def call(site, target, *args):
    return ["call", site, ["fn", target] if isinstance(target, str) else target, list(args)]


def emit(tag, value):
    return ["emit", tag, value]


def ensure(tag, body):
    return ["ensure", tag, body]


def let(name, initial, body):
    return ["let", name, initial, body]


def request(main, limit, **others):
    return {"functions": {"main": [[], main], **others}, "limit": limit}


def identity():
    return [["x"], var("x")]


def _mutual():
    def step(site, target, answer):
        return [["n"], ["if", var("n"), call(site, target, ["sub", var("n"), 1]), answer]]

    return request(call("start", "even", 10000), 1,
                   even=step("even->odd", "odd", 19), odd=step("odd->even", "even", 23))


def _closure_chain():
    # Self-application keeps a handler in the caller. No extra frame is
    # available inside the loop, including when control transfers to escape.
    again = call("loop", var("self"), var("self"), ["sub", var("n"), 1],
                 var("escape"), var("mark"))
    step = ["lambda", ["self", "n", "escape", "mark"],
            ["if", var("n"), again, call("exit", var("escape"), emit("at_exit", var("mark")))]]
    escape = ["lambda", ["z"], ensure("inside", ["throw", ["add", var("z"), var("mark")]])]
    start = call("entry", var("step"), var("step"), 10000, escape, 7)
    rescue = call("recover", "add", emit("caught", var("e")), var("mark"))
    body = let("mark", 37, let("step", step, ["catch", ensure("outside", start), "e", rescue]))
    return request(body, 2, add=[["a", "b"], ["add", var("a"), var("b")]])


def _swap():
    callee = ["seq", emit("target", 0), ["fn", "pair"]]
    flipped = call("flip", callee, emit("first", var("y")), emit("second", var("x")))
    pair = [["x", "y"], ["add", ["mul", var("x"), 100], var("y")]]
    return request(call("begin", "swap", 3, 8), 2, swap=[["x", "y"], flipped], pair=pair)


def _escape():
    save = ["lambda", ["x"], ["add", ["mul", 10, var("n")], ["add", var("v"), var("x")]]]
    step = ["if", ["eq", var("n"), 6],
            let("v", 13, call("save", "walk", 5, save)),
            ["if", var("n"), call("walk", "walk", ["sub", var("n"), 1], var("read")),
             let("v", 99, call("read", var("read"), 2))]]
    return request(call("start", "walk", 6, ["lambda", ["x"], -1]), 1,
                   walk=[["n", "read"], let("x", 404, step)])


def _cleanup():
    die = [[], ensure("callee", ["throw", emit("source", 4)])]
    handler = ensure("rethrow", ["throw", emit("again", ["add", var("e"), 3])])
    guarded = ["catch", ensure("first", call("die", "die")), "e", handler]
    recovered = ensure("recovered", emit("last", var("e")))
    return request(["catch", ensure("outer", guarded), "e", recovered], 2, die=die)


def _restore():
    fault = let("x", -44, let("e", -99, ["throw", emit("hidden", var("x"))]))
    handler = ["seq", emit("outer-x", var("x")), emit("error", var("e"))]
    body = ["seq", ["catch", fault, "e", handler], emit("outer-e", var("e")), var("x")]
    return request(let("x", 9, let("e", 70, body)), 1)


def _non_tail(n, limit):
    step = ["if", var("n"), ["add", 1, call("descend", "count", ["sub", var("n"), 1])], 0]
    guarded = ["catch", ensure("count", call("count", "count", n)), "e", emit("caught", var("e"))]
    return request(guarded, limit, count=[["n"], step])


def _static():
    """Dormant sites in all contexts. No event or call can execute."""
    def one(site):
        return call(site, "id", 1)

    indirect = call("K", call("kF", "make"), one("kA"))
    choose = ["if", one("kC"), indirect, one("K2")]
    protected = ensure("wrap", ["catch", one("H"), "e", one("C")])
    nested = ["catch", ensure("deeper", one("C2")), "e", one("H2")]
    deferred = let("slot", one("10"), ["seq", one("2"), choose])
    dead = ["seq", protected, ["catch", nested, "e", one("v")],
            emit("e", one("E")), ["throw", one("T")], deferred]
    separate = ["catch", one("A"), "e", ["seq", one("w"), one("B")]]
    # The lambda is a bound value inside ensure. Its body starts fresh at tail.
    body = ensure("unreachable", let("unused", ["lambda", [], dead], one("U")))
    main = ["if", 0, body, 42]
    return request(main, 1, id=identity(), make=[[], ["fn", "id"]], unused=[[], separate])


def _argument_throw():
    target = ["seq", emit("target", 1), ["fn", "third"]]
    fail = ensure("bad", ["throw", emit("failure", 7)])
    args = [emit("first", 5), fail, call("skipped", "id", emit("third", 8))]
    body = ["catch", call("aborted", target, *args), "e", call("rescue", "id", var("e"))]
    return request(body, 1, third=[["a", "b", "c"], var("c")], id=identity())


def _variants(seed):
    """Small trees with mixed exits, repeated local names and indirect calls."""
    rng = Random(seed)
    serial = 0

    def name():
        nonlocal serial
        serial += 1
        return "s" + str(serial)

    def build(depth):
        if not depth:
            return rng.choice([var("x"), rng.randrange(-20, 21), call(name(), "id", var("x"))])

        def sub():
            return build(depth - 1)

        kind = rng.randrange(10)
        if kind == 0:
            return let("x", sub(), sub())
        if kind == 1:
            return ["if", ["lt", var("x"), rng.randrange(-2, 3)], sub(), sub()]
        if kind == 2:
            return ["seq", sub(), sub()]
        if kind == 3:
            return ["catch", sub(), "x", sub()]
        if kind == 4:
            return ensure(name(), sub())
        if kind == 5:
            return ["throw", sub()]
        if kind == 6:
            return emit(name(), sub())
        if kind == 7:
            return call(name(), ["lambda", ["x"], sub()], sub())
        if kind == 8:
            return call(name(), ["seq", emit(name(), var("x")), ["fn", "id"]], sub())
        return [rng.choice(["add", "sub", "mul", "eq", "lt"]), sub(), sub()]

    body = let("x", rng.randrange(-4, 5), build(5))
    return request(body, rng.randrange(1, 5), id=identity())


def cases():
    rows = []

    def add(key, group, req, legacy=None):
        req["optimize"] = True
        rows.append((key, group, req))
        if legacy:
            rows.append((legacy, "legacy", dict(deepcopy(req), optimize=False)))

    add("mutual_10000", "core", _mutual(), "disabled_mutual")
    add("closure_throw_10000", "core", _closure_chain(), "disabled_closure")
    add("swap_order", "core", _swap(), "disabled_swap")
    add("escaped_capture", "core", _escape())
    add("cleanup_rethrow", "core", _cleanup(), "disabled_cleanup")
    add("handler_restore", "core", _restore())
    add("non_tail_limit", "edge", _non_tail(9, 5), "disabled_non_tail")
    add("non_tail_exact", "edge", _non_tail(3, 5))
    add("non_tail_deep", "edge", _non_tail(1500, 1502))
    add("nested_sites", "edge", _static(), "disabled_sites")
    add("arg_throw", "edge", _argument_throw(), "disabled_argument")
    add("at_limit_tail", "edge", request(call("pass", "id", 7), 1, id=identity()), "disabled_tail")

    # Handler removal before executing its body permits a tail call even
    # though the original protected expression needed a handler.
    branch = ["catch", call("full", "id", emit("ready", 5)), "err",
              call("allowed", "id", emit("overflow", var("err")))]
    add("full_then_rescue", "core", request(branch, 1, id=identity()), "disabled_rescue")

    good = ["catch", ensure("out", ensure("in", call("ok", "id", emit("input", 7)))),
            "e", call("dead", "id", 33)]
    add("cleanup_success", "core", request(good, 2, id=identity()))
    nested = ensure("outer", ensure("inner", call("last", "id", emit("start", 8))))
    add("ensure_limit", "edge", request(nested, 1, id=identity()))
    add("ensure_exact", "core", request(deepcopy(nested), 2, id=identity()))
    failed = call("never", ["throw", emit("callee", 3)], emit("skipped", 8))
    add("callee_throw", "edge", request(ensure("leave", failed), 1))
    add("throw_in_throw", "edge", request(["throw", ["throw", 23]], 1))

    factory = [["x"], ["lambda", ["y"], ["add", var("x"), var("y")]]]
    applied = call("apply", call("factory", "make", emit("capture", 7)),
                   call("arg", "id", emit("param", 5)))
    add("higher_order", "core", request(applied, 2, make=factory, id=identity()),
        "disabled_higher_order")
    saved = ["catch", let("x", -1, call("raise", "fail")), "e",
             ["lambda", [], ["sub", var("x"), var("e")]]]
    use = let("f", saved, let("x", 30, let("e", 100, call("invoke", var("f")))))
    add("escaped_handler", "core", request(let("x", 9, use), 2, fail=[[], ["throw", 8]]))

    choose = ["if", call("if", "id", -2), ["seq", call("seq", "id", emit("a", 1)),
              let("x", call("let", "id", emit("b", 2)), ["seq", call("last", "id", var("x"))])],
              call("dead", "id", emit("bad", 90))]
    add("tail_inheritance", "core", request(choose, 2, id=identity()))
    cycle = ["if", var("x"), call("next", "f", ["sub", var("x"), 1]), 13]
    add("no_stack_leak", "core", request(["add", call("a", "f", 9), call("b", "f", 7)],
                                        2, f=[["x"], cycle]))
    raised = ["catch", call("start", "raise"), "e", ["throw", ["sub", var("e"), 1]]]
    add("uncaught_after_tail", "edge", request(raised, 2, **{
        "raise": [[], call("transfer", "end")], "end": [[], ensure("done", ["throw", 4])]}))
    seq = ["seq", emit("left", ["eq", -3, -3]), emit("right", ["lt", 3, -3]), 2**80 + 1]
    add("big_integer", "edge", request(seq, 100000))
    add("builtin_payload", "edge", request(["catch", ["throw", -9001], "x", var("x")], 1))
    rows.append(("default_flags", "edge", {"functions": {
        "main": [[], call("default", "id", 5)], "id": identity()}}))

    for index in range(14):
        add(f"seed_{index:02d}", "edge", _variants(4103 + index))
    return rows
