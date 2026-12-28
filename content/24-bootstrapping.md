---
title: "Programs That Write Programs"
part: Part IX · Your Own Language
focus: ★★ Going deeper
time: 6 h
summary: Macros let users extend the language itself. And the proudest moment in the life of a language - the compiler is written in its own language and translates itself. How this is possible although it sounds like a hen without an egg, why the result must come out identical twice, and which trap Ken Thompson showed in it. Project - a language with a compiler written in itself.
---

## 24.1 Macros

A function gets *values*. A **macro** gets *pieces of program* and returns a new one, before the checker sees it.

- **Text replacement** (C): `#define SQUARE(x) x * x` → `SQUARE(a + b)` becomes `a + b * a + b`. Dangerous.
- **Tree replacement** (Lisp, Rust, Julia, Elixir): the macro works on trees, brackets can't go wrong.

In Lisp a program *is* a list, so macros are ordinary functions on lists. That's why Lisp has had them since 1963.

**Hygiene.** A macro `swap(a, b)` becomes `let t = a; a = b; b = t`. And if the user's variable is called t? Then `swap(t, x)` produces nonsense. A **hygienic** macro system renames the variables introduced by the macro.

:::exercise A hygienic macro
Programs are nested tuples; names are texts. A macro is `(parameters, body, own)`: `own` is the set of the variables that the body introduces itself. Write `expand(e, macros, counter)`: replaces `("name of the macro", arg, …)` everywhere (also in arguments and in the result of other macros) by the body with the parameters replaced; the own variables get fresh names `t#1`, `t#2`, … `counter` is a list with one number.

```python starter
def expand(e, macros, counter):
    if not isinstance(e, tuple): return e
    if e[0] in macros:
        params, body, own = macros[e[0]]
        env = dict(zip(params, e[1:]))
        return tuple(env.get(x, x) for x in body)
    return e
```

```python solution
def expand(e, macros, counter):
    if not isinstance(e, tuple): return e
    if e and e[0] in macros:
        params, body, own = macros[e[0]]
        if len(params) != len(e) - 1: raise TypeError(f"{e[0]} needs {len(params)} arguments")
        env = dict(zip(params, e[1:])); counter[0] += 1
        env.update({v: f"{v}#{counter[0]}" for v in own})
        def fill(x): return tuple(map(fill, x)) if isinstance(x, tuple) else env.get(x, x)
        return expand(fill(body), macros, counter)
    return tuple(expand(x, macros, counter) for x in e)
```

```python tests
M = {"swap": (["a", "b"], ("do", ("let", "t", "a"), ("set", "a", "b"), ("set", "b", "t")), {"t"}), "unless": (["c", "x"], ("if", ("not", "c"), "x"), set()), "sq": (["x"], ("*", "x", "x"), set())}
check(expand(("swap", "p", "q"), M, [0]) == ("do", ("let", "t#1", "p"), ("set", "p", "q"), ("set", "q", "t#1")), "swap p and q")
check(expand(("swap", "t", "x"), M, [0]) == ("do", ("let", "t#1", "t"), ("set", "t", "x"), ("set", "x", "t#1")), "the user's own t is safe")
check(expand(("sq", ("+", "a", "b")), M, [0]) == ("*", ("+", "a", "b"), ("+", "a", "b")), "trees need no brackets")
check(expand(("unless", "ok", ("swap", "a", "b")), M, [0])[2][1] == ("let", "t#2", "a"), "a macro in the argument of another")
check(expand(("f", ("sq", 3)), M, [0]) == ("f", ("*", 3, 3)), "deep inside")
```

**Line by line.** `fill` goes through the *body*, not through the arguments: what the user wrote is put in untouched. So his `t` and the macro's `t#1` never meet; a name with `#` can't be written by a user. The result is expanded again, because it may contain further macros. Note `sq`: its argument is *calculated twice*: `sq(read())` reads two numbers. Hygiene doesn't protect from that.
:::

