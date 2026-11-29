import * as THREE from "three";
import { clothTexture, ropeTexture, woodTexture } from "./textures";

/**
 * Every material renders two ways and blends between them with `uInk`:
 *   0 = the built machine (lit timber, cane, silk)
 *   1 = pen and ink on the sheet (outline, hatching, a little wash)
 *
 * In ink mode a fragment writes only its ink coverage as alpha, so the paper
 * behind the canvas shows through wherever the pen did not touch.
 */
export const inkUniforms = {
  uInk: { value: 1 },
  uDpr: { value: 1 },
  uRes: { value: new THREE.Vector2(1, 1) },
  /** Display-space sRGB: iron-gall ink that has aged to brown. */
  uInkColor: { value: new THREE.Vector3(0.235, 0.158, 0.09) },
  uInkGain: { value: 1.1 },
  /** Direction towards the key light in view space. Upper left, as drawn. */
  uKeyDirView: { value: new THREE.Vector3(-0.56, 0.72, 0.41).normalize() },
};

const FRAG_PARS = /* glsl */ `
uniform float uInk;
uniform float uDpr;
uniform float uInkGain;
uniform vec3 uInkColor;
uniform vec3 uKeyDirView;
uniform float uWash;
uniform float uToneBias;
#ifdef INK_CLOTH
varying float vInkEdge;
#endif

float inkHash(float n) { return fract(sin(n * 127.1) * 43758.5453); }
float inkHash2(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float inkNoise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(inkHash2(i), inkHash2(i + vec2(1.0, 0.0)), f.x),
    mix(inkHash2(i + vec2(0.0, 1.0)), inkHash2(i + vec2(1.0, 1.0)), f.x),
    f.y
  );
}

// One family of parallel pen strokes. Each stroke has its own threshold so
// strokes arrive one at a time as the tone darkens, and the pen lifts now and
// then so they read as separate marks rather than a printed screen.
float inkStrokes(vec2 p, float ang, float spacing, float amount, float seed) {
  vec2 d = vec2(cos(ang), sin(ang));
  vec2 n = vec2(-d.y, d.x);
  float u = dot(p, n) / spacing + seed * 17.0;
  float v = dot(p, d);
  u += (inkNoise(p * 0.03) - 0.5) * 0.55;
  float id = floor(u);
  float r = inkHash(id + seed * 7.3);
  float on = smoothstep(r * 0.55, r * 0.55 + 0.45, amount);
  float lift = inkNoise(vec2(v * 0.02 + r * 40.0, id * 3.1));
  on *= smoothstep(0.2, 0.36, lift + amount * 0.3);
  float w = mix(0.28, 0.6, on) * (0.75 + 0.5 * r);
  float dist = abs(fract(u) - 0.5) * spacing;
  return on * (1.0 - smoothstep(w - 0.55, w + 0.55, dist));
}

// Leonardo drew with his left hand, so his shading falls from upper left to
// lower right. Screen space has y up, hence the negative angle.
float inkHatch(vec2 p, float dark) {
  const float A = -0.92;
  float h = inkStrokes(p, A, 4.6, smoothstep(0.25, 0.7, dark), 0.0);
  h = max(h, inkStrokes(p, A + 0.03, 4.6, smoothstep(0.6, 0.95, dark), 0.5));
  h = max(h, 0.8 * inkStrokes(p, A - 0.5, 4.2, smoothstep(0.86, 1.0, dark), 1.3));
  return h;
}
`;

const FRAG_NORMAL = /* glsl */ `
float inkBack = 0.0;
#ifdef INK_CLOTH
// Thin cloth passes light: a face turned away from the lamp is lit from behind.
if (dot(normal, uKeyDirView) < 0.0) {
  normal = -normal;
  inkBack = 1.0;
}
#endif
`;

const FRAG_HEM = /* glsl */ `
#ifdef INK_CLOTH
diffuseColor.rgb *= mix(1.0, 0.68, smoothstep(0.972, 0.99, vInkEdge));
#endif
`;

const FRAG_LIGHT = /* glsl */ `
// Direct light with the surface colour divided back out: pure tone for the pen.
float inkLight = dot(reflectedLight.directDiffuse, vec3(0.3333)) / max(dot(material.diffuseColor, vec3(0.3333)), 0.0001);
#ifdef INK_CLOTH
reflectedLight.directDiffuse *= mix(vec3(1.0), vec3(0.82, 0.67, 0.5), inkBack);
#endif
`;

const FRAG_OUT = /* glsl */ `
{
  vec2 inkP = gl_FragCoord.xy / uDpr;
  float inkTone = clamp(inkLight * uInkGain, 0.0, 1.0);
  inkTone = mix(inkTone, inkTone * 0.55, inkBack);
  float inkDark = clamp(1.0 - inkTone - uToneBias, 0.0, 1.0);
  float inkH = inkHatch(inkP, inkDark) * 0.72;
  float inkW = uWash * (0.25 + 0.75 * inkDark);
  float inkA = inkH + inkW * (1.0 - inkH);
  #ifdef INK_CLOTH
  float inkE = (1.0 - vInkEdge) / max(fwidth(vInkEdge), 0.00001);
  inkA = max(inkA, (1.0 - smoothstep(1.1 * uDpr, 2.3 * uDpr, inkE)) * 0.85);
  #endif
  inkA = clamp(inkA, 0.0, 1.0);
  gl_FragColor = mix(vec4(gl_FragColor.rgb, 1.0), vec4(uInkColor * inkA, inkA), uInk);
}
`;

