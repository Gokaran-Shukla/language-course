---
title: "Parsing Theory: Tables That Parse"
part: Part II · The Front End
focus: ★★ Going deeper
time: 6 h
summary: The other way to parse, from the bottom up, with a table that a program calculates from the grammar. How LR parsers work and what "shift/reduce conflict" means; parsing expression grammars that never doubt; Earley's algorithm that can parse anything, even a natural language. And when to choose which. Project - a parser generator.
---

You can skip this module on the first way through: a handwritten parser (Module 4) is enough for your language. But if you want to understand tools like yacc, Bison, ANTLR or Tree-sitter, or invent grammars that others will use, you'll need it.

## 6.1 Top-down and bottom-up

Recursive descent goes **from the top**: "I expect a sum; a sum begins with a product; …" It decides at the *first* word of a rule.

An **LR parser** goes **from the bottom**: it collects words on a stack, and when the top of the stack looks like the right side of a rule, it replaces it by the name of the rule. It decides at the *last* word: it has seen more, so it can handle more grammars, for example left recursion.

```text
rules:  S → S + P | P       P → P * n | n

stack            rest            action
                 n + n * n       shift
n                + n * n         reduce P → n
P                + n * n         reduce S → P
S                + n * n         shift, shift
S + n            * n             reduce P → n
S + P            * n             shift, shift     (don't reduce S + P yet: a * follows!)
S + P * n                        reduce P → P * n
S + P                            reduce S → S + P
S                                done
```

The interesting line is the sixth: on top of the stack lies `S + P`, a complete rule, but the next word `*` says: wait. Who knows such things? A table.

## 6.2 Where does the table come from?

An **item** is a rule with a dot: `S → S + • P` means "we've seen `S +` and now expect a P". A **state** of the parser is a set of items: all the possibilities at the same time (the idea of the subset construction from Module 3!).

- **Closure**: if the dot stands before P, then all rules of P with the dot at the beginning belong to the set as well.
- **Goto**: move the dot over a symbol: that gives the next state.

From the start state all others are found by trying all symbols. For each state and each next word the table says: *shift* (and go to state n), *reduce* (with rule k), *accept*, or error.

**When to reduce?** If the dot stands at the end of a rule. The simplest version (**SLR**) reduces only if the next word is in the FOLLOW set of the rule (Module 2). LALR and LR(1) look more closely.

:::quiz single
What's a "shift/reduce conflict"?
- [x] In a state, for the same next word, both going on reading and finishing a rule would be possible
- [ ] Two rules have the same name
- [ ] The stack has run out
- [ ] The lexer has made a mistake
> The dangling else is the classic: after `if a if b x`, with `else` as the next word, one can shift (else belongs to the inner if) or reduce (to the outer one). yacc shifts, and tells you.
:::

:::exercise Closure and goto
An item is `(name, alternative, dot)`; the alternative is a tuple of symbols. The grammar maps names to lists of tuples. Write `closure(items, grammar)` and `goto(items, symbol, grammar)`, both returning `frozenset`s.

```python starter
def closure(items, grammar):
    return frozenset(items)

def goto(items, symbol, grammar):
    return frozenset((n, a, d + 1) for n, a, d in items)
```

```python solution
def closure(items, grammar):
    out, work = set(items), list(items)
    while work:
        n, alt, dot = work.pop()
        if dot < len(alt) and alt[dot] in grammar:
            for a in grammar[alt[dot]]:
                item = (alt[dot], a, 0)
                if item not in out: out.add(item); work.append(item)
    return frozenset(out)

def goto(items, symbol, grammar):
    return closure([(n, a, d + 1) for n, a, d in items if d < len(a) and a[d] == symbol], grammar)
```

```python tests
G = {"S": [("S", "+", "P"), ("P",)], "P": [("n",), ("(", "S", ")")]}
c = closure([("S", ("P",), 0)], G)
check(c == {("S", ("P",), 0), ("P", ("n",), 0), ("P", ("(", "S", ")"), 0)}, "before a P: all rules of P")
start = closure([("S", ("S", "+", "P"), 0)], G)
check(len(start) == 4, "S begins with itself: no endless loop")
check(goto(start, "n", G) == {("P", ("n",), 1)}, "after n the rule is complete")
check(len(goto(start, "(", G)) == 5, "after ( everything is open again")
check(goto(start, ")", G) == frozenset(), "an impossible word: the empty set")
```

