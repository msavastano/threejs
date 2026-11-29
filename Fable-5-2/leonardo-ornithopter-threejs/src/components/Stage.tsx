import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { inkUniforms } from "../three/ink";
import { buildOrnithopter } from "../three/ornithopter";

type Props = {
  /** 1 = pen drawing on the sheet, 0 = the built machine. */
  ink: number;
  playing: boolean;
  /** Key of the part to pick out, if any. */
  active: string | null;
  labels: string[];
};

const DEG = Math.PI / 180;
const FOV = 30;
const ELEVATION = 21 * DEG;
const TARGET = new THREE.Vector3(0, 0.75, 0.55);
const RIM_DIR = new THREE.Vector3(0.75, 0.2, -0.62).normalize();
const BEATS_PER_SECOND = 0.42;
/** Wings raised in a shallow V with the hand just starting to drop. */
const REST_PHASE = 2.6;

/** Fits the machine into the part of the sheet the text leaves free. */
function framing(w: number, h: number) {
  const wide = w >= 1024;
  const short = h < 560;
  // Room the text takes: a column on the left when wide, bands above and below when stacked.
  const left = wide ? 400 : 0;
  const top = wide || short ? 0 : 150;
  const bottom = wide ? 130 : short ? 112 : 250;
  const zoneW = w - left;
  const zoneH = Math.max(160, h - top - bottom);
  const landscape = zoneW > zoneH * 1.2;
  const pxPerMetre = Math.min(zoneW / (landscape ? 11.5 : 7.4), zoneH / (landscape ? 6.2 : 5.6));
  return {
    distance: THREE.MathUtils.clamp(h / pxPerMetre / (2 * Math.tan((FOV * DEG) / 2)), 8, 60),
    // Narrow screens see it more from the side, so the span is foreshortened.
    azimuth: (landscape ? -145 : -118) * DEG,
    shiftX: wide ? 172 : short ? 95 : 0,
    shiftY: wide ? 14 : short ? 42 : 24,
  };
}

