"""Step 3 of Ember: names and types. Finds out what every name means and which type every expression has; infers what isn't written. MIT License."""
from __future__ import annotations

from .lexer import EmberError, place
from .parser import Node

INT, FLOAT, BOOL, STR, UNIT, NEVER = "int", "float", "bool", "str", "unit", "never"
T, K, V = ("param", "T"), ("param", "K"), ("param", "V")
# name -> (parameter types, result type). The polymorphic ones that need a look at the argument are in Checker.special.
BUILTINS = {
    "push": ((("list", T), T), UNIT), "pop": ((("list", T),), T), "byte": ((STR, INT), INT), "slice": ((STR, INT, INT), STR), "chr": ((INT,), STR), "chars": ((STR,), ("list", STR)),
    "sqrt": ((FLOAT,), FLOAT), "sin": ((FLOAT,), FLOAT), "cos": ((FLOAT,), FLOAT), "exp": ((FLOAT,), FLOAT), "log": ((FLOAT,), FLOAT), "floor": ((FLOAT,), FLOAT), "pow": ((FLOAT, FLOAT), FLOAT),
    "has": ((("map", K, V), K), BOOL), "remove": ((("map", K, V), K), UNIT), "keys": ((("map", K, V),), ("list", K)), "clock": ((), FLOAT), "read_line": ((), STR), "read_file": ((STR,), STR), "panic": ((STR,), NEVER),
    "assert": ((BOOL, STR), UNIT), "cores": ((), INT), "_lapack": ((INT, INT, INT, INT, ("list", ("list", FLOAT))), INT), "atan2": ((FLOAT, FLOAT), FLOAT), "_thread_start": ((("fn", (), UNIT),), INT), "_thread_join": ((INT,), UNIT),
    "_mon_new": ((), INT), "_mon_enter": ((INT,), UNIT), "_mon_leave": ((INT,), UNIT), "_mon_wait": ((INT,), BOOL), "_mon_wake": ((INT,), UNIT),
}
QUANTITY = str                                                             # how a type with a physical unit is called (see ember/bloch)
SPECIAL = ("print", "len", "str", "int", "float")


class Var:
    """A type that isn't known yet."""
    count = 0
    __slots__ = ("to", "n")

    def __init__(self): Var.count += 1; self.to = None; self.n = Var.count


class Local:
    __slots__ = ("name", "ty", "mutable", "line", "col", "used", "depth", "id")
    count = 0

    def __init__(self, name, ty, mutable, node, depth):
        Local.count += 1
        self.name, self.ty, self.mutable, self.line, self.col, self.used, self.depth, self.id = name, ty, mutable, node.line, node.col, False, depth, Local.count


def prune(t):
    while isinstance(t, Var) and t.to is not None: t = t.to
    return t


def resolve(t, sub=None):
    """The type with everything known filled in; what stays open becomes int."""
    t = prune(t)
    if isinstance(t, Var): return INT
    if isinstance(t, str): return t
    if t[0] == "param": return sub[t[1]] if sub and t[1] in sub else t
    if t[0] == "fn": return ("fn", tuple(resolve(a, sub) for a in t[1]), resolve(t[2], sub))
    if t[0] == "data": return ("data", t[1], tuple(resolve(a, sub) for a in t[2]))
    return (t[0],) + tuple(resolve(a, sub) for a in t[1:])


def show(t) -> str:
    t = prune(t)
    if isinstance(t, Var): return "?"
    if isinstance(t, str): return QUANTITY(t) if t[0] == "#" else t
    if t[0] == "list": return f"[{show(t[1])}]"
    if t[0] == "map": return f"[{show(t[1])}: {show(t[2])}]"
    if t[0] == "param": return t[1]
    if t[0] == "fn": return "fn(" + ", ".join(map(show, t[1])) + ")" + ("" if prune(t[2]) == UNIT else f" -> {show(t[2])}")
    return t[1] + ("[" + ", ".join(map(show, t[2])) + "]" if t[2] else "")


def distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1): prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


class Context:
    """One function or lambda that's being checked."""
    def __init__(self, ret, generics, lam=None): self.ret, self.generics, self.lam, self.loops, self.captures = ret, generics, lam, 0, []


