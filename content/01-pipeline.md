---
title: "A Language in One Hour"
part: Part I · Before the First Line
focus: ★ Start here
time: 3 h
summary: What happens between the text that you write and the machine that does it? Not magic, but five simple translations, one after the other. In this module you build all of them in a hundred lines - words, tree, meaning, instructions, machine - for a tiny language that you can use at the end. Project - your first complete compiler.
---

## 1.1 What is a programming language?

Three things together:

1. **A set of texts** that are allowed (the *syntax*): `x = 3 + 4` is, `= 3 x +` isn't.
2. **A meaning** for each of them (the *semantics*): afterwards x has the value 7.
3. **A program that carries the meaning out** (the *implementation*). That's what we build.

The implementation is itself only a program. It reads a text and does something with it, like a program that counts words. Whoever can write a loop, a function and a dictionary can write a programming language. You need no mathematics beyond school, and no "low-level" knowledge: where it's needed, this course brings it along.

**What you'll have at the end.** This course builds a complete language, called **Ember**. It has types that are found by themselves, functions as values, pattern matching, generic functions, a garbage collector, a debugger, and it translates to machine code that runs about as fast as C or Rust ([measured](../benchmarks.html)). Try it right here:

```ember
fn fib(n: int) -> int { if n < 2 { n } else { fib(n - 1) + fib(n - 2) } }

for i in 0..10 { print("fib({i}) =", fib(i)) }
```

The whole compiler has under 4000 lines, and you'll have understood every one of them. In the last module you use it as the starting point for *your own* language. If you're impatient: the [Language Designer](../designer.html) lets you choose other words, even in Hindi or Arabic, and download the result.

## 1.2 The way of a program

Look at the line `total = price * 2 + 5`. A computer sees only characters. So it goes step by step:

| Step | Input | Output | Module |
|---|---|---|---|
| **Lexer** | characters | words: `total` `=` `price` `*` `2` `+` `5` | 3 |
| **Parser** | words | a tree: the + has two children, the * and the 5 | 4–6 |
| **Checker** | tree | a tree with types; or an error message | 9–10 |
| **Translator** | tree | simple instructions | 12, 15 |
| **Optimiser** | instructions | fewer instructions | 16 |
| **Machine** | instructions | the result | 7, 12–18 |

Each step makes the next one easy. This is the whole secret of the trade: **don't solve a hard problem; translate it into a slightly less hard one, several times.**

If the last step runs the instructions itself, one says *interpreter*; if it writes a program for another machine, *compiler*. The boundary isn't sharp: Python, Java and JavaScript do both.

:::quiz single
Which step notices that in `(3 + 4` a bracket is missing?
- [ ] The lexer
- [x] The parser
- [ ] The checker
- [ ] The machine
> The lexer sees five perfectly good words. Only the parser knows how words may be combined.
:::

## 1.3 Words

The first step cuts the text into words, called **tokens**. For our tiny language there are three kinds: numbers, names, and signs. In Python a single pattern does it:

```python
import re

def tokens(text):
    return re.findall(r"\d+|[a-z]+|\S", text)

print(tokens("total = price * 2 + 5"))
```

`\d+` is a run of digits, `[a-z]+` a run of letters, `\S` any single sign that isn't a space. Spaces belong to no word, so they disappear.

## 1.4 The tree

`price * 2 + 5` must mean `(price * 2) + 5`. The nicest way to write this down is a tree:

```text
        +
       / \
      *   5
     / \
 price  2
```

A **recursive descent parser** has one function for each level. A *sum* consists of *products*; a *product* consists of *atoms*; an *atom* is a number, a name, or a sum in brackets. Read the code aloud: it's almost the same sentence.

