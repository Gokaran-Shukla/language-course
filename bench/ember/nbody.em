// floating-point numbers in records: the solar system
struct Body { x: float, y: float, z: float, vx: float, vy: float, vz: float, mass: float }
let PI = 3.141592653589793
let SUN = 4.0 * PI * PI
let YEAR = 365.24
fn energy(bodies: [Body]) -> float {
  var e = 0.0
  for i in 0..len(bodies) {
    let a = bodies[i]
    e += 0.5 * a.mass * (a.vx * a.vx + a.vy * a.vy + a.vz * a.vz)
    for j in i + 1..len(bodies) {
      let b = bodies[j]
      let dx = a.x - b.x
      let dy = a.y - b.y
      let dz = a.z - b.z
      e -= a.mass * b.mass / sqrt(dx * dx + dy * dy + dz * dz)
    }
  }
  e
}
fn advance(bodies: [Body], dt: float) {
  for i in 0..len(bodies) {
    let a = bodies[i]
    for j in i + 1..len(bodies) {
      let b = bodies[j]
      let dx = a.x - b.x
      let dy = a.y - b.y
      let dz = a.z - b.z
      let d2 = dx * dx + dy * dy + dz * dz
      let mag = dt / (d2 * sqrt(d2))
      a.vx -= dx * b.mass * mag
      a.vy -= dy * b.mass * mag
      a.vz -= dz * b.mass * mag
      b.vx += dx * a.mass * mag
      b.vy += dy * a.mass * mag
      b.vz += dz * a.mass * mag
    }
  }
  for b in bodies {
    b.x += dt * b.vx
    b.y += dt * b.vy
    b.z += dt * b.vz
  }
}
fn main() {
  let bodies = [
    Body(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, SUN),
    Body(4.84143144246472090, -1.16032004402742839, -0.103622044471123109, 0.00166007664274403694 * YEAR, 0.00769901118419740425 * YEAR, -0.0000690460016972063023 * YEAR, 0.000954791938424326609 * SUN),
    Body(8.34336671824457987, 4.12479856412430479, -0.403523417114321381, -0.00276742510726411831 * YEAR, 0.00499852801234917238 * YEAR, 0.0000230417297573763929 * YEAR, 0.000285885980666130812 * SUN),
    Body(12.8943695621391310, -15.1111514016986312, -0.223307578892655734, 0.00296460137564761618 * YEAR, 0.00237847173959480950 * YEAR, -0.0000296589568540237556 * YEAR, 0.0000436624404335156298 * SUN),
    Body(15.3796971148509165, -25.9193146099879641, 0.179258772950371181, 0.00268067772490389322 * YEAR, 0.00162824170038242295 * YEAR, -0.0000951592254519715870 * YEAR, 0.0000515138902046611451 * SUN),
  ]
  var px = 0.0
  var py = 0.0
  var pz = 0.0
  for b in bodies { px += b.vx * b.mass; py += b.vy * b.mass; pz += b.vz * b.mass }
  bodies[0].vx = -px / SUN
  bodies[0].vy = -py / SUN
  bodies[0].vz = -pz / SUN
  print(energy(bodies))
  for _i in 0..2000000 { advance(bodies, 0.01) }
  print(energy(bodies))
}