class Checker:
    def __init__(self, items: list[Node], prelude: list[Node] = ()):
        self.structs, self.enums, self.fns, self.variants, self.globals = {}, {}, {}, {}, {}
        self.scopes: list[dict] = []
        self.ctx: list[Context] = []
        self.todo: list = []                                              # bounds to look at when all types are known
        self.warnings: list[EmberError] = []
        self.changed: set = set()                                         # types of records of which some field is assigned somewhere
        self.lib = {id(n) for n in prelude}
        self.items = list(prelude) + list(items)
        self.run()

    # ------------------------------------------------------------ the whole program
    def run(self):
        for n in self.items:
            if n.kind in ("Struct", "Enum", "Fn"):
                table = {"Struct": self.structs, "Enum": self.enums, "Fn": self.fns}[n.kind]
                for t in ((self.structs, self.enums) if n.kind != "Fn" else (self.fns,)):
                    if n.name in t and id(t[n.name]) not in self.lib: self.fail(f"'{n.name}' is defined twice", n, f"the first one is in line {place(t[n.name].line)}")
                if n.kind == "Fn" and n.name in SPECIAL + tuple(BUILTINS): self.fail(f"'{n.name}' is a built-in function", n, "choose another name")
                table[n.name] = n
        for n in self.items:
            g = {a for a, _ in getattr(n, "generics", [])}
            if n.kind == "Struct": n.fty = {f: self.type(t, g) for f, t in n.fieldlist}
            if n.kind == "Enum":
                n.vty = [(v, tuple(self.type(t, g) for t in ts)) for v, ts in n.variants]
                for i, (v, ts) in enumerate(n.vty): self.variants[v] = (n, i, ts)
            if n.kind == "Fn": n.pty = tuple(self.type(t, g) for _, t in n.params); n.rty = self.type(n.ret, g) if n.ret else UNIT
        script = [n for n in self.items if n.kind not in ("Struct", "Enum", "Fn", "Import")]
        self.script = script
        self.ctx.append(Context(UNIT, {})); self.scopes.append({})
        for n in script:
            if n.kind == "Let":
                ty = self.let_type(n)
                if n.name in self.globals: self.fail(f"'{n.name}' is defined twice", n)
                self.globals[n.name] = n; n.gty = ty; n.is_global = True
            else: self.stmt(n)
        self.ctx.pop(); self.scopes.pop()
        for n in self.items:
            if n.kind != "Fn": continue
            c = Context(n.rty, dict(n.generics)); self.ctx.append(c); self.scopes.append({})
            n.locals = [self.declare(p, t, False, n, used=True) for (p, _), t in zip(n.params, n.pty)]
            self.body(n.body, n.rty, n); self.ctx.pop(); self.scopes.pop()
        if "main" in self.fns and (self.fns["main"].params or self.fns["main"].generics): self.fail("main takes no parameters", self.fns["main"])
        self.warnings = [w for w in self.warnings if w.line < 1 << 20]    # those of modules are the business of their authors
        for ty, bound, node in self.todo: self.bound(ty, bound, node)
        if "main" not in self.fns and not any(n.kind != "Let" for n in script): self.fail("nothing to run: there's no main", Node("x", type("t", (), {"line": 0, "col": 0})), "write fn main() { … }, or statements at the top level")

    def body(self, block, ret, node):
        t = self.block(block, prune(ret) != UNIT, ret)
        if prune(ret) == UNIT: return
        if prune(t) == UNIT: self.fail(f"not every path returns a value of type {show(ret)}", node, "add a return at the end")
        self.unify(ret, t, block.body[-1] if block.body else node, "the function promises")

    def bound(self, ty, bound, node):
        t = prune(ty)
        if isinstance(t, Var): t.to = INT; t = INT
        if bound == "key":
            if t not in (INT, STR, BOOL) and not (isinstance(t, tuple) and t[0] == "param"): self.fail(f"{show(t)} can't be the key of a map", node, "keys are int, str or bool")
            return
        own = isinstance(t, tuple) and t[0] == "param" and any(b == bound or b == "Num" for n in self.items if n.kind == "Fn" for a, b in n.generics if a == t[1])
        if not own and t not in ((INT, FLOAT) if bound == "Num" else (INT, FLOAT, STR)): self.fail(f"{show(t)} isn't {'a number' if bound == 'Num' else 'ordered'}", node, f"the type parameter demands {bound}")

    # ------------------------------------------------------------ helpers
    def fail(self, msg, n, hint=""): raise EmberError(msg, n.line, n.col, hint, len(getattr(n, "name", "") or "x") if n.kind in ("Name", "Let", "Field") else 1)

    def type(self, n: Node, g=()):
        a = n.args
        if n.name in (INT, FLOAT, BOOL, STR, UNIT) and not a: return n.name
        if n.name in g and not a: return ("param", n.name)
        if n.name == "list": return ("list", self.type(a[0], g))
        if n.name == "map": k = self.type(a[0], g); self.todo.append((k, "key", n)); return ("map", k, self.type(a[1], g))
        if n.name == "fn": return ("fn", tuple(self.type(x, g) for x in a[:-1]), self.type(a[-1], g))
        d = self.structs.get(n.name) or self.enums.get(n.name)
        if not d: self.fail(f"unknown type '{n.name}'", n, self.near(n.name, [INT, FLOAT, BOOL, STR, *self.structs, *self.enums, *g]))
        if len(a) != len(d.generics): self.fail(f"{n.name} needs {len(d.generics)} type argument{'s' if len(d.generics) != 1 else ''}, found {len(a)}", n)
        return ("data", n.name, tuple(self.type(x, g) for x in a))

    def near(self, name, among):
        best = min(among, key=lambda x: distance(name.lower(), x.lower()), default="")
        return f"did you mean '{best}'?" if best and distance(name.lower(), best.lower()) <= max(1, len(name) // 3) else ""

    def unify(self, a, b, node, what="expected"):
        if not self.same(a, b): self.fail(f"{what} {show(a)}, found {show(b)}", node, self.convert(prune(a), prune(b)))

    def convert(self, a, b):
        return {(FLOAT, INT): "write float(x), or 1.0 instead of 1", (INT, FLOAT): "write int(x): it cuts off the fraction", (STR, INT): "write str(x) or \"{x}\"", (STR, FLOAT): "write str(x) or \"{x}\""}.get((a, b) if isinstance(a, str) and isinstance(b, str) else 0, "")

    def same(self, a, b) -> bool:
        a, b = prune(a), prune(b)
        if a is b or a == NEVER or b == NEVER: return True
        if isinstance(a, Var) or isinstance(b, Var):
            if not isinstance(a, Var): a, b = b, a
            if self.occurs(a, b): return False
            a.to = b; return True
        if isinstance(a, str) or isinstance(b, str): return a == b
        if a[0] != b[0]: return False
        if a[0] == "param": return a == b
        if a[0] == "fn": return len(a[1]) == len(b[1]) and all(map(self.same, a[1], b[1])) and self.same(a[2], b[2])
        if a[0] == "data": return a[1] == b[1] and all(map(self.same, a[2], b[2]))
        return all(map(self.same, a[1:], b[1:]))

    def occurs(self, v, t):
        t = prune(t)
        if t is v: return True
        if not isinstance(t, tuple) or t[0] == "param": return False
        parts = [*t[1], t[2]] if t[0] == "fn" else t[2] if t[0] == "data" else t[1:]
        return any(self.occurs(v, x) for x in parts)

    def fresh(self, names): return {n: Var() for n in names}

    def put(self, t, sub):
        """The type t with its parameters replaced."""
        t = prune(t)
        if isinstance(t, (str, Var)): return t
        if t[0] == "param": return sub.get(t[1], t)
        if t[0] == "fn": return ("fn", tuple(self.put(x, sub) for x in t[1]), self.put(t[2], sub))
        if t[0] == "data": return ("data", t[1], tuple(self.put(x, sub) for x in t[2]))
        return (t[0],) + tuple(self.put(x, sub) for x in t[1:])

    def declare(self, name, ty, mutable, node, used=False):
        l = Local(name, ty, mutable, node, len(self.ctx)); l.used = used or name.startswith("_"); self.scopes[-1][name] = l
        return l

    def scoped(self, f):
        self.scopes.append({})
        try: return f()
        finally:
            for l in self.scopes.pop().values():
                if not l.used and l.line: self.warnings.append(EmberError(f"'{l.name}' is never used", l.line, l.col, f"call it _{l.name} if that's on purpose"))

    def find(self, n, name):
        for s in reversed(self.scopes):
            if name in s:
                l = s[name]; l.used = True
                for c in self.ctx[l.depth:]:                              # every lambda between here and there has to bring it along
                    if l not in c.captures: c.captures.append(l)
                return l
        return None

    # ------------------------------------------------------------ statements
    def block(self, b: Node, want=False, expect=None):
        def go():
            t = UNIT
            for i, s in enumerate(b.body):
                last = i == len(b.body) - 1
                if last and want and s.kind == "Expr": s.valued = True; t = self.expr(s.value, expect, True)
                else:
                    t = self.stmt(s)
                    if t == NEVER and not last: self.warnings.append(EmberError("this is never reached", b.body[i + 1].line, b.body[i + 1].col)); self_never[0] = True
            return NEVER if self_never[0] else t
        self_never = [False]
        b.valued = want
        return self.scoped(go)

    def let_type(self, n):
        want = self.type(n.type, self.ctx[-1].generics) if n.type else None
        t = self.expr(n.value, want, True)
        if want is not None: self.unify(want, t, n.value); t = want
        if prune(t) == UNIT: self.fail("this expression has no value", n.value)
        return t

    def stmt(self, n: Node):
        k = n.kind
        if k == "Let":
            t = self.let_type(n)
            n.local = self.declare(n.name, t, n.mutable, n)
        elif k == "Assign": self.assign(n)
        elif k == "While":
            self.unify(BOOL, self.expr(n.cond), n.cond, "a condition must be"); self.ctx[-1].loops += 1; t = self.block(n.body); self.ctx[-1].loops -= 1
            if n.cond.kind == "Bool" and n.cond.value and not self.has_break(n.body): return NEVER
        elif k == "For":
            if n.stop is not None: self.unify(INT, self.expr(n.start), n.start, "a range needs"); self.unify(INT, self.expr(n.stop), n.stop, "a range needs"); et = INT
            else:
                et = Var(); lt = self.expr(n.start)
                self.unify(("list", et), lt, n.start, "'for' runs over a range a..b or a list; expected")
            def go():
                n.local = self.declare(n.name, et, False, n, used=True); self.ctx[-1].loops += 1; self.block(n.body); self.ctx[-1].loops -= 1
            self.scoped(go)
        elif k == "Return":
            r = self.ctx[-1].ret
            if n.value is None: self.unify(r, UNIT, n, "the function promises")
            else: self.unify(r, self.expr(n.value, r, True), n.value, "the function promises")
            return NEVER
        elif k in ("Break", "Continue"):
            if not self.ctx[-1].loops: self.fail(f"'{k.lower()}' outside of a loop", n)
            return NEVER
        elif k == "Block": return self.block(n)
        elif k == "Expr": return NEVER if prune(self.expr(n.value, None, False)) == NEVER else UNIT
        return UNIT

    def has_break(self, n):
        if n.kind == "Break": return True
        if n.kind in ("While", "For", "Lambda"): return False
        def walk(v):
            if isinstance(v, Node): return self.has_break(v)
            return isinstance(v, (list, tuple)) and any(map(walk, v))
        return any(map(walk, n.fields().values()))

    def assign(self, n):
        t = n.target; tt = None
        if t.kind == "Name":
            tt = self.expr(t)
            if t.ref[0] == "local":
                l = t.ref[1]
                if l.depth != len(self.ctx): self.fail(f"'{t.name}' belongs to the surrounding function; a lambda has only a copy of it", t, "return the new value, or keep the state in a list")
                if not l.mutable: self.fail(f"'{t.name}' can't be changed", t, f"declare it with 'var {t.name}' instead of 'let' (line {place(l.line)})")
            elif t.ref[0] == "global":
                if not self.globals[t.name].mutable: self.fail(f"'{t.name}' can't be changed", t, "declare it with 'var'")
            else: self.fail(f"'{t.name}' is a function", t)
        else:
            tt = self.expr(t)
            if t.kind == "Field": self.changed.add(prune(t.a.ty)[1])                      # records of all other types never change: lower.py uses that
            if t.kind == "Index" and prune(t.a.ty) == STR: self.fail("texts can't be changed", t, "build a new one with slice and +")
        v = self.expr(n.value, tt, True)
        if n.op and self.overloaded(n.op, tt, v):                         # x += y with an own operator: x = x + y
            def simple(x): return x.kind in ("Name", "Int") or x.kind == "Field" and simple(x.a) or x.kind == "Index" and simple(x.a) and simple(x.i)
            if not simple(t): self.fail(f"'{n.op}=' would calculate this place twice", n, "store the index in a variable first")
            n.value = Node("Bin", n, op=n.op, a=t, b=n.value); n.op = None; v = self.expr(n.value)
        if n.op: self.unify(tt, self.binop(n.op, tt, v, n), n.value)
        else: self.unify(tt, v, n.value)

    # ------------------------------------------------------------ expressions
    def expr(self, n: Node, expect=None, want=True):
        t = getattr(self, "x_" + n.kind)(n, expect, want); n.ty = t
        return t

    def x_Int(self, n, e, w): return INT
    def x_Float(self, n, e, w): return FLOAT
    def x_Bool(self, n, e, w): return BOOL
    def x_Str(self, n, e, w): return STR

    def x_Interp(self, n, e, w):
        for p in n.parts:
            if prune(self.expr(p)) == UNIT: self.fail("this expression has no value", p)
        return STR

    def x_Name(self, n, e, w):
        l = self.find(n, n.name)
        if l: n.ref = ("local", l); return l.ty
        if n.name in self.globals: n.ref = ("global", n.name); return self.globals[n.name].gty
        if n.name in self.variants:
            d, i, ts = self.variants[n.name]
            if ts: self.fail(f"{n.name} needs {len(ts)} value{'s' if len(ts) > 1 else ''}", n, f"write {n.name}(…)")
            n.ref = ("variant", d.name, i); return ("data", d.name, tuple(Var() for _ in d.generics))
        if n.name in self.fns:
            f = self.fns[n.name]; sub = self.fresh(a for a, _ in f.generics); n.ref = ("fn", f); n.targs = list(sub.values())
            for a, b in f.generics:
                if b: self.todo.append((sub[a], b, n))
            return ("fn", tuple(self.put(t, sub) for t in f.pty), self.put(f.rty, sub))
        if n.name in SPECIAL + tuple(BUILTINS): self.fail(f"the built-in function '{n.name}' can't be used as a value", n, f"wrap it: |x| {n.name}(x)")
        names = [x for s in self.scopes for x in s] + [*self.globals, *self.fns, *self.variants, *self.structs, *BUILTINS, *SPECIAL]
        self.fail(f"unknown name '{n.name}'", n, self.near(n.name, names))

    def x_Un(self, n, e, w):
        t = prune(self.expr(n.a))
        if n.op == "-" and self.overloaded("-", t): return self.expr(self.operator(n, self.overloaded("-", t), [n.a]))
        if n.op == "not": self.unify(BOOL, t, n.a, "'not' needs"); return BOOL
        if n.op == "~": self.unify(INT, t, n.a, "'~' needs"); return INT
        if t not in (INT, FLOAT) and not self.param(t, "Num"): self.fail(f"'-' needs a number, found {show(t)}", n)
        return t

    def param(self, t, bound):
        if not (isinstance(t, tuple) and t[0] == "param"): return False
        b = next((c.generics.get(t[1]) for c in reversed(self.ctx) if t[1] in c.generics), None)
        return b == bound or b == "Num"

    def binop(self, op, a, b, n):
        a, b = prune(a), prune(b)
        if isinstance(a, Var) and not isinstance(b, Var): a.to = b; a = b
        if isinstance(a, Var): self.fail(f"the types around '{op}' aren't known here", n, "give the parameter a type: |x: int| …")
        if not self.same(a, b): self.fail(f"'{op}' needs two values of the same type, found {show(a)} and {show(b)}", n, self.convert(FLOAT, INT) if {a, b} == {INT, FLOAT} else self.convert(STR, INT) if STR in (a, b) else self.defined(op, a, b))
        a = prune(a)
        if op in ("==", "!="):
            if isinstance(a, tuple) and a[0] == "fn": self.fail("functions can't be compared", n)
            return BOOL
        if op in ("<", "<=", ">", ">="):
            if a not in (INT, FLOAT, STR) and not self.param(a, "Ord"): self.fail(f"values of type {show(a)} have no order", n, "write the parameter as [T: Ord]" if isinstance(a, tuple) and a[0] == "param" else "")
            return BOOL
        ok = (INT,) if op in ("%", "&", "|", "^", "<<", ">>") else (INT, FLOAT, STR) if op == "+" else (INT, FLOAT)
        if a not in ok and not (self.param(a, "Num") and op in "+-*/"): self.fail(f"'{op}' isn't defined for {show(a)}", n, "write the parameter as [T: Num]" if isinstance(a, tuple) and a[0] == "param" else f"define it: fn {op}(a: {show(a)}, b: {show(a)}) -> {show(a)} {{ … }}" if op in "+-*/" and isinstance(a, tuple) else "")
        return a

    def x_Bin(self, n, e, w):
        a = self.expr(n.a); b = self.expr(n.b, a); f = self.overloaded(n.op, a, b)
        if not f: return self.binop(n.op, a, b, n)
        return self.expr(self.operator(n, f, [n.a, n.b]))

    def operator(self, n, f, args):
        """a + b with an own meaning is a call of the function '+ A B'."""
        n.callop = Node("Call", n, f=Node("Name", n, name=f), args=args); return n.callop

    def head(self, t):
        t = prune(t)
        return t if isinstance(t, str) else "?" if isinstance(t, Var) else f"[{self.head(t[1])}]" if t[0] == "list" else t[1] if t[0] == "data" else "?"

    def overloaded(self, op, *ts): f = " ".join([op, *map(self.head, ts)]); return f if f in self.fns else None

    def defined(self, op, a, b):
        """A hint: which own meanings of this operator have to do with one of the two types?"""
        found = [f"{x[1]} {op} {x[2]}" for x in (f.split(" ") for f in self.fns) if x[0] == op and len(x) == 3 and {self.head(a), self.head(b)} - {INT, FLOAT} & set(x[1:])]
        return "defined are " + ", ".join(found[:6]) if found else ""

    def x_Logic(self, n, e, w):
        for x in (n.a, n.b): self.unify(BOOL, self.expr(x), x, f"'{n.op}' needs")
        return BOOL

    def x_List(self, n, e, w):
        e = prune(e) if e is not None else None
        et = e[1] if isinstance(e, tuple) and e[0] == "list" else Var()
        for x in n.items: self.unify(et, self.expr(x, et), x, "the list holds")
        return ("list", et)

    def x_Fill(self, n, e, w): t = self.expr(n.value); self.unify(INT, self.expr(n.count), n.count, "the length must be"); return ("list", t)

    def x_MapLit(self, n, e, w):
        e = prune(e) if e is not None else None
        kt, vt = e[1:] if isinstance(e, tuple) and e[0] == "map" else (Var(), Var())
        for k, v in n.items: self.unify(kt, self.expr(k, kt), k, "the keys are"); self.unify(vt, self.expr(v, vt), v, "the values are")
        self.todo.append((kt, "key", n)); return ("map", kt, vt)

    def x_Index(self, n, e, w):
        t = prune(self.expr(n.a)); i = self.expr(n.i)
        if isinstance(t, Var): lt = ("list", Var()); t.to = lt; t = lt
        if isinstance(t, tuple) and t[0] == "map": self.unify(t[1], i, n.i, "the keys are"); return t[2]
        self.unify(INT, i, n.i, "an index must be")
        if t == STR: return STR
        if isinstance(t, tuple) and t[0] == "list": return t[1]
        self.fail(f"{show(t)} has no elements", n)

    def x_Field(self, n, e, w):
        t = prune(self.expr(n.a))
        if isinstance(t, tuple) and t[0] == "data" and t[1] in self.structs:
            d = self.structs[t[1]]
            if n.name in d.fty: n.index = list(d.fty).index(n.name); return self.put(d.fty[n.name], dict(zip((a for a, _ in d.generics), t[2])))
            self.fail(f"{show(t)} has no field '{n.name}'", n, self.near(n.name, list(d.fty)) or "fields: " + ", ".join(d.fty))
        self.fail(f"{show(t)} has no field '{n.name}'", n, f"to call a function write .{n.name}()" if n.name in self.fns or n.name in BUILTINS or n.name in SPECIAL else "")

    def x_Call(self, n, e, w):
        f = n.f
        if f.kind == "Name" and getattr(n, "method", False) and f.name not in self.fns and f.name not in BUILTINS and f.name not in SPECIAL:       # p.f(x) where f is a field that holds a function
            f = n.f = Node("Field", f, a=n.args.pop(0), name=f.name)
        if f.kind == "Name" and not any(f.name in s for s in self.scopes) and f.name not in self.globals:
            if f.name in self.fns: return self.call(n, self.x_Name(f, None, True), n.args, f.name)
            if f.name in SPECIAL: n.special = f.name; return self.special(n, f.name)
            if f.name in BUILTINS:
                ps, r = BUILTINS[f.name]; sub = self.fresh("TKV"); n.builtin = f.name
                return self.call(n, ("fn", tuple(self.put(p, sub) for p in ps), self.put(r, sub)), n.args, f.name)
            if f.name in self.variants:
                d, i, ts = self.variants[f.name]; sub = self.fresh(a for a, _ in d.generics); n.variant = (d.name, i)
                if e is not None and isinstance(prune(e), tuple) and prune(e)[:2] == ("data", d.name): sub = dict(zip(sub, prune(e)[2]))
                return self.call(n, ("fn", tuple(self.put(t, sub) for t in ts), ("data", d.name, tuple(sub.values()))), n.args, f.name)
            if f.name in self.structs:
                d = self.structs[f.name]; sub = self.fresh(a for a, _ in d.generics); n.struct = d.name
                return self.call(n, ("fn", tuple(self.put(t, sub) for t in d.fty.values()), ("data", d.name, tuple(sub.values()))), n.args, f.name, list(d.fty))
        t = prune(self.expr(f))
        if isinstance(t, Var): t.to = ("fn", tuple(Var() for _ in n.args), Var()); t = t.to
        if not isinstance(t, tuple) or t[0] != "fn": self.fail(f"{show(t)} can't be called", n)
        n.indirect = True
        return self.call(n, t, n.args, "this function")

    def call(self, n, t, args, name, fields=None):
        t = prune(t); ps = t[1]
        if len(ps) != len(args): self.fail(f"{name} needs {len(ps)} argument{'s' if len(ps) != 1 else ''}, found {len(args)}", n, "fields: " + ", ".join(fields) if fields else "")
        for i, (p, a) in enumerate(zip(ps, args)): self.unify(p, self.expr(a, p), a, f"argument {i + 1} of {name} must be" if not fields else f"the field '{fields[i]}' is")
        return t[2]

    def special(self, n, name):
        ts = [prune(self.expr(a)) for a in n.args]
        for t, a in zip(ts, n.args):
            if t == UNIT: self.fail("this expression has no value", a)
        if name == "print": return UNIT
        if len(ts) != 1: self.fail(f"{name} needs 1 argument, found {len(ts)}", n)
        t = ts[0]
        if name == "len":
            if t != STR and not (isinstance(t, tuple) and t[0] in ("list", "map")): self.fail(f"{show(t)} has no length", n)
            return INT
        if name == "str": return STR
        if t not in ((INT, FLOAT, BOOL) if name == "int" else (INT, FLOAT, STR)): self.fail(f"{show(t)} can't become {name}", n, "parse_int(text) gives an Option[int]" if t == STR else "")
        return INT if name == "int" else FLOAT

    def x_If(self, n, e, w):
        self.unify(BOOL, self.expr(n.cond), n.cond, "a condition must be"); n.valued = w and n.b is not None
        a = self.block(n.a, n.valued, e); b = self.block(n.b, n.valued, e) if n.b else UNIT
        if not n.valued: return NEVER if a == NEVER and b == NEVER else UNIT
        if prune(a) == NEVER: return b
        self.unify(a, b, n.b.body[-1] if n.b.body else n, "both branches must have the same type:"); return a

    def x_Match(self, n, e, w):
        vt = self.expr(n.value); n.valued = w; out = None; rows = []
        if not n.arms: self.fail("a match needs at least one arm", n)
        for i, (p, g, b, line) in enumerate(n.arms):
            def go():
                self.pattern(p, vt)
                if g is not None: self.unify(BOOL, self.expr(g), g, "a guard must be")
                return self.block(b, w, e)
            t = self.scoped(go)
            if self.useful(rows, [p], [vt]) is None: self.warnings.append(EmberError("this arm can never match: the arms above catch everything", p.line, p.col))
            if g is None: rows.append([p])
            if w and out is not None and prune(out) != NEVER: self.unify(out, t, b.body[-1] if b.body else n, "all arms must have the same type:")
            elif out is None or prune(out) == NEVER: out = t
        miss = self.useful(rows, [Node("PAny", n)], [vt])
        if miss: self.fail(f"the match doesn't cover {miss[0]}", n, "add an arm for it, or a last arm _ => …")
        return out if w else (NEVER if prune(out) == NEVER and len(n.arms) == 1 else UNIT)

    def pattern(self, p, t):
        p.ty = t
        if p.kind == "PLit":
            v = p.value; self.unify(t, BOOL if isinstance(v, bool) else INT if isinstance(v, int) else FLOAT if isinstance(v, float) else STR, p, "the value has the type")
        elif p.kind == "PCon":
            if p.name in self.variants and (p.args is not None or not self.variants[p.name][2]):
                d, i, ts = self.variants[p.name]; sub = self.fresh(a for a, _ in d.generics)
                self.unify(t, ("data", d.name, tuple(sub.values())), p, "the value has the type"); p.variant = (d.name, i); args = p.args or []
                if len(args) != len(ts): self.fail(f"{p.name} holds {len(ts)} value{'s' if len(ts) != 1 else ''}, the pattern has {len(args)}", p)
                for a, u in zip(args, ts): self.pattern(a, self.put(u, sub))
            elif p.name in self.structs and p.args is not None:
                d = self.structs[p.name]; sub = self.fresh(a for a, _ in d.generics); self.unify(t, ("data", d.name, tuple(sub.values())), p, "the value has the type"); p.struct = d.name
                if len(p.args) != len(d.fty): self.fail(f"{p.name} has {len(d.fty)} fields, the pattern has {len(p.args)}", p)
                for a, u in zip(p.args, d.fty.values()): self.pattern(a, self.put(u, sub))
            elif p.args is not None: self.fail(f"unknown variant '{p.name}'", p, self.near(p.name, list(self.variants)))
            else:
                if p.name in self.variants: self.fail(f"{p.name} holds {len(self.variants[p.name][2])} values", p, f"write {p.name}(…)")
                if p.name[0].isupper(): self.warnings.append(EmberError(f"'{p.name}' is a new name here and matches everything", p.line, p.col, self.near(p.name, list(self.variants))))
                p.local = self.declare(p.name, t, False, p)

    # Is there a value that no row catches, but q does? (Maranget's algorithm.) Returns an example, or None.
    def useful(self, rows, q, ts):
        if not q: return None if rows else []
        t = prune(ts[0]); head = q[0]
        def con(p): return ("v", p.variant[1]) if hasattr(p, "variant") else ("s",) if hasattr(p, "struct") else ("l", p.value) if p.kind == "PLit" else None
        def sub(c, n):
            out = []
            for r in rows:
                k = con(r[0])
                if k == c: out.append(list(getattr(r[0], "args", None) or []) + r[1:])
                elif k is None: out.append([Node("PAny", r[0])] * n + r[1:])
            return out
        def step(c, args_t, name):
            h = con(head); n = len(args_t)
            if h is not None and h != c: return None
            qs = (list(getattr(head, "args", None) or []) if h else [Node("PAny", head)] * n) + q[1:]
            w = self.useful(sub(c, n), qs, list(args_t) + ts[1:])
            return None if w is None else [name + (f"({', '.join(w[:n])})" if n else "")] + w[n:]
        if con(head) is None and all(con(r[0]) is None for r in rows):          # nobody looks at this value
            w = self.useful([r[1:] for r in rows], q[1:], ts[1:]); return None if w is None else ["_"] + w
        if isinstance(t, tuple) and t[0] == "data":
            if t[1] in self.enums:
                d = self.enums[t[1]]; s = dict(zip((a for a, _ in d.generics), t[2])); cons = [(("v", i), [self.put(x, s) for x in a], v) for i, (v, a) in enumerate(d.vty)]
            else: d = self.structs[t[1]]; s = dict(zip((a for a, _ in d.generics), t[2])); cons = [(("s",), [self.put(x, s) for x in d.fty.values()], d.name)]
        elif t == BOOL: cons = [(("l", True), [], "true"), (("l", False), [], "false")]
        else:
            if con(head) is not None: return step(con(head), [], repr(head.value))
            w = self.useful([r[1:] for r in rows if con(r[0]) is None], q[1:], ts[1:]); return None if w is None else ["_"] + w
        for c, a, name in cons:
            w = step(c, a, name)
            if w is not None: return w
        return None

    def x_Lambda(self, n, e, w):
        e = prune(e) if e is not None else None; g = {}
        for c in self.ctx: g.update(c.generics)
        known = e[1] if isinstance(e, tuple) and e[0] == "fn" and len(e[1]) == len(n.params) else [Var() for _ in n.params]
        ps = [self.type(t, g) if t else k for (_, t), k in zip(n.params, known)]
        for p, k, (name, _) in zip(ps, known, n.params): self.unify(k, p, n, f"the parameter '{name}' must be")
        ret = self.type(n.ret, g) if n.ret else (e[2] if isinstance(e, tuple) and e[0] == "fn" else Var())
        c = Context(ret, g, n); self.ctx.append(c)
        def go():
            n.locals = [self.declare(p, t, False, n, used=True) for (p, _), t in zip(n.params, ps)]
            if prune(ret) == UNIT: self.block(n.body, False); return
            t = self.block(n.body, True, ret)
            if prune(t) == NEVER and isinstance(prune(ret), Var): pass
            elif prune(ret) != UNIT and not self.same(ret, t): self.fail(f"the lambda must give {show(ret)}, found {show(t)}", n.body.body[-1] if n.body.body else n)
        self.scoped(go); self.ctx.pop()
        n.captures = c.captures; return ("fn", tuple(ps), ret)