**Line by line.** The work list is needed because a new item can bring further ones. The test `not in out` prevents the endless loop with left-recursive rules: what's a catastrophe for recursive descent is harmless here. `goto` moves the dot only in those items that expect exactly this symbol.
:::

## 6.3 PEG: always the first that fits

A **parsing expression grammar** looks like EBNF, but the choice is *ordered*: `a / b` means "try a; only if it fails, b". So a PEG is never ambiguous. The price: the order matters silently. `"a" / "ab"` never finds `ab`.

With a memory for each pair of rule and place (**packrat parsing**) every PEG runs in linear time. Python has used a PEG parser since version 3.9.

:::exercise Combinators
A parser can be a *function*: it takes the text and a place and returns `(value, new place)` or `None`. Then parsers can be combined like building bricks. Write `lit(s)`, `seq(*ps)` (all one after the other, a list of values), `alt(*ps)` (the first that fits), `many(p)` (any number, a list), and `apply(p, f)` (changes the value).

```python starter
def lit(s): return lambda t, i: (s, i + len(s)) if t.startswith(s, i) else None
def seq(*ps): return None
def alt(*ps): return None
def many(p): return None
def apply(p, f): return None
```

```python solution
def lit(s): return lambda t, i: (s, i + len(s)) if t.startswith(s, i) else None

def seq(*ps):
    def run(t, i):
        out = []
        for p in ps:
            r = p(t, i)
            if r is None: return None
            out.append(r[0]); i = r[1]
        return out, i
    return run

def alt(*ps):
    def run(t, i):
        for p in ps:
            r = p(t, i)
            if r is not None: return r
    return run

def many(p):
    def run(t, i):
        out = []
        while (r := p(t, i)) is not None and r[1] > i: out.append(r[0]); i = r[1]
        return out, i
    return run

def apply(p, f):
    def run(t, i):
        r = p(t, i)
        return None if r is None else (f(r[0]), r[1])
    return run
```

```python tests
digit = alt(*[lit(c) for c in "0123456789"])
number = apply(seq(digit, many(digit)), lambda v: int(v[0] + "".join(v[1])))
check(number("123+", 0) == (123, 3), "a number")
check(number("x", 0) is None, "not a number")
def product(t, i): return apply(seq(atom, many(seq(lit("*"), atom))), lambda v: eval("*".join(map(str, [v[0]] + [x[1] for x in v[1]]))))(t, i)
def total(t, i): return apply(seq(product, many(seq(lit("+"), product))), lambda v: v[0] + sum(x[1] for x in v[1]))(t, i)
def atom(t, i): return alt(number, apply(seq(lit("("), total, lit(")")), lambda v: v[1]))(t, i)
check(total("2*(3+4)+1", 0) == (15, 9), "a calculator from bricks")
check(alt(lit("a"), lit("ab"))("ab", 0) == ("a", 1), "ordered choice: the first that fits wins")
check(many(lit("a"))("", 0) == ([], 0), "many may be none")
```

**Line by line.** Each function returns a function: closures at work. `many` stops when nothing more is read, otherwise `many(many(x))` would never end. Such **parser combinators** (Haskell's Parsec, Rust's nom) are popular for small formats: the grammar *is* the program. For a big language error messages are the weak point, since "None" doesn't say why.
:::

## 6.4 Earley: everything

Jay Earley's algorithm (1968) can handle *every* context-free grammar, also ambiguous ones, by keeping for every place in the text the set of all items that could be active there. Time: $n^3$ in the worst case, linear for sensible grammars. It's used for natural language, and where users write grammars themselves. LR states are nothing but Earley sets that were calculated in advance.

## 6.5 What to choose?

