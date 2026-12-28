"""Step 4 of Ember: the typed tree -> a small core language. Removes sugar, makes one copy of every generic function per type, turns
closures into records and patterns into tests. All compilers start from the core. MIT License.

Types in the core: i (whole number, bool), f (float), p (pointer). Expressions are tuples:
  (int v) (float v) (str n) (get slot) (gget n) (bin op a b kind line) (neg a k) (not a) (inv a) (i2f a) (f2i a) (bits a) (unbits a)
  (call name args ret) (calli closure args ret) (rt name args ret) (math name a) (and a b) (or a b)
  (idx list i kind line) (llen list) (fld object n kind) (new args) (list args) (fnref name)
Statements:
  (set slot e) (gset n e) (setidx list i v line) (setfld object n v) (do e) (if c A B) (loop cond body step) (break) (continue) (ret e)"""
from __future__ import annotations

from .checker import BOOL, FLOAT, INT, NEVER, STR, UNIT, Checker, resolve
from .checker import show as show_type
from .lexer import EmberError

OPS = {"+": "add", "-": "sub", "*": "mul", "/": "div", "%": "rem", "&": "and", "|": "or", "^": "xor", "<<": "shl", ">>": "shr", "==": "eq", "!=": "ne", "<": "lt", "<=": "le", ">": "gt", ">=": "ge"}
COMPARE = {"eq", "ne", "lt", "le", "gt", "ge"}
RET = {"concat": "p", "streq": "i", "strcmp": "i", "str_i": "p", "str_f": "p", "str_b": "p", "quote": "p", "stridx": "p", "slen": "i", "byte": "i", "slice": "p", "chr": "p", "chars": "p", "push": None, "pop": "i",
       "fill": "p", "map_new": "p", "map_set": None, "map_get": "i", "map_has": "i", "map_del": None, "map_len": "i", "map_keys": "p", "pow": "f", "clock": "f", "read_line": "p", "read_file": "p", "s2f": "f",
       "panic": None, "print": None, "_thread_start": "i", "_thread_join": None, "cores": "i", "_mon_new": "i", "_mon_enter": None, "_mon_leave": None, "_mon_wait": "i", "_mon_wake": None, "atan2": "f", "_lapack": "i"}


def kind(e, fn):
    """The type of a core expression."""
    k = e[0]
    if k in ("int", "not", "inv", "f2i", "and", "or", "llen", "fnref", "bits"): return "i"
    if k in ("float", "i2f", "math", "unbits"): return "f"
    if k in ("str", "new", "list"): return "p"
    if k == "get": return fn.slots[e[1]]
    if k == "gget": return e[2]
    if k == "bin": return "i" if e[1] in COMPARE else e[4]
    if k == "neg": return e[2]
    return e[3]                                                           # call, calli, rt, idx, fld


class CoreFn:
    def __init__(self, name, line=0): self.name, self.params, self.ret, self.slots, self.body, self.names, self.line = name, [], None, [], [], [], line


class Core:
    def __init__(self): self.fns, self.strings, self.globals, self.index = {}, [], [], {}

    def string(self, s):
        if s not in self.index: self.index[s] = len(self.strings); self.strings.append(s)
        return self.index[s]