export default function Stage({ ink, playing, active, labels }: Props) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const inkRef = useRef(ink);
  const playRef = useRef(playing);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    inkRef.current = ink;
  }, [ink]);

  useEffect(() => {
    playRef.current = playing;
  }, [playing]);

  useEffect(() => {
    const wrap = wrapRef.current;
    const canvas = canvasRef.current;
    const svg = svgRef.current;
    if (!wrap || !canvas || !svg) return;

    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
    } catch {
      setFailed(true);
      return;
    }
    renderer.setClearColor(0x000000, 0);
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(FOV, 1, 0.5, 140);
    const model = buildOrnithopter();
    scene.add(model.root);

    // Light is fixed to the viewer, not the world: it always falls from the
    // upper left, the way the sheet is drawn, however the machine is turned.
    const sky = new THREE.HemisphereLight(0xfff6e8, 0x9b7c58, 1.0);
    const key = new THREE.DirectionalLight(0xfff2de, 3);
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    key.shadow.bias = -0.0006;
    key.shadow.normalBias = 0.025;
    const shade = key.shadow.camera;
    shade.left = shade.bottom = -7.5;
    shade.right = shade.top = 7.5;
    shade.near = 2;
    shade.far = 42;
    key.target.position.copy(TARGET);
    const rim = new THREE.DirectionalLight(0xffe6c8, 0.7);
    rim.target.position.copy(TARGET);
    scene.add(sky, key, key.target, rim, rim.target);

    const controls = new OrbitControls(camera, canvas);
    controls.target.copy(TARGET);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.enablePan = false;
    controls.rotateSpeed = 0.7;
    controls.zoomSpeed = 0.7;
    controls.minDistance = 5;
    controls.maxDistance = 60;
    controls.minPolarAngle = 0.25;
    controls.maxPolarAngle = 2.05;
    controls.autoRotate = !still;
    controls.autoRotateSpeed = 0.5;

    let touched = false;
    const onStart = () => {
      touched = true;
      controls.autoRotate = false;
    };
    controls.addEventListener("start", onStart);

    const tmp = new THREE.Vector3();
    const orbit = new THREE.Spherical();
    const onKey = (event: KeyboardEvent) => {
      let turn = 0;
      let tilt = 0;
      let zoom = 1;
      if (event.key === "ArrowLeft") turn = -0.14;
      else if (event.key === "ArrowRight") turn = 0.14;
      else if (event.key === "ArrowUp") tilt = -0.12;
      else if (event.key === "ArrowDown") tilt = 0.12;
      else if (event.key === "+" || event.key === "=") zoom = 0.88;
      else if (event.key === "-" || event.key === "_") zoom = 1 / 0.88;
      else return;
      event.preventDefault();
      onStart();
      orbit.setFromVector3(tmp.copy(camera.position).sub(controls.target));
      orbit.theta += turn;
      orbit.phi = THREE.MathUtils.clamp(orbit.phi + tilt, controls.minPolarAngle, controls.maxPolarAngle);
      orbit.radius = THREE.MathUtils.clamp(orbit.radius * zoom, controls.minDistance, controls.maxDistance);
      camera.position.setFromSpherical(orbit).add(controls.target);
    };
    canvas.addEventListener("keydown", onKey);

    let width = 0;
    let height = 0;
    const resize = () => {
      const w = wrap.clientWidth;
      const h = wrap.clientHeight;
      if (!w || !h) return;
      const first = width === 0;
      width = w;
      height = h;

      // Sharp lines matter here, but cap the pixel count so very large screens stay smooth.
      const dpr = Math.max(1, Math.min(window.devicePixelRatio || 1, 2, Math.sqrt(5.5e6 / (w * h))));
      renderer.setPixelRatio(dpr);
      renderer.setSize(w, h, false);
      inkUniforms.uDpr.value = dpr;
      inkUniforms.uRes.value.set(w * dpr, h * dpr);

      const frame = framing(w, h);
      camera.aspect = w / h;
      camera.setViewOffset(w, h, -frame.shiftX, frame.shiftY, w, h);

      if (first) {
        camera.position.set(
          TARGET.x + frame.distance * Math.sin(frame.azimuth) * Math.cos(ELEVATION),
          TARGET.y + frame.distance * Math.sin(ELEVATION),
          TARGET.z + frame.distance * Math.cos(frame.azimuth) * Math.cos(ELEVATION),
        );
      } else if (!touched) {
        // Keep the angle the slow turn has reached; only refit the distance.
        tmp.copy(camera.position).sub(TARGET).setLength(frame.distance);
        camera.position.copy(TARGET).add(tmp);
      }
    };
    const observer = new ResizeObserver(resize);
    observer.observe(wrap);
    resize();

    // Letter marks: projected from points on the machine, updated without React.
    const marks = model.anchors.flatMap((anchor) => {
      const g = svg.querySelector(`[data-mark="${anchor.key}"]`);
      const line = g?.querySelector(".mark-line");
      const dot = g?.querySelector(".mark-dot");
      const ring = g?.querySelector(".mark-ring");
      const letter = g?.querySelector(".mark-letter");
      return g instanceof SVGGElement && line && dot && ring && letter
        ? [{ anchor, group: g, line, dot, ring, letter, hidden: 0 }]
        : [];
    });
    const sight = new THREE.Raycaster();
    const toPoint = new THREE.Vector3();
    const centre = new THREE.Vector3();
    const point = new THREE.Vector3();
    const annotate = (inkNow: number) => {
      centre.copy(TARGET).project(camera);
      const cx = (centre.x * 0.5 + 0.5) * width;
      const cy = (-centre.y * 0.5 + 0.5) * height;
      for (const mark of marks) {
        point.copy(mark.anchor.local);
        mark.anchor.object.localToWorld(point);

        // A drawing can show a part through the wing; the built machine cannot.
        // So a mark fades when solid cloth comes between it and the eye.
        toPoint.copy(point).sub(camera.position);
        const reach = toPoint.length();
        sight.set(camera.position, toPoint.divideScalar(reach));
        sight.far = reach - 0.12;
        const covered = sight.intersectObjects(model.cloths, false).length > 0 ? 1 : 0;
        mark.hidden += (covered - mark.hidden) * 0.14;
        mark.group.style.opacity = (1 - mark.hidden * (1 - inkNow) * 0.8).toFixed(3);

        point.project(camera);
        const x = (point.x * 0.5 + 0.5) * width;
        const y = (-point.y * 0.5 + 0.5) * height;

        // Lean away from the middle of the drawing; near the middle, use the mark's own preference.
        let dx = x - cx;
        let dy = y - cy;
        const away = Math.hypot(dx, dy) || 1;
        const pull = Math.min(1, away / 160) * 0.7;
        dx = (dx / away) * pull + mark.anchor.lean[0];
        dy = (dy / away) * pull + mark.anchor.lean[1];
        const norm = Math.hypot(dx, dy) || 1;
        dx /= norm;
        dy /= norm;

        const tx = THREE.MathUtils.clamp(x + dx * 44, 18, width - 18);
        const ty = THREE.MathUtils.clamp(y + dy * 44, 18, height - 18);
        mark.line.setAttribute("x1", (x + dx * 5).toFixed(1));
        mark.line.setAttribute("y1", (y + dy * 5).toFixed(1));
        mark.line.setAttribute("x2", (x + dx * 30).toFixed(1));
        mark.line.setAttribute("y2", (y + dy * 30).toFixed(1));
        mark.dot.setAttribute("cx", x.toFixed(1));
        mark.dot.setAttribute("cy", y.toFixed(1));
        mark.ring.setAttribute("cx", tx.toFixed(1));
        mark.ring.setAttribute("cy", ty.toFixed(1));
        mark.letter.setAttribute("x", tx.toFixed(1));
        mark.letter.setAttribute("y", ty.toFixed(1));
      }
    };

    // Built, the machine leaves the sheet: its shadow parts from it, down and to the right.
    let lifted = -1;
    const castOnSheet = (inkNow: number) => {
      const lift = 1 - inkNow;
      if (Math.abs(lift - lifted) < 0.004) return;
      lifted = lift;
      canvas.style.filter =
        lift < 0.01
          ? "none"
          : `drop-shadow(${(8 + 22 * lift).toFixed(1)}px ${(12 + 34 * lift).toFixed(1)}px ${(5 + 19 * lift).toFixed(1)}px rgba(58,36,14,${(0.38 * lift).toFixed(3)}))`;
    };

    const clock = new THREE.Clock();
    let phase = still ? REST_PHASE : 0.9;
    let drive = 0;
    let inkNow = inkRef.current;
    let shown = false;
    let raf = 0;

    const tick = () => {
      raf = requestAnimationFrame(tick);
      const dt = Math.min(clock.getDelta(), 0.05);

      drive += ((playRef.current ? 1 : 0) - drive) * (1 - Math.exp(-dt * 4));
      phase += dt * drive * BEATS_PER_SECOND * Math.PI * 2;
      model.update(phase, drive);

      const inkGoal = inkRef.current;
      inkNow = still ? inkGoal : inkNow + (inkGoal - inkNow) * (1 - Math.exp(-dt * 10));
      if (Math.abs(inkGoal - inkNow) < 0.002) inkNow = inkGoal;
      model.setInk(inkNow);
      castOnSheet(inkNow);

      controls.update();
      key.position.copy(TARGET).addScaledVector(tmp.copy(inkUniforms.uKeyDirView.value).applyQuaternion(camera.quaternion), 20);
      rim.position.copy(TARGET).addScaledVector(tmp.copy(RIM_DIR).applyQuaternion(camera.quaternion), 20);

      renderer.render(scene, camera);
      annotate(inkNow);

      if (!shown) {
        shown = true;
        if (!still) {
          canvas.classList.add("is-entering");
          canvas.addEventListener("animationend", () => canvas.classList.remove("is-entering"), { once: true });
        }
        canvas.style.opacity = "1";
        svg.style.opacity = "1";
      }
    };
    tick();

    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
      canvas.removeEventListener("keydown", onKey);
      controls.removeEventListener("start", onStart);
      controls.dispose();
      model.dispose();
      renderer.dispose();
      canvas.style.filter = "none";
      canvas.classList.remove("is-entering");
    };
  }, []);

  return (
    <div ref={wrapRef} className="absolute inset-0">
      <canvas
        ref={canvasRef}
        tabIndex={0}
        role="img"
        aria-label="Three-dimensional model of Leonardo da Vinci's ornithopter with its wings beating. Drag or use the arrow keys to turn it; scroll, pinch, or press plus and minus to zoom."
        className="stage-canvas block h-full w-full touch-none"
      />
      <svg ref={svgRef} aria-hidden="true" className="stage-marks pointer-events-none absolute inset-0 h-full w-full">
        {labels.map((label) => (
          <g key={label} data-mark={label} className={label === active ? "mark is-active" : "mark"}>
            <line className="mark-line" />
            <circle className="mark-dot" r={1.9} />
            <circle className="mark-ring" r={14} />
            <text className="mark-letter" textAnchor="middle" dominantBaseline="central">
              {label}
            </text>
          </g>
        ))}
      </svg>
      {failed && (
        <p className="absolute left-1/2 top-1/2 w-[min(26rem,calc(100%-2.5rem))] -translate-x-1/2 -translate-y-1/2 text-center text-lg leading-snug text-ink">
          The model is drawn with WebGL, which this browser hasn’t made available. Turning on hardware acceleration, or
          opening the page in another browser, should bring it up.
        </p>
      )}
    </div>
  );
}
