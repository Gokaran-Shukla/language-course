"""The first engine: walks over the syntax tree and does what it says. Short, clear, and slow. MIT License."""
from __future__ import annotations

import sys

from . import values as V
from .checker import Checker
from .values import Data, Panic, wrap

NEXT, BREAK, CONT, RET = 0, 1, 2, 3                                       # what a statement tells the one around it


class Function:
    __slots__ = ("node", "env")

    def __init__(self, node, env): self.node, self.env = node, env


class Interpreter:
    def __init__(self, c: Checker, out=None):
        self.c, self.globals, self.out, self.steps, self.depth = c, {}, out or sys.stdout.write, 0, 0
        self.hook = None                                                  # a debugger may look at every statement before it runs
        self.stack, self.profile, self.inside = ["main$"], None, 0
        self.value = None                                                 # the value of the last return
        self.table = {k[2:]: getattr(self, k) for k in dir(self) if k.startswith(("x_", "s_"))}

    def run(self):
        env = {}; V.CUSTOM = {n[4:]: (lambda v, f=f: self.call(Function(f, {}), [v])) for n, f in self.c.fns.items() if n.startswith("str ")}
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
        for n in self.c.script: self.stmt(n, env)
        if "main" in self.c.fns: self.call(Function(self.c.fns["main"], {}), [])

    def call(self, f: Function, args):
        n = f.node; env = dict(f.env)
        for l, a in zip(n.locals, args): env[l.id] = a
        self.depth += 1
        if self.depth > 1500: raise Panic("too many nested calls", n.line)
        if self.hook or self.profile is not None:
            self.stack.append(getattr(n, "name", None) or f"lambda in line {n.line}")
            if self.profile is not None: p = self.profile.setdefault(self.stack[-1], [0, 0]); p[0] += 1; before, outer, self.inside = self.steps, self.inside, 0
        s = self.block(n.body, env); self.depth -= 1
        if self.hook or self.profile is not None:
            self.stack.pop()
            if self.profile is not None: spent = self.steps - before; p[1] += spent - self.inside; self.inside = outer + spent
        v, self.value = self.value, None
        return v if s == RET or n.body.valued else None

    # ------------------------------------------------------------ statements
    def block(self, b, env):
        for s in b.body:
            r = self.stmt(s, env)
            if r: return r
        return NEXT

    def stmt(self, n, env):
        self.steps += 1
        if self.hook: self.hook(self, n, env)
        return self.table[n.kind](n, env)

    def s_Block(self, n, env): return self.block(n, env)
    def s_Break(self, n, env): return BREAK
    def s_Continue(self, n, env): return CONT

    def s_Expr(self, n, env):
        k = n.value.kind
        if k == "If": return self.if_(n.value, env)
        if k == "Match": return self.match(n.value, env)
        v = self.expr(n.value, env)
        if getattr(n, "valued", False): self.value = v
        return NEXT

    def s_Let(self, n, env):
        v = self.expr(n.value, env)
        if hasattr(n, "is_global"): self.globals[n.name] = v
        else: env[n.local.id] = v

    def s_Assign(self, n, env):
        t = n.target
        if t.kind == "Name":
            v = self.expr(n.value, env)
            if n.op: v = self.binop(n.op, self.expr(t, env), v, n.line)
            if t.ref[0] == "local": env[t.ref[1].id] = v
            else: self.globals[t.name] = v
        elif t.kind == "Field":
            o = self.expr(t.a, env); v = self.expr(n.value, env); o.vals[t.index] = self.binop(n.op, o.vals[t.index], v, n.line) if n.op else v
        else:
            o, i, v = self.expr(t.a, env), self.expr(t.i, env), self.expr(n.value, env)
            if n.op: v = self.binop(n.op, V.mget(o, i, n.line) if isinstance(o, dict) else V.at(o, i, n.line), v, n.line)
            elif not isinstance(o, dict): V.at(o, i, n.line)
            o[i] = v

    def s_While(self, n, env):
        while self.expr(n.cond, env):
            r = self.block(n.body, env)
            if r == BREAK: break
            if r == RET: return RET

    def s_For(self, n, env):
        i = n.local.id; a = self.expr(n.start, env)
        if n.stop is not None: it = range(a, self.expr(n.stop, env))
        else: it = a
        for v in it:
            env[i] = v; r = self.block(n.body, env)
            if r == BREAK: break
            if r == RET: return RET

    def s_Return(self, n, env): self.value = self.expr(n.value, env) if n.value else None; return RET

    def if_(self, n, env): return self.block(n.a, env) if self.expr(n.cond, env) else self.block(n.b, env) if n.b else NEXT

    def match(self, n, env):
        v = self.expr(n.value, env)
        for p, g, b, _ in n.arms:
            if self.fits(p, v, env) and (g is None or self.expr(g, env)): return self.block(b, env)

    def fits(self, p, v, env):
        if p.kind == "PAny": return True
        if p.kind == "PLit": return p.value == v
        if hasattr(p, "local"): env[p.local.id] = v; return True
        if hasattr(p, "variant") and p.variant[1] != v.tag: return False
        return all(self.fits(q, x, env) for q, x in zip(p.args or [], v.vals))

    # ------------------------------------------------------------ expressions
    def expr(self, n, env): self.steps += 1; return self.table[n.kind](n, env)

    def x_Int(self, n, env): return n.value
    x_Float = x_Bool = x_Str = x_Int
    def x_Interp(self, n, env): return "".join(V.show(self.expr(p, env)) for p in n.parts)

    def x_As(self, n, env): return self.expr(n.a, env) / n.scale

    def x_Name(self, n, env):
        r = n.ref
        if r[0] == "local": return env[r[1].id]
        if r[0] == "global": return self.globals[r[1]]
        if r[0] == "fn": return Function(r[1], {})
        return Data(n.name, r[2], [])

    def x_Un(self, n, env):
        if hasattr(n, "callop"): return self.expr(n.callop, env)
        a = self.expr(n.a, env)
        return not a if n.op == "not" else ~a if n.op == "~" else -a if isinstance(a, float) else wrap(-a)

    def x_Logic(self, n, env): return self.expr(n.a, env) and self.expr(n.b, env) if n.op == "and" else self.expr(n.a, env) or self.expr(n.b, env)
    def x_Bin(self, n, env): return self.expr(n.callop, env) if hasattr(n, "callop") else self.binop(n.op, self.expr(n.a, env), self.expr(n.b, env), n.line)

    def binop(self, op, a, b, line):
        if op == "+": return wrap(a + b) if type(a) is int else a + b
        if op == "-": return wrap(a - b) if type(a) is int else a - b
        if op == "*": return wrap(a * b) if type(a) is int else a * b
        if op == "/": return V.div(a, b, line) if type(a) is int else V.fdiv(a, b)
        if op == "%": return V.rem(a, b, line)
        if op == "==": return a == b
        if op == "!=": return a != b
        if op in ("<", "<=", ">", ">="):
            if type(a) is str: a, b = V.raw(a), V.raw(b)
            return a < b if op == "<" else a <= b if op == "<=" else a > b if op == ">" else a >= b
        if op == "<<": return wrap(a << (b & 63))
        if op == ">>": return a >> (b & 63)
        return a & b if op == "&" else a | b if op == "|" else a ^ b

    def x_List(self, n, env): return [self.expr(x, env) for x in n.items]
    def x_Fill(self, n, env): return V.fill(self.expr(n.value, env), self.expr(n.count, env))
    def x_MapLit(self, n, env): return {self.expr(k, env): self.expr(v, env) for k, v in n.items}

    def x_Index(self, n, env):
        a, i = self.expr(n.a, env), self.expr(n.i, env)
        if isinstance(a, str): V.byte(a, i, n.line); return V.slice_(a, i, i + 1)
        return V.mget(a, i, n.line) if isinstance(a, dict) else V.at(a, i, n.line)

    def x_Field(self, n, env): return self.expr(n.a, env).vals[n.index]
    def x_Lambda(self, n, env): return Function(n, {l.id: env[l.id] for l in n.captures})

    def x_If(self, n, env):
        r = self.if_(n, env); v, self.value = self.value, None
        if r: raise Leave(r, v)
        return v

    def x_Match(self, n, env):
        r = self.match(n, env); v, self.value = self.value, None
        if r: raise Leave(r, v)
        return v

    def x_Call(self, n, env):
        if getattr(n, "special", "") == "print": self.out(" ".join([V.show(self.expr(a, env)) for a in n.args]) + "\n"); return None
        args = [self.expr(a, env) for a in n.args]
        if hasattr(n, "special"): return self.special(n.special, args, n.line)
        if hasattr(n, "builtin"): return self.builtin(n.builtin, args, n.line)
        if hasattr(n, "variant"): return Data(n.f.name, n.variant[1], args)
        if hasattr(n, "struct"): return Data(n.struct, 0, args)
        return self.call(self.expr(n.f, env), args)

    def special(self, name, a, line):
        v = a[0]
        if name == "len": return V.slen(v) if isinstance(v, str) else len(v)
        if name == "str": return V.show(v)
        if name == "int": return V.f2i(v) if isinstance(v, float) else int(v)
        return V.to_float(v, line) if isinstance(v, str) else float(v)

    def builtin(self, f, a, line):
        if f in V.MATH: return V.MATH[f](a[0])
        if f == "push": a[0].append(a[1]); return None
        if f == "pop": return V.pop(a[0], line)
        if f == "byte": return V.byte(*a, line)
        if f == "slice": return V.slice_(*a, line)
        if f == "has": return a[1] in a[0]
        if f == "remove": a[0].pop(a[1], None); return None
        if f == "keys": return list(a[0])
        if f == "panic": raise Panic(a[0], line)
        if f == "assert":
            if not a[0]: raise Panic("assertion failed: " + a[1], line)
            return None
        if f[0] == "_" or f == "cores": return {"_thread_start": -1, "cores": 1, "_lapack": 0, "_mon_new": 0, "_mon_wait": False}.get(f)             # tasks run one after the other here
        return {"atan2": V.atan2, "chr": V.chr_, "chars": list, "pow": V.fpow, "clock": V.clock, "read_line": V.read_line, "read_file": lambda p: V.read_file(p, line)}[f](*a)


class Leave(Exception):
    """return, break or continue in the middle of an expression: let x = if ok { 1 } else { return 0 }"""
    def __init__(self, what, value): self.what, self.value = what, value


def _catch(f):
    def g(self, n, env):
        try: return f(self, n, env)
        except Leave as e: self.value = e.value; return e.what
    return g


for _k in ("s_Expr", "s_Let", "s_Assign", "s_Return"): setattr(Interpreter, _k, _catch(getattr(Interpreter, _k)))