/** Teaches a standard material to draw itself in ink. */
function inked(material: THREE.MeshStandardMaterial, wash: number, toneBias = 0, cloth = false) {
  if (cloth) {
    // three sets `defines` on standard materials at runtime; the typings omit it.
    const withDefines = material as THREE.MeshStandardMaterial & { defines?: Record<string, string> };
    withDefines.defines = { ...(withDefines.defines ?? {}), INK_CLOTH: "" };
  }

  material.onBeforeCompile = (shader) => {
    shader.uniforms.uInk = inkUniforms.uInk;
    shader.uniforms.uDpr = inkUniforms.uDpr;
    shader.uniforms.uInkGain = inkUniforms.uInkGain;
    shader.uniforms.uInkColor = inkUniforms.uInkColor;
    shader.uniforms.uKeyDirView = inkUniforms.uKeyDirView;
    shader.uniforms.uWash = { value: wash };
    shader.uniforms.uToneBias = { value: toneBias };

    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        "#include <common>\n#ifdef INK_CLOTH\nattribute float aEdge;\nvarying float vInkEdge;\n#endif",
      )
      .replace("#include <begin_vertex>", "#include <begin_vertex>\n#ifdef INK_CLOTH\nvInkEdge = aEdge;\n#endif");

    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", `#include <common>\n${FRAG_PARS}`)
      .replace("#include <map_fragment>", `#include <map_fragment>\n${FRAG_HEM}`)
      .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>\n${FRAG_NORMAL}`)
      .replace("#include <lights_fragment_end>", `#include <lights_fragment_end>\n${FRAG_LIGHT}`)
      .replace("#include <dithering_fragment>", FRAG_OUT);
  };

  return material;
}

/**
 * The pen outline: the same geometry drawn inside-out and pushed outward by a
 * fixed number of pixels, so only a rim shows. The width varies a little from
 * one end of each timber to the other, like pressure on a quill.
 */
function outlineMaterial(width: number) {
  return new THREE.ShaderMaterial({
    side: THREE.BackSide,
    uniforms: {
      uInk: inkUniforms.uInk,
      uDpr: inkUniforms.uDpr,
      uRes: inkUniforms.uRes,
      uInkColor: inkUniforms.uInkColor,
      uWidth: { value: width },
    },
    vertexShader: /* glsl */ `
      uniform float uInk;
      uniform float uDpr;
      uniform vec2 uRes;
      uniform float uWidth;
      void main() {
        vec4 clip = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        vec3 n = normalize(normalMatrix * normal);
        float l = length(n.xy);
        vec2 dir = l > 0.0001 ? n.xy / l : vec2(0.0);
        float pressure = 0.72 + 0.56 * fract(sin(dot(position, vec3(12.9898, 78.233, 37.719))) * 43758.5453);
        float w = uWidth * uDpr * pressure * smoothstep(0.0, 0.55, uInk);
        clip.xy += dir * w * 2.0 / uRes * clip.w;
        gl_Position = clip;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform vec3 uInkColor;
      uniform float uInk;
      void main() {
        float a = 0.92 * smoothstep(0.0, 0.4, uInk);
        gl_FragColor = vec4(uInkColor * a, a);
      }
    `,
  });
}

export type SolidKey = "wood" | "pine" | "cane" | "iron" | "rope" | "lash" | "leather";

export type Materials = Record<SolidKey, THREE.MeshStandardMaterial> & {
  cloth: THREE.MeshStandardMaterial;
  outline: THREE.ShaderMaterial;
  dispose: () => void;
};

export function createMaterials(): Materials {
  const grain = woodTexture();
  const weave = clothTexture();
  const twist = ropeTexture();
  twist.repeat.set(1, 18);

  const solid = (params: THREE.MeshStandardMaterialParameters, wash: number, toneBias = 0) =>
    inked(new THREE.MeshStandardMaterial(params), wash, toneBias);

  const materials = {
    wood: solid({ color: 0x7d5430, map: grain, roughness: 0.72 }, 0.15, 0.12),
    pine: solid({ color: 0xc99c64, map: grain, roughness: 0.8 }, 0.09, 0.12),
    cane: solid({ color: 0xdab678, map: grain, roughness: 0.55 }, 0.07, 0.12),
    iron: solid({ color: 0x35312d, roughness: 0.42, metalness: 0.55 }, 0.5),
    rope: solid({ color: 0xcdb384, map: twist, roughness: 0.95 }, 0.8),
    lash: solid({ color: 0xbfa372, map: twist, roughness: 0.95 }, 0.3, 0.1),
    leather: solid({ color: 0x6d3d22, roughness: 0.6 }, 0.32),
    cloth: inked(
      new THREE.MeshStandardMaterial({
        color: 0xeee4ce,
        map: weave,
        roughness: 0.92,
        side: THREE.DoubleSide,
        transparent: true,
        premultipliedAlpha: true,
      }),
      0.2,
      0.3,
      true,
    ),
    outline: outlineMaterial(1.15),
  };

  return {
    ...materials,
    dispose: () => {
      grain.dispose();
      weave.dispose();
      twist.dispose();
      Object.values(materials).forEach((m) => m.dispose());
    },
  };
}
