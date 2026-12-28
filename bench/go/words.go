package main
import "fmt"
import "strconv"
func main() { c := map[string]int{}; s := 42; for i := 0; i < 2000000; i++ { s = (s*1103515245 + 12345) % 2147483648; c["w"+strconv.Itoa(s/65536%5000)]++ }; m := 0; for _, v := range c { m = max(m, v) }; fmt.Println(len(c), m) }
