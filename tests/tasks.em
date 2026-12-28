// Tasks, channels, locks. The output is the same on every engine.
fn work(n: int) -> int { var s = 0; for i in 0..n { let xs = [i, i + 1, i + 2]; s += sum(map(xs, |x| x % 7)) }; s }
fn main() {
  let ts = map(range(1, 9), |k| spawn(|| work(k * 2000)))
  print(map(ts, |t| wait(t)))
  print(parallel_map(range(0, 40), |x| x * x) == map(range(0, 40), |x| x * x))
  let c: Channel[str] = channel()
  let maker = spawn(|| { for i in 0..3000 { send(c, "text {i}") }; close(c); 3000 })
  var n = 0; var total = 0; var going = true
  while going { match recv(c) { Some(s) => { n += 1; total += len(s) }, None => { going = false } } }
  print(n, total, wait(maker))
  let l = lock(); let box = [0]
  let adders = map(range(0, 6), |k| spawn(|| { for i in 0..1000 { locked(l, || { box[0] += 1; 0 }) }; k }))
  print(sum(map(adders, |t| wait(t))), box[0])
  let m: [str: int] = [:]
  let words = map(range(0, 4), |k| spawn(|| { let own: [str: int] = [:]; for i in 0..2000 { let w = "w{(i * k) % 50}"; own[w] = or_else(get(own, w), 0) + 1 }; own }))
  for t in words { let o = wait(t); for k in keys(o) { m[k] = or_else(get(m, k), 0) + o[k] } }
  print(len(m), m["w0"], m["w49"])
}
