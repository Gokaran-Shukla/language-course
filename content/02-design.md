---
title: "Designing a Language"
part: Part I · Before the First Line
focus: ★ Start here
time: 5 h
summary: Before the first line of code come the decisions. For whom is the language, and what should become easy? Values that change or don't, types that are written or found, errors that stop or are returned. How to write a grammar that people and programs can read, how to find its traps before they find you - and why every feature costs more than it seems. Project - a program that tests grammars.
---

## 2.1 For whom, and for what?

Every successful language made *one* thing much easier than before:

| Language | What became easy |
|---|---|
| Fortran (1957) | writing formulas instead of machine instructions |
| C (1972) | writing an operating system that runs on other machines too |
| SQL (1974) | asking questions about tables without saying how to search |
| Python (1991) | reading a program that somebody else wrote |
| Java (1995) | one program for all computers |
| JavaScript (1995) | making a web page react |
| Rust (2015) | programs without a garbage collector that don't crash |

Write such a sentence for your language *first*: "It makes ___ easy for ___." It decides all later questions. For Ember the sentence is: *it makes understanding a compiler easy, for people who learn, and is still good enough for real calculations.* That's why it has few words, no surprises, and types.

## 2.2 The big decisions

There's no free choice: each has a price.

**Types: checked before or during the run?** Static types find mistakes early and make programs fast (Module 17), but the compiler must be cleverer. Dynamic types are easier to build and more flexible. Ember: static, but **inferred**: you rarely write them.

**Can values change?** If nothing changes, programs are easier to understand. But loops and arrays want change. Ember: `let` is fixed, `var` may change; the contents of lists and records may change.

**Expressions or statements?** In Ember `if` and `match` have a value: `let s = if x < 0 { "minus" } else { "plus" }`. This saves many temporary variables.

**What if something goes wrong?** Exceptions (Python, Java), error values (Go, Rust), stop (assertions). Ember: `Option` and `Result` for what may happen, `panic` for what must not.

**Who cleans up memory?** The programmer (C), the compiler (Rust), the language while it runs (Module 14). Ember: a garbage collector.

**Is there a null?** Its inventor, Tony Hoare, called it his "billion-dollar mistake": every value may suddenly be missing. Ember has none; who needs it writes `Option[T]`, and the checker forces everyone to think of `None`.

:::quiz single
A team wants a language for spreadsheet experts who write short rules for tax calculations. Which property matters most?
- [ ] Manual control of memory
- [x] Errors that are found and explained before the calculation
- [ ] The highest possible speed
- [ ] As many features as possible
> The users are experts in taxes, not in debugging. A wrong result costs money, and the calculations are small.
:::

## 2.3 The budget of strangeness

People learn a new language by comparing it with an old one. Every unusual thing costs them effort: that's your **strangeness budget**. Spend it where your language is *really* new, and nowhere else. If yours is about physical units, then units may be unusual, but comments should be `//` or `#`, calls should be `f(x)`, and `=` should assign.

Three tests before you add a feature:

1. **Can it be expressed with what's there?** Then it belongs in the library.
2. **How does it work together with all others?** Ten features have 45 pairs. Lambdas *and* changeable variables: what happens when a lambda changes a captured variable? (Ember: forbidden, a lambda copies. A one-line rule saved us a chapter of trouble.)
3. **Can you explain it in one sentence?** If not, wait.

"Perfection is achieved not when there is nothing more to add": Ember has 20 keywords, C has 32 (in 1989), C++ over 90.

## 2.4 Writing a grammar

A **grammar** is a list of rules that says which texts are allowed. The notation (**EBNF**) is quickly learned: `|` or, `{ }` any number of times, `[ ]` perhaps, quotes for signs that appear literally.

```text
program    = { function | struct | enum | statement } ;
function   = "fn" name "(" [ parameter { "," parameter } ] ")" [ "->" type ] block ;
parameter  = name ":" type ;
block      = "{" { statement } "}" ;
statement  = ( "let" | "var" ) name [ ":" type ] "=" expression
           | "while" expression block
           | "for" name "in" expression [ ".." expression ] block
           | "return" [ expression ] | "break" | "continue"
           | place ( "=" | "+=" | "-=" | "*=" | "/=" ) expression
           | expression ;
expression = operand { operator operand } ;           (* precedence: see the table *)
operand    = [ "-" | "not" | "~" ] atom { "(" arguments ")" | "[" expression "]" | "." name } ;
atom       = number | text | name | "(" expression ")" | list | map | lambda | if | match ;
```

