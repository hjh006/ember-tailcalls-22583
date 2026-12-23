"""Ember: a small expression compiler and stack machine (standard library only)."""

import json
import operator
import sys
from collections import namedtuple


ARITH = {"add": operator.add, "sub": operator.sub, "mul": operator.mul,
         "lt": operator.lt, "eq": operator.eq}
Code = namedtuple("Code", "params ops")
Closure = namedtuple("Closure", "code env")
Binding = namedtuple("Binding", "name value outer")
Handler = namedtuple("Handler", "name target env height")
Cleanup = namedtuple("Cleanup", "tag")


class Compiler:
    def __init__(self, optimize=True):
        self.optimize = optimize
        self.sites = []

    def function(self, definition):
        params, body = definition
        ops = []

        def emit(*instruction):
            ops.append(instruction)
            return len(ops) - 1

        def build(expr, context="value"):
            # Only continuations that return the result directly propagate
            # context. Ordinary operands always start in value context.
            if type(expr) is int:
                emit("INT", expr)
                return
            op, *args = expr
            if op == "var":
                emit("READ", args[0])
            elif op == "fn":
                emit("GLOBAL", args[0])
            elif op == "lambda":
                emit("CLOSURE", self.function(args))
            elif op in ARITH:
                build(args[0])
                build(args[1])
                emit("BINARY", op)
            elif op == "let":
                name, value, inside = args
                build(value)
                emit("BIND", name)
                build(inside, context)
                emit("LEAVE")
            elif op == "seq":
                for item in args[:-1]:
                    build(item)
                    emit("POP")
                build(args[-1], context)
            elif op == "if":
                condition, yes, no = args
                build(condition)
                branch = emit("IF_ZERO")
                build(yes, context)
                jump = emit("JUMP")
                ops[branch] = ("IF_ZERO", len(ops))
                build(no, context)
                ops[jump] = ("JUMP", len(ops))
            elif op == "call":
                site, callee, actuals = args
                build(callee)
                for actual in actuals:
                    build(actual)
                reason = context
                if reason == "tail" and not self.optimize:
                    reason = "disabled"
                opcode = "TAILCALL" if reason == "tail" else "CALL"
                emit(opcode, len(actuals), site)
                self.sites.append({"site": site, "op": opcode, "reason": reason})
            elif op == "emit":
                build(args[1])
                emit("EMIT", args[0])
            elif op == "throw":
                build(args[0])
                emit("THROW")
            elif op == "ensure":
                tag, inside = args
                emit("ENSURE", tag)
                build(inside, "cleanup")
                emit("CLEAN")
            elif op == "catch":
                protected, name, handler = args
                start = emit("CATCH")
                build(protected, "handler")
                emit("UNCATCH")
                jump = emit("JUMP")
                ops[start] = ("CATCH", name, len(ops))
                build(handler, context)
                emit("LEAVE")
                ops[jump] = ("JUMP", len(ops))
            else:
                raise ValueError(op)

        build(body, "tail")
        emit("RETURN")
        return Code(tuple(params), tuple(ops))


class Frame:
    __slots__ = ("ops", "pc", "env", "values", "guards")

    def __init__(self, closure, actuals):
        self.ops = closure.code.ops
        self.pc = 0
        self.env = closure.env
        for name, arg in zip(closure.code.params, actuals, strict=True):
            self.env = Binding(name, arg, self.env)
        self.values = []
        self.guards = []

    def read(self, name):
        cell = self.env
        while cell is not None:
            if cell.name == name:
                return cell.value
            cell = cell.outer
        raise NameError(name)

    def prepare_call(self, argc):
        pos = len(self.values) - argc - 1
        closure = self.values[pos]
        actuals = self.values[pos + 1:]
        del self.values[pos:]
        return Frame(closure, actuals)


def unwind(stack, payload, events):
    """Resume at the closest handler, or report that the exception escaped."""
    while stack:
        frame = stack[-1]
        while frame.guards:
            guard = frame.guards.pop()
            if isinstance(guard, Cleanup):
                events.append(["cleanup", guard.tag])
                continue
            del frame.values[guard.height:]
            frame.env = Binding(guard.name, payload, guard.env)
            frame.pc = guard.target
            return True
        stack.pop()
    return False


def run(request):
    compiler = Compiler(request.get("optimize", True))
    functions = {key: Closure(compiler.function(source), None)
                 for key, source in request["functions"].items()}
    limit = request.get("limit", 64)
    stack = [Frame(functions["main"], ())]
    events = []
    peak = 1
    calls = 0
    tailcalls = 0

    def result(status, value):
        return {"status": status, "value": value, "events": events,
                "max_depth": peak, "calls": calls, "tailcalls": tailcalls,
                "sites": sorted(compiler.sites, key=operator.itemgetter("site"))}

    while stack:
        frame = stack[-1]
        instruction = frame.ops[frame.pc]
        frame.pc += 1
        op = instruction[0]
        values = frame.values
        if op == "INT":
            values.append(instruction[1])
        elif op == "READ":
            values.append(frame.read(instruction[1]))
        elif op == "GLOBAL":
            values.append(functions[instruction[1]])
        elif op == "CLOSURE":
            values.append(Closure(instruction[1], frame.env))
        elif op == "BINARY":
            right = values.pop()
            left = values.pop()
            values.append(int(ARITH[instruction[1]](left, right)))
        elif op == "BIND":
            frame.env = Binding(instruction[1], values.pop(), frame.env)
        elif op == "LEAVE":
            frame.env = frame.env.outer
        elif op == "POP":
            values.pop()
        elif op == "IF_ZERO":
            if values.pop() == 0:
                frame.pc = instruction[1]
        elif op == "JUMP":
            frame.pc = instruction[1]
        elif op == "TAILCALL":
            # All arguments are ready. No guard can be pending in this frame.
            # Keep the caller below us, including its handlers and return PC.
            stack[-1] = frame.prepare_call(instruction[1])
            tailcalls += 1
        elif op == "CALL":
            if len(stack) >= limit:
                if not unwind(stack, -9001, events):
                    return result("throw", -9001)
                continue
            stack.append(frame.prepare_call(instruction[1]))
            calls += 1
            peak = max(peak, len(stack))
        elif op == "EMIT":
            events.append(["emit", instruction[1], values[-1]])
        elif op == "THROW":
            payload = values.pop()
            if not unwind(stack, payload, events):
                return result("throw", payload)
        elif op == "ENSURE":
            frame.guards.append(Cleanup(instruction[1]))
        elif op == "CLEAN":
            events.append(["cleanup", frame.guards.pop().tag])
        elif op == "CATCH":
            frame.guards.append(Handler(instruction[1], instruction[2],
                                        frame.env, len(values)))
        elif op == "UNCATCH":
            frame.guards.pop()
        elif op == "RETURN":
            value = values.pop()
            stack.pop()
            if not stack:
                return result("return", value)
            stack[-1].values.append(value)
        else:
            raise RuntimeError(op)


if __name__ == "__main__":
    # The offline language accepts Python integers of unrestricted digit count.
    sys.set_int_max_str_digits(0)
    print(json.dumps(run(json.load(sys.stdin)), ensure_ascii=True))
