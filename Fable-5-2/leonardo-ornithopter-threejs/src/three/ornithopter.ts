import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { createMaterials, inkUniforms, type Materials, type SolidKey } from "./ink";
import { mulberry32 } from "./textures";

/*
 * A reconstruction after Paris Manuscript B, f. 74v: the pilot lies prone on a
 * cradle and beats a pair of jointed, bat-like wings through cords and pulleys.
 *
 * Axes: +X starboard, +Y up, -Z forward. Units are metres.
 */

const DEG = Math.PI / 180;
const UP = new THREE.Vector3(0, 1, 0);
const AXIS_X = new THREE.Vector3(1, 0, 0);
const AXIS_Z = new THREE.Vector3(0, 0, 1);
const NO_TURN = new THREE.Quaternion();
const v3 = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z);
const rand = mulberry32(1488);

type Rot = [number, number, number];

/** Runs the wood grain along a member and gives each piece its own offset. */
function runGrain(g: THREE.BufferGeometry, length: number) {
  const uv = g.attributes.uv as THREE.BufferAttribute;
  const ou = rand();
  const ov = rand();
  for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) + ou, uv.getY(i) * length * 1.1 + ov);
}

/** Collects primitives per material and bakes each set into a single mesh. */
class Kit {
  private parts = new Map<SolidKey, THREE.BufferGeometry[]>();

  private add(key: SolidKey, g: THREE.BufferGeometry) {
    const list = this.parts.get(key);
    if (list) list.push(g);
    else this.parts.set(key, [g]);
  }

  /** Round member from a to b, optionally tapered. */
  pole(key: SolidKey, a: THREE.Vector3, b: THREE.Vector3, r0: number, r1 = r0, sides = 10) {
    const d = b.clone().sub(a);
    const length = d.length();
    const g = new THREE.CylinderGeometry(r1, r0, length, sides, 1);
    runGrain(g, length);
    g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(UP, d.normalize()));
    g.translate((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2);
    this.add(key, g);
  }

  /** Squared timber. Grain follows the longest side on every face. */
  box(key: SolidKey, sx: number, sy: number, sz: number, at: THREE.Vector3, rot?: Rot) {
    const g = new THREE.BoxGeometry(sx, sy, sz);
    const uv = g.attributes.uv as THREE.BufferAttribute;
    const dims = [sx, sy, sz];
    const long = dims.indexOf(Math.max(sx, sy, sz));
    const faceU = [2, 2, 0, 0, 0, 0];
    const faceV = [1, 1, 2, 2, 1, 1];
    const ou = rand();
    const ov = rand();
    for (let f = 0; f < 6; f++) {
      const swap = faceU[f] === long;
      const uAxis = swap ? faceV[f] : faceU[f];
      const vAxis = swap ? faceU[f] : faceV[f];
      for (let i = f * 4; i < f * 4 + 4; i++) {
        const u = swap ? uv.getY(i) : uv.getX(i);
        const v = swap ? uv.getX(i) : uv.getY(i);
        uv.setXY(i, (u * dims[uAxis]) / 0.3 + ou, v * dims[vAxis] * 1.1 + ov);
      }
    }
    if (rot) g.rotateX(rot[0]).rotateY(rot[1]).rotateZ(rot[2]);
    g.translate(at.x, at.y, at.z);
    this.add(key, g);
  }

  /** Bent, tapering cane through a set of points. */
  tube(key: SolidKey, points: THREE.Vector3[], r0: number, r1: number, segments = 18, sides = 8) {
    const curve = new THREE.CatmullRomCurve3(points);
    const g = new THREE.TubeGeometry(curve, segments, 1, sides, false);
    const pos = g.attributes.position as THREE.BufferAttribute;
    const uv = g.attributes.uv as THREE.BufferAttribute;
    const length = curve.getLength();
    const centre = v3();
    const p = v3();
    const ou = rand();
    const ov = rand();
    for (let i = 0; i <= segments; i++) {
      const t = i / segments;
      curve.getPointAt(t, centre);
      const r = r0 + (r1 - r0) * t;
      for (let j = 0; j <= sides; j++) {
        const k = i * (sides + 1) + j;
        p.fromBufferAttribute(pos, k).sub(centre).multiplyScalar(r).add(centre);
        pos.setXYZ(k, p.x, p.y, p.z);
        uv.setXY(k, j / sides + ou, t * length * 1.1 + ov);
      }
    }
    this.add(key, g);
  }

