// a large list and simple loops
fn sieve(n: int) -> int {
  let prime = [true; n + 1]
  var count = 0
  for i in 2..n + 1 {
    if prime[i] {
      count += 1
      var j = i * i
      while j <= n { prime[j] = false; j += i }
    }
  }
  count
}
print(sieve(20000000))