class Lower:
    def __init__(self, c: Checker):
        self.c, self.core, self.queue = c, Core(), []
        self.gslots, self.fixed = {}, {}
        for n in c.script:
            if n.kind == "Let": self.gslots[n.name] = len(self.core.globals); self.core.globals.append(self.k(resolve(n.gty)))
        f = self.begin("main$", 0, UNIT, {})
        for n in c.script: self.stmt(n)
        if "main" in c.fns: self.emit("do", ("call", self.want(c.fns["main"], ()), (), self.k(resolve(c.fns["main"].rty))))
        self.emit("ret", None)
        while self.queue: self.queue.pop(0)()
        del f

    # ------------------------------------------------------------ types and names
    def k(self, t):
        if t in (INT, BOOL): return "i"
        if t == FLOAT or isinstance(t, str) and t[0] == "#": return "f"              # #...: a number with a physical unit
        if t in (UNIT, NEVER): return None
        if isinstance(t, tuple) and t[0] == "data" and self.plain(t): return "i"
        return "p"

    def plain(self, t): return t[1] in self.c.enums and all(not a for _, a in self.c.enums[t[1]].variants)         # an enum without contents is just a number

    def ty(self, x): return resolve(x, self.sub)

    def begin(self, name, line, ret, sub):
        f = CoreFn(name, line); f.ret = self.k(ret); self.core.fns[name] = f
        self.fn, self.sub, self.slot, self.out = f, sub, {}, f.body
        return f

    def new_slot(self, k, name=""): self.fn.slots.append(k); self.fn.names.append(name); return len(self.fn.slots) - 1

    def want(self, f, targs):
        """The name of the copy of f for these types; makes it if there's none."""
        name = f.name + ("[" + ", ".join(map(show_type, targs)) + "]" if targs else "")
        if name not in self.core.fns:
            self.core.fns[name] = CoreFn(name)
            sub = dict(zip((a for a, _ in f.generics), targs))
            def make():
                g = self.begin(name, f.line, resolve(f.rty, sub), sub)
                self.function(f, g)
            self.queue.append(make)
        return name

    def function(self, node, g):
        for l in node.locals: k = self.k(self.ty(l.ty)) or "i"; s = self.new_slot(k, l.name); g.params.append(s); self.slot[l.id] = s
        self.body(node.body, g.ret)

    def body(self, block, ret):
        if ret and block.valued:
            v = self.block_value(block, ret)
            if v is not None: self.emit("ret", v)
        else: self.block(block)
        if not ret: self.emit("ret", None)

    def emit(self, *s): self.out.append(s)

    def inner(self, f):
        """Collect the statements that f makes in a list of their own."""
        old, self.out = self.out, []
        f(); r, self.out = self.out, old
        return r

    # ------------------------------------------------------------ statements
    def block(self, b):
        for s in b.body: self.stmt(s)

    def block_value(self, b, k):
        for s in b.body[:-1]: self.stmt(s)
        if not b.body: return None
        s = b.body[-1]
        if s.kind == "Expr" and getattr(s, "valued", False): return self.expr(s.value)
        self.stmt(s); return None

    def assign_value(self, b, slot, k):
        v = self.block_value(b, k)
        if v is not None: self.emit("set", slot, v)

    def stmt(self, n):
        k = n.kind
        if k == "Let":
            v = self.expr(n.value)
            if hasattr(n, "is_global"):
                self.emit("gset", self.gslots[n.name], v); s = getattr(n.value, "struct", None)
                if s and not n.mutable and self.ty(n.value.ty)[1] not in self.c.changed and all(a[0] in ("int", "float") for a in v[1]): self.fixed[n.name] = v          # a constant record: make it anew where it's used, the optimiser dissolves it
            else: s = self.new_slot(self.k(self.ty(n.local.ty)), n.name); self.slot[n.local.id] = s; self.emit("set", s, v)
        elif k == "Assign": self.assign(n)
        elif k == "While":
            box = []
            def cond(): box.append(self.expr(n.cond))
            pre = self.inner(cond); c = box[0]
            if pre: body = self.inner(lambda: (self.out.extend(pre), self.emit("if", c, [], [("break",)]), self.block(n.body))); self.emit("loop", None, body, [])
            else: self.emit("loop", None if c == ("int", 1) else c, self.inner(lambda: self.block(n.body)), [])
        elif k == "For":
            i = self.new_slot("i", n.name if n.stop is not None else n.name + ".i"); a = self.expr(n.start)
            if n.stop is not None:
                b = self.expr(n.stop); v = self.new_slot("i", n.name)                      # the loop variable is a copy: changing the counter isn't possible anyway
                end = self.atom_of(b); self.emit("set", i, a); self.slot[n.local.id] = v
                body = self.inner(lambda: (self.emit("set", v, ("get", i)), self.block(n.body)))
                self.emit("loop", ("bin", "lt", ("get", i), end, "i", n.line), body, [("set", i, ("bin", "add", ("get", i), ("int", 1), "i", n.line))])
            else:
                xs = self.atom_of(a); ek = self.k(self.ty(n.local.ty)); v = self.new_slot(ek, n.name); self.slot[n.local.id] = v; self.emit("set", i, ("int", 0))
                body = self.inner(lambda: (self.emit("set", v, ("idx", xs, ("get", i), ek, n.line)), self.block(n.body)))
                self.emit("loop", ("bin", "lt", ("get", i), ("llen", xs), "i", n.line), body, [("set", i, ("bin", "add", ("get", i), ("int", 1), "i", n.line))])
        elif k == "Return":
            v = self.expr(n.value) if n.value else None
            self.emit("ret", v if self.fn.ret else None)
        elif k in ("Break", "Continue"): self.emit(k.lower())
        elif k == "Block": self.block(n)
        elif k == "Expr":
            v = n.value
            if v.kind == "If" and not v.valued:
                c = self.expr(v.cond); self.emit("if", c, self.inner(lambda: self.block(v.a)), self.inner(lambda: self.block(v.b)) if v.b else [])
            elif v.kind == "Match" and not v.valued: self.match(v, None, None)
            else:
                e = self.expr(v)
                if e is not None and e[0] in ("call", "calli", "rt", "idx", "bin"): self.emit("do", e)

    def atom_of(self, e):
        """Something that can be read twice."""
        if e[0] in ("int", "float", "str"): return e
        s = self.new_slot(kind(e, self.fn)); self.emit("set", s, e); return ("get", s)

    def assign(self, n):
        t = n.target; tt = self.ty(t.ty); k = self.k(tt)
        val = lambda old, v: self.binop(n.op, old, v, tt, n.line) if n.op else v
        if t.kind == "Name":
            old = self.expr(t); v = self.expr(n.value)
            if t.ref[0] == "local": self.emit("set", self.slot[t.ref[1].id], val(old, v))
            else: self.emit("gset", self.gslots[t.name], val(old, v))
        elif t.kind == "Field": o, v = self.exprs([t.a, n.value]); o = self.atom_of(o) if n.op else o; self.emit("setfld", o, t.index, val(("fld", o, t.index, k), v))
        else:
            o, i, v = self.exprs([t.a, t.i, n.value])
            if n.op: o, i = self.atom_of(o), self.atom_of(i)
            if self.ty(t.a.ty)[0] == "map": self.emit("do", ("rt", "map_set", (o, i, self.bits(val(self.from_bits(("rt", "map_get", (o, i, ("int", n.line)), "i"), k), v))), None))
            else: self.emit("setidx", o, i, val(("idx", o, i, k, n.line), v), n.line)

    def bits(self, e): return ("bits", e) if kind(e, self.fn) == "f" else e
    def from_bits(self, e, k): return ("unbits", e) if k == "f" else (e[:3] + (k,) if k == "p" else e)

    # ------------------------------------------------------------ expressions
    def exprs(self, ns):
        """Several expressions, evaluated from left to right. If a later one needs statements of its own, the earlier ones are saved first."""
        out = []
        for n in ns:
            at = len(self.out); e = self.expr(n)
            if len(self.out) > at:
                new = self.out[at:]; del self.out[at:]
                for j, x in enumerate(out):
                    if x[0] not in ("int", "float", "str"): out[j] = self.atom_of(x)
                self.out.extend(new)
            out.append(e)
        return out

    def expr(self, n): return getattr(self, "x_" + n.kind)(n)
    def x_Int(self, n): return ("int", n.value)
    def x_Bool(self, n): return ("int", int(n.value))
    def x_Float(self, n): return ("float", n.value)
    def x_As(self, n): return ("bin", "div", self.expr(n.a), ("float", n.scale), "f", n.line)       # a quantity as a plain number (Bloch)
    def x_Str(self, n): return ("str", self.core.string(n.value))

    def x_Interp(self, n): return self.text([self.as_text(e, self.ty(p.ty)) for e, p in zip(self.exprs(n.parts), n.parts)])

    def text(self, es):
        a = es[0] if es else ("str", self.core.string(""))
        for b in es[1:]: a = ("rt", "concat", (a, b), "p")
        return a

    def x_Name(self, n):
        r = n.ref
        if r[0] == "local": return ("get", self.slot[r[1].id])
        if r[0] == "global" and r[1] in self.fixed: return self.fixed[r[1]]
        if r[0] == "global": return ("gget", self.gslots[r[1]], self.core.globals[self.gslots[r[1]]])
        if r[0] == "variant": return ("int", r[2]) if self.plain(("data", r[1])) else ("new", (("int", r[2]),))
        return self.fn_value(r[1], tuple(self.ty(t) for t in n.targs))

    def fn_value(self, f, targs):
        name = self.want(f, targs); w = name + "$value"                    # a function used as a value gets a thin cover that ignores the environment
        if w not in self.core.fns:
            g = CoreFn(w); self.core.fns[w] = g; sub = dict(zip((a for a, _ in f.generics), targs)); g.ret = self.k(resolve(f.rty, sub))
            g.slots = ["p"] + [self.k(resolve(t, sub)) for t in f.pty]; g.names = ["env"] + [p for p, _ in f.params]; g.params = list(range(len(g.slots)))
            c = ("call", name, tuple(("get", i) for i in g.params[1:]), g.ret); g.body = [("ret", c)] if g.ret else [("do", c), ("ret", None)]
        return ("new", (("fnref", w),))

    def x_Lambda(self, n):
        name = f"lambda{len(self.core.fns)}"; self.core.fns[name] = CoreFn(name); sub = self.sub
        caps = [(l, self.fn.slots[self.slot[l.id]]) for l in n.captures]
        def make():
            t = resolve(n.ty, sub); g = self.begin(name, n.line, t[2], sub); env = self.new_slot("p", "env"); g.params.append(env)
            for l in n.locals: s = self.new_slot(self.k(self.ty(l.ty)) or "i", l.name); g.params.append(s); self.slot[l.id] = s
            for i, (l, k) in enumerate(caps): s = self.new_slot(k, l.name); self.slot[l.id] = s; self.emit("set", s, ("fld", ("get", env), i + 1, k))
            self.body(n.body, g.ret)
        self.queue.append(make)
        return ("new", (("fnref", name),) + tuple(("get", self.slot[l.id]) for l in n.captures))

    def x_Un(self, n):
        if hasattr(n, "callop"): return self.expr(n.callop)
        a = self.expr(n.a); k = kind(a, self.fn)
        if n.op == "-" and a[0] == "int": return ("int", -a[1])
        if n.op == "-" and a[0] == "float": return ("float", -a[1])
        return ("not", a) if n.op == "not" else ("inv", a) if n.op == "~" else ("neg", a, k)

    def x_Logic(self, n):
        a = self.expr(n.a); box = []
        pre = self.inner(lambda: box.append(self.expr(n.b)))
        if not pre: return (n.op, a, box[0])
        s = self.new_slot("i"); self.emit("set", s, a); pre.append(("set", s, box[0]))
        self.emit("if", ("get", s), *((pre, []) if n.op == "and" else ([], pre))); return ("get", s)

    def x_Bin(self, n):
        if hasattr(n, "callop"): return self.expr(n.callop)
        a, b = self.exprs([n.a, n.b]); return self.binop(n.op, a, b, self.ty(n.a.ty), n.line)

    def binop(self, op, a, b, t, line):
        o = OPS[op]
        if t == STR:
            if op == "+": return ("rt", "concat", (a, b), "p")
            if op == "==": return ("rt", "streq", (a, b), "i")
            if op == "!=": return ("not", ("rt", "streq", (a, b), "i"))
            return ("bin", o, ("rt", "strcmp", (a, b), "i"), ("int", 0), "i", line)
        if self.k(t) == "p": e = ("call", self.equal(t), (a, b), "i"); return e if op == "==" else ("not", e)
        return ("bin", o, a, b, self.k(t), line)

    def x_List(self, n): return ("list", tuple(self.exprs(n.items)))
    def x_Fill(self, n): v, c = self.exprs([n.value, n.count]); return ("rt", "fill", (self.bits(v), c), "p")

    def x_MapLit(self, n):
        kt = self.ty(n.ty)[1]; m = self.atom_of(("rt", "map_new", (("int", int(kt == STR)),), "p"))
        for k, v in n.items: a, b = self.exprs([k, v]); self.emit("do", ("rt", "map_set", (m, a, self.bits(b)), None))
        return m

    def x_Index(self, n):
        a, i = self.exprs([n.a, n.i]); t = self.ty(n.a.ty); L = ("int", n.line)
        if t == STR: return ("rt", "stridx", (a, i, L), "p")
        if t[0] == "map": return self.from_bits(("rt", "map_get", (a, i, L), "i"), self.k(t[2]))
        return ("idx", a, i, self.k(t[1]), n.line)

    def x_Field(self, n): return ("fld", self.expr(n.a), n.index, self.k(self.ty(n.ty)))

    def x_If(self, n):
        k = self.k(self.ty(n.ty)); c = self.expr(n.cond); s = self.new_slot(k or "i") if n.valued else None
        go = lambda b: self.inner(lambda: self.assign_value(b, s, k) if n.valued and k else self.block(b))
        self.emit("if", c, go(n.a), go(n.b) if n.b else []); return ("get", s) if n.valued and k else ("int", 0)

    def x_Match(self, n):
        k = self.k(self.ty(n.ty)) if n.ty is not None else None
        s = self.new_slot(k) if n.valued and k else None
        self.match(n, s, k); return ("get", s) if s is not None else ("int", 0)

    def match(self, n, slot, k):
        """Tests the arms one after the other inside a loop that runs once; the first that fits leaves it."""
        t = self.ty(n.value.ty); v = self.atom_of(self.expr(n.value))
        def arms(rest):
            if not rest: self.emit("do", ("rt", "panic", (("str", self.core.string("no arm of the match fits")), ("int", n.line)), None)); return
            p, g, b, _ = rest[0]; tests, binds = [], []
            self.pattern(p, v, t, tests, binds)
            def hit():
                for l, e in binds: s = self.new_slot(self.k(self.ty(l.ty)), l.name); self.slot[l.id] = s; self.emit("set", s, e)
                def go(): self.assign_value(b, slot, k) if slot is not None else self.block(b)
                if g is None: go(); return
                c = self.expr(g); self.emit("if", c, self.inner(lambda: (self.emit("set", done, ("int", 1)), go())), [])
            if g is None:
                if not tests: hit(); return
                self.emit("if", self.all(tests), self.inner(hit), self.inner(lambda: arms(rest[1:])))
            else:
                done = self.new_slot("i"); self.emit("set", done, ("int", 0))
                if tests: self.emit("if", self.all(tests), self.inner(hit), [])
                else: hit()
                self.emit("if", ("get", done), [], self.inner(lambda: arms(rest[1:])))
        arms(n.arms)

    def all(self, ts):
        a = ts[0]
        for b in ts[1:]: a = ("and", a, b)
        return a

    def pattern(self, p, v, t, tests, binds):
        if p.kind == "PAny": return
        if p.kind == "PLit":
            e = ("str", self.core.string(p.value)) if isinstance(p.value, str) else ("float", p.value) if isinstance(p.value, float) else ("int", int(p.value))
            tests.append(self.binop("==", v, e, t, p.line)); return
        if hasattr(p, "local"): binds.append((p.local, v)); return
        if hasattr(p, "variant"):
            d = self.c.enums[p.variant[0]]; tag = v if self.plain(t) else ("fld", v, 0, "i")
            if len(d.variants) > 1: tests.append(("bin", "eq", tag, ("int", p.variant[1]), "i", p.line))
            ts, off = d.vty[p.variant[1]][1], 1
        else: d = self.c.structs[p.struct]; ts, off = list(d.fty.values()), 0
        s = dict(zip((a for a, _ in d.generics), t[2]))
        for i, (q, u) in enumerate(zip(p.args or [], ts)): u = resolve(u, s); self.pattern(q, ("fld", v, i + off, self.k(u)), u, tests, binds)

    def x_Call(self, n):
        a = self.exprs(n.args); ts = [self.ty(x.ty) for x in n.args]; L = ("int", n.line)
        if hasattr(n, "special"): return self.special(n.special, a, ts, L)
        if hasattr(n, "builtin"): return self.builtin(n.builtin, a, ts, L)
        if hasattr(n, "struct"): return ("new", tuple(a))
        if hasattr(n, "variant"): return ("new", (("int", n.variant[1]),) + tuple(a))
        ret = self.k(self.ty(n.ty))
        if hasattr(n, "indirect"):
            at = len(self.out); f = self.expr(n.f)
            if len(self.out) > at or f[0] not in ("get", "gget"): f = self.atom_of(f)
            return ("calli", f, tuple(a), ret)
        return ("call", self.want(n.f.ref[1], tuple(self.ty(t) for t in n.f.targs)), tuple(a), ret)

    def special(self, f, a, ts, L):
        if f == "print":
            es = [self.as_text(x, t) for x, t in zip(a, ts)]; space = ("str", self.core.string(" "))
            return ("rt", "print", (self.text([y for i, x in enumerate(es) for y in ([space, x] if i else [x])]),), None)
        t = ts[0]
        if f == "len": return ("rt", "slen", (a[0],), "i") if t == STR else ("llen", a[0]) if t[0] == "list" else ("rt", "map_len", (a[0],), "i")
        if f == "str": return self.as_text(a[0], t)
        if f == "int": return ("f2i", a[0]) if t == FLOAT else a[0]
        return ("i2f", a[0]) if t == INT else ("rt", "s2f", (a[0], L), "f") if t == STR else a[0]

    def builtin(self, f, a, ts, L):
        if f in ("sqrt", "sin", "cos", "exp", "log", "floor"): return ("math", f, a[0])
        if f == "push": return ("rt", "push", (a[0], self.bits(a[1])), None)
        if f == "pop": return self.from_bits(("rt", "pop", (a[0], L), "i"), self.k(ts[0][1]))
        if f in ("byte", "slice", "panic", "read_file"): return ("rt", f, tuple(a) + (L,), RET[f])
        if f == "assert":
            self.emit("if", a[0], [], self.inner(lambda: self.emit("do", ("rt", "panic", (("rt", "concat", (("str", self.core.string("assertion failed: ")), a[1]), "p"), L), None)))); return ("int", 0)
        name = {"has": "map_has", "remove": "map_del", "keys": "map_keys"}.get(f, f)
        return ("rt", name, tuple(a), RET[name])

    # ------------------------------------------------------------ functions that the compiler writes itself
    def as_text(self, e, t, inside=False):
        if t == INT: return ("rt", "str_i", (e,), "p")
        if t == FLOAT or t[0] == "#": return ("rt", "str_f", (e,), "p")
        if t == BOOL: return ("rt", "str_b", (e,), "p")
        if t == STR: return ("rt", "quote", (e,), "p") if inside else e
        if t[0] == "fn": return ("str", self.core.string("<fn>"))
        if t[0] == "data" and f"str {t[1]}" in self.c.fns: return ("call", self.want(self.c.fns[f"str {t[1]}"], ()), (e,), "p")       # fn str(x: T) -> str: an own way to be shown
        return ("call", self.auto("show", t, self.make_show, "p", 1), (e,), "p")

    def equal(self, t): return self.auto("equal", t, self.make_equal, "i", 2)

    def auto(self, what, t, make, ret, n):
        name = f"{what}${show_type(t)}"
        if name not in self.core.fns:
            self.core.fns[name] = CoreFn(name)
            def go():
                g = self.begin(name, 0, STR if ret == "p" else INT, {})
                for i in range(n): g.params.append(self.new_slot(self.k(t), "ab"[i]))
                make(t, g)
            self.queue.append(go)
        return name

    def same(self, a, b, t):
        return self.binop("==", a, b, t, 0)

    def parts(self, t):
        """The variants of a data type: (name, [(field number, type)])"""
        d = self.c.structs.get(t[1]) or self.c.enums[t[1]]; s = dict(zip((a for a, _ in d.generics), t[2]))
        if t[1] in self.c.structs: return [(d.name, [(i, resolve(u, s)) for i, u in enumerate(d.fty.values())])]
        return [(v, [(i + 1, resolve(u, s)) for i, u in enumerate(us)]) for v, us in d.vty]

    def make_show(self, t, g):
        S = lambda x: ("str", self.core.string(x)); a = ("get", 0)
        if t[0] == "data":
            vs = self.parts(t)
            for i, (name, fs) in enumerate(vs):
                es = [S(name.split(".")[-1])]
                for j, (f, u) in enumerate(fs): es += [S("(" if j == 0 else ", "), self.as_text(("fld", a, f, self.k(u)), u, True)]
                r = ("ret", self.text(es + ([S(")")] if fs else [])))
                if i == len(vs) - 1: self.emit(*r)
                else: self.emit("if", ("bin", "eq", a if self.plain(t) else ("fld", a, 0, "i"), ("int", i), "i", 0), [r], [])
            return
        out, i = self.new_slot("p"), self.new_slot("i"); xs = a if t[0] == "list" else ("get", self.new_slot("p"))
        n = ("llen", xs); vt = t[1]; ek = self.k(vt)
        if t[0] == "map":
            self.emit("set", xs[1], ("rt", "map_keys", (a,), "p")); self.emit("if", ("bin", "eq", n, ("int", 0), "i", 0), [("ret", S("[:]"))], [])
        self.emit("set", out, S("[")); self.emit("set", i, ("int", 0)); item = ("idx", xs, ("get", i), ek, 0); s = self.as_text(item, vt, True)
        if t[0] == "map": s = self.text([s, S(": "), self.as_text(self.from_bits(("rt", "map_get", (a, item, ("int", 0)), "i"), self.k(t[2])), t[2], True)])
        cat = lambda x: ("set", out, ("rt", "concat", (("get", out), x), "p"))
        self.emit("loop", ("bin", "lt", ("get", i), n, "i", 0), [("if", ("get", i), [cat(S(", "))], []), cat(s)], [("set", i, ("bin", "add", ("get", i), ("int", 1), "i", 0))])
        self.emit("ret", ("rt", "concat", (("get", out), S("]")), "p"))

    def make_equal(self, t, g):
        a, b = ("get", 0), ("get", 1); no = [("ret", ("int", 0))]
        if t[0] == "data":
            vs = self.parts(t)
            if len(vs) > 1: self.emit("if", ("bin", "ne", ("fld", a, 0, "i"), ("fld", b, 0, "i"), "i", 0), no, [])
            for i, (_, fs) in enumerate(vs):
                es = [self.same(("fld", a, f, self.k(u)), ("fld", b, f, self.k(u)), u) for f, u in fs]; r = ("ret", self.all(es) if es else ("int", 1))
                if i == len(vs) - 1: self.emit(*r)
                else: self.emit("if", ("bin", "eq", ("fld", a, 0, "i"), ("int", i), "i", 0), [r], [])
            return
        i = self.new_slot("i"); step = [("set", i, ("bin", "add", ("get", i), ("int", 1), "i", 0))]
        if t[0] == "list":
            ek = self.k(t[1]); self.emit("if", ("bin", "ne", ("llen", a), ("llen", b), "i", 0), no, []); self.emit("set", i, ("int", 0))
            self.emit("loop", ("bin", "lt", ("get", i), ("llen", a), "i", 0), [("if", self.same(("idx", a, ("get", i), ek, 0), ("idx", b, ("get", i), ek, 0), t[1]), [], no)], step)
        else:
            ks = self.new_slot("p"); key = ("idx", ("get", ks), ("get", i), self.k(t[1]), 0); g2 = lambda m: self.from_bits(("rt", "map_get", (m, key, ("int", 0)), "i"), self.k(t[2]))
            self.emit("if", ("bin", "ne", ("rt", "map_len", (a,), "i"), ("rt", "map_len", (b,), "i"), "i", 0), no, []); self.emit("set", ks, ("rt", "map_keys", (a,), "p")); self.emit("set", i, ("int", 0))
            self.emit("loop", ("bin", "lt", ("get", i), ("llen", ("get", ks)), "i", 0), [("if", ("and", ("rt", "map_has", (b, key), "i"), self.same(g2(a), g2(b), t[2])), [], no)], step)
        self.emit("ret", ("int", 1))