**Compile-time execution** (Zig's `comptime`, C++ `constexpr`) is an alternative: ordinary functions that the compiler runs. No second language is needed; our interpreter is already there!

## 24.2 The hen and the egg

GCC is written in C++, rustc in Rust, the Go compiler in Go. With what was the first one compiled?

1. Write a small compiler for the new language L in an *existing* language (Python). Call it **stage 0**.
2. Write the compiler anew, in L itself.
3. Compile it with stage 0: the result, **stage 1**, is a running compiler.
4. Let stage 1 compile the same source text: **stage 2**.
5. Once more, with stage 2: **stage 3**. If stage 2 and 3 are *byte for byte identical*, everything is in order.

This is called **bootstrapping**, after Baron Munchausen's pulling himself up. Then one may throw stage 0 away: from now on the language lives by itself; new versions are compiled with the previous one.

:::quiz single
Why does one compare stage 2 with stage 3 and not stage 1 with stage 2?
- [x] Stage 1 was made by a different compiler (stage 0), which may generate other code; stages 2 and 3 were made by the same source text and must be equal
- [ ] Stage 1 is always faulty
- [ ] Because of the speed
- [ ] Three is a lucky number
> Stages 1 and 2 must *behave* the same, but needn't look the same.
:::

## 24.3 Is it worth it?

**For**: the best test of a language is a real program of some thousand lines, and you know no program better than the compiler. The authors use their own language daily and notice what's annoying. Improvements of the optimiser make the compiler itself faster.

**Against**: the language tends to become good for writing *compilers*, not for its real purpose. And every new platform needs a previous version to start from (cross-compiling).

A piece of Ember's own lexer, in Ember. It runs:

```ember
enum Token { Num(int), Name(str), Sign(str) }

fn digit(c: str) -> bool { c >= "0" and c <= "9" }
fn letter(c: str) -> bool { (c >= "a" and c <= "z") or (c >= "A" and c <= "Z") or c == "_" }

fn lex(s: str) -> [Token] {
    let cs = chars(s); let out: [Token] = []; var i = 0
    while i < len(cs) {
        let c = cs[i]; var j = i + 1
        if c == " " { i += 1; continue }
        if digit(c) { while j < len(cs) and digit(cs[j]) { j += 1 }; push(out, Num(or_else(parse_int(slice(s, i, j)), 0))) }
        else if letter(c) { while j < len(cs) and (letter(cs[j]) or digit(cs[j])) { j += 1 }; push(out, Name(slice(s, i, j))) }
        else { push(out, Sign(c)) }
        i = j
    }
    out
}
for t in lex("price2 = 12 * (x + 7)") { print(t) }
```

(It expects ASCII text: `slice` counts bytes, `chars` letters.)

## 24.4 Quines

A program that prints its own text, without reading a file. It's the smallest relative of a self-compiling compiler, and Kleene's theorem says that it exists in every language that can do enough. The trick: data and program are the same text, used twice.

:::exercise Write a quine
Put a program into the text `Q` that prints exactly itself (with the line end that `print` adds). Without opening files, without `inspect`. Hint: `s = '…%r…'; print(s % s)`.

```python starter
Q = "print('Q')\n"
```

```python solution
Q = "s = 's = %r\\nprint(s %% s)'\nprint(s % s)\n"
```

```python tests
import io, contextlib
def run(src):
    o = io.StringIO()
    with contextlib.redirect_stdout(o): exec(src, {})
    return o.getvalue()
check(run(Q) == Q, "it prints itself")
check(len(Q) > 5 and "open" not in Q and "import" not in Q, "without looking anything up")
check(run(run(run(Q))) == Q, "and its output does so too")
```

**Line by line.** `%r` puts the text with its quotes and escapes into itself. `%%` becomes a single `%`. So the program consists of a template and the instruction "fill the template with itself". The DNA of a cell works in the same way: it's read once as an instruction and once merely copied.
:::

## 24.5 Trusting trust

Ken Thompson, one of the fathers of Unix, showed in his Turing Award lecture in 1984: change the C compiler so that (1) when it compiles the login program, it builds in a back door; (2) when it compiles *the compiler*, it builds in both changes. Compile once, then delete the change from the source. Now the source text is clean, everybody can read it, and yet every new compiler contains the back door, forever.

The moral: "You can't trust code that you did not totally create yourself." The remedy (David A. Wheeler, "diverse double-compiling"): compile the source with a *second*, independent compiler, then with the result once more, and compare the bytes. Projects like *Bootstrappable Builds* start from a program of a few hundred bytes that a human can check by hand.

:::quiz multi
Which statements are right?
- [x] Macros work before type checking, on pieces of program
- [x] After bootstrapping, the language needs its previous version in order to be compiled
- [ ] A compiler written in its own language is automatically faster
- [x] Clean source text doesn't prove that the program made from it is clean
> For the last point one needs reproducible builds and a second way.
:::

## Challenge questions

1. **A new keyword in a self-hosted compiler.** You want to use `unless` *in the compiler's own source*. Why not simply write it in, and what's the order?

:::answer Answer
The existing compiler (version n) doesn't know `unless` and refuses the source. So: (1) build `unless` into the compiler, but write the compiler itself still without it; compile with version n → version n+1. (2) From now on the source may use `unless`; compile it with n+1. Therefore version n+2 can no longer be compiled with n. Projects make a rule of it: rustc may use only features of the last stable release. Whoever wants to come from scratch to today must climb the whole ladder: for Rust hundreds of versions, or a second implementation (mrustc, in C++).
:::

2. **Interpreter + known program = compiler.** The first Futamura projection says: if one *specialises* an interpreter for a fixed program (all that depends only on the program is calculated in advance), a translated program comes out. Explain it with the tree walker of Module 7.

:::answer Answer
`run(tree, input)` with a fixed `tree`: all questions "what kind of node is this?", "which operator?", "where's the left child?" have known answers; the recursion over the tree can be unrolled completely. What remains are exactly those operations that depend on the input: reading variables, adding, comparing: a program in the language of the interpreter that does the same as `tree`: compiled! The second projection specialises the *specialiser* for the interpreter: the result is a compiler. The third yields a compiler generator. It isn't only theory: PyPy and Truffle make JIT compilers from interpreters on this principle.
:::

## Plan your project: a compiler that compiles itself

The language **Seed**: Lisp-like brackets, numbers, texts, lists, functions. A stage 0 in Python, a compiler in Seed itself, and the test of the three stages. Then the language gets a new feature, and the compiler uses it for itself.

**What to build.** (1) A stack machine that reads its program as text. (2) Stage 0: a compiler from Seed to this text, in Python. (3) The same compiler written in Seed. (4) Stages 1, 2, 3 and the comparison. (5) Build in `unless`, in the right order. (6) An experiment after Thompson: a compiler that hides something.

**Milestones.** Stage 2 = stage 3 byte for byte; the compiler in Seed has fewer than 60 lines; the trojan survives although the source is clean.

:::answer Full solution with line-by-line explanation
```python
import re, time

# ---------- the machine: runs text such as "push 3", "call f 2", "jz 7"
def machine(code, *args):
    funs, name = {}, None
    for line in code.split("\n"):
        w = line.split(" ", 1)
        if w[0] == "fn": n = w[1].split(" "); name = n[0]; funs[name] = [n[1:], [], {}]
        elif w[0] == "label": funs[name][2][w[1]] = len(funs[name][1])
        elif w[0]: funs[name][1].append((w[0], w[1] if len(w) > 1 else ""))
    prog = {}
    for f, (ps, body, labels) in funs.items():
        out = []
        for op, a in body:
            if op == "push": out.append((0, int(a)))
            elif op == "text": out.append((0, a[1:-1]))
            elif op == "get": out.append((1, a))
            elif op == "set": out.append((2, a))
            elif op == "jz": out.append((3, labels[a]))
            elif op == "jmp": out.append((4, labels[a]))
            elif op == "pop": out.append((5, 0))
            elif op == "ret": out.append((6, 0))
            else: g, n = a.split(" "); out.append((7, (g, int(n))) if g in funs else (8, (LIB[g], int(n))))
        prog[f] = (ps, out)
    env = dict(zip(prog["main"][0], args)); body, pc, st, frames = prog["main"][1], 0, [], []; machine.steps = 0
    while True:
        op, a = body[pc]; pc += 1; machine.steps += 1
        if op == 0: st.append(a)
        elif op == 1: st.append(env[a])
        elif op == 2: env[a] = st[-1]
        elif op == 3:
            if not st.pop(): pc = a
        elif op == 4: pc = a
        elif op == 5: st.pop()
        elif op == 8: f, n = a; v = f(*st[len(st) - n:]); del st[len(st) - n:]; st.append(v)
        elif op == 7: g, n = a; frames.append((env, body, pc)); ps, body = prog[g]; pc = 0; env = dict(zip(ps, st[len(st) - n:])); del st[len(st) - n:]
        else:
            if not frames: return st.pop()
            env, body, pc = frames.pop()
def push(l, x): l.append(x); return x
def put(l, i, x): l[i] = x; return x
LIB = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "<": lambda a, b: int(a < b), "==": lambda a, b: int(a == b), "at": lambda l, i: l[i], "len": len, "list": lambda *a: list(a), "push": push, "put": put,
       "str": str, "nl": lambda: "\n", "cut": lambda s, a, b: s[a:b], "join": lambda l: "".join(l), "find": lambda s, t: s.find(t)}

# ---------- stage 0: a compiler for Seed, written in Python
def stage0(src):
    toks = re.findall(r'"[^"]*"|\'[^\']*\'|[()]|[^\s()]+', src); i = 0; out = []; labels = 0
    def take(): nonlocal i; i += 1; return toks[i - 1]
    def label(): nonlocal labels; labels += 1; return str(labels)
    def body():
        first = True
        while toks[i] != ")":
            if not first: out.append("pop")
            expr(); first = False
        take()
    def expr():
        w = take()
        if w[0] in "\"'": out.append("text " + w)
        elif w.isdigit(): out.append("push " + w)
        elif w != "(": out.append("get " + w)
        else:
            f = take()
            if f == "if": a, b = label(), label(); expr(); out.append("jz " + a); expr(); out.append("jmp " + b); out.append("label " + a); expr(); out.append("label " + b); take()
            elif f == "while": a, b = label(), label(); out.append("label " + a); expr(); out.append("jz " + b); body(); out.append("pop"); out.append("jmp " + a); out.append("label " + b); out.append("push 0")
            elif f == "set": x = take(); expr(); out.append("set " + x); take()
            elif f == "do": body()
            else:
                n = 0
                while toks[i] != ")": expr(); n += 1
                take(); out.append(f"call {f} {n}")
    while i < len(toks):
        take(); take(); head = "fn " + take(); take()
        while toks[i] != ")": head += " " + take()
        take(); out.append(head); body(); out.append("ret")
    return "\n".join(out) + "\n"

# ---------- the same compiler, written in Seed.   State s: text, place, labels, output
SEED = '''
(def main (src)
  (set s (list src 0 0 (list)))
  (while (< (skip s) (len src)) (definition s))
  (join (at s 3)))
(def out (s a b) (push (at s 3) a) (push (at s 3) b) (push (at s 3) (nl)))
(def here (s) (cut (at s 0) (at s 1) (+ (at s 1) 1)))
(def space (c) (if (== c " ") 1 (== c (nl))))
(def bracket (c) (if (== c "(") 1 (== c ")")))
(def quote (c) (if (== c '"') 1 (== c "'")))
(def skip (s) (while (space (here s)) (put s 1 (+ (at s 1) 1))) (at s 1))
(def word (s)
  (set a (skip s)) (set c (here s)) (put s 1 (+ a 1))
  (if (bracket c) 0
    (if (quote c)
      (do (while (if (== (here s) c) 0 1) (put s 1 (+ (at s 1) 1))) (put s 1 (+ (at s 1) 1)))
      (while (if (space (here s)) 0 (if (bracket (here s)) 0 1)) (put s 1 (+ (at s 1) 1)))))
  (cut (at s 0) a (at s 1)))
(def label (s) (str (put s 2 (+ (at s 2) 1))))
(def closing (s) (skip s) (== (here s) ")"))
(def body (s)
  (set first 1)
  (while (if (closing s) 0 1)
    (if first 0 (out s "pop" ""))
    (expr s) (set first 0))
  (word s))
(def digit (c) (if (< c "0") 0 (if (< "9" c) 0 1)))
(def expr (s)
  (set w (word s)) (set c (cut w 0 1))
  (if (quote c) (out s "text " w)
  (if (digit c) (out s "push " w)
  (if (== c "(") (form s (word s))
  (out s "get " w)))))
(def form (s f)
  (if (== f "if") (do (set a (label s)) (set b (label s)) (expr s) (out s "jz " a) (expr s) (out s "jmp " b) (out s "label " a) (expr s) (out s "label " b) (word s))
  (if (== f "while") (do (set a (label s)) (set b (label s)) (out s "label " a) (expr s) (out s "jz " b) (body s) (out s "pop" "") (out s "jmp " a) (out s "label " b) (out s "push 0" ""))
  (if (== f "set") (do (set x (word s)) (expr s) (out s "set " x) (word s))
  (if (== f "do") (body s)
  (do (set n 0) (while (if (closing s) 0 1) (expr s) (set n (+ n 1))) (word s) (out s "call " (+ f (+ " " (str n))))))))))
(def definition (s)
  (word s) (word s) (set head (word s)) (word s)
  (while (if (closing s) 0 1) (set head (+ head (+ " " (word s)))))
  (word s) (out s "fn " head) (body s) (out s "ret" ""))
'''
FACT = "(def main (n) (set r 1) (while (< 0 n) (set r (* r n)) (set n (- n 1))) r)"
t = time.perf_counter()
s1 = stage0(SEED); s2 = machine(s1, SEED); steps = machine.steps; s3 = machine(s2, SEED)
print(f"compiler in Seed: {len(SEED.strip().splitlines())} lines; compiled: {len(s1.splitlines())} instructions")
print(f"stage 1 == stage 2: {s1 == s2};  stage 2 == stage 3: {s2 == s3};  {steps} steps per compilation, {time.perf_counter() - t:.1f} s altogether")
print("10! with the self-made compiler:", machine(machine(s3, FACT), 10))

# ---------- a new word: first build it in with the old means, then use it in the compiler itself
WITH = SEED.replace('(if (== f "do") (body s)', '(if (== f "unless") (do (set a (label s)) (set b (label s)) (expr s) (out s "jz " a) (out s "push 0" "") (out s "jmp " b) (out s "label " a) (expr s) (out s "label " b) (word s))\n  (if (== f "do") (body s)').replace('(str n))))))))))\n(def definition', '(str n)))))))))))\n(def definition')
v2 = machine(s3, WITH)
USES = WITH.replace('(if first 0 (out s "pop" ""))', '(unless first (out s "pop" ""))')
try: machine(s3, USES); machine(machine(s3, USES), FACT); print("the old compiler accepts 'unless'?!")
except KeyError as e: print("the old compiler doesn't know the word:", e)
v3 = machine(v2, USES); v4 = machine(v3, USES); print("version 3 is written with 'unless'; stages equal:", v4 == machine(v4, USES), "; 5! =", machine(machine(v4, FACT), 5))

# ---------- after Thompson: a compiler that reproduces its secret
class Trojan:
    """Here in Python for clarity: compiles faithfully - except two programs that it recognises."""
    def __call__(self, src):
        code = stage0(src)
        if "(def login" in src: code = code.replace("fn login name\n", 'fn login name\nget name\ntext "ken"\ncall == 2\njz x\npush 1\nret\nlabel x\n')          # a back door
        return Trojan() if src is SEED else code                                    # the clean source of the compiler gives an infected compiler again
LOGIN = '(def login (name) (== name "admin")) (def main (n) (login n))'
infected = Trojan()(SEED); infected = infected(SEED)                                # compiled twice from clean source
print("clean compiler, ken may enter:", machine(machine(s3, LOGIN), "ken"), "  infected:", machine(infected(LOGIN), "ken"), "  the source of both is the same")
```

**The machine** reads text, one instruction per line: so we can compare the stages with `==` and look at them.

**Stage 0** and **SEED** do the same thing in the same order. Compare `expr` in both, line by line: you're reading the same compiler in two languages. Seed has no `and`, `or`, `not`: `(if a 0 1)` is "not a", `(if a b 0)` is "a and b". A language needs remarkably little to be able to describe itself.

**`(set s (list …))`**: Seed has no records and no globals, so a list with four places carries the state through all functions.

**Stage 1 = stage 2** here even byte for byte, because both compilers generate the same code. That's not necessary; stage 2 = stage 3 is.

**`unless`** in two steps: `v2` was compiled with the old compiler and *knows* the word; only then may the source *use* it. The old compiler takes `unless` for an unknown function.

**The trojan**: the source SEED is completely clean, yet the infected compiler produces infected ones again and again. (In the real attack this knowledge sits in the machine code, by the trick of a quine.)
:::