  /** Hoop or part-hoop lying in the XY plane before rotation. */
  ring(
    key: SolidKey,
    at: THREE.Vector3,
    radius: number,
    thickness: number,
    opts: { arc?: number; rot?: Rot; squash?: Rot } = {},
  ) {
    const arc = opts.arc ?? Math.PI * 2;
    const g = new THREE.TorusGeometry(radius, thickness, 8, Math.max(10, Math.round((arc / (Math.PI * 2)) * 30)), arc);
    if (opts.squash) {
      g.scale(opts.squash[0], opts.squash[1], opts.squash[2]);
      g.computeVertexNormals();
    }
    if (opts.rot) g.rotateX(opts.rot[0]).rotateY(opts.rot[1]).rotateZ(opts.rot[2]);
    g.translate(at.x, at.y, at.z);
    this.add(key, g);
  }

  /** Wheel or drum turned on one of the main axes. */
  drum(key: SolidKey, at: THREE.Vector3, axis: "x" | "z", radius: number, length: number) {
    const g = new THREE.CylinderGeometry(radius, radius, length, 18, 1);
    if (axis === "x") g.rotateZ(Math.PI / 2);
    else g.rotateX(Math.PI / 2);
    g.translate(at.x, at.y, at.z);
    this.add(key, g);
  }

  ball(key: SolidKey, at: THREE.Vector3, radius: number) {
    const g = new THREE.SphereGeometry(radius, 12, 8);
    g.translate(at.x, at.y, at.z);
    this.add(key, g);
  }

  /** Cord whipped round a joint. */
  lash(at: THREE.Vector3, along: THREE.Vector3, radius: number, width = 0.07) {
    const half = along.clone().normalize().multiplyScalar(width / 2);
    this.pole("lash", at.clone().sub(half), at.clone().add(half), radius, radius, 12);
  }

  build(parent: THREE.Object3D, mats: Materials, hulls: THREE.Mesh[]) {
    for (const [key, list] of this.parts) {
      const geometry = mergeGeometries(list, false);
      list.forEach((g) => g.dispose());
      if (!geometry) continue;
      const mesh = new THREE.Mesh(geometry, mats[key]);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      parent.add(mesh);
      // Cords are thin enough to be their own pen line.
      if (key === "rope") continue;
      const hull = new THREE.Mesh(geometry, mats.outline);
      mesh.add(hull);
      hulls.push(hull);
    }
  }
}

/* ───────────────────────────── Wing geometry ───────────────────────────── */

type Rib = { frame: "arm" | "hand"; base: THREE.Vector3; dir: THREE.Vector3; len: number; droop: number };

/** Where the wing hangs on the cabane, in the machine's frame. */
const HINGE = v3(0.42, 0.62, -0.15);
/** Wing frame: origin on the hinge axis, +X out along the span, +Z to the trailing edge. */
const SHOULDER = v3(0.05, 0, 0);
const ELBOW = v3(1.25, 0, -0.175);
const WRIST = v3(2.45, 0, -0.35);
const SPAR_DIR = WRIST.clone().sub(SHOULDER).normalize();
/** The wrist hinges across the spar so the hand can drop on the upstroke. */
const FOLD_AXIS = v3(-SPAR_DIR.z, 0, SPAR_DIR.x).normalize();
const EYE_TOP = ELBOW.clone().add(v3(0, 0.06, 0));
const EYE_BOTTOM = ELBOW.clone().add(v3(0, -0.06, 0));

const fan = (deg: number) => v3(Math.cos(deg * DEG), 0, Math.sin(deg * DEG));

/** Five cane fingers spreading from the wrist, leading edge first. */
const FINGERS = [
  { ang: -8, len: 2.55, droop: 0.26, r0: 0.036, r1: 0.015 },
  { ang: 16, len: 2.5, droop: 0.23, r0: 0.03, r1: 0.012 },
  { ang: 38, len: 2.3, droop: 0.2, r0: 0.028, r1: 0.012 },
  { ang: 60, len: 2.05, droop: 0.17, r0: 0.028, r1: 0.012 },
  { ang: 84, len: 1.85, droop: 0.14, r0: 0.028, r1: 0.012 },
];