def lower(c: Checker) -> Core:
    core = Lower(c).core
    if len(core.fns) > 5000: raise EmberError("this program needs endlessly many copies of its generic functions")
    return core


def core_text(core: Core) -> str:
    def e(x):
        if not isinstance(x, tuple): return str(x)
        if x[0] == "str": return repr(core.strings[x[1]])
        if x[0] in ("int", "float"): return str(x[1])
        if x[0] == "get": return f"s{x[1]}"
        if x[0] == "bin": return f"({x[1]}.{x[4]} {e(x[2])} {e(x[3])})"
        return "(" + " ".join([x[0]] + [" ".join(map(e, y)) if isinstance(y, tuple) and (not y or isinstance(y[0], tuple)) else e(y) for y in x[1:] if y is not None]) + ")"
    def st(ss, d):
        o = ""
        for s in ss:
            p = "  " * d
            if s[0] == "if": o += f"{p}if {e(s[1])}\n{st(s[2], d + 1)}" + (f"{p}else\n{st(s[3], d + 1)}" if s[3] else "")
            elif s[0] == "loop": o += f"{p}loop while {e(s[1]) if s[1] else 'true'}\n{st(s[2], d + 1)}" + (f"{p}step\n{st(s[3], d + 1)}" if s[3] else "")
            elif s[0] in ("set", "gset"): o += f"{p}{'s' if s[0] == 'set' else 'g'}{s[1]} = {e(s[2])}\n"
            else: o += p + " ".join([s[0]] + [e(x) for x in s[1:] if x is not None]) + "\n"
        return o
    return "\n".join(f"fn {f.name}({', '.join(f's{p}:{f.slots[p]}' for p in f.params)}) -> {f.ret or '-'}\n{st(f.body, 1)}" for f in core.fns.values())
