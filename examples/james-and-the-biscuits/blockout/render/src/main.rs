//! inkrender: a small software renderer with a pen-and-watercolour finish.
//! Usage: inkrender MESHES SCENE [--pass beauty|depth|line] [--threads N] > rgb24
//! No dependencies. MESHES is the binary written by build.py; SCENE is text.

use std::io::{BufWriter, Read, Write};

#[derive(Clone, Copy, Default)]
struct V(f32, f32, f32);
impl V {
    fn add(self, o: V) -> V { V(self.0 + o.0, self.1 + o.1, self.2 + o.2) }
    fn sub(self, o: V) -> V { V(self.0 - o.0, self.1 - o.1, self.2 - o.2) }
    fn mul(self, s: f32) -> V { V(self.0 * s, self.1 * s, self.2 * s) }
    fn had(self, o: V) -> V { V(self.0 * o.0, self.1 * o.1, self.2 * o.2) }
    fn dot(self, o: V) -> f32 { self.0 * o.0 + self.1 * o.1 + self.2 * o.2 }
    fn cross(self, o: V) -> V {
        V(self.1 * o.2 - self.2 * o.1, self.2 * o.0 - self.0 * o.2, self.0 * o.1 - self.1 * o.0)
    }
    fn len(self) -> f32 { self.dot(self).sqrt() }
    fn norm(self) -> V { let l = self.len(); if l > 1e-12 { self.mul(1.0 / l) } else { self } }
    fn lerp(self, o: V, t: f32) -> V { self.add(o.sub(self).mul(t)) }
}

struct Mesh { pos: Vec<V>, nrm: Vec<V>, idx: Vec<[u32; 3]> }

#[derive(Clone)]
struct Inst { mesh: usize, group: u32, pattern: u32, color: V, alpha: f32, flags: u32, m: [f32; 12], dents: Vec<[f32; 4]> }

const EMISSIVE: u32 = 1;
const NOSHADOW: u32 = 2;
const NOLINE: u32 = 4;

#[derive(Clone, Default)]
struct Frame {
    eye: V, target: V, fov: f32,
    sun_dir: V, sun: V, amb: V,
    shadow_c: V, shadow_r: f32,
    lamps: Vec<(V, V, f32)>,
    insts: Vec<Inst>,
}

#[derive(Clone, Copy)]
struct Vert { c: V, w: V, n: V, l: V } // camera space, world, world normal, local

#[derive(Clone, Copy)]
struct Px { z: f32, n: V, w: V, col: V, group: u32, flags: u32 }

fn xform(m: &[f32; 12], p: V) -> V {
    V(m[0] * p.0 + m[1] * p.1 + m[2] * p.2 + m[3],
      m[4] * p.0 + m[5] * p.1 + m[6] * p.2 + m[7],
      m[8] * p.0 + m[9] * p.1 + m[10] * p.2 + m[11])
}

/// Normal transform: cofactor matrix, so non-uniform scale stays correct.
fn normal_matrix(m: &[f32; 12]) -> [V; 3] {
    let r0 = V(m[0], m[1], m[2]);
    let r1 = V(m[4], m[5], m[6]);
    let r2 = V(m[8], m[9], m[10]);
    let det = r0.dot(r1.cross(r2));
    let s = if det < 0.0 { -1.0 } else { 1.0 };
    [r1.cross(r2).mul(s), r2.cross(r0).mul(s), r0.cross(r1).mul(s)]
}

fn hash(x: i32, y: i32, z: i32) -> f32 {
    let mut h = (x as u32).wrapping_mul(374761393)
        ^ (y as u32).wrapping_mul(668265263)
        ^ (z as u32).wrapping_mul(1440662683);
    h = (h ^ (h >> 13)).wrapping_mul(1274126177);
    ((h ^ (h >> 16)) & 0xffff) as f32 / 65535.0
}

fn noise(p: V) -> f32 {
    let (xi, yi, zi) = (p.0.floor(), p.1.floor(), p.2.floor());
    let s = |t: f32| t * t * (3.0 - 2.0 * t);
    let (fx, fy, fz) = (s(p.0 - xi), s(p.1 - yi), s(p.2 - zi));
    let (x, y, z) = (xi as i32, yi as i32, zi as i32);
    let l = |a: f32, b: f32, t: f32| a + (b - a) * t;
    let c = |dz: i32| l(
        l(hash(x, y, z + dz), hash(x + 1, y, z + dz), fx),
        l(hash(x, y + 1, z + dz), hash(x + 1, y + 1, z + dz), fx), fy);
    l(c(0), c(1), fz)
}

fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

/// Surface patterns, evaluated in the part's own coordinates so they move with it.
fn pattern(id: u32, col: V, l: V) -> V {
    let stripe = V(0.74, 0.36, 0.09);
    let cream = V(0.98, 0.93, 0.82);
    match id {
        // cat torso: x runs tail->head, z up. Bands over the back, cream underside.
        1 => {
            let wob = (noise(l.mul(28.0)) - 0.5) * 0.9;
            let band = ((l.0 * 95.0 + (l.2 * 22.0).sin() * 1.1 + wob).sin() - 0.35) * 4.0;
            let top = smooth(-0.035, 0.015, l.2);
            let c = col.lerp(stripe, band.clamp(0.0, 1.0) * top);
            let belly = smooth(-0.035, -0.065, l.2 - (l.0 - 0.05).max(0.0) * 0.55);
            c.lerp(cream, belly)
        }
        // cat head, drawn on a unit ball: x forward, y sideways. Forehead and cheek
        // stripes, cream muzzle and chin.
        2 => {
            let fore = smooth(0.35, 0.7, l.2) * ((l.1 * 13.0).cos() - 0.55).max(0.0) * 2.4;
            let cheek = smooth(0.6, 0.85, l.1.abs()) * ((l.2 * 11.0 + 1.0).sin() - 0.55).max(0.0) * 2.5
                * smooth(0.6, 0.0, l.0);
            let c = col.lerp(stripe, (fore + cheek).clamp(0.0, 1.0));
            let d = V(l.0 - 0.9, l.1 * 0.9, (l.2 + 0.6) * 1.1).len();
            c.lerp(cream, smooth(0.85, 0.65, d))
        }
        // haunches, on a unit ball
        6 => {
            let band = ((l.0 * 7.0 + l.2 * 2.0).sin() - 0.45) * 4.0;
            col.lerp(stripe, band.clamp(0.0, 1.0) * smooth(-0.2, 0.3, l.2))
        }
        // floor boards
        3 => {
            let row = (l.0 * 7.0).floor();
            let shade = 0.88 + hash(row as i32, ((l.1 + hash(row as i32, 0, 0) * 3.0) * 0.9).floor() as i32, 1) * 0.22;
            let seam = if (l.0 * 7.0 - row) < 0.05 { 0.68 } else { 1.0 };
            col.mul(shade * seam)
        }
        // brick
        4 => {
            let row = (l.2 * 7.0).floor();
            let u = (l.0 + l.1) * 3.5 + row * 0.5;
            let seam = if l.2 * 7.0 - row < 0.12 || u - u.floor() < 0.05 { 1.18 } else { 1.0 };
            col.mul(seam * (0.9 + hash(u.floor() as i32, row as i32, 3) * 0.2))
        }
        // corduroy / knit ribs
        5 => col.mul(if ((l.0 * 160.0).sin()) > 0.4 { 0.86 } else { 1.0 }),
        _ => col,
    }
}

struct Target { w: usize, h: usize, px: Vec<Px> }

fn clip_near(tri: [Vert; 3], near: f32, out: &mut Vec<[Vert; 3]>) {
    let mut poly: Vec<Vert> = Vec::with_capacity(4);
    for i in 0..3 {
        let a = tri[i];
        let b = tri[(i + 1) % 3];
        if a.c.2 >= near { poly.push(a); }
        if (a.c.2 >= near) != (b.c.2 >= near) {
            let t = (near - a.c.2) / (b.c.2 - a.c.2);
            poly.push(Vert { c: a.c.lerp(b.c, t), w: a.w.lerp(b.w, t), n: a.n.lerp(b.n, t), l: a.l.lerp(b.l, t) });
        }
    }
    for i in 1..poly.len().saturating_sub(1) {
        out.push([poly[0], poly[i], poly[i + 1]]);
    }
}

