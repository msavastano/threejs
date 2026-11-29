import * as THREE from "three";

/** Small seeded PRNG so the model and its textures come out the same every load. */
export function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

type Draw = (g: CanvasRenderingContext2D, w: number, h: number) => void;

function canvasTexture(w: number, h: number, draw: Draw) {
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const g = canvas.getContext("2d");
  if (g) draw(g, w, h);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  texture.anisotropy = 8;
  return texture;
}

/** Pale straight grain running along V. Tinted per timber by the material colour. */
export function woodTexture() {
  const rnd = mulberry32(7);
  return canvasTexture(256, 512, (g, w, h) => {
    g.fillStyle = "#efe6d8";
    g.fillRect(0, 0, w, h);

    for (let i = 0; i < 26; i++) {
      g.fillStyle = `rgba(120,80,40,${0.04 + rnd() * 0.08})`;
      g.fillRect(rnd() * w, 0, 6 + rnd() * 26, h);
    }

    for (let i = 0; i < 240; i++) {
      const x0 = rnd() * w;
      const sway = 1 + rnd() * 5;
      const waves = 1 + Math.floor(rnd() * 3);
      const phase = rnd() * Math.PI * 2;
      g.strokeStyle = `rgba(70,40,18,${0.06 + rnd() * 0.22})`;
      g.lineWidth = 0.5 + rnd() * 1.4;
      g.beginPath();
      for (let y = 0; y <= h; y += 16) {
        const x = x0 + Math.sin((y / h) * Math.PI * 2 * waves + phase) * sway;
        if (y === 0) g.moveTo(x, y);
        else g.lineTo(x, y);
      }
      g.stroke();
    }

    for (let i = 0; i < 500; i++) {
      g.fillStyle = `rgba(50,28,10,${0.05 + rnd() * 0.12})`;
      g.fillRect(rnd() * w, rnd() * h, 1, 3 + rnd() * 9);
    }
  });
}

/** Plain-weave cloth: uneven dye, slubs in the thread, and two sewn seams per tile. */
export function clothTexture() {
  const rnd = mulberry32(23);
  return canvasTexture(512, 512, (g, w, h) => {
    g.fillStyle = "#f6f0e2";
    g.fillRect(0, 0, w, h);

    for (let i = 0; i < 44; i++) {
      const x = rnd() * w;
      const y = rnd() * h;
      const r = 40 + rnd() * 110;
      const strength = 0.03 + rnd() * 0.06;
      for (const ox of [-w, 0, w]) {
        for (const oy of [-h, 0, h]) {
          const blot = g.createRadialGradient(x + ox, y + oy, 0, x + ox, y + oy, r);
          blot.addColorStop(0, `rgba(150,118,68,${strength})`);
          blot.addColorStop(1, "rgba(150,118,68,0)");
          g.fillStyle = blot;
          g.fillRect(x + ox - r, y + oy - r, r * 2, r * 2);
        }
      }
    }

    for (let y = 0; y < h; y += 2) {
      g.fillStyle = `rgba(95,72,40,${0.05 + rnd() * 0.1})`;
      g.fillRect(0, y, w, 1);
    }
    for (let x = 0; x < w; x += 2) {
      g.fillStyle = `rgba(95,72,40,${0.05 + rnd() * 0.1})`;
      g.fillRect(x, 0, 1, h);
    }

    for (let i = 0; i < 260; i++) {
      g.fillStyle = `rgba(80,58,30,${0.08 + rnd() * 0.12})`;
      const long = 6 + rnd() * 26;
      if (rnd() > 0.5) g.fillRect(rnd() * w, rnd() * h, long, 1);
      else g.fillRect(rnd() * w, rnd() * h, 1, long);
    }

    for (const y of [6, h / 2 + 6]) {
      g.fillStyle = "rgba(90,62,30,0.07)";
      g.fillRect(0, y - 5, w, 10);
      g.strokeStyle = "rgba(84,56,26,0.42)";
      g.lineWidth = 1.5;
      g.setLineDash([7, 5]);
      g.beginPath();
      g.moveTo(0, y);
      g.lineTo(w, y);
      g.stroke();
      g.setLineDash([]);
    }
  });
}

/** Laid hemp: diagonal strands that tile in both directions. */
export function ropeTexture() {
  return canvasTexture(32, 32, (g, w, h) => {
    g.fillStyle = "#efe4c8";
    g.fillRect(0, 0, w, h);
    g.strokeStyle = "rgba(84,58,26,0.55)";
    g.lineWidth = 2.6;
    for (let i = -4; i < 8; i++) {
      g.beginPath();
      g.moveTo(i * 8, 0);
      g.lineTo(i * 8 + w, h);
      g.stroke();
    }
  });
}