const WING_RIBS: Rib[] = [
  ...FINGERS.map((f): Rib => ({ frame: "hand", base: v3(), dir: fan(f.ang), len: f.len, droop: f.droop })),
  { frame: "arm", base: ELBOW, dir: fan(84), len: 1.92, droop: 0.12 },
  { frame: "arm", base: v3(0.12, 0, -0.015), dir: fan(84), len: 1.6, droop: 0.07 },
];

const TAIL_RIBS: Rib[] = [40, 20, 0, -20, -40].map((a, i) => ({
  frame: "arm",
  base: v3(),
  dir: v3(Math.sin(a * DEG), 0, Math.cos(a * DEG)),
  len: [1.12, 1.28, 1.34, 1.28, 1.12][i],
  droop: 0.05,
}));

function ribPoint(rib: Rib, s: number, out: THREE.Vector3) {
  out.copy(rib.dir).multiplyScalar(rib.len * s).add(rib.base);
  out.y -= rib.droop * s * s;
  return out;
}

function ribCane(kit: Kit, rib: Rib, r0: number, r1: number) {
  const points: THREE.Vector3[] = [];
  for (let i = 0; i <= 5; i++) points.push(ribPoint(rib, i / 5, v3()));
  kit.tube("cane", points, r0, r1);
}

/**
 * Cloth stretched between neighbouring ribs. Each panel is a small grid whose
 * free edge is drawn in between the rib tips, and which fills or slackens with
 * the stroke. Rebuilt on the CPU every frame so it follows the folding hand.
 */
class Membrane {
  readonly geometry = new THREE.BufferGeometry();
  private position: THREE.BufferAttribute;
  private a = v3();
  private b = v3();
  private handUp = v3();

  constructor(
    private ribs: Rib[],
    private scallop: number,
    private ns = 10,
    private nt = 8,
  ) {
    const panels = ribs.length - 1;
    const row = nt + 1;
    const per = (ns + 1) * row;
    const count = panels * per;

    this.position = new THREE.BufferAttribute(new Float32Array(count * 3), 3);
    this.position.setUsage(THREE.DynamicDrawUsage);
    const edge = new Float32Array(count);
    const index: number[] = [];

    for (let p = 0; p < panels; p++) {
      for (let j = 0; j <= ns; j++) {
        for (let k = 0; k <= nt; k++) {
          const i = p * per + j * row + k;
          edge[i] = j / ns;
          if (j < ns && k < nt) index.push(i, i + 1, i + row, i + 1, i + row + 1, i + row);
        }
      }
    }

    this.geometry.setIndex(index);
    this.geometry.setAttribute("position", this.position);
    this.geometry.setAttribute("aEdge", new THREE.BufferAttribute(edge, 1));

    // Lay the weave out flat from the rest pose, so it does not swim as the wing moves.
    this.update(NO_TURN, 0);
    const uv = new Float32Array(count * 2);
    for (let i = 0; i < count; i++) {
      uv[i * 2] = this.position.getX(i) / 1.2;
      uv[i * 2 + 1] = this.position.getZ(i) / 1.2;
    }
    this.geometry.setAttribute("uv", new THREE.BufferAttribute(uv, 2));

    // The cloth moves every frame; one generous bound saves recomputing it for ray tests.
    this.geometry.computeBoundingSphere();
    if (this.geometry.boundingSphere) this.geometry.boundingSphere.radius *= 1.6;
  }

  private place(rib: Rib, s: number, hand: THREE.Quaternion, out: THREE.Vector3) {
    ribPoint(rib, s, out);
    if (rib.frame === "hand") out.applyQuaternion(hand).add(WRIST);
  }