| | handwritten + Pratt | LR generator | PEG | Earley |
|---|---|---|---|---|
| Effort for a language | medium | small (if there are no conflicts) | small | small |
| Error messages | **best** | hard | hard | hard |
| Finds ambiguities of the grammar | no | **yes** | no, hides them | shows all trees |
| Used by | gcc, clang, Go, Rust, V8, Ember | Ruby (long), PostgreSQL, OCaml | Python | grammar tools, linguistics |

A good combination: write the grammar down, let a generator check it for conflicts, and write the parser by hand.

:::quiz multi
Which statements are right?
- [x] LR parsers can process left-recursive rules
- [x] A PEG is never ambiguous, because the first alternative wins
- [ ] Earley's algorithm is always faster than recursive descent
- [x] Recursive descent decides at the beginning of a rule, LR at its end
> That's why LR can handle more grammars with the same single word of look-ahead.
:::

## Challenge questions

1. **C's typedef problem.** `a * b;` in C is either a multiplication or the declaration of a pointer b of type a. What does this mean for the parser, and how do C compilers solve it?

:::answer Answer
The grammar alone can't decide: it depends on whether `a` was declared as a type *before*. So C isn't context-free in the strict sense. The solution, called the "lexer hack": the parser tells the lexer which names are types, and the lexer then returns a different kind of word (TYPE_NAME). Parsing and name lookup must run interleaved. clang keeps the lexer clean and lets the parser ask the symbol table. The lesson for designers: a new word (`let`, `var`, `fn`) at the beginning of a declaration costs three letters and saves such trouble forever. Go, Rust, Swift and Ember all do it.
:::

2. **Incremental parsing.** An editor needs a new tree after every key press, in a file of 10 000 lines, within some milliseconds. How would you do it?

:::answer Answer
Most of the tree doesn't change. Tree-sitter (a generator for LR parsers) keeps the old tree; after a change it marks the nodes that contain the changed place, and re-parses only from the last state before it; subtrees behind the change are reused as soon as the parser is again in the same state with the same words. It also has to live with *wrong* programs, because while typing the program is almost always wrong: so it inserts error nodes at the cheapest place. For a language of your own there's a simpler way that's often enough: re-parse only the function in which the cursor is (functions begin at `fn` at the top level), or simply everything: a fast parser reads 10 000 lines in some milliseconds.
:::

## Plan your project: a parser generator

A small yacc: grammar in, table out, and a driver that builds trees.

**What to build.** (1) FIRST and FOLLOW. (2) All states with closure and goto. (3) The table, with a list of the conflicts. (4) The driver. (5) A calculator grammar with left recursion, a grammar with the dangling else, and an ambiguous one, `E → E + E`, whose conflicts are resolved by precedence, as in yacc.

**Milestones.** The calculator has no conflicts; `10 - 4 - 3` is 3; the ambiguous grammar reports nine conflicts and becomes usable through a table of precedences.