fn world_verts(mesh: &Mesh, inst: &Inst) -> Vec<(V, V)> {
    let nm = normal_matrix(&inst.m);
    let mut out: Vec<(V, V)> = mesh.pos.iter().zip(&mesh.nrm)
        .map(|(&p, &n)| (xform(&inst.m, p), V(nm[0].dot(n), nm[1].dot(n), nm[2].dot(n)).norm()))
        .collect();
    // dents: push the surface down around a point, then tilt the normals to match
    for &[x, y, depth, radius] in &inst.dents {
        for (p, n) in out.iter_mut() {
            let (dx, dy) = (p.0 - x, p.1 - y);
            let f = (-(dx * dx + dy * dy) / (radius * radius)).exp();
            p.2 -= depth * f;
            if n.2 > 0.2 {
                let g = 2.0 * depth * f / (radius * radius);
                *n = V(n.0 - n.2 * g * dx, n.1 - n.2 * g * dy, n.2).norm();
            }
        }
    }
    out
}

fn raster(t: &mut Target, tri: &[Vert; 3], inst: &Inst, focal: f32, ortho: bool) {
    let (w, h) = (t.w as f32, t.h as f32);
    let mut s = [(0.0f32, 0.0f32, 0.0f32); 3];
    for i in 0..3 {
        let c = tri[i].c;
        let iz = if ortho { 1.0 } else { 1.0 / c.2 };
        s[i] = (w * 0.5 + c.0 * focal * iz, h * 0.5 - c.1 * focal * iz, iz);
    }
    let area = (s[1].0 - s[0].0) * (s[2].1 - s[0].1) - (s[2].0 - s[0].0) * (s[1].1 - s[0].1);
    if area.abs() < 1e-9 { return; }
    let minx = s.iter().map(|p| p.0).fold(f32::MAX, f32::min).floor().max(0.0) as usize;
    let maxx = s.iter().map(|p| p.0).fold(f32::MIN, f32::max).ceil().min(w - 1.0);
    let miny = s.iter().map(|p| p.1).fold(f32::MAX, f32::min).floor().max(0.0) as usize;
    let maxy = s.iter().map(|p| p.1).fold(f32::MIN, f32::max).ceil().min(h - 1.0);
    if maxx < 0.0 || maxy < 0.0 { return; }
    let inv = 1.0 / area;
    for y in miny..=maxy as usize {
        for x in minx..=maxx as usize {
            let (px, py) = (x as f32 + 0.5, y as f32 + 0.5);
            let b0 = ((s[1].0 - px) * (s[2].1 - py) - (s[2].0 - px) * (s[1].1 - py)) * inv;
            let b1 = ((s[2].0 - px) * (s[0].1 - py) - (s[0].0 - px) * (s[2].1 - py)) * inv;
            let b2 = 1.0 - b0 - b1;
            if b0 < -1e-5 || b1 < -1e-5 || b2 < -1e-5 { continue; }
            let (z, q) = if ortho {
                (b0 * tri[0].c.2 + b1 * tri[1].c.2 + b2 * tri[2].c.2, [b0, b1, b2])
            } else {
                let iz = b0 * s[0].2 + b1 * s[1].2 + b2 * s[2].2;
                let z = 1.0 / iz;
                (z, [b0 * s[0].2 * z, b1 * s[1].2 * z, b2 * s[2].2 * z])
            };
            let p = &mut t.px[y * t.w + x];
            if z >= p.z { continue; }
            let mix = |f: fn(&Vert) -> V| f(&tri[0]).mul(q[0]).add(f(&tri[1]).mul(q[1])).add(f(&tri[2]).mul(q[2]));
            if inst.alpha < 0.999 {
                p.col = p.col.lerp(inst.color, inst.alpha);
                continue;
            }
            *p = Px {
                z,
                n: mix(|v| v.n).norm(),
                w: mix(|v| v.w),
                col: pattern(inst.pattern, inst.color, mix(|v| v.l)),
                group: inst.group,
                flags: inst.flags,
            };
        }
    }
}

fn draw(t: &mut Target, meshes: &[Mesh], f: &Frame, eye: V, basis: [V; 3], focal: f32, ortho: bool, shadow: bool) {
    let mut tris = Vec::new();
    // opaque first, then translucent over it
    for translucent in [false, true] {
        for inst in &f.insts {
            if (inst.alpha < 0.999) != translucent { continue; }
            if shadow && (translucent || inst.flags & (NOSHADOW | EMISSIVE) != 0) { continue; }
            let mesh = &meshes[inst.mesh];
            let wv = world_verts(mesh, inst);
            for ix in &mesh.idx {
                let mk = |k: u32| {
                    let (wp, n) = wv[k as usize];
                    let d = wp.sub(eye);
                    Vert { c: V(d.dot(basis[0]), d.dot(basis[1]), d.dot(basis[2])), w: wp, n, l: mesh.pos[k as usize] }
                };
                let tri = [mk(ix[0]), mk(ix[1]), mk(ix[2])];
                tris.clear();
                if ortho { tris.push(tri); } else { clip_near(tri, 0.02, &mut tris); }
                for tr in &tris { raster(t, tr, inst, focal, ortho); }
            }
        }
    }
}