  update(hand: THREE.Quaternion, billow: number) {
    const { ribs, ns, nt, a, b, handUp, position } = this;
    handUp.copy(UP).applyQuaternion(hand);
    let i = 0;
    for (let p = 0; p < ribs.length - 1; p++) {
      const ribA = ribs[p];
      const ribB = ribs[p + 1];
      const handA = ribA.frame === "hand" ? 1 : 0;
      const handB = ribB.frame === "hand" ? 1 : 0;
      for (let j = 0; j <= ns; j++) {
        const sn = j / ns;
        for (let k = 0; k <= nt; k++) {
          const t = k / nt;
          const s = sn * (1 - this.scallop * 4 * t * (1 - t));
          this.place(ribA, s, hand, a);
          this.place(ribB, s, hand, b);
          const lift = billow * a.distanceTo(b) * Math.sin(Math.PI * t) * (0.25 + 0.75 * sn);
          const h = handA + (handB - handA) * t;
          position.setXYZ(
            i++,
            a.x + (b.x - a.x) * t + lift * handUp.x * h,
            a.y + (b.y - a.y) * t + lift * (handUp.y * h + 1 - h),
            a.z + (b.z - a.z) * t + lift * handUp.z * h,
          );
        }
      }
    }
    position.needsUpdate = true;
    this.geometry.computeVertexNormals();
  }
}

function buildWing(mats: Materials, hulls: THREE.Mesh[], skin: Membrane) {
  const root = new THREE.Group();
  root.position.copy(HINGE);

  const arm = new Kit();
  const fork = v3(0.62, 0, -0.085);
  for (const z of [-0.22, 0.22]) {
    arm.ring("iron", v3(0, 0, z), 0.05, 0.014);
    arm.pole("wood", v3(0.03, 0, z), fork, 0.03, 0.026);
  }
  arm.pole("wood", SHOULDER, WRIST, 0.046, 0.036, 12);
  arm.lash(fork, SPAR_DIR, 0.056, 0.11);
  ribCane(arm, WING_RIBS[5], 0.024, 0.011);
  ribCane(arm, WING_RIBS[6], 0.022, 0.011);
  arm.lash(ELBOW, SPAR_DIR, 0.051, 0.09);
  arm.lash(WING_RIBS[6].base, SPAR_DIR, 0.054, 0.08);
  // Eyes for the hauling cords, above and below the elbow.
  arm.ring("iron", EYE_TOP, 0.026, 0.008, { rot: [0, Math.PI / 2, 0] });
  arm.ring("iron", EYE_BOTTOM, 0.026, 0.008, { rot: [0, Math.PI / 2, 0] });
  // Wrist: leather cuff over an iron pin.
  arm.pole(
    "leather",
    WRIST.clone().addScaledVector(SPAR_DIR, -0.16),
    WRIST.clone().addScaledVector(SPAR_DIR, -0.03),
    0.052,
    0.056,
    12,
  );
  arm.pole(
    "iron",
    WRIST.clone().addScaledVector(FOLD_AXIS, -0.1),
    WRIST.clone().addScaledVector(FOLD_AXIS, 0.1),
    0.014,
  );
  arm.build(root, mats, hulls);

  const hand = new THREE.Group();
  hand.position.copy(WRIST);
  root.add(hand);

  const fingers = new Kit();
  FINGERS.forEach((f, i) => {
    const rib = WING_RIBS[i];
    ribCane(fingers, rib, f.r0, f.r1);
    fingers.lash(ribPoint(rib, 0.085, v3()), rib.dir, f.r0 + 0.007, 0.06);
  });
  fingers.ball("leather", v3(), 0.066);
  fingers.build(hand, mats, hulls);

  const cloth = new THREE.Mesh(skin.geometry, mats.cloth);
  cloth.castShadow = true;
  cloth.receiveShadow = true;
  cloth.frustumCulled = false;
  root.add(cloth);

  return { root, hand, cloth };
}

/* ───────────────────────────── The machine ───────────────────────────── */

export type Anchor = {
  key: string;
  object: THREE.Object3D;
  local: THREE.Vector3;
  /** Screen direction the letter prefers to sit in (x right, y down). */
  lean: [number, number];
};

