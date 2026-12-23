"""Reference semantics for valid Ember trees. No compiler or VM dependencies."""


def _sites(functions, optimize):
    """Walk the full source, including unreachable expressions, without executing it."""
    pending = [(body, "tail") for _, body in functions.values()]
    rows = []
    while pending:
        expr, role = pending.pop()
        if isinstance(expr, int):
            continue
        tag, *parts = expr
        if tag in ("fn", "var"):
            continue
        if tag == "lambda":
            pending.append((parts[1], "tail"))
        elif tag == "call":
            site, callee, args = parts
            reason = "disabled" if role == "tail" and not optimize else role
            op = "TAILCALL" if reason == "tail" else "CALL"
            rows.append({"site": site, "op": op, "reason": reason})
            pending.append((callee, "value"))
            pending.extend((arg, "value") for arg in args)
        elif tag == "catch":
            pending.extend(((parts[0], "handler"), (parts[2], role)))
        elif tag == "ensure":
            pending.append((parts[1], "cleanup"))
        elif tag == "if":
            pending.extend(((parts[0], "value"), (parts[1], role), (parts[2], role)))
        elif tag == "let":
            pending.extend(((parts[1], "value"), (parts[2], role)))
        elif tag == "seq":
            pending.append((parts[-1], role))
            pending.extend((arg, "value") for arg in parts[:-1])
        elif tag in ("throw", "emit"):
            pending.append((parts[-1], "value"))
        else:
            pending.extend((arg, "value") for arg in parts)
    return sorted(rows, key=lambda row: row["site"])


_BINARY = {
    "add": lambda x, y: x + y,
    "sub": lambda x, y: x - y,
    "mul": lambda x, y: x * y,
    "eq": lambda x, y: int(x == y),
    "lt": lambda x, y: int(x < y),
}


def expected(request):
    """Evaluate expressions with explicit continuations and immutable environments.

    An expression runs in its definition environment. Every suspended sibling
    stores its own environment so normal completion and unwinding restore scope
    in exactly the same way. A call is dynamically in tail position iff there
    is nothing left to do before the current function returns. This decision
    deliberately does not depend on the independent static diagnostics walk.
    """
    functions = request["functions"]
    optimize = request.get("optimize", True)
    limit = request.get("limit", 64)
    expr = functions["main"][1]
    env = {}
    todo = []
    events = []
    depth = peak = 1
    calls = tails = 0
    thrown = False
    value = None
    while True:
        # expr is None only while supplying a result to a continuation.
        if expr is not None:
            if isinstance(expr, int):
                value, expr = expr, None
                continue
            tag, *p = expr
            expr = None
            if tag == "fn":
                params, body = functions[p[0]]
                value = (params, body, {})
            elif tag == "var":
                value = env[p[0]]
            elif tag == "lambda":
                value = (p[0], p[1], env)
            elif tag == "let":
                todo.append(("bind", p[0], p[2], env))
                expr = p[1]
            elif tag == "if":
                todo.append(("choose", p[1], p[2], env))
                expr = p[0]
            elif tag == "seq":
                for sibling in reversed(p[1:]):
                    todo.append(("next", sibling, env))
                expr = p[0]
            elif tag in _BINARY:
                todo.append(("left", tag, p[1], env))
                expr = p[0]
            elif tag == "call":
                todo.append(("apply", p[2], env, []))
                expr = p[1]
            elif tag in ("emit", "ensure"):
                todo.append((tag, p[0]))
                expr = p[1]
            elif tag == "catch":
                todo.append(("rescue", p[1], p[2], env))
                expr = p[0]
            elif tag == "throw":
                todo.append(("throw",))
                expr = p[0]
            else:
                raise AssertionError(tag)
            continue

        if not todo:
            break
        kind, *k = todo.pop()
        # Both normal values and exceptions pass through frame and cleanup
        # boundaries. An exception discards all other work up to its handler.
        if kind == "back":
            depth -= 1
        elif kind == "ensure":
            events.append(["cleanup", k[0]])
        elif kind == "rescue":
            if thrown:
                name, expr, outer = k
                env = outer | {name: value}
                thrown = False
        elif thrown:
            continue
        elif kind == "throw":
            thrown = True
        elif kind == "emit":
            events.append(["emit", k[0], value])
        elif kind == "next":
            expr, env = k
        elif kind == "bind":
            name, expr, outer = k
            env = outer | {name: value}
        elif kind == "choose":
            yes, no, env = k
            expr = yes if value else no
        elif kind == "left":
            op, expr, env = k
            todo.append(("right", op, value))
        elif kind == "right":
            value = _BINARY[k[0]](k[1], value)
        elif kind == "apply":
            args, caller, slots = k
            slots.append(value)  # callee, then the actual arguments
            if len(slots) <= len(args):
                todo.append(("apply", args, caller, slots))
                expr, env = args[len(slots) - 1], caller
                continue
            if optimize and (not todo or todo[-1][0] == "back"):
                tails += 1
            elif depth == limit:
                value, thrown = -9001, True
                continue
            else:
                todo.append(("back",))
                calls += 1
                depth += 1
                peak = max(peak, depth)
            params, expr, captured = slots[0]
            env = captured | dict(zip(params, slots[1:], strict=True))
        else:
            raise AssertionError(kind)

    assert depth == 1
    return {
        "status": "throw" if thrown else "return",
        "value": value,
        "events": events,
        "max_depth": peak,
        "calls": calls,
        "tailcalls": tails,
        "sites": _sites(functions, optimize),
    }