const BG: Px = Px { z: f32::MAX, n: V(0.0, 0.0, 0.0), w: V(0.0, 0.0, 0.0), col: V(0.97, 0.95, 0.90), group: 0, flags: EMISSIVE | NOLINE };

fn look(eye: V, target: V) -> [V; 3] {
    let fw = target.sub(eye).norm();
    let up = if fw.2.abs() > 0.99 { V(0.0, 1.0, 0.0) } else { V(0.0, 0.0, 1.0) };
    let right = fw.cross(up).norm();
    [right, right.cross(fw), fw]
}

fn render(meshes: &[Mesh], f: &Frame, ow: usize, oh: usize, pass: &str) -> Vec<u8> {
    const SS: usize = 2;
    let (w, h) = (ow * SS, oh * SS);
    let basis = look(f.eye, f.target);
    let focal = w as f32 * 0.5 / (f.fov.to_radians() * 0.5).tan();
    let mut g = Target { w, h, px: vec![BG; w * h] };
    draw(&mut g, meshes, f, f.eye, basis, focal, false, false);

    // shadow map: orthographic from the sun
    const SM: usize = 1536;
    let sd = f.sun_dir.norm();
    let seye = f.shadow_c.add(sd.mul(20.0));
    let sb = look(seye, f.shadow_c);
    let sfocal = SM as f32 * 0.5 / f.shadow_r;
    let mut sm = Target { w: SM, h: SM, px: vec![BG; SM * SM] };
    if pass == "beauty" { draw(&mut sm, meshes, f, seye, sb, sfocal, true, true); }

    let lit = |p: V| -> f32 {
        let d = p.sub(seye);
        let x = SM as f32 * 0.5 + d.dot(sb[0]) * sfocal;
        let y = SM as f32 * 0.5 - d.dot(sb[1]) * sfocal;
        let z = d.dot(sb[2]);
        let mut sum = 0.0;
        for dy in -2..=2 {
            for dx in -2..=2 {
                let (xx, yy) = (x as isize + dx * 2, y as isize + dy * 2);
                if xx < 0 || yy < 0 || xx >= SM as isize || yy >= SM as isize { sum += 1.0; continue; }
                if sm.px[yy as usize * SM + xx as usize].z > z - 0.03 { sum += 1.0; }
            }
        }
        sum / 25.0
    };

    // outlines
    let mut edge = vec![0.0f32; w * h];
    for y in 1..h - 2 {
        for x in 1..w - 2 {
            let a = &g.px[y * w + x];
            let mut e = 0.0f32;
            for (dx, dy) in [(2isize, 0isize), (0, 2), (-2, 0), (0, -2)] {
                let xx = (x as isize + dx).clamp(0, w as isize - 1) as usize;
                let yy = (y as isize + dy).clamp(0, h as isize - 1) as usize;
                let b = &g.px[yy * w + xx];
                if a.z >= b.z { continue; } // ink on the nearer side only
                if a.flags & NOLINE != 0 { continue; }
                let jump = (b.z - a.z) / a.z;
                if a.group != b.group { e = 1.0; }
                else if jump > 0.035 { e = e.max(0.9); }
                else if a.n.dot(b.n) < 0.45 && a.group < 1000 { e = e.max(0.65); }
            }
            edge[y * w + x] = e;
        }
    }

    let mut big = vec![V::default(); w * h];
    for y in 0..h {
        for x in 0..w {
            let i = y * w + x;
            let p = &g.px[i];
            let paper = V(0.985, 0.965, 0.915);
            let (ux, uy) = (x as f32 / SS as f32, y as f32 / SS as f32);
            if pass == "depth" {
                let d = if p.z == f32::MAX { 0.0 } else { (1.6 / (p.z + 0.6)).clamp(0.0, 1.0) };
                big[i] = V(d, d, d);
                continue;
            }
            // wobbly pen: look up the edge at a slightly displaced point
            let ox = (noise(V(ux * 0.06, uy * 0.06, 0.0)) - 0.5) * 3.2 * SS as f32;
            let oy = (noise(V(ux * 0.06, uy * 0.06, 9.0)) - 0.5) * 3.2 * SS as f32;
            let ex = (x as f32 + ox).clamp(0.0, w as f32 - 1.0) as usize;
            let ey = (y as f32 + oy).clamp(0.0, h as f32 - 1.0) as usize;
            let ink = edge[ey * w + ex] * (0.6 + 0.4 * noise(V(ux * 0.11, uy * 0.11, 4.0)));
            if pass == "line" {
                let v = 1.0 - edge[i];
                big[i] = V(v, v, v);
                continue;
            }
            let mut col = p.col;
            if p.flags & EMISSIVE == 0 {
                let ndl = p.n.dot(sd).max(0.0);
                let sh = if ndl > 0.0 { lit(p.w.add(p.n.mul(0.012))) } else { 0.0 };
                let direct = smooth(0.0, 0.55, ndl) * sh;
                // screen space occlusion
                let mut occ = 0.0;
                let r = (focal * 0.05 / p.z).clamp(3.0, 40.0);
                for k in 0..10 {
                    let ang = k as f32 * 2.39996;
                    let rr = r * ((k as f32 + 1.0) / 10.0);
                    let xx = (x as f32 + ang.cos() * rr).clamp(0.0, w as f32 - 1.0) as usize;
                    let yy = (y as f32 + ang.sin() * rr).clamp(0.0, h as f32 - 1.0) as usize;
                    let dz = p.z - g.px[yy * w + xx].z;
                    if dz > 0.012 && dz < 0.3 { occ += 0.1; }
                }
                let hemi = 0.82 + 0.18 * p.n.2;
                let mut light = f.amb.mul(hemi * (1.0 - occ * 0.55)).add(f.sun.mul(direct));
                for &(lp, lc, rad) in &f.lamps {
                    let d = lp.sub(p.w);
                    let dist = d.len();
                    let fall = 1.0 / (1.0 + (dist / rad) * (dist / rad));
                    let wrap = (p.n.dot(d.norm()) * 0.6 + 0.4).max(0.0);
                    light = light.add(lc.mul(fall * wrap));
                }
                col = col.had(light);
                // crosshatching in the deepest shade
                let lum = light.0 * 0.3 + light.1 * 0.5 + light.2 * 0.2;
                let dark = smooth(0.66, 0.46, lum) + occ * 0.5;
                let j = noise(V(ux * 0.08, uy * 0.08, 2.0)) * 5.0;
                if dark > 0.35 && ((ux + uy + j) % 7.0) < 1.1 { col = col.mul(1.0 - 0.16 * dark.min(1.0)); }
            }
            // pigment: blooms stick to surfaces, grain sticks to the paper
            let bloom = noise(p.w.mul(5.0)) * 0.6 + noise(p.w.mul(17.0)) * 0.4;
            let dens = 0.66 + (bloom - 0.5) * 0.34;
            let pig = V(col.0.min(1.0), col.1.min(1.0), col.2.min(1.0));
            // pigment thins out in places and lets the paper through
            let wash = V(1.0 - (1.0 - pig.0) * dens * 1.15, 1.0 - (1.0 - pig.1) * dens * 1.15, 1.0 - (1.0 - pig.2) * dens * 1.15);
            let wash = wash.lerp(V(1.0, 1.0, 1.0), smooth(0.66, 0.9, noise(p.w.mul(2.3))) * 0.12);
            let grain = 0.955 + 0.06 * noise(V(ux * 0.55, uy * 0.55, 7.0)) + 0.025 * hash(ux as i32, uy as i32, 5);
            let mut out = wash.had(paper).mul(grain);
            out = out.lerp(V(0.17, 0.10, 0.08), ink * 0.88);
            // ragged white margin
            let m = (ux.min(ow as f32 - ux)).min(uy.min(oh as f32 - uy));
            let ragged = m - noise(V(ux * 0.02, uy * 0.02, 11.0)) * 30.0 - noise(V(ux * 0.11, uy * 0.11, 12.0)) * 8.0;
            out = paper.mul(grain).lerp(out, smooth(-2.0, 7.0, ragged));
            big[i] = out;
        }
    }

    let mut rgb = Vec::with_capacity(ow * oh * 3);
    for y in 0..oh {
        for x in 0..ow {
            let mut s = V::default();
            for dy in 0..SS { for dx in 0..SS { s = s.add(big[(y * SS + dy) * w + x * SS + dx]); } }
            let s = s.mul(255.0 / (SS * SS) as f32);
            rgb.extend([s.0, s.1, s.2].map(|c| c.clamp(0.0, 255.0) as u8));
        }
    }
    rgb
}