```python
import re

def tokens(text): return re.findall(r"\d+|[a-z]+|\S", text)

def parse(words):
    words = words + ["end"]
    place = 0
    def take():
        nonlocal place
        place += 1
        return words[place - 1]
    def total():                                      # product { (+|-) product }
        a = product()
        while words[place] in "+-": a = (take(), a, product())
        return a
    def product():                                    # atom { (*|/) atom }
        a = atom()
        while words[place] in "*/": a = (take(), a, atom())
        return a
    def atom():
        w = take()
        if w == "(":
            a = total()
            if take() != ")": raise SyntaxError("a closing bracket is missing")
            return a
        if w.isdigit(): return int(w)
        if w.isalpha() and w != "end": return w
        raise SyntaxError(f"did not expect {w!r}")
    tree = total()
    if words[place] != "end": raise SyntaxError(f"did not expect {words[place]!r}")
    return tree

print(parse(tokens("price * 2 + 5")))
print(parse(tokens("2 * (3 + 4) - x")))
```

Why does `*` bind more strongly than `+`? Because `total` asks `product` for its parts, and `product` greedily collects all multiplications before it returns. Precedence is nothing but *who calls whom*.

:::exercise Walk over the tree
Write `run(tree, vars)`: the value of a tree made by `parse`. Numbers are Python numbers, names are texts that you look up in the dictionary `vars`, everything else is a tuple `(sign, left, right)`. `/` is division of whole numbers (`//`). An unknown name raises `NameError`.

```python starter
def run(tree, vars):
    if isinstance(tree, int): return tree
    sign, a, b = tree
    if sign == "+": return a + b
```

```python solution
def run(tree, vars):
    if isinstance(tree, int): return tree
    if isinstance(tree, str):
        if tree not in vars: raise NameError(tree)
        return vars[tree]
    sign, a, b = tree
    a, b = run(a, vars), run(b, vars)
    if sign == "+": return a + b
    if sign == "-": return a - b
    if sign == "*": return a * b
    return a // b
```

```python tests
check(run(("+", ("*", "price", 2), 5), {"price": 10}) == 25, "price * 2 + 5 with price = 10")
check(run(("-", 10, ("-", 4, 3)), {}) == 9, "10 - (4 - 3)")
check(run(("/", 17, 5), {}) == 3, "whole numbers")
try: run("cat", {}); check(False, "an unknown name")
except NameError: check(True, "an unknown name")
```

**Line by line.** The function mirrors the tree: a number is its own value; a name is looked up; for an operation first the two *subtrees* are calculated, by the same function. The starter forgets this and tries to add the subtrees themselves. This one recursive idea is the heart of every interpreter: Module 7 only adds more kinds of nodes.
:::

## 1.5 Instructions instead of a tree

Walking over a tree again and again costs time. A real machine prefers a flat list of tiny steps. The simplest such machine has a **stack**, a pile of numbers: `push 3` puts one on top, `add` takes two off and puts their sum back.

```text
price * 2 + 5     →     load price
                        push 2
                        mul
                        push 5
                        add
```

Compare with the tree: first the left child, then the right one, then the sign. Translating a tree into stack instructions is one line of recursion.

:::exercise From tree to stack
Write `code(tree)`: a list of instructions `("push", 3)`, `("load", "x")`, `("+",)`, `("-",)`, `("*",)`, `("/",)`. And `machine(program, vars)`: runs them and returns the number that's left.

```python starter
def code(tree):
    if isinstance(tree, int): return [("push", tree)]
    return []

def machine(program, vars):
    stack = []
    for step in program:
        if step[0] == "push": stack.append(step[1])
    return stack
```

```python solution
def code(tree):
    if isinstance(tree, int): return [("push", tree)]
    if isinstance(tree, str): return [("load", tree)]
    sign, a, b = tree
    return code(a) + code(b) + [(sign,)]

def machine(program, vars):
    stack = []
    for step in program:
        if step[0] == "push": stack.append(step[1])
        elif step[0] == "load": stack.append(vars[step[1]])
        else:
            b = stack.pop(); a = stack.pop()
            stack.append(a + b if step[0] == "+" else a - b if step[0] == "-" else a * b if step[0] == "*" else a // b)
    return stack.pop()
```