This is most of Ember. Each rule becomes one function of the parser (Module 4). If a rule is hard to write down, it will be hard to implement and hard to learn: the grammar is the cheapest place to notice that.

**Traps.** A grammar is **ambiguous** if one text has two trees:

- `a - b - c`: from the left or from the right? (Say it.)
- `if a if b x else y`: to which `if` does the `else` belong? (The "dangling else". Ember demands braces: no question arises.)
- `a < b > (c)`: a comparison, or a call of a generic function? (C++ and C# struggle with it. Ember writes type parameters in `[ ]`.)
- `x (y)` over two lines: one call or two statements? (JavaScript's famous semicolon trap. Ember: a line that can end, ends.)

:::exercise Which words can come first?
A parser that reads from left to right must decide by the *next word* which rule to take. The set of possible first words of a rule is called **FIRST**. Grammar: a dictionary from names to lists of alternatives; an alternative is a list of symbols; whatever isn't a key is a literal word; an empty alternative `[]` means "nothing". Write `first(grammar)`: for each name the set of words it can begin with; the set contains `""` if the rule can be empty.

```python starter
def first(grammar):
    out = {}
    for name, alternatives in grammar.items():
        out[name] = {a[0] for a in alternatives if a}
    return out
```

```python solution
def first(grammar):
    out = {name: set() for name in grammar}
    changed = True
    while changed:                                       # repeat until nothing new appears
        changed = False
        for name, alternatives in grammar.items():
            for alt in alternatives:
                new, empty = set(), True
                for symbol in alt:
                    f = out[symbol] if symbol in grammar else {symbol}
                    new |= f - {""}
                    if "" not in f: empty = False; break
                if empty: new.add("")
                if not new <= out[name]: out[name] |= new; changed = True
    return out
```

```python tests
g = {"sum": [["product", "more"]], "more": [["+", "product", "more"], []], "product": [["number"], ["(", "sum", ")"]]}
f = first(g)
check(f["product"] == {"number", "("}, "a product begins with a number or a bracket")
check(f["sum"] == {"number", "("}, "a sum begins like its product")
check(f["more"] == {"+", ""}, "'more' may be empty")
check(first({"a": [["b", "c"]], "b": [[], ["x"]], "c": [["y"]]})["a"] == {"x", "y"}, "if the first part can be empty, the second counts too")
check(first({"list": [["list", "x"], ["x"]]})["list"] == {"x"}, "a rule that begins with itself")
```

**Line by line.** The rules refer to each other in circles, so one pass isn't enough: we begin with empty sets and repeat until nothing changes. This pattern, a **fixed point**, appears again and again: in type inference, in liveness, in garbage collection. The inner loop goes on to the next symbol only while everything so far can be empty.
:::

## 2.5 Semantics: saying what it means

"What does `-7 / 2` give?" C, Java and Rust say −3, Python says −4. Whoever doesn't decide it, decides it by accident. Make a list of such questions *before* you build, and answer each with one sentence and one test:

| Question | Ember's answer |
|---|---|
| Whole numbers too large? | 64 bits, wrap around |
| Division by zero? | whole numbers: panic; floating point: `inf` |
| `-7 / 2`, `-7 % 2` | −3, −1: cut towards zero |
| Index outside of a list? | panic with the line |
| In which order are arguments calculated? | from left to right |
| Is an argument copied? | numbers, bools: yes; lists, records, maps: the same object |
| `"é"` has which length? | 2 bytes; `chars` gives letters |
| What does `let` in a loop mean? | a new variable in each round |

Such a table, a grammar, and a test for each row *are* the definition of the language. The file `tests/all.em` in the repository is Ember's: six different engines must print exactly the same.

```ember
print(-7 / 2, -7 % 2, 9223372036854775807 + 1, 1.0 / 0.0, len("é"), chars("é"))
```

:::exercise Two meanings of division
Write `cut(a, b)` and `rest(a, b)`: division towards zero, as in C and Ember, using only Python's own operators (which round *down*). Always `cut(a, b) * b + rest(a, b) == a`. No floating-point numbers: they'd be wrong for large values.

```python starter
def cut(a, b):
    return int(a / b)

def rest(a, b):
    return a % b
```

```python solution
def cut(a, b):
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q

def rest(a, b):
    return a - cut(a, b) * b
```

```python tests
check([cut(7, 2), cut(-7, 2), cut(7, -2), cut(-7, -2)] == [3, -3, -3, 3], "towards zero")
check([rest(7, 2), rest(-7, 2), rest(7, -2), rest(-7, -2)] == [1, -1, 1, -1], "the rest has the sign of the first number")
check(cut(9007199254740993, 1) == 9007199254740993, "a large number: int(a / b) loses the last digit")
check(all(cut(a, b) * b + rest(a, b) == a for a in range(-9, 10) for b in (-4, -1, 3)), "both fit together")
```

**Line by line.** Divide the absolute values, then repair the sign. The rest follows from the rule that both must fit together, not from a formula of its own. The starter's `a / b` is a floating-point number with 53 bits: above $2^{53}$ it goes wrong. A language implementer meets such corners every day, and tests them first.
:::

:::quiz multi
Which are good reasons to put something into the library and not into the language?
- [x] It can be written with existing means
- [x] Users can then exchange or improve it
- [ ] The library is always slower, and that teaches patience
- [x] The grammar stays small
> With a good optimiser (Module 16) a library function costs nothing extra: `map` in Ember is an ordinary function and disappears by inlining.
:::

## Challenge questions

1. **Significant spaces.** Python uses indentation instead of braces. Collect three arguments for it and three against, from the view of (a) the reader, (b) the parser, (c) the tools.

:::answer Answer
*For*: the reader sees the structure anyway from the indentation, so it can't lie (the famous bug `if (x) a(); b();` with a wrong indentation is impossible); fewer lines with only a brace; uniform style. *Against*: copying code from a web page or a chat can destroy the meaning; mixtures of tabs and spaces; one-line lambdas with several statements have no place; generated code must count spaces. For the parser it's a small effort: the lexer keeps a stack of indentations and emits the words INDENT and DEDENT, and the grammar uses them like braces (you build it in Module 3). For tools: a formatter can't repair indentation, because it *is* the meaning. Neither side is right; but the decision must fit the audience.
:::

2. **The cost of one keyword.** You want to add `unless` (the opposite of `if`) to a language with a million users. List what has to be changed.

:::answer Answer
The lexer; the parser; the documentation, all books and courses; the formatter; the syntax colouring of five editors; the language server; the linters; the programs that already use `unless` as a name (they break: so an edition or a warning period is needed); the translation of error messages; tests; and every user must learn to read it, even those who never write it. In return, `not` is saved in some places. This is why old languages add features so hesitantly, and why *you* should try things out now, while you have no users. Words that you may need later can be reserved from the beginning.
:::

## Plan your project: the grammar tester

A program that reads a grammar in EBNF-like text and finds its problems, before a parser exists.

**What to build.** (1) A reader for rules like `sum = product more ;`. (2) FIRST and FOLLOW (which words can come *after* a rule). (3) Three warnings: names that aren't defined; rules that call themselves on the left (a recursive descent parser would never end); alternatives that begin with the same word (one word of look-ahead isn't enough). (4) A generator of random sentences: the quickest way to see what your grammar *really* allows.

**Milestones.** A clean grammar passes; a left-recursive one and one with a dangling else are found; ten random sentences of the calculator look sensible.

:::answer Full solution with line-by-line explanation
```python
import random, re

def read(text):
    """name = a b | c ;     words in quotes are literal, NAME and NUMBER are classes of words"""
    rules = {}
    for rule in text.split(";"):
        if not rule.strip(): continue
        name, body = rule.split("=", 1)
        rules[name.strip()] = [re.findall(r'"[^"]+"|\w+', alt) for alt in body.split("|")]
    return rules

def is_word(symbol): return symbol[0] == '"' or symbol.isupper()

def first_of(seq, first):
    out = set()
    for s in seq:
        f = {s} if is_word(s) else first.get(s, set())
        out |= f - {""}
        if "" not in f: return out
    return out | {""}

def analyse(rules):
    first = {n: set() for n in rules}; follow = {n: set() for n in rules}
    follow[next(iter(rules))].add("END")
    while True:                                              # a fixed point for both tables at once
        before = sum(map(len, first.values())) + sum(map(len, follow.values()))
        for n, alts in rules.items():
            for alt in alts:
                first[n] |= first_of(alt, first)
                for i, s in enumerate(alt):
                    if s in rules:
                        rest = first_of(alt[i + 1:], first)
                        follow[s] |= rest - {""}
                        if "" in rest: follow[s] |= follow[n]
        if sum(map(len, first.values())) + sum(map(len, follow.values())) == before: return first, follow

def problems(rules):
    first, follow = analyse(rules); out = []
    for n, alts in rules.items():
        for alt in alts:
            for s in alt:
                if not is_word(s) and s not in rules: out.append(f"{n}: '{s}' is not defined")
    def left(n, start, seen):                                # can n begin with start?
        for alt in rules.get(n, []):
            for s in alt:
                if s == start: return True
                if s in rules and s not in seen and left(s, start, seen | {s}): return True
                if is_word(s) or "" not in first.get(s, set()): break
        return False
    for n in rules:
        if left(n, n, {n}): out.append(f"{n} begins with itself: a recursive descent parser would never end")
    for n, alts in rules.items():
        sets = [(first_of(a, first) - {""}) | (follow[n] if "" in first_of(a, first) else set()) for a in alts]
        for i in range(len(sets)):
            for j in range(i):
                both = sets[i] & sets[j]
                if both: out.append(f"{n}: alternatives {j + 1} and {i + 1} both can begin with {', '.join(sorted(both))}")
    return out

def sentence(rules, rng, symbol=None, depth=0):
    symbol = symbol or next(iter(rules))
    if is_word(symbol): return [{"NUMBER": str(rng.randint(0, 99)), "NAME": rng.choice("abxy")}.get(symbol, symbol.strip('"'))]
    alts = rules[symbol]
    if depth > 6: alts = [min(alts, key=len)]                # come to an end
    return [w for s in rng.choice(alts) for w in sentence(rules, rng, s, depth + 1)]

GOOD = '''sum = product moresum ;
moresum = "+" product moresum | "-" product moresum | ;
product = atom moreproduct ;
moreproduct = "*" atom moreproduct | ;
atom = NUMBER | NAME | "(" sum ")" ;'''
LEFT = 'sum = sum "+" atom | atom ;  atom = NUMBER ;'
ELSE = 'st = "if" NAME st rest | "go" ;  rest = "else" st | ;'
TYPO = 'list = "[" items "]" ;  items = NUMBER more ;  more = "," NUMBER mroe | ;'
for name, g in (("calculator", GOOD), ("left recursion", LEFT), ("dangling else", ELSE), ("typing mistake", TYPO)):
    print(f"{name}: {problems(read(g)) or 'no problems'}")
first, follow = analyse(read(GOOD))
print("after a product may come:", sorted(follow["product"]))
rng = random.Random(4)
for _ in range(5): print("  ", " ".join(sentence(read(GOOD), rng)))
```

**`read`** splits at `;`, `=` and `|`: a grammar for grammars, processed with three splits. An empty alternative becomes the empty list.

**`analyse`** repeats all rules until both tables stop growing. For FOLLOW the thought is: in `atom moreproduct` the atom can be followed by whatever `moreproduct` begins with, and, if that is empty, by whatever may follow the whole rule.

**The three checks.** *Left recursion*: walk along the symbols that can stand at the very beginning; if the rule itself is reached, the parser function would call itself without having read a word. *Conflicts*: two alternatives with a common first word; for an empty alternative the FOLLOW set counts, because then the *next* word belongs to somebody else.

**The dangling else** shows up exactly there: after an inner `if` the word `else` may belong to `rest` or come after it.

**`sentence`** chooses rules at random; from a certain depth on it takes the shortest one so that it ends. Read ten sentences of your grammar before you write a parser: you'll be surprised.
:::
