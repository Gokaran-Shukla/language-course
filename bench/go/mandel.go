package main
import "fmt"
func main() { n := 800; inside := 0; for y := 0; y < n; y++ { for x := 0; x < n; x++ { cr, ci := 2.0*float64(x)/float64(n)-1.5, 2.0*float64(y)/float64(n)-1.0; zr, zi, i := 0.0, 0.0, 0; for i < 100 && zr*zr+zi*zi <= 4.0 { zr, zi = zr*zr-zi*zi+cr, 2.0*zr*zi+ci; i++ }; if i == 100 { inside++ } } }; fmt.Println(inside) }