```python tests
t = ("-", ("*", 2, ("+", 3, 4)), "x")
check(code(t) == [("push", 2), ("push", 3), ("push", 4), ("+",), ("*",), ("load", "x"), ("-",)], "2 * (3 + 4) - x")
check(machine(code(t), {"x": 1}) == 13, "and its value")
check(machine(code(("-", 10, 3)), {}) == 7, "the order of the operands")
check(machine(code(("/", 20, ("/", 9, 2))), {}) == 5, "nested division")
```

**Line by line.** `code(a) + code(b) + [(sign,)]`: the value of a lies on the stack, then that of b on top of it, then the operation. Therefore `pop` gives b *first*. Whoever swaps the two gets 3 − 10. All stack machines in the world, from the Java machine to WebAssembly, work exactly like this.
:::

## 1.6 How this course works

- Each module has explanations, quizzes, exercises that check themselves, questions to think about, and a project with a full solution. The Python code runs in this page.
- We write the language in **Python**, because it's short and runs everywhere. Module 13 rewrites the core of the machine in C, and Modules 17 and 18 produce machine code: there the speed comes from.
- Beside your small versions there's always the real one: the folder `ember` in the [repository](https://github.com/Gokaran-Shukla/language-course). [Ember Studio](../studio.html) shows what each stage does with *your* program.

:::quiz multi
Which statements are right?
- [x] An interpreter and a compiler share the first steps
- [x] The precedence of operators can be expressed by which function calls which
- [ ] A compiler must be written in the language that it compiles
- [x] A stack machine needs the operands before the operation
> Compilers *can* be written in their own language (Module 24), but none begins that way.
:::

## Challenge questions

1. **Left or right?** In the parser above, replace the `while` loop of `total` by a recursion: "a sum is a product, or a product + a sum". Which result does `10 - 4 - 3` have then, and why?

:::answer Answer
9 instead of 3. The recursion builds the tree from the right: `10 - (4 - 3)`. The loop builds it from the left: `(10 - 4) - 3`. Subtraction and division must associate to the *left*. For exponentiation one wants the right: $2^{3^2}=2^9$. So the shape of the code (loop or recursion) decides the meaning. Module 4 makes both possible with a single small change of a number.
:::

2. **Is a spreadsheet a programming language?** Check it with the three parts of Section 1.1.

:::answer Answer
Yes. Syntax: `=SUM(A1:A9)*2`. Semantics: the value of a cell follows from the formulas; there's no order of execution, the program finds it by itself from the dependencies. Implementation: the spreadsheet program. It's a *functional*, *declarative* language without loops, and probably the one with the most users in the world. The same test shows that HTML is a formal language, but not one for calculating. "Language" is a wide notion, and your own may be small and special: a language for knitting patterns, for tax rules or for crystal structures can be more useful than the hundredth general one.
:::

## Plan your project: a complete compiler

A language with assignments, `print`, `while` and calculations. A program is a list of lines:

```text
n = 10
sum = 0
while n
  sum = sum + n
  n = n - 1
end
print sum
```

**What to build.** (1) The parser of Section 1.4 for expressions. (2) A translator from lines to stack instructions; `while` becomes a conditional jump and a jump back. (3) The machine, with a program counter. (4) For fun, a second translator that writes Python instead: then you have a compiler to another language.

**Milestones.** The sum of 1 to 10 is 55; a factorial works; nested loops work; the translated Python gives the same.

