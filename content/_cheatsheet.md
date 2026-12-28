# Cheat sheet

<p class="lede">Ember on one page, and the rules of the trade behind it.</p>

## Ember in five minutes

```ember
// values: let is fixed, var may change
let name = "Ada"; var n = 3
n += 1
print("hello {name}, n = {n}, {n * 2}")          // programs inside texts

// functions; the last expression is the result
fn area(w: float, h: float) -> float { w * h }
print(area(2.0, 3.5))

// records, variants, match
struct Point { x: int, y: int }
enum Shape { Dot(Point), Line(Point, Point), Nothing }
fn length2(s: Shape) -> int {
    match s {
        Line(a, b) => (a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y),
        Dot(_) => 0,
        Nothing => 0,
    }
}
print(length2(Line(Point(0, 0), Point(3, 4))))

// lists, maps, loops, lambdas
let xs = [3, 1, 2]; push(xs, 9)
for x in xs { if x == 2 { continue }; print(x) }
print(xs.map(|x| x * x).filter(|x| x > 3).sort())
let ages = ["Ada": 36, "Alan": 41]; ages["Grace"] = 85
print(len(ages), has(ages, "Ada"), ages["Alan"])

// generic functions, errors as values
fn biggest[T: Ord](xs: [T]) -> T { var b = xs[0]; for x in xs { if x > b { b = x } }; b }
print(biggest(["b", "abc", "c"]))
print(or_else(parse_int("12x"), -1))
```

## Operators, tasks, modules

```ember
// own operators, and how print shows a type
struct Vec { x: int, y: int }
fn +(a: Vec, b: Vec) -> Vec { Vec(a.x + b.x, a.y + b.y) }
fn str(a: Vec) -> str { "<{a.x}, {a.y}>" }
print(Vec(1, 2) + Vec(3, 4))

// tasks: in native programs they run at the same time
let t = spawn(|| sum(range(0, 1000)))
print(wait(t), parallel_map([1, 2, 3], |x| x * x))
let c: Channel[int] = channel()
let sender = spawn(|| { send(c, 7); close(c); 0 })
print(recv(c), recv(c))
let l = lock(); let box = [0]
locked(l, || { box[0] += 1; 0 })                 // one at a time
```

```text
import geometry                  // reads geometry.em; its pub names are geometry.area, geometry.Point
import geometry as g             // g.area
pub fn area(r: float) -> float   // visible outside; without pub: hidden
```

## Bloch, the language for physics

```bloch
let a = 2.46 angstrom; let t = 2.7 eV            // units, checked by the compiler
print(sqrt(3.0) * a * t / (2.0 * hbar))          // a speed
print((kB * 300 K) as meV)                       // a plain number
let z = 1.0 + 2.0i; print(z * conj(z), mag(z))   // complex numbers
let H = matrix([[1.0 + 0.0i, 0.0 - 1.0i], [0.0 + 1.0i, 2.0 + 0.0i]])
let e = eigh(H); print(e.values)                 // eigenvalues, ascending; e.vectors has the vectors in its columns

let b = hoppings(400); for i in 0..399 { hop(b, i, i + 1, Complex(-1.0, 0.0)) }
print(lowest(sparse(b), 2).values)               // a few states of a very large sparse matrix; also closest(H, energy, n)
```

## On the command line

| Command | Does |
|---|---|
| `./ember.sh run p.em` | runs a program (`--engine=tree`, `vm`, `cvm`, `c`, `x86`) |
| `./ember.sh build p.em -o p` | makes a native program (`--backend=c`, `x86`, `wasm`; `-O0` to `-O2`) |
| `./ember.sh check`, `fmt`, `test`, `doc`, `profile` | errors only, one style, tests, documentation, where the time goes |
| `./ember.sh tokens`, `ast`, `core`, `bytecode`, `ir`, `asm` | shows a stage of the compiler |
| `./ember.sh repl`, `lsp` | interactive mode, server for editors |

## The stages

| Stage | Question | Idea | Module |
|---|---|---|---|
| Lexer | which words? | longest match | 3 |
| Parser | which structure? | one function per rule, Pratt's table | 4 |
| Checker | does it fit? | infer(e, env), unification | 9, 10 |
| Lowering | how does it get simpler? | few core operations, copies per type | 12 |
| Bytecode | which steps? | operands, then operation | 12, 13 |
| SSA | where does each value come from? | one name, one definition, phi | 15 |
| Optimiser | what is superfluous? | fold, share, hoist, drop, inline | 16 |
| Back end | which register? | liveness, linear scan | 17 |
| Runtime | who cleans up? | reachable from the roots | 14 |

## Rules of thumb

| Topic | Rule |
|---|---|
| Precedence | go on while the next operator is stronger than the one outside; right-associative: strength − 1 |
| Error message | what, where, what to do; one mistake, one message |
| Unification | follow links; same: done; unknown: occurs check, link; same head: the parts |
| Match complete? | open the first column by variants; no columns left and no rows: a gap |
| Call | arguments become the first variables; save code, place, window |
| Collect garbage | when as much was allocated as was alive last time |
| Superfluous phi | all operands equal, apart from itself |
| Move out of a loop | operands from outside, no effect, can't fail |
| x86-64 (Linux) | arguments rdi rsi rdx rcx r8 r9, result rax; keep rbx rbp r12–r15; stack divisible by 16 |
| JIT | compile when interpreting has cost as much as compiling would |
| Measuring | alternate, median, spread, same output, publish the source |
| Trust | verifier after each pass, all engines agree, random programs |

## What things cost (order of magnitude)

| Thing | Time |
|---|---|
| Addition in a register | 0.3 ns |
| Load from the first cache | 1–1.5 ns |
| Wrongly predicted jump | 5 ns |
| Function call | 1–2 ns |
| Allocation of a small object | 5–30 ns |
| Access to main memory | 80–100 ns |
| One step of a bytecode machine in C | 1–3 ns |
| One step of a tree walker in Python | 0.5–1 µs |
| System call | 100–500 ns |
