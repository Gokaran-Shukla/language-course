struct Tree { a: Option<Box<Tree>>, b: Option<Box<Tree>> }
fn build(d: i64) -> Box<Tree> { if d == 0 { Box::new(Tree { a: None, b: None }) } else { Box::new(Tree { a: Some(build(d - 1)), b: Some(build(d - 1)) }) } }
fn check(t: &Option<Box<Tree>>) -> i64 { match t { None => 0, Some(t) => 1 + check(&t.a) + check(&t.b) } }
fn main() { let most = 17; let long = Some(build(most)); let mut d = 4; while d <= most { let r = 1i64 << (most - d + 4); let mut s = 0; for _ in 0..r { s += check(&Some(build(d))); } println!("{} trees of depth {} check {}", r, d, s); d += 4; } println!("long lived tree {}", check(&long)); }
