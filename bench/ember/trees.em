// millions of small objects: the garbage collector at work
enum Tree { Leaf, Node(Tree, Tree) }
fn build(depth: int) -> Tree { if depth == 0 { Node(Leaf, Leaf) } else { Node(build(depth - 1), build(depth - 1)) } }
fn check(t: Tree) -> int { match t { Leaf => 0, Node(a, b) => 1 + check(a) + check(b) } }
fn main() {
  let most = 17
  let long = build(most)
  var depth = 4
  while depth <= most {
    let rounds = 1 << (most - depth + 4)
    var sum = 0
    for _i in 0..rounds { sum += check(build(depth)) }
    print(rounds, "trees of depth", depth, "check", sum)
    depth += 4
  }
  print("long lived tree", check(long))
}