fn load_meshes(path: &str) -> Vec<Mesh> {
    let mut b = Vec::new();
    std::fs::File::open(path).expect("open meshes").read_to_end(&mut b).unwrap();
    let mut o = 0usize;
    let mut u = |b: &[u8]| { let v = [b[o], b[o + 1], b[o + 2], b[o + 3]]; o += 4; v };
    let n = u32::from_le_bytes(u(&b)) as usize;
    (0..n).map(|_| {
        let nv = u32::from_le_bytes(u(&b)) as usize;
        let nt = u32::from_le_bytes(u(&b)) as usize;
        let mut vecs = |b: &[u8], k: usize| (0..k).map(|_| {
            V(f32::from_le_bytes(u(b)), f32::from_le_bytes(u(b)), f32::from_le_bytes(u(b)))
        }).collect::<Vec<_>>();
        let pos = vecs(&b, nv);
        let nrm = vecs(&b, nv);
        let idx = (0..nt).map(|_| [u32::from_le_bytes(u(&b)), u32::from_le_bytes(u(&b)), u32::from_le_bytes(u(&b))]).collect();
        Mesh { pos, nrm, idx }
    }).collect()
}

fn parse(text: &str) -> (usize, usize, Vec<Frame>) {
    let (mut w, mut h) = (960, 640);
    let mut frames = Vec::new();
    let mut cur = Frame::default();
    let mut dents: Vec<[f32; 4]> = Vec::new();
    for line in text.lines() {
        let mut it = line.split_ascii_whitespace();
        let Some(key) = it.next() else { continue };
        let a: Vec<f32> = it.map(|s| s.parse().expect("number")).collect();
        let v = |i: usize| V(a[i], a[i + 1], a[i + 2]);
        match key {
            "size" => { w = a[0] as usize; h = a[1] as usize; }
            "cam" => { cur.eye = v(0); cur.target = v(3); cur.fov = a[6]; }
            "sun" => { cur.sun_dir = v(0); cur.sun = v(3); }
            "amb" => cur.amb = v(0),
            "shadow" => { cur.shadow_c = v(0); cur.shadow_r = a[3]; }
            "lamp" => cur.lamps.push((v(0), v(3), a[6])),
            "dent" => dents.push([a[0], a[1], a[2], a[3]]),
            "i" => cur.insts.push(Inst {
                dents: std::mem::take(&mut dents),
                mesh: a[0] as usize, group: a[1] as u32, pattern: a[2] as u32,
                color: v(3), alpha: a[6], flags: a[7] as u32,
                m: a[8..20].try_into().expect("12 matrix values"),
            }),
            "end" => frames.push(std::mem::take(&mut cur)),
            other => panic!("unknown key {other}"),
        }
    }
    (w, h, frames)
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 3 { eprintln!("usage: inkrender MESHES SCENE [--pass beauty|depth|line] [--threads N]"); std::process::exit(2); }
    let opt = |name: &str| args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).cloned();
    let pass = opt("--pass").unwrap_or_else(|| "beauty".into());
    let threads: usize = opt("--threads").and_then(|s| s.parse().ok())
        // each thread holds about 300 MB at 1152 wide, so the default is capped
        .unwrap_or_else(|| std::thread::available_parallelism().map(|n| n.get()).unwrap_or(4).min(12));
    let meshes = load_meshes(&args[1]);
    let (w, h, frames) = parse(&std::fs::read_to_string(&args[2]).expect("read scene"));
    let out = std::io::stdout();
    let mut out = BufWriter::new(out.lock());
    for chunk in frames.chunks(threads) {
        let images: Vec<Vec<u8>> = std::thread::scope(|s| {
            let jobs: Vec<_> = chunk.iter().map(|f| { let (m, p) = (&meshes, &pass); s.spawn(move || render(m, f, w, h, p)) }).collect();
            jobs.into_iter().map(|j| j.join().unwrap()).collect()
        });
        for img in images { out.write_all(&img).unwrap(); }
    }
}
