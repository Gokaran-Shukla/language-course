import geometry
import units
import stats
fn area(x: int) -> int { x + 1 }
let v = geometry.Vec(1.0, 2.0) + geometry.origin
let c: geometry.Shape = geometry.Circle(v, 2.0)
print(v, c, geometry.area(c), area(1), geometry.hidden())
match c { geometry.Circle(p, r) => print("circle at", p.x, r), geometry.Poly(_) => print("poly") }
let sq = [geometry.Vec(0.0, 0.0), geometry.Vec(2.0, 0.0), geometry.Vec(2.0, 2.0), geometry.Vec(0.0, 2.0)]
print(units.show(geometry.area(geometry.Poly(sq)), "m2"), geometry.first(sq), stats.mean([1.0, 2.0, 6.0]))
print(map(sq, |p| p.x + units.pi))