export function buildOrnithopter() {
  const mats = createMaterials();
  const root = new THREE.Group();
  const hulls: THREE.Mesh[] = [];

  /* Cradle, cabane, mast, keel and tail boom: one rigid frame. */
  const body = new Kit();
  const boomDir = v3(0, 0.17, 1.08).normalize();

  for (const sx of [-1, 1]) {
    body.box("wood", 0.07, 0.09, 2.86, v3(sx * 0.3, 0, 0.15));
    body.lash(v3(sx * 0.3, 0, -1.24), AXIS_Z, 0.062, 0.07);

    // Cabane posts carry the wing hinges above the pilot's back.
    for (const z of [-0.4, 0.1]) {
      body.pole("wood", v3(sx * 0.3, 0.03, z), v3(sx * 0.42, 0.62, z), 0.034, 0.03);
      body.lash(v3(sx * 0.42, 0.62, z), AXIS_X, 0.045, 0.07);
      body.lash(v3(sx * 0.3, 0, z), AXIS_Z, 0.062, 0.07);
    }
    body.pole("iron", v3(sx * 0.42, 0.62, -0.47), v3(sx * 0.42, 0.62, 0.17), 0.016);

    // Pulleys at the mast head and on the keel.
    body.drum("pine", v3(sx * 0.13, 1.5, -0.105), "z", 0.06, 0.03);
    body.pole("iron", v3(sx * 0.13, 1.5, -0.16), v3(sx * 0.13, 1.5, -0.08), 0.008);
    body.drum("pine", v3(sx * 0.1, -0.6, -0.105), "z", 0.055, 0.03);
    body.pole("iron", v3(sx * 0.1, -0.6, -0.16), v3(sx * 0.1, -0.6, -0.08), 0.008);

    body.pole("wood", v3(sx * 0.3, -0.04, -0.15), v3(0, -0.56, -0.15), 0.018);
    body.box("wood", 0.05, 0.2, 0.08, v3(sx * 0.3, 0.135, -0.85));
    body.pole("wood", v3(sx * 0.3, 0, 1.57), v3(0, 0.115, 2.25), 0.02);

    // Standing rigging: mast head to windlass, and stays to the cradle ends.
    body.pole("rope", v3(sx * 0.1, 1.46, -0.105), v3(sx * 0.06, 0.3, -0.85), 0.008, 0.008, 6);
    body.pole("rope", v3(0, 1.46, -0.15), v3(sx * 0.3, 0.05, -1.24), 0.006, 0.006, 6);
    body.pole("rope", v3(0, 1.46, -0.15), v3(sx * 0.3, 0.05, 1.55), 0.006, 0.006, 6);

    // Steering cords from the head yoke back to the tail.
    body.pole("rope", v3(sx * 0.345, 0.02, -1.22), v3(sx * 0.345, 0.03, 1.58), 0.006, 0.006, 6);
    body.pole("rope", v3(sx * 0.345, 0.03, 1.58), v3(sx * 0.05, 0.17, 2.62), 0.006, 0.006, 6);
  }

  for (const z of [-1.0, -0.15, 1.56]) body.box("wood", 0.67, 0.05, 0.07, v3(0, -0.012, z));
  for (let i = 0; i < 7; i++) {
    body.box("pine", 0.72, 0.022, 0.16, v3(0, 0.056, -0.52 + i * 0.235), [0, (rand() - 0.5) * 0.04, 0]);
  }
  body.box("pine", 0.72, 0.026, 0.34, v3(0, 0.058, -0.79));

  // Head yoke: a bent hoop round the pilot's head.
  body.ring("wood", v3(0, 0, -1.28), 0.3, 0.024, { arc: Math.PI, rot: [-Math.PI / 2, 0, 0] });

  for (const z of [-0.4, 0.1]) body.pole("wood", v3(-0.47, 0.62, z), v3(0.47, 0.62, z), 0.03);
  body.box("wood", 0.08, 0.06, 0.6, v3(0, 0.635, -0.15));
  body.pole("wood", v3(0, 0.64, -0.15), v3(0, 1.58, -0.15), 0.036, 0.028);
  body.lash(v3(0, 0.71, -0.15), UP, 0.047, 0.08);
  body.pole("wood", v3(-0.19, 1.5, -0.15), v3(0.19, 1.5, -0.15), 0.022);
  body.lash(v3(0, 1.5, -0.15), AXIS_X, 0.037, 0.07);

  body.pole("wood", v3(0, -0.03, -0.15), v3(0, -0.64, -0.15), 0.032, 0.026);
  body.pole("wood", v3(-0.15, -0.6, -0.15), v3(0.15, -0.6, -0.15), 0.02);

  body.pole("wood", v3(0, 0, 1.56), v3(0, 0.17, 2.64), 0.034, 0.026);
  body.lash(v3(0, 0.115, 2.25), boomDir, 0.041, 0.08);
  body.pole("rope", v3(0, 1.46, -0.15), v3(0, 0.19, 2.5), 0.006, 0.006, 6);

  body.pole("wood", v3(-0.38, -0.075, 0.95), v3(0.38, -0.075, 0.95), 0.022);
  // Girth strap over the small of the back.
  body.ring("leather", v3(0, 0.05, 0.42), 0.335, 0.011, { arc: Math.PI, squash: [1, 0.6, 4.5] });
  body.build(root, mats, hulls);

  /* Wings: one membrane, shared, because both sides beat together. */
  const skin = new Membrane(WING_RIBS, 0.14);
  const starboard = buildWing(mats, hulls, skin);
  const port = buildWing(mats, hulls, skin);
  const mirror = new THREE.Group();
  mirror.scale.x = -1;
  mirror.add(port.root);
  root.add(starboard.root, mirror);
  const wings = [starboard, port];

  /* Windlass under the pilot's hands. */
  const windlass = new THREE.Group();
  windlass.position.set(0, 0.235, -0.85);
  const reel = new Kit();
  reel.drum("pine", v3(), "x", 0.065, 0.46);
  reel.drum("lash", v3(), "x", 0.079, 0.2);
  reel.pole("iron", v3(-0.4, 0, 0), v3(0.4, 0, 0), 0.014);
  for (const sx of [-1, 1]) {
    reel.pole("iron", v3(sx * 0.4, 0, 0), v3(sx * 0.4, sx * 0.15, 0), 0.013);
    reel.pole("pine", v3(sx * 0.39, sx * 0.15, 0), v3(sx * 0.53, sx * 0.15, 0), 0.021);
  }
  reel.build(windlass, mats, hulls);
  root.add(windlass);

  /* Pedals at the feet, rocking in turn. */
  const pedals = [-1, 1].map((sx) => {
    const pedal = new THREE.Group();
    pedal.position.set(sx * 0.16, -0.075, 0.95);
    const kit = new Kit();
    kit.box("wood", 0.11, 0.024, 0.58, v3(0, 0.034, 0.27));
    kit.ring("leather", v3(0, 0.046, 0.4), 0.064, 0.01, { arc: Math.PI, squash: [1, 1.15, 3.2] });
    kit.ring("iron", v3(0, 0.005, 0.52), 0.022, 0.007, { rot: [0, Math.PI / 2, 0] });
    kit.build(pedal, mats, hulls);
    root.add(pedal);
    return pedal;
  });
  const PEDAL_EYE = v3(0, -0.015, 0.52);

  /* Tail: a fan on the end of the boom. */
  const tail = new THREE.Group();
  tail.position.set(0, 0.17, 2.64);
  const tailKit = new Kit();
  TAIL_RIBS.forEach((rib) => {
    ribCane(tailKit, rib, 0.02, 0.009);
    tailKit.lash(ribPoint(rib, 0.1, v3()), rib.dir, 0.026, 0.05);
  });
  tailKit.ball("leather", v3(), 0.058);
  tailKit.build(tail, mats, hulls);
  const tailSkin = new Membrane(TAIL_RIBS, 0.13, 8, 6);
  tailSkin.update(NO_TURN, 0.08);
  const tailCloth = new THREE.Mesh(tailSkin.geometry, mats.cloth);
  tailCloth.castShadow = true;
  tailCloth.receiveShadow = true;
  tail.add(tailCloth);
  root.add(tail);

  /* Running cords: re-strung every frame between moving points. */
  const cordGeometry = new THREE.CylinderGeometry(0.009, 0.009, 1, 6, 1, true);
  const cords = Array.from({ length: 6 }, () => {
    const cord = new THREE.Mesh(cordGeometry, mats.rope);
    cord.castShadow = true;
    cord.frustumCulled = false;
    root.add(cord);
    return cord;
  });
  const from = v3();
  const to = v3();
  const dir = v3();
  const string = (cord: THREE.Mesh) => {
    dir.copy(to).sub(from);
    const length = dir.length();
    cord.position.copy(from).add(to).multiplyScalar(0.5);
    cord.scale.set(1, length, 1);
    cord.quaternion.setFromUnitVectors(UP, dir.divideScalar(length));
  };

  const handTurn = new THREE.Quaternion();

  /**
   * @param phase position in the wing beat, radians. sin(phase) = 1 is the top of the stroke.
   * @param drive 0 at rest, 1 in full flight; fades the effects that come from moving air.
   */
  function update(phase: number, drive: number) {
    const s = Math.sin(phase);
    const c = Math.cos(phase);

    const flap = 0.13 + 0.42 * s;
    // The hand lags the arm: it drops through the upstroke and locks flat coming down.
    const fold = -0.6 * (0.5 + 0.5 * Math.cos(phase - 0.35));
    handTurn.setFromAxisAngle(FOLD_AXIS, fold);
    for (const wing of wings) {
      wing.root.rotation.z = flap;
      wing.hand.quaternion.copy(handTurn);
      wing.root.updateMatrix();
    }
    // Cloth fills on the downstroke and goes slack on the way up.
    skin.update(handTurn, 0.055 - 0.07 * c * drive);

    windlass.rotation.x = phase;
    pedals[0].rotation.x = 0.2 * s;
    pedals[1].rotation.x = -0.2 * s;
    pedals.forEach((pedal) => pedal.updateMatrix());
    tail.rotation.x = 0.07 * Math.sin(phase + 1.1) * drive;

    // The body rides the beat: lowest as the wings bite hardest.
    root.position.y = 0.09 * c * drive;
    root.rotation.x = 0.022 * s * drive;

    for (let side = 0; side < 2; side++) {
      const sx = side === 0 ? 1 : -1;
      const matrix = wings[side].root.matrix;

      from.copy(EYE_TOP).applyMatrix4(matrix);
      from.x *= sx;
      to.set(sx * 0.14, 1.555, -0.105);
      string(cords[side * 3]);

      from.copy(EYE_BOTTOM).applyMatrix4(matrix);
      from.x *= sx;
      to.set(sx * 0.115, -0.645, -0.105);
      string(cords[side * 3 + 1]);

      from.set(sx * 0.1, -0.655, -0.105);
      to.copy(PEDAL_EYE).applyMatrix4(pedals[side === 0 ? 1 : 0].matrix);
      string(cords[side * 3 + 2]);
    }
  }

  function setInk(ink: number) {
    inkUniforms.uInk.value = ink;
    const show = ink > 0.01;
    if (hulls[0].visible !== show) hulls.forEach((hull) => (hull.visible = show));
    // As a drawing the cloth is a wash you can see the ribs through; built, it is solid.
    mats.cloth.depthWrite = ink < 0.5;
  }

  const anchors: Anchor[] = [
    { key: "a", object: port.hand, local: ribPoint(WING_RIBS[1], 0.62, v3()), lean: [0, -1] },
    { key: "b", object: starboard.root, local: WRIST.clone(), lean: [0, -1] },
    { key: "c", object: root, local: v3(0.3, 0.25, -0.85), lean: [-1, -0.3] },
    { key: "d", object: pedals[0], local: v3(0, 0, 0.56), lean: [0.2, 1] },
    { key: "e", object: tail, local: v3(0, -0.04, 1.3), lean: [0.6, -0.8] },
    { key: "f", object: root, local: v3(0, 0, -1.58), lean: [-0.5, 0.85] },
  ];

  function dispose() {
    root.traverse((object) => {
      if (object instanceof THREE.Mesh) object.geometry.dispose();
    });
    mats.dispose();
  }

  update(0, 0);
  setInk(inkUniforms.uInk.value);

  /** The big occluders: used to tell when a marked part is hidden behind cloth. */
  const cloths = [starboard.cloth, port.cloth, tailCloth];

  return { root, update, setInk, anchors, cloths, dispose };
}

export type Ornithopter = ReturnType<typeof buildOrnithopter>;
