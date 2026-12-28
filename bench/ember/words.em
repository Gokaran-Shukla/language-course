// texts and maps: count words
fn main() {
  let count: [str: int] = [:]
  var seed = 42
  for _i in 0..2000000 {
    seed = (seed * 1103515245 + 12345) % 2147483648
    let w = "w{seed / 65536 % 5000}"
    if has(count, w) { count[w] += 1 } else { count[w] = 1 }
  }
  var most = 0
  for w in keys(count) { most = max(most, count[w]) }
  print(len(count), most)
}