:::answer Full solution with line-by-line explanation
```python
import re

def tokens(text): return re.findall(r"\d+|[a-z]+|\S", text)

def parse(words):                                      # as in Section 1.4
    words = words + ["end"]; place = 0
    def take():
        nonlocal place
        place += 1
        return words[place - 1]
    def total():
        a = product()
        while words[place] in "+-": a = (take(), a, product())
        return a
    def product():
        a = atom()
        while words[place] in "*/": a = (take(), a, atom())
        return a
    def atom():
        w = take()
        if w == "(":
            a = total()
            if take() != ")": raise SyntaxError("a closing bracket is missing")
            return a
        if w.isdigit(): return int(w)
        if w.isalpha() and w != "end": return w
        raise SyntaxError(f"did not expect {w!r}")
    tree = total()
    if words[place] != "end": raise SyntaxError(f"did not expect {words[place]!r}")
    return tree

def code(tree):
    if isinstance(tree, int): return [("push", tree)]
    if isinstance(tree, str): return [("load", tree)]
    return code(tree[1]) + code(tree[2]) + [(tree[0],)]

def compile_program(text):
    out, loops = [], []
    for number, line in enumerate(text.strip().split("\n"), 1):
        w = tokens(line)
        try:
            if not w: continue
            if w[0] == "print": out += code(parse(w[1:])) + [("print",)]
            elif w[0] == "while":
                loops.append(len(out))                 # here the condition begins
                out += code(parse(w[1:])) + [("exit?", None)]
                loops.append(len(out) - 1)             # this jump gets its target later
            elif w == ["end"]:
                jump, start = loops.pop(), loops.pop()
                out.append(("goto", start)); out[jump] = ("exit?", len(out))
            elif len(w) > 2 and w[1] == "=": out += code(parse(w[2:])) + [("store", w[0])]
            else: raise SyntaxError("this is not a statement")
        except (SyntaxError, IndexError) as e: raise SyntaxError(f"line {number}: {e}") from None
    if loops: raise SyntaxError("a while has no end")
    return out

def machine(program):
    stack, vars, pc, steps, shown = [], {}, 0, 0, []
    while pc < len(program):
        op, *arg = program[pc]; pc += 1; steps += 1
        if op == "push": stack.append(arg[0])
        elif op == "load": stack.append(vars[arg[0]])
        elif op == "store": vars[arg[0]] = stack.pop()
        elif op == "print": shown.append(stack.pop())
        elif op == "goto": pc = arg[0]
        elif op == "exit?":
            if stack.pop() == 0: pc = arg[0]
        else:
            b = stack.pop(); a = stack.pop()
            stack.append(a + b if op == "+" else a - b if op == "-" else a * b if op == "*" else a // b)
    return shown, steps

def to_python(text):                                   # the second back end: another language
    show = lambda t: str(t) if not isinstance(t, tuple) else f"({show(t[1])} {'//' if t[0] == '/' else t[0]} {show(t[2])})"
    out, pad = [], ""
    for line in text.strip().split("\n"):
        w = tokens(line)
        if not w: continue
        if w[0] == "print": out.append(f"{pad}shown.append({show(parse(w[1:]))})")
        elif w[0] == "while": out.append(f"{pad}while {show(parse(w[1:]))}:"); pad += "    "
        elif w == ["end"]: pad = pad[4:]
        else: out.append(f"{pad}{w[0]} = {show(parse(w[2:]))}")
    return "\n".join(out)

source = """
n = 10
sum = 0
fact = 1
while n
  sum = sum + n
  fact = fact * n
  n = n - 1
end
print sum
print fact
rows = 3
while rows
  c = rows
  while c
    print rows * 10 + c
    c = c - 1
  end
  rows = rows - 1
end
"""
program = compile_program(source)
for i, step in enumerate(program[:14]): print(f"{i:3d}  {' '.join(map(str, step))}")
print("...")
shown, steps = machine(program)
print("output:", shown, f"({steps} steps)")
py = to_python(source)
print(py.split("rows")[0])
box = {"shown": []}
exec(py, box)
print("the same from the second back end:", box["shown"] == shown)
try: compile_program("a = 1\nb = (a + 2")
except SyntaxError as e: print("error message:", e)
```

**`compile_program`** translates line by line. Expressions reuse everything from before: that's the reward for clean steps.

**Loops.** When `while` comes, we don't yet know where the loop will end. So we write a jump with the target `None`, remember its place, and fill it in when `end` appears. This is called **backpatching**, and real compilers do the same. The list `loops` works as a stack: so nested loops close in the right order.

**`machine`** has a **program counter** `pc`. Normally it goes on by one; a jump simply sets it. More isn't behind any loop in any language.

**`to_python`** uses the same trees but writes text. A language with several back ends needs only one front end: that's why the big compilers are built in two halves.

**What's missing?** Functions, texts, types, good error messages, speed. That's the plan for the next 24 modules.
:::
