use std::collections::HashMap;
fn main() { let mut c: HashMap<String, i64> = HashMap::new(); let mut s: i64 = 42; for _ in 0..2_000_000 { s = (s * 1103515245 + 12345) % 2147483648; *c.entry(format!("w{}", s / 65536 % 5000)).or_insert(0) += 1; } println!("{} {}", c.len(), c.values().max().unwrap()); }