:::answer Full solution with line-by-line explanation
```python
import re

def grammar(text):
    rules = []
    for line in text.strip().split("\n"):
        name, body = line.split("->")
        rules += [(name.strip(), tuple(alt.split())) for alt in body.split("|")]
    return [("START", (rules[0][0],))] + rules

def tables(rules, power=None):
    names = {n for n, _ in rules}; words = {s for _, a in rules for s in a} - names | {"$"}
    first, follow = {n: set() for n in names}, {n: set() for n in names}; follow["START"] = {"$"}
    empty = {n for n, a in rules if not a}
    def first_of(seq):
        out = set()
        for s in seq:
            out |= first[s] if s in names else {s}
            if s not in empty: return out, False
        return out, True
    while True:
        size = sum(map(len, first.values())) + sum(map(len, follow.values())) + len(empty)
        for n, a in rules:
            f, e = first_of(a); first[n] |= f
            if e: empty.add(n)
            for i, s in enumerate(a):
                if s in names: f, e = first_of(a[i + 1:]); follow[s] |= f | (follow[n] if e else set())
        if size == sum(map(len, first.values())) + sum(map(len, follow.values())) + len(empty): break
    def closure(items):
        out, work = set(items), list(items)
        while work:
            r, d = work.pop(); a = rules[r][1]
            if d < len(a) and a[d] in names:
                for k, (n, _) in enumerate(rules):
                    if n == a[d] and (k, 0) not in out: out.add((k, 0)); work.append((k, 0))
        return frozenset(out)
    states = [closure({(0, 0)})]; number = {states[0]: 0}; table, conflicts = [], []
    for i, st in enumerate(states):
        row = {}; table.append(row)
        for s in sorted({rules[r][1][d] for r, d in st if d < len(rules[r][1])}):
            to = closure({(r, d + 1) for r, d in st if d < len(rules[r][1]) and rules[r][1][d] == s})
            if to not in number: number[to] = len(states); states.append(to)
            row[s] = ("shift", number[to])
        for r, d in sorted(st):
            n, a = rules[r]
            if d < len(a): continue
            for w in follow[n]:
                new = ("accept",) if r == 0 else ("reduce", r)
                if w in row:                                  # two possibilities: ask the table of precedences, or complain
                    op = next((x for x in reversed(a) if x in words), None)
                    if power and op in power and w in power and row[w][0] == "shift":
                        if power[op] >= power[w]: row[w] = new        # the rule on the stack is at least as strong: finish it
                        continue
                    conflicts.append(f"state {i}, next word {w!r}: {row[w][0]} or {new[0]} {n} -> {' '.join(a)}"); continue
                row[w] = new
    return table, conflicts

def parse(rules, table, tokens, build):
    stack, values, toks = [0], [], list(tokens) + [("$", None)]; i = 0
    while True:
        kind, val = toks[i]; act = table[stack[-1]].get(kind)
        if act is None: raise SyntaxError(f"unexpected {val if val is not None else 'end'!r}; possible: {' '.join(sorted(k for k in table[stack[-1]] if not k[0].isupper()))}")
        if act[0] == "shift": stack.append(act[1]); values.append(val); i += 1
        elif act[0] == "accept": return values[-1]
        else:
            n, a = rules[act[1]]; k = len(a); args = values[len(values) - k:]
            if k: del stack[-k:], values[-k:]
            values.append(build(n, a, args)); stack.append(table[stack[-1]][n][1])

def words(text): return [("n", int(w)) if w.isdigit() else (w, w) for w in re.findall(r"\d+|\S", text)]
def value(name, alt, v):
    if len(v) == 1: return v[0]
    if v[0] == "(": return v[1]
    return v[0] + v[2] if v[1] == "+" else v[0] - v[2] if v[1] == "-" else v[0] * v[2]

calc = grammar("""S -> S + P | S - P | P
P -> P * A | A
A -> n | ( S )""")
t, c = tables(calc); print("calculator:", len(t), "states,", len(c), "conflicts")
for s in ("10 - 4 - 3", "2 * (3 + 4) + 1"): print("  ", s, "=", parse(calc, t, words(s), value))
try: parse(calc, t, words("2 * + 3"), value)
except SyntaxError as e: print("  ", e)

dangling = grammar("""S -> if b S | if b S else S | x""")
print("dangling else:", tables(dangling)[1])

short = grammar("""E -> E + E | E - E | E * E | ( E ) | n""")
t, c = tables(short); print("ambiguous grammar:", len(t), "states,", len(c), "conflicts, for example:", c[0])
t, c = tables(short, {"+": 1, "-": 1, "*": 2}); print("with precedences:", len(c), "conflicts;", "10 - 4 - 3 * 2 =", parse(short, t, words("10 - 4 - 3 * 2"), value))
```

**`tables`** first calculates FIRST, FOLLOW and the empty rules as a common fixed point, then the states. The loop `for i, st in enumerate(states)` runs over a list that grows while it runs: when it ends, all reachable states exist.

**Conflicts** are collected, not thrown. The first entry (shift) stays: that's what yacc does as well, and for the dangling else it's what everybody wants.

**Precedence.** In the state "E + E •" with the next word `*`: the rule on the stack has the operator `+` (1), the word has 2: shift. With `-` as the next word: equal: reduce, so the left side closes first: left-associative. With two numbers in a table the ambiguous but short grammar becomes usable: it's Pratt's idea again, seen from the other side.

**`parse`** is the whole driver: twelve lines, no recursion. The table does the thinking. Error messages can list what would have been possible: that's cheap here.
:::
