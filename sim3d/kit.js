// Parallel Earth 3D kit: places, people, events and cameras for "What if" simulations.
// One clip = buildWorld(spec) + frame(t). spec = {place, event, p0, p1, dur, cam, seed, target}
// p is the progress of the event across the whole video (0 = calm, ~0.15 = it starts, 0.85 = peak, >0.92 = aftermath).
import * as THREE from 'three';
import { EffectComposer } from './node_modules/three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from './node_modules/three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from './node_modules/three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { SMAAPass } from './node_modules/three/examples/jsm/postprocessing/SMAAPass.js';
import { OutputPass } from './node_modules/three/examples/jsm/postprocessing/OutputPass.js';
import { RoomEnvironment } from './node_modules/three/examples/jsm/environments/RoomEnvironment.js';
import { RoundedBoxGeometry } from './node_modules/three/examples/jsm/geometries/RoundedBoxGeometry.js';

export const PLACES = ['backyard', 'street', 'beach'];
export const EVENTS = ['gravity', 'vanish', 'flood', 'quake', 'meteor', 'darkness', 'freeze', 'heat', 'storm', 'moon', 'giant', 'shrink'];
export const CAMS = ['wide', 'hero', 'low', 'orbit', 'close'];

let W = 1080, H = 1920;
const ease = x => x < 0 ? 0 : x > 1 ? 1 : x * x * (3 - 2 * x);
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const lerp = (a, b, k) => a + (b - a) * k;

export function makeKit(spec, msaa = 4) {
  const SC = Math.min(1, Math.max(0.4, +(spec.scale || 1))); const WIDE = !!spec.wide; W = Math.round((WIDE ? 1920 : 1080) * SC / 2) * 2; H = Math.round((WIDE ? 1080 : 1920) * SC / 2) * 2;  // wide = 16:9 long-form
  // ---------------------------------------------------------------- renderer + scene
  const renderer = new THREE.WebGLRenderer({antialias: false, preserveDrawingBuffer: true});
  renderer.setPixelRatio(1); renderer.setSize(W, H);
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 0.95;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  document.body.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  { const pm = new THREE.PMREMGenerator(renderer); scene.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture; scene.environmentIntensity = 0.18; }
  scene.fog = new THREE.Fog(0xbfe3ff, 45, 160);
  const camera = new THREE.PerspectiveCamera(WIDE ? 34 : 50, W / H, 0.1, 600);

  let seed = (spec.seed || 7) * 7919 % 2147483647 || 7;
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;

  // ---------------------------------------------------------------- materials / primitives
  const M = (c, o = {}) => new THREE.MeshStandardMaterial({color: c, roughness: 0.55, metalness: 0, ...o});
  const add = (m, parent = scene, cast = true) => { m.castShadow = cast; m.receiveShadow = true; parent.add(m); return m; };
  const box = (w, h, d, c, x, y, z, parent = scene, o = {}) => { const m = add(new THREE.Mesh(new RoundedBoxGeometry(w, h, d, 3, Math.min(w, h, d) * 0.28), M(c, o)), parent); m.position.set(x, y, z); return m; };
  const sph = (r, c, x, y, z, parent = scene, o = {}) => { const m = add(new THREE.Mesh(new THREE.SphereGeometry(r, 32, 22), M(c, o)), parent); m.position.set(x, y, z); return m; };
  const cyl = (r1, r2, h, c, x, y, z, parent = scene, o = {}, seg = 20) => { const m = add(new THREE.Mesh(new THREE.CylinderGeometry(r1, r2, h, seg), M(c, o)), parent); m.position.set(x, y, z); return m; };
  const cap = (r, l, c, x, y, z, parent = scene, o = {}) => { const m = add(new THREE.Mesh(new THREE.CapsuleGeometry(r, l, 8, 16), M(c, o)), parent); m.position.set(x, y, z); return m; };
  const group = (x = 0, y = 0, z = 0, parent = scene) => { const g = new THREE.Group(); g.position.set(x, y, z); parent.add(g); return g; };

  // world registry: everything events can act on
  const W_ = {props: [], people: [], trees: [], buildings: [], vehicles: [], lights: [], water: null, ground: null, center: new THREE.Vector3(0, 0, 6)};
  const prop = (obj, kind, mass = 1) => { obj.userData = {kind, mass, base: obj.position.clone(), baseRot: obj.rotation.clone(), baseScale: obj.scale.clone(), rnd: rnd(), spin: new THREE.Vector3(rnd() - .5, rnd() - .5, rnd() - .5)}; W_.props.push(obj); return obj; };

  // ---------------------------------------------------------------- sky, sun, lights
  const skyU = {top: {value: new THREE.Color(0x1f6fd6).convertSRGBToLinear()}, bot: {value: new THREE.Color(0xa8dcff).convertSRGBToLinear()}, stars: {value: 0}};
  const sky = new THREE.Mesh(new THREE.SphereGeometry(400, 32, 16), new THREE.ShaderMaterial({
    side: THREE.BackSide, uniforms: skyU, depthWrite: false, fog: false,
    vertexShader: 'varying vec3 p; void main(){p=(modelMatrix*vec4(position,1.)).xyz; gl_Position=projectionMatrix*viewMatrix*modelMatrix*vec4(position,1.);}',
    fragmentShader: `uniform vec3 top; uniform vec3 bot; uniform float stars; varying vec3 p;
      float h(vec3 q){return fract(sin(dot(q,vec3(12.9898,78.233,45.164)))*43758.5453);}
      void main(){ vec3 n=normalize(p); float k=clamp(n.y*1.4,0.,1.); vec3 c=mix(bot,top,k);
        vec3 g=floor(n*260.); float s=step(0.9975,h(g))*stars*k; gl_FragColor=vec4(c+vec3(s),1.);}`
  }));
  scene.add(sky);
  const hemi = new THREE.HemisphereLight(0xdff1ff, 0x5a8a3c, 0.9); scene.add(hemi);
  const sun = new THREE.DirectionalLight(0xffeccc, 3.2); sun.position.set(25, 40, 15); sun.castShadow = true;
  sun.shadow.mapSize.set(4096, 4096); sun.shadow.bias = -0.0004; sun.shadow.radius = 3;
  Object.assign(sun.shadow.camera, {left: -45, right: 45, top: 45, bottom: -45, near: 1, far: 140}); scene.add(sun);
  const rim = new THREE.DirectionalLight(0xbfe0ff, 0.9); rim.position.set(-20, 15, -30); scene.add(rim);
  const sunDisk = new THREE.Mesh(new THREE.SphereGeometry(9, 24, 16), new THREE.MeshBasicMaterial({color: 0xfff6c8, fog: false})); sunDisk.position.set(120, 150, -260); scene.add(sunDisk);
  const clouds = [];
  for (let i = 0; i < 9; i++) {
    const c = group(-100 + i * 26 + rnd() * 10, 40 + rnd() * 18, -80 - rnd() * 70);
    for (let j = 0; j < 6; j++) { const b = new THREE.Mesh(new THREE.SphereGeometry(4 + rnd() * 4, 20, 14), new THREE.MeshStandardMaterial({color: 0xffffff, emissive: 0xffffff, emissiveIntensity: 0.35, roughness: 1})); b.position.set((rnd() - .5) * 14, (rnd() - .3) * 3, (rnd() - .5) * 5); b.scale.y = 0.7; c.add(b); }
    clouds.push(c);
  }
  const SKY0 = {top: skyU.top.value.clone(), bot: skyU.bot.value.clone(), fog: scene.fog.color.clone(), sun: sun.intensity, hemi: hemi.intensity};

  // ---------------------------------------------------------------- people (jointed rig: hips, spine, neck, shoulders, elbows, hips, knees)
  const SKINS = [0xf4c79a, 0xd9a066, 0x8d5524, 0xffdbac], SHIRTS = [0x2a9d8f, 0xe63946, 0xf4a261, 0x6a4c93, 0x1d3557, 0xffb703], HAIR = [0x4a2c1a, 0x1b1b1b, 0xc68642, 0x7f4f24];
  const PANTS = [0x264653, 0x3d405b, 0x5e503f, 0x1d3557];
  function person(x, z, ry, s = 1, main = false) {
    const root = group(x, 0, z); root.rotation.y = ry; root.scale.setScalar(s);
    const skin = main ? SKINS[0] : SKINS[Math.floor(rnd() * 4)], shirt = main ? SHIRTS[0] : SHIRTS[1 + Math.floor(rnd() * 5)];
    const hairC = main ? HAIR[0] : HAIR[Math.floor(rnd() * 4)], pants = main ? PANTS[0] : PANTS[Math.floor(rnd() * 4)];
    const cloth = new THREE.MeshPhysicalMaterial({color: shirt, roughness: 0.8, sheen: 1, sheenColor: 0xffffff, sheenRoughness: 0.5});
    const hips = group(0, 1.22, 0, root);
    const spine = group(0, 0, 0, hips);
    const chest = cap(0.5, 0.7, shirt, 0, 0.6, 0, spine); chest.material = cloth;
    { const col = add(new THREE.Mesh(new THREE.TorusGeometry(0.33, 0.07, 10, 24), M(0xffffff)), spine); col.rotation.x = Math.PI / 2; col.position.y = 1.2; }
    { const belt = add(new THREE.Mesh(new THREE.TorusGeometry(0.49, 0.06, 10, 28), M(0x3b2a20)), spine); belt.rotation.x = Math.PI / 2; belt.position.y = 0.1; box(0.16, 0.12, 0.05, 0xd4af37, 0, 0.1, 0.52, spine, {metalness: 0.8, roughness: 0.3}); }
    for (const bx of [0.13, 0.31, 0.49, 0.67]) sph(0.035, 0xffffff, 0, 1.05 - bx * 0.9 + 0.3, 0.5, spine).scale.z = 0.4;      // shirt buttons
    const pocket = box(0.26, 0.2, 0.05, shirt, 0.22, 0.9, 0.47, spine); pocket.material = cloth;
    const neck = group(0, 1.32, 0, spine);
    const headG = group(0, 0.6, 0, neck);
    sph(0.78, skin, 0, 0, 0, headG);
    const hair = add(new THREE.Mesh(new THREE.SphereGeometry(0.82, 32, 16, 0, Math.PI * 2, 0, Math.PI * 0.42), M(hairC)), headG); hair.position.y = 0.08; hair.rotation.x = -0.25;
    const tufts = group(0, 0.78, 0, headG);
    for (const [hx, hz, r] of [[-0.2, 0.55, 0.4], [0.15, 0.6, -0.3], [0.45, 0.35, -0.7], [-0.45, 0.2, 0.8]]) { const tuft = add(new THREE.Mesh(new THREE.ConeGeometry(0.16, 0.42, 12), M(hairC)), tufts); tuft.position.set(hx, 0, hz * 0.4); tuft.rotation.z = r; }
    const eyes = [];
    for (const ex of [-0.27, 0.27]) {
      const white = sph(0.2, 0xffffff, ex, 0.08, 0.66, headG, {roughness: 0.15});
      const pupilG = group(ex, 0.08, 0.66, headG);
      const iris = sph(0.115, 0x4a2e1a, 0, 0, 0.15, pupilG, {roughness: 0.1}); iris.scale.z = 0.5;
      const pupil = sph(0.07, 0x0b0b0b, 0, 0, 0.19, pupilG, {roughness: 0.05}); pupil.scale.z = 0.5;
      sph(0.03, 0xffffff, 0.035, 0.04, 0.215, pupilG, {emissive: 0xffffff, emissiveIntensity: 0.6});
      const lid = sph(0.212, skin, ex, 0.08, 0.66, headG); lid.scale.y = 0.01;
      const lidLow = sph(0.205, skin, ex, 0.0, 0.64, headG); lidLow.scale.set(1, 0.01, 1);
      eyes.push({white, pupilG, pupil, lid, lidLow});
    }
    const mouthG = group(0, -0.32, 0.7, headG);
    const mouth = sph(0.13, 0x5a1a1a, 0, 0, 0, mouthG); mouth.scale.set(1.2, 0.3, 0.5);
    const teeth = box(0.2, 0.05, 0.04, 0xffffff, 0, 0.05, 0.04, mouthG); teeth.visible = false;
    const tongue = sph(0.07, 0xd9534f, 0, -0.05, 0.02, mouthG); tongue.scale.set(1.2, 0.5, 0.8); tongue.visible = false;
    sph(0.09, 0xf0b07f, 0, -0.08, 0.8, headG);
    const cheeks = [sph(0.13, 0xf7a8a0, -0.5, -0.15, 0.55, headG), sph(0.13, 0xf7a8a0, 0.5, -0.15, 0.55, headG)]; cheeks.forEach(c => c.scale.set(1, 0.6, 0.4));
    sph(0.16, skin, -0.78, 0, 0, headG).scale.set(0.5, 1, 0.8); sph(0.16, skin, 0.78, 0, 0, headG).scale.set(0.5, 1, 0.8);
    const brows = [box(0.26, 0.06, 0.06, 0x3a2214, -0.27, 0.36, 0.72, headG), box(0.26, 0.06, 0.06, 0x3a2214, 0.27, 0.36, 0.72, headG)];
    const sweat = sph(0.06, 0xbfe9ff, 0.55, 0.3, 0.55, headG, {roughness: 0.05, transparent: true, opacity: 0.8}); sweat.scale.y = 1.5; sweat.visible = false;
    function arm(side) {
      const sh = group(side * 0.62, 1.05, 0, spine);
      const upper = cap(0.17, 0.3, shirt, 0, -0.24, 0, sh); upper.material = cloth;
      const elbow = group(0, -0.5, 0, sh);
      cap(0.14, 0.28, skin, 0, -0.2, 0, elbow);
      const hand = group(0, -0.44, 0, elbow);
      sph(0.17, skin, 0, 0, 0, hand).scale.set(0.9, 1.1, 0.75);
      const thumb = cap(0.05, 0.1, skin, side * -0.12, 0.02, 0.08, hand); thumb.rotation.z = side * 0.7;
      return {sh, elbow, hand};
    }
    function leg(side) {
      const hip = group(side * 0.24, 0, 0, hips);
      cap(0.2, 0.32, pants, 0, -0.27, 0, hip);
      const knee = group(0, -0.56, 0, hip);
      cap(0.18, 0.28, pants, 0, -0.22, 0, knee);
      const foot = group(0, -0.5, 0, knee);
      sph(0.24, 0xffffff, 0, -0.02, 0.1, foot).scale.set(1, 0.55, 1.45);
      box(0.4, 0.06, 0.66, 0x333333, 0, -0.13, 0.1, foot);
      return {hip, knee, foot};
    }
    const P = {g: root, hips, spine, neck, headG, tufts, eyes, mouth, mouthG, teeth, tongue, brows, sweat, cheeks,
      armL: arm(-1), armR: arm(1), legL: leg(-1), legR: leg(1),
      base: root.position.clone(), ry, main, ph: rnd() * 6, sp: 0.85 + rnd() * 0.3,
      mode: 'idle', k: 0, lift: 0, run: new THREE.Vector3(), cold: 0, w: {}, lastMode: 'idle', modeT: 0, lastT: 0, tuftV: 0, tuftA: 0, prevY: 0};
    W_.people.push(P); return P;
  }

  // poses: each returns joint targets; animPerson blends them with smoothed weights
  const POSES = {
    idle(P, t) { const b = Math.sin(t * 1.7 + P.ph);
      return {hipsY: 0, spX: 0.03 + b * 0.01, spZ: Math.sin(t * 0.45 + P.ph) * 0.03, nkX: Math.sin(t * 0.33 + P.ph) * 0.06, nkY: Math.sin(t * 0.27 + P.ph * 2) * 0.35, nkZ: Math.sin(t * 0.5 + P.ph) * 0.05,
        shLx: 0.05 + b * 0.03, shLz: -0.12, shRx: 0.05 - b * 0.03, shRz: 0.12, elL: 0.25, elR: 0.25, hpL: 0, hpR: 0, knL: 0.04, knR: 0.04, ftL: 0, ftR: 0,
        mouth: 0.05, brow: 0, wide: 0, pupX: Math.sin(t * 0.27 + P.ph * 2) * 0.03, pupY: 0, breath: b, rotX: 0, rotZ: 0}; },
    lookup(P, t) { const pt = P.main;
      return {hipsY: -0.03, spX: -0.12, spZ: 0, nkX: -0.55, nkY: 0.15, nkZ: 0, shLx: 0.1, shLz: -0.2, shRx: pt ? -2.5 : 0.1, shRz: pt ? 0.25 : 0.2, elL: 0.4, elR: pt ? 0.05 : 0.4,
        hpL: 0, hpR: 0, knL: 0.08, knR: 0.08, ftL: 0, ftR: 0, mouth: 0.55, brow: 1, wide: 1, pupX: 0, pupY: 0.05, breath: 0, rotX: 0, rotZ: 0}; },
    flail(P, t) { const f = t * 9 * P.sp + P.ph;
      return {hipsY: Math.abs(Math.sin(f * 0.5)) * 0.05, spX: -0.08 + Math.sin(f * 0.5) * 0.05, spZ: Math.sin(f * 0.37) * 0.12, nkX: -0.2, nkY: Math.sin(f * 0.6) * 0.5, nkZ: Math.sin(f * 0.8) * 0.15,
        shLx: -0.3 + Math.sin(f) * 0.5, shLz: -2.3 - Math.sin(f * 1.1) * 0.4, shRx: -0.3 + Math.sin(f + 2) * 0.5, shRz: 2.3 + Math.sin(f * 1.1 + 1) * 0.4, elL: 0.6 + Math.sin(f * 1.3) * 0.5, elR: 0.6 + Math.sin(f * 1.3 + 1) * 0.5,
        hpL: Math.sin(f * 0.8) * 0.4, hpR: -Math.sin(f * 0.8) * 0.4, knL: 0.3 + Math.max(0, Math.sin(f * 0.8)) * 0.6, knR: 0.3 + Math.max(0, -Math.sin(f * 0.8)) * 0.6, ftL: 0, ftR: 0,
        mouth: 0.85 + Math.sin(t * 23) * 0.08, brow: 1, wide: 1, pupX: Math.sin(f * 0.7) * 0.05, pupY: 0.02, breath: 0, rotX: 0, rotZ: 0}; },
    float(P, t) { const f = t * 3 * P.sp + P.ph;
      return {hipsY: 0, spX: -0.15 + Math.sin(f * 0.5) * 0.1, spZ: Math.sin(f * 0.4) * 0.15, nkX: -0.35, nkY: Math.sin(f * 0.3) * 0.6, nkZ: 0,
        shLx: Math.sin(f) * 1.2 - 0.6, shLz: -1.4 - Math.cos(f) * 0.6, shRx: Math.sin(f + 0.5) * 1.2 - 0.6, shRz: 1.4 + Math.cos(f + 0.5) * 0.6, elL: 0.8 + Math.sin(f) * 0.5, elR: 0.8 + Math.sin(f + 0.5) * 0.5,
        hpL: Math.sin(f * 1.2) * 0.7, hpR: Math.sin(f * 1.2 + 3) * 0.7, knL: 0.6 + Math.sin(f * 1.2) * 0.5, knR: 0.6 + Math.sin(f * 1.2 + 3) * 0.5, ftL: 0.3, ftR: 0.3,
        mouth: 0.7, brow: 1, wide: 1, pupX: Math.sin(f) * 0.05, pupY: -0.03, breath: 0, rotX: Math.sin(t * 0.7 + P.ph) * 0.35, rotZ: Math.sin(t * 0.55 + P.ph) * 0.45}; },
    run(P, t) { const f = t * 10 * P.sp + P.ph, s = Math.sin(f), back = Math.sin(t * 0.8 + P.ph) > 0.75;
      return {hipsY: Math.abs(Math.cos(f)) * 0.14 - 0.06, spX: 0.32, spZ: s * 0.05, nkX: back ? 0.1 : -0.15, nkY: back ? 1.1 : s * 0.08, nkZ: 0,
        shLx: s * 1.1, shLz: -0.2, shRx: -s * 1.1, shRz: 0.2, elL: 1.4, elR: 1.4,
        hpL: -s * 0.9, hpR: s * 0.9, knL: 0.25 + Math.max(0, s) * 1.4, knR: 0.25 + Math.max(0, -s) * 1.4, ftL: Math.max(0, s) * 0.4, ftR: Math.max(0, -s) * 0.4,
        mouth: 0.75, brow: 1, wide: 0.8, pupX: back ? -0.06 : 0, pupY: 0, breath: 0, rotX: 0, rotZ: 0}; },
    cover(P, t) { const j = Math.sin(t * 31 + P.ph) * 0.02;
      return {hipsY: -0.38, spX: 0.55 + j, spZ: j, nkX: 0.35, nkY: 0, nkZ: 0, shLx: -2.6, shLz: -0.55, shRx: -2.6, shRz: 0.55, elL: 1.9, elR: 1.9,
        hpL: -1.0, hpR: -1.0, knL: 1.7, knR: 1.7, ftL: -0.6, ftR: -0.6, mouth: 0.4, brow: 1, wide: 0.6, pupX: 0, pupY: -0.04, breath: 0, rotX: 0, rotZ: 0}; },
    shiver(P, t) { const j = Math.sin(t * 42 + P.ph) * 0.03;
      return {hipsY: -0.06, spX: 0.25 + j, spZ: j * 0.6, nkX: 0.2, nkY: Math.sin(t * 0.6 + P.ph) * 0.3, nkZ: j, shLx: -0.9, shLz: 0.45, shRx: -0.9, shRz: -0.45, elL: 2.1 + j, elR: 2.1 - j,
        hpL: 0, hpR: 0, knL: 0.15, knR: 0.15, ftL: 0, ftR: 0, mouth: 0.15 + Math.abs(Math.sin(t * 30)) * 0.15, brow: 0.6, wide: 0.3, pupX: 0, pupY: 0, breath: 0, rotX: 0, rotZ: 0}; },
  };
  POSES.cover2 = POSES.cover;
  const JOINTS = ['hipsY', 'spX', 'spZ', 'nkX', 'nkY', 'nkZ', 'shLx', 'shLz', 'shRx', 'shRz', 'elL', 'elR', 'hpL', 'hpR', 'knL', 'knR', 'ftL', 'ftR', 'mouth', 'brow', 'wide', 'pupX', 'pupY', 'breath', 'rotX', 'rotZ'];
  function animPerson(P, t) {
    const dt = Math.min(0.1, Math.max(0, t - P.lastT)); P.lastT = t;
    if (P.mode !== P.lastMode) { P.lastMode = P.mode; P.modeT = 0; } else P.modeT += dt;
    // target weights: on the first moment of any reaction people look up (the main character points), then act it out
    const act = POSES[P.mode] ? P.mode : 'idle', react = act !== 'idle';
    const look = react ? clamp(1 - P.modeT / 1.1) * (act === 'run' || act === 'cover' ? 0.7 : 1) : 0;
    const tw = {idle: react ? 0 : 1, lookup: look, [act]: react ? (1 - look) * Math.max(0.35, P.k) : 0};
    if (react && P.k < 0.35) tw.idle = (1 - look) * (0.35 - P.k) / 0.35;
    const rate = 1 - Math.exp(-dt * 7);
    for (const n of Object.keys(POSES)) { const cur = P.w[n] || 0; P.w[n] = cur + ((tw[n] || 0) - cur) * rate; }
    if (t < 0.05) for (const n of Object.keys(POSES)) P.w[n] = tw[n] || 0;
    let sum = 0; const J = {}; for (const j of JOINTS) J[j] = 0;
    for (const n of Object.keys(POSES)) { const w = P.w[n]; if (w < 0.002) continue; const pz = POSES[n](P, t); sum += w; for (const j of JOINTS) J[j] += pz[j] * w; }
    if (sum > 0) for (const j of JOINTS) J[j] /= sum;
    // skeleton
    P.hips.position.y = 1.22 + J.hipsY; P.spine.rotation.set(J.spX, 0, J.spZ); P.chestScale = 1 + J.breath * 0.015;
    P.spine.scale.set(1 + J.breath * 0.01, 1 + J.breath * 0.012, 1 + J.breath * 0.01);
    P.neck.rotation.set(J.nkX, J.nkY, J.nkZ);
    P.armL.sh.rotation.set(J.shLx, 0, J.shLz); P.armR.sh.rotation.set(J.shRx, 0, J.shRz);
    P.armL.elbow.rotation.x = -J.elL; P.armR.elbow.rotation.x = -J.elR;
    P.legL.hip.rotation.x = J.hpL; P.legR.hip.rotation.x = J.hpR; P.legL.knee.rotation.x = J.knL; P.legR.knee.rotation.x = J.knR; P.legL.foot.rotation.x = J.ftL; P.legR.foot.rotation.x = J.ftR;
    // face
    const blinkCycle = (t * P.sp + P.ph) % 3.3, blink = blinkCycle < 0.13 ? Math.sin(blinkCycle / 0.13 * Math.PI) : 0;
    for (const e of P.eyes) { e.lid.scale.y = 0.01 + Math.max(blink, (1 - J.wide) * 0.07); e.lidLow.scale.y = 0.01 + (1 - J.wide) * 0.05;
      e.white.scale.setScalar(1 + J.wide * 0.25); e.pupilG.scale.setScalar(1 + J.wide * 0.25); e.pupilG.position.y = 0.08; e.pupilG.rotation.set(clamp(-J.pupY * 4 + J.nkX * 0.5, -0.45, 0.45), clamp(J.pupX * 5, -0.5, 0.5), 0);
      e.pupil.scale.set(1 - J.wide * 0.35, 1 - J.wide * 0.35, 0.5); }
    for (const [i, b] of P.brows.entries()) { b.position.y = 0.36 + J.brow * 0.13; b.rotation.z = (i ? -1 : 1) * (J.brow * 0.3 - (P.mode === 'idle' ? 0 : 0)); }
    const mo = J.mouth; P.mouth.scale.set(1.2 - mo * 0.45, 0.3 + mo * 1.1, 0.5); P.teeth.visible = P.tongue.visible = mo > 0.45; P.teeth.position.y = 0.04 + mo * 0.06;
    P.sweat.visible = P.mode === 'run' || P.mode === 'flail' || (P.cold < 0 && P.k > 0.3); if (P.sweat.visible) P.sweat.position.y = 0.3 - ((t * 0.6 + P.ph) % 1) * 0.5;
    // root: position, lift, tumbling; hair lags behind head motion (secondary motion)
    const y = P.base.y + P.lift;
    P.g.position.set(P.base.x + P.run.x, y, P.base.z + P.run.z);
    P.g.rotation.set(J.rotX, P.ry + (P.mode === 'run' ? Math.atan2(P.run.x, P.run.z) * 0.0 : 0), J.rotZ);
    const acc = (y - P.prevY) / Math.max(dt, 1e-3); P.prevY = y;
    P.tuftV += (-P.tuftA * 60 - P.tuftV * 6 - acc * 0.8 + J.nkY * 0) * dt; P.tuftA += P.tuftV * dt; P.tuftA = clamp(P.tuftA, -0.6, 0.6);
    P.tufts.rotation.x = P.tuftA + Math.sin(t * 20 + P.ph) * J.mouth * 0.04;
  }

  // ---------------------------------------------------------------- procedural textures (no image files)
  function canvasTex(size, draw, repeat = 1) {
    const c = document.createElement('canvas'); c.width = c.height = size; const g = c.getContext('2d'); draw(g, size);
    const tx = new THREE.CanvasTexture(c); tx.wrapS = tx.wrapT = THREE.RepeatWrapping; tx.repeat.set(repeat, repeat); tx.colorSpace = THREE.SRGBColorSpace; tx.anisotropy = 4; return tx;
  }
  const speckle = (base, spread, n, sz) => (g, S) => { g.fillStyle = base; g.fillRect(0, 0, S, S);
    for (let i = 0; i < n; i++) { const l = (rnd() - 0.5) * spread; g.fillStyle = `hsla(0,0%,${l > 0 ? 100 : 0}%,${Math.abs(l)})`; const r = sz * (0.5 + rnd()); g.fillRect(rnd() * S, rnd() * S, r, r); } };
  const TEX = {
    grass: () => canvasTex(512, (g, S) => { speckle('#6fbf4a', 0.22, 9000, 3)(g, S); for (let i = 0; i < 60; i++) { g.fillStyle = `rgba(40,90,30,${0.08 + rnd() * 0.1})`; g.beginPath(); g.arc(rnd() * S, rnd() * S, 10 + rnd() * 40, 0, 7); g.fill(); } }, 40),
    sand: () => canvasTex(512, (g, S) => { speckle('#f0d9a6', 0.18, 14000, 2)(g, S); g.strokeStyle = 'rgba(160,120,70,0.13)'; g.lineWidth = 3; for (let y = 0; y < S; y += 22) { g.beginPath(); for (let x = 0; x <= S; x += 16) g.lineTo(x, y + Math.sin(x * 0.04 + y) * 5); g.stroke(); } }, 45),
    asphalt: () => canvasTex(512, speckle('#3d3f45', 0.25, 16000, 2), 6),
    pavement: () => canvasTex(256, (g, S) => { speckle('#c9c4ba', 0.12, 3000, 2)(g, S); g.strokeStyle = 'rgba(90,85,75,0.45)'; g.lineWidth = 3; for (let i = 0; i <= S; i += S / 4) { g.beginPath(); g.moveTo(i, 0); g.lineTo(i, S); g.moveTo(0, i); g.lineTo(S, i); g.stroke(); } }, 1),
    siding: (col) => canvasTex(256, (g, S) => { g.fillStyle = col; g.fillRect(0, 0, S, S); for (let y = 0; y < S; y += 16) { g.fillStyle = 'rgba(0,0,0,0.12)'; g.fillRect(0, y + 13, S, 3); g.fillStyle = 'rgba(255,255,255,0.12)'; g.fillRect(0, y, S, 2); } }, 1),
    shingles: (col) => canvasTex(256, (g, S) => { g.fillStyle = col; g.fillRect(0, 0, S, S); for (let y = 0, r = 0; y < S; y += 20, r++) for (let x = (r % 2) * 16 - 16; x < S; x += 32) { g.fillStyle = `rgba(0,0,0,${0.06 + rnd() * 0.12})`; g.fillRect(x + 1, y + 1, 30, 18); g.fillStyle = 'rgba(0,0,0,0.25)'; g.fillRect(x, y + 17, 32, 3); } }, 1),
    bark: () => canvasTex(128, (g, S) => { g.fillStyle = '#8d5a3b'; g.fillRect(0, 0, S, S); for (let i = 0; i < 40; i++) { g.fillStyle = `rgba(40,20,10,${0.15 + rnd() * 0.2})`; g.fillRect(rnd() * S, 0, 2 + rnd() * 3, S); } }, 1),
    brick: (col) => canvasTex(256, (g, S) => { g.fillStyle = '#d9d2c5'; g.fillRect(0, 0, S, S); for (let y = 0, r = 0; y < S; y += 16, r++) for (let x = (r % 2) * 16 - 16; x < S; x += 32) { const c = new THREE.Color(col).offsetHSL(0, 0, (rnd() - 0.5) * 0.08); g.fillStyle = '#' + c.getHexString(); g.fillRect(x + 1, y + 1, 30, 14); } }, 1),
  };
  const texMat = (tex, o = {}) => new THREE.MeshStandardMaterial({map: tex, roughness: 0.9, ...o});

  // ---------------------------------------------------------------- shared props
  const leafCols = [0x4caf50, 0x43a047, 0x66bb6a, 0x5cb85c, 0x388e3c, 0x7cc35a];
  function tree(x, z, s = 1, palm = false) {
    const g = group(x, 0, z); g.rotation.y = rnd() * 6;
    const sway = group(0, 0, 0, g); g.userData.sway = sway;
    if (palm) {
      for (let i = 0; i < 9; i++) { const seg = cyl(0.3 * s, 0.37 * s, 0.75 * s, i % 2 ? 0x9c7a4f : 0x8a6a42, i * i * 0.012 * s, (0.38 + i * 0.72) * s, 0, sway); seg.rotation.z = -i * 0.035; }
      const crown = group(0.95 * s, 6.6 * s, 0, sway);
      for (let i = 0; i < 9; i++) { const a = i / 9 * Math.PI * 2; const fr = group(0, 0, 0, crown); fr.rotation.y = a;
        for (let j = 0; j < 5; j++) { const lf = add(new THREE.Mesh(new THREE.SphereGeometry(0.55 * s, 12, 6), M(leafCols[(i + j) % 6])), fr); lf.scale.set(1.5, 0.12, 0.5); lf.position.set((0.6 + j * 0.75) * s, -j * j * 0.09 * s, 0); lf.rotation.z = -0.15 - j * 0.12; } }
      for (let i = 0; i < 4; i++) sph(0.22 * s, 0x6b4a2b, 0.9 * s + Math.cos(i * 1.6) * 0.3 * s, 6.3 * s, Math.sin(i * 1.6) * 0.3 * s, sway);   // coconuts
    } else {
      const trunk = cyl(0.3 * s, 0.45 * s, 3.2 * s, 0x8d5a3b, 0, 1.6 * s, 0, sway, {}, 16); trunk.material = texMat(TEX.bark());
      for (const [bx, by, br] of [[0.5, 2.6, -0.8], [-0.5, 3.0, 0.8], [0.1, 3.3, 0.2]]) { const b = cyl(0.07 * s, 0.12 * s, 1.4 * s, 0x7b4f31, bx * s, by * s, 0, sway, {}, 8); b.rotation.z = br; }
      for (let i = 0; i < 11; i++) { const a = rnd() * 6.28, r = rnd() * 1.5; sph((0.9 + rnd() * 0.9) * s, leafCols[Math.floor(rnd() * 6)], Math.cos(a) * r * s, (3.8 + rnd() * 1.9) * s, Math.sin(a) * r * s, sway); }
      for (let i = 0; i < 5; i++) { const a = rnd() * 6.28; sph(0.12 * s, [0xff5252, 0xffd23f, 0xffffff][i % 3], Math.cos(a) * 1.7 * s, (3.9 + rnd() * 1.2) * s, Math.sin(a) * 1.7 * s, sway); }   // fruit / blossoms
    }
    W_.trees.push(g); prop(g, 'tree', 6); return g;
  }
  function car(x, z, ry, color) {
    const g = group(x, 0, z); g.rotation.y = ry;
    const paint = new THREE.MeshPhysicalMaterial({color, roughness: 0.25, clearcoat: 1, clearcoatRoughness: 0.08});
    const chrome = {metalness: 0.9, roughness: 0.2};
    box(4.4, 1.0, 2.2, color, 0, 1.0, 0, g).material = paint; box(2.5, 1.0, 2.0, color, -0.2, 1.95, 0, g).material = paint;
    const glass = new THREE.MeshPhysicalMaterial({color: 0x9fd6ff, roughness: 0.05, metalness: 0.3, clearcoat: 1});
    box(2.3, 0.75, 2.04, 0x9ad4ff, -0.2, 2.0, 0, g).material = glass;
    box(0.12, 0.8, 2.06, color, -0.2, 2.0, 0, g).material = paint;                                 // door pillar
    for (const sx of [-2.25, 2.25]) { box(0.35, 0.35, 2.3, 0x8a8a8a, sx, 0.65, 0, g, chrome); box(0.08, 0.28, 0.75, 0xf2f2f2, sx * 1.04, 0.95, 0, g); }   // bumpers, plates
    box(0.1, 0.3, 1.2, 0x222222, -2.22, 1.05, 0, g);                                                // grille
    for (const sz of [-1, 1]) { box(1.9, 0.04, 0.04, 0x1a1a1a, 0.1, 1.05, sz * 1.11, g); box(0.04, 0.8, 0.04, 0x1a1a1a, -0.2, 1.1, sz * 1.11, g); box(0.25, 0.08, 0.05, 0x777777, 0.4, 1.25, sz * 1.12, g, chrome);   // door seams, handles
      const mir = box(0.25, 0.18, 0.3, color, -1.2, 1.75, sz * 1.25, g); mir.material = paint; }
    for (const [wx, wz] of [[-1.4, 1.1], [1.4, 1.1], [-1.4, -1.1], [1.4, -1.1]]) { const w = cyl(0.55, 0.55, 0.4, 0x1e1e1e, wx, 0.55, wz, g, {roughness: 0.9}, 24); w.rotation.x = Math.PI / 2;
      const rim = cyl(0.32, 0.32, 0.42, 0xc0c0c0, wx, 0.55, wz, g, chrome, 16); rim.rotation.x = Math.PI / 2; const arch = cyl(0.68, 0.68, 0.36, 0x151515, wx, 0.62, wz * 0.98, g, {}, 20); arch.rotation.x = Math.PI / 2; arch.scale.set(1, 1, 1); arch.visible = false; }
    for (const wz of [0.65, -0.65]) { sph(0.18, 0xfff6cc, -2.25, 1.15, wz, g, {emissive: 0xfff2b0, emissiveIntensity: 1.5}).scale.x = 0.4; sph(0.15, 0xff2a2a, 2.25, 1.15, wz, g, {emissive: 0xff0000, emissiveIntensity: 1.2}).scale.x = 0.4; }
    W_.vehicles.push(g); prop(g, 'car', 4); return g;
  }
  function bird(x, y, z, scale = 1) {   // flying bird with flapping wings, circles over the scene
    const g = group(x, y, z); g.scale.setScalar(scale);
    sph(0.25, 0xf5f5f5, 0, 0, 0, g).scale.set(1.6, 0.8, 0.8); sph(0.14, 0xf5f5f5, 0.38, 0.1, 0, g); const bk = add(new THREE.Mesh(new THREE.ConeGeometry(0.05, 0.16, 8), M(0xffb703)), g); bk.position.set(0.55, 0.08, 0); bk.rotation.z = -Math.PI / 2;
    const wings = [-1, 1].map(sd => { const w = group(0, 0.05, sd * 0.1, g); const f = sph(0.32, 0xe0e0e0, 0, 0, sd * 0.32, w); f.scale.set(0.8, 0.08, 1.3); return w; });
    const B = {g, wings, cx: x, cz: z, y, r: 4 + rnd() * 6, ph: rnd() * 6, sp: 0.25 + rnd() * 0.2, flee: 0}; (W_.birds = W_.birds || []).push(B); return B;
  }
  function animBirds(t, panic) {
    for (const B of W_.birds || []) { B.flee += (panic - B.flee) * 0.03; const a = t * B.sp * (1 + B.flee * 2) + B.ph;
      B.g.position.set(B.cx + Math.cos(a) * B.r + B.flee * 30, B.y + Math.sin(a * 2) * 0.6 + B.flee * 12, B.cz + Math.sin(a) * B.r);
      B.g.rotation.y = -a - Math.PI / 2; const fl = Math.sin(t * (9 + B.flee * 8) + B.ph) * 0.7; B.wings[0].rotation.x = fl; B.wings[1].rotation.x = -fl; }
  }
  function dog(x, z) {   // small pet: wags its tail, panics with the event
    const g = group(x, 0, z), fur = 0xc8873f;
    const body = cap(0.38, 0.8, fur, 0, 0.8, 0, g); body.rotation.z = Math.PI / 2;
    const head = group(0.75, 1.25, 0, g); sph(0.34, fur, 0, 0, 0, head); sph(0.2, 0xe8c79a, 0.25, -0.08, 0, head).scale.set(1.2, 0.8, 1); sph(0.07, 0x111111, 0.45, -0.02, 0, head);
    for (const sz of [-1, 1]) { sph(0.06, 0x111111, 0.22, 0.1, sz * 0.15, head); const ear = sph(0.15, 0x8a5a2b, -0.05, 0.18, sz * 0.27, head); ear.scale.set(0.6, 1.3, 0.4); }
    const tail = group(-0.75, 1.0, 0, g); cap(0.07, 0.45, fur, 0, 0.25, 0, tail);
    const legs = [[0.45, 0.22], [0.45, -0.22], [-0.45, 0.22], [-0.45, -0.22]].map(([lx, lz]) => { const lg = group(lx, 0.62, lz, g); cap(0.1, 0.35, fur, 0, -0.3, 0, lg); return lg; });
    W_.dog = {g, head, tail, legs, base: g.position.clone()}; return W_.dog;
  }
  function animDog(t, panic) {
    const D = W_.dog; if (!D) return;
    D.tail.rotation.x = Math.sin(t * (panic > 0.2 ? 6 : 14)) * (panic > 0.2 ? 0.2 : 0.6); D.tail.rotation.z = panic > 0.2 ? -1.2 : 0.3;
    const run = panic > 0.2, f = t * 12;
    D.legs.forEach((l, i) => l.rotation.z = run ? Math.sin(f + (i % 2) * Math.PI + (i > 1 ? 0.5 : 0)) * 0.8 : 0);
    D.head.rotation.z = run ? 0.2 : Math.sin(t * 0.9) * 0.15; D.head.rotation.x = run ? 0 : Math.sin(t * 0.6) * 0.25;
    const a = t * 1.6; D.g.position.set(D.base.x + (run ? Math.cos(a) * 3 : 0), (run ? Math.abs(Math.sin(f)) * 0.15 : 0), D.base.z + (run ? Math.sin(a) * 2 : 0)); D.g.rotation.y = run ? -a - Math.PI / 2 : 0.4;
  }
  function item(k, x, z, c) {
    const g = group(x, 0, z); g.rotation.y = rnd() * 6;
    if (k === 'ball') sph(0.45, c, 0, 0.45, 0, g);
    if (k === 'pot') { cyl(0.4, 0.28, 0.6, 0xc8693a, 0, 0.3, 0, g); sph(0.45, 0x4caf50, 0, 0.85, 0, g); sph(0.12, c, 0, 1.25, 0, g); }
    if (k === 'bucket') { const b = cyl(0.38, 0.3, 0.6, c, 0, 0.3, 0, g); b.geometry = new THREE.CylinderGeometry(0.38, 0.3, 0.6, 20, 1, true); b.material.side = THREE.DoubleSide; }
    if (k === 'chair') { box(0.9, 0.12, 0.9, c, 0, 0.55, 0, g); box(0.9, 0.8, 0.12, c, 0, 0.95, -0.4, g); for (const [lx, lz] of [[-0.38, -0.38], [0.38, -0.38], [-0.38, 0.38], [0.38, 0.38]]) cyl(0.05, 0.05, 0.55, c, lx, 0.27, lz, g, {}, 8); }
    if (k === 'duck') { sph(0.35, 0xffd23f, 0, 0.35, 0, g); sph(0.22, 0xffd23f, 0, 0.72, 0.15, g); const bk = add(new THREE.Mesh(new THREE.ConeGeometry(0.08, 0.2, 12), M(0xff8c1a)), g); bk.position.set(0, 0.7, 0.38); bk.rotation.x = Math.PI / 2; }
    if (k === 'bottle') { cyl(0.18, 0.18, 0.7, c, 0, 0.35, 0, g, {roughness: 0.1, transparent: true, opacity: 0.75}); cyl(0.07, 0.12, 0.25, c, 0, 0.82, 0, g, {roughness: 0.1, transparent: true, opacity: 0.75}); }
    if (k === 'umbrella') { cyl(0.05, 0.05, 3, 0xffffff, 0, 1.5, 0, g, {}, 8); const top = add(new THREE.Mesh(new THREE.ConeGeometry(1.8, 0.7, 16, 1, true), M(c, {side: THREE.DoubleSide})), g); top.position.y = 3; }
    if (k === 'bin') { cyl(0.45, 0.4, 1.1, c, 0, 0.55, 0, g); cyl(0.5, 0.5, 0.12, 0x333333, 0, 1.15, 0, g); }
    if (k === 'phone') { box(0.35, 0.05, 0.7, 0x222222, 0, 0.05, 0, g); }
    prop(g, k, k === 'umbrella' ? 1.5 : 0.6); return g;
  }
  function grassField(n, xr, z0, z1, avoid = () => false) {
    const blade = new THREE.PlaneGeometry(0.07, 0.5, 1, 4); blade.translate(0, 0.25, 0);
    { const bp = blade.attributes.position; for (let i = 0; i < bp.count; i++) { const y = bp.getY(i), kk = y / 0.5; bp.setX(i, bp.getX(i) * (1 - kk * 0.9)); bp.setZ(i, kk * kk * 0.12); } blade.computeVertexNormals(); }
    const mesh = new THREE.InstancedMesh(blade, new THREE.MeshStandardMaterial({roughness: 0.85, side: THREE.DoubleSide}), n); mesh.receiveShadow = true;
    const info = [], col = new THREE.Color();
    for (let i = 0; i < n; i++) { let x, z; do { x = (rnd() - .5) * xr; z = z0 + rnd() * (z1 - z0); } while (avoid(x, z)); info.push({x, z, s: 0.7 + rnd() * 0.9, ph: rnd() * 6}); col.setHSL(0.27 + rnd() * 0.06, 0.55, 0.32 + rnd() * 0.15); mesh.setColorAt(i, col); }
    scene.add(mesh);
    const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), sc = new THREE.Vector3(), ps = new THREE.Vector3();
    mesh.userData.update = (t, wind = 0, tint = null) => {
      for (let i = 0; i < n; i++) { const b = info[i]; const tl = Math.sin(t * (1.6 + wind * 3) + b.ph) * (0.12 + wind * 0.25) + wind * 0.6;
        e.set(tl, b.ph, tl * 0.5); q.setFromEuler(e); sc.setScalar(b.s); ps.set(b.x, 0, b.z); m4.compose(ps, q, sc); mesh.setMatrixAt(i, m4); }
      mesh.instanceMatrix.needsUpdate = true;
    };
    return mesh;
  }

  // ---------------------------------------------------------------- places
  let grass = null;
  function backyard() {
    const ground = add(new THREE.Mesh(new THREE.PlaneGeometry(500, 500, 60, 60), texMat(TEX.grass())), scene, false); ground.rotation.x = -Math.PI / 2;
    { const p = ground.geometry.attributes.position; for (let i = 0; i < p.count; i++) p.setZ(i, (rnd() - 0.5) * 0.25); ground.geometry.computeVertexNormals(); }
    W_.ground = ground;
    for (let z = -7; z < 24; z += 1.6) { const st = cyl(0.75 + rnd() * 0.2, 0.8, 0.14, 0xcdbfa6, (rnd() - .5) * 0.5, 0.06, z); st.castShadow = false; }
    for (const [x, z, r, c] of [[-80, -130, 45, 0x5fa64a], [10, -150, 55, 0x67b14f], [90, -125, 40, 0x5a9e45], [-160, -100, 50, 0x64aa4c]]) { const h = add(new THREE.Mesh(new THREE.SphereGeometry(r, 32, 16), M(c)), scene, false); h.scale.y = 0.35; h.position.set(x, 0, z); }
    const house = group(0, 0, -12); W_.buildings.push(house);
    box(12, 6, 8, 0xf2e3c6, 0, 3, 0, house).material = texMat(TEX.siding('#f2e3c6'), {roughness: 0.7});
    box(12.4, 0.5, 8.4, 0xd9c7a5, 0, 0.25, 0, house);                                                    // foundation
    const roof = add(new THREE.Mesh(new THREE.CylinderGeometry(0.01, 7.6, 4, 4, 1), texMat(TEX.shingles('#c0533a'))), house);
    for (const sz of [-1, 1]) { const gu = cyl(0.13, 0.13, 12.2, 0xeeeeee, 0, 6.05, sz * 4.35, house, {}, 10); gu.rotation.z = Math.PI / 2; }   // gutters
    cyl(0.1, 0.1, 6, 0xeeeeee, 6.25, 3, 4.3, house, {}, 8);                                               // downpipe
    sph(0.22, 0xfff3c4, 1.5, 3.3, 4.25, house, {emissive: 0xffe9a0, emissiveIntensity: 0.8}); box(0.3, 0.35, 0.2, 0x333333, 1.5, 3.05, 4.15, house);   // porch lamp
    box(1.6, 0.06, 0.9, 0x7a5230, 0, 0.62, 5.1, house);                                                   // doormat
    for (const x of [-3.6, 3.6]) { box(0.95, 1.5, 0.08, 0xff8fab, x - 0.6, 3.65, 3.98, house); box(0.95, 1.5, 0.08, 0xff8fab, x + 0.6, 3.65, 3.98, house); }   // curtains
    box(0.7, 0.4, 0.1, 0x1d3557, 1.6, 4.4, 4.1, house);  roof.rotation.y = Math.PI / 4; roof.scale.set(1.15, 1, 0.8); roof.position.set(0, 8, 0);
    box(2, 3.4, 0.2, 0x7a4a2b, 0, 1.7, 4.05, house); sph(0.12, 0xffd23f, 0.6, 1.7, 4.2, house);
    for (const x of [-3.6, 3.6]) {
      box(2.2, 1.8, 0.2, 0x9ad4ff, x, 3.6, 4.05, house).material = new THREE.MeshPhysicalMaterial({color: 0xa8dcff, roughness: 0.05, metalness: 0.2, clearcoat: 1, emissive: 0x2a4a66, emissiveIntensity: 0.15});
      box(2.6, 0.22, 0.3, 0xffffff, x, 4.6, 4.15, house); box(2.6, 0.22, 0.3, 0xffffff, x, 2.6, 4.15, house); box(0.22, 2.2, 0.3, 0xffffff, x - 1.2, 3.6, 4.15, house); box(0.22, 2.2, 0.3, 0xffffff, x + 1.2, 3.6, 4.15, house);
      box(0.1, 1.8, 0.24, 0xffffff, x, 3.6, 4.18, house); box(2.2, 0.1, 0.24, 0xffffff, x, 3.6, 4.18, house); box(2.4, 0.4, 0.5, 0x8d5a3b, x, 2.35, 4.4, house);
      for (let k = 0; k < 5; k++) prop(sph(0.13, [0xff4d6d, 0xffd23f, 0xffffff, 0xff8fab, 0xc77dff][k], x - 1 + k * 0.5, 2.65, -7.55), 'flower', 0.1);
    }
    box(1.4, 3.5, 1.4, 0xa0522d, 3.6, 9.2, -13.2); prop(box(1.7, 0.35, 1.7, 0x8b4513, 3.6, 11.1, -13.2), 'tile', 1);
    box(3, 0.3, 1.2, 0xd8cbb3, 0, 0.15, -7.3); box(2.6, 0.3, 0.9, 0xd8cbb3, 0, 0.45, -7.5);
    for (let i = 0; i < 14; i++) { const tx = (rnd() - .5) * 8, tz = (rnd() - .5) * 5; prop(box(1.2, 0.22, 0.9, 0xc85a3c, tx, 9.6 - 4 * Math.max(Math.abs(tx) / 6.4, Math.abs(tz) / 4.4) - 0.35, -12 + tz), 'tile', 0.5); }
    for (const [x, z, r] of [[-6.5, -7.2, 1.2], [-5, -7, 0.9], [5.2, -7.1, 1.0], [6.6, -7.3, 1.3], [-12, 1, 1.1], [12.5, 0.6, 1.2]]) sph(r, 0x3e8e41, x, r * 0.7, z).scale.y = 0.8;
    [tree(-9, -4, 1.1), tree(10, -6, 1.3), tree(-14, 6, 0.9), tree(15, 4, 1), tree(-22, -14, 1.4), tree(24, -16, 1.5)];
    for (let i = -20; i <= 20; i += 2.2) { const f = cap(0.16, 1.1, 0xffffff, i, 0.7, 2); if (Math.abs(i) > 4) prop(f, 'fence', 0.4); }
    box(42, 0.2, 0.15, 0xffffff, 0, 1.1, 2);
    for (const [x, z, wall, rc, ry] of [[-26, -26, 0xd9e7f2, 0x5b6c8f, 0.3], [28, -30, 0xf6d7b0, 0x8f5b3a, -0.25]]) {
      const g = group(x, 0, z); g.rotation.y = ry; box(8, 4.5, 6, wall, 0, 2.25, 0, g);
      const r = add(new THREE.Mesh(new THREE.CylinderGeometry(0.01, 5.6, 3, 4, 1), M(rc)), g); r.rotation.y = Math.PI / 4; r.scale.set(1.15, 1, 0.85); r.position.y = 6;
      box(1.5, 1.2, 0.15, 0x9ad4ff, -2, 2.8, 3.05, g); box(1.5, 1.2, 0.15, 0x9ad4ff, 2, 2.8, 3.05, g); W_.buildings.push(g); prop(g, 'house', 20);
    }
    car(7, 9, -0.4, 0xd8322c);
    { const dh = group(9, 0, 0.5); dh.rotation.y = -0.5; box(1.8, 1.4, 1.8, 0xb5651d, 0, 0.7, 0, dh); const dr = add(new THREE.Mesh(new THREE.CylinderGeometry(0.01, 1.5, 0.9, 4, 1), M(0xe63946)), dh); dr.rotation.y = Math.PI / 4; dr.position.y = 1.85; box(0.8, 0.9, 0.1, 0x2b1b0e, 0, 0.5, 0.91, dh); prop(dh, 'doghouse', 3); }
    dog(4.2, 8.3);
    for (let i = 0; i < 5; i++) bird(-6 + rnd() * 12, 13 + rnd() * 5, -4 + rnd() * 8, 0.9);
    { const mb = group(2.6, 0, 3.2); cap(0.08, 1.1, 0x6b4f3a, 0, 0.6, 0, mb); box(0.6, 0.5, 0.9, 0x2f6fde, 0, 1.35, 0, mb); box(0.06, 0.35, 0.18, 0xe63946, 0.33, 1.55, 0.2, mb); prop(mb, 'mailbox', 0.8); }
    const kinds = [['ball', 0xff4d6d], ['pot', 0xff6b9a], ['bucket', 0x3a86ff], ['chair', 0xffffff], ['duck', 0], ['ball', 0x8338ec], ['pot', 0xffd23f], ['chair', 0x06d6a0], ['bottle', 0x7fd1ff]];
    for (let i = 0; i < 16; i++) { const [k, c] = kinds[i % kinds.length]; item(k, (rnd() - .5) * 18, 3 + rnd() * 6, c); }
    for (let i = 0; i < 160; i++) prop(sph(0.09, [0xffffff, 0xffd23f, 0xff6b9a, 0xc77dff][i % 4], (rnd() - .5) * 30, 0.28, -4 + rnd() * 24), 'flower', 0.05).castShadow = false;
    grass = grassField(16000, 38, -6, 24, (x, z) => Math.abs(x) < 1.1 && z > -7);
    person(-2.2, 10, 0.35, 1, true); person(5.5, 4.5, -0.6, 0.95); person(-8, 3, 0.8, 0.9);
    W_.center.set(-1, 0, 5);
  }
  function street() {
    scene.fog.near = 50; scene.fog.far = 180;
    const ground = add(new THREE.Mesh(new THREE.PlaneGeometry(500, 500), M(0x8f8f8f)), scene, false); ground.rotation.x = -Math.PI / 2; W_.ground = ground;
    const road = add(new THREE.Mesh(new THREE.PlaneGeometry(14, 400), texMat((() => { const tx = TEX.asphalt(); tx.repeat.set(2, 60); return tx; })(), {roughness: 0.8})), scene, false); road.rotation.x = -Math.PI / 2; road.position.set(0, 0.02, 0);
    for (let z = -150; z < 60; z += 6) { const l = add(new THREE.Mesh(new THREE.PlaneGeometry(0.3, 2.6), M(0xf2f2f2)), scene, false); l.rotation.x = -Math.PI / 2; l.position.set(0, 0.03, z); }
    for (let x = -6; x <= 6; x += 1.4) { const c = add(new THREE.Mesh(new THREE.PlaneGeometry(0.8, 4), M(0xffffff)), scene, false); c.rotation.x = -Math.PI / 2; c.position.set(x, 0.03, 4); }
    for (const sx of [-1, 1]) { const sw = box(6, 0.35, 400, 0xc9c4ba, sx * 10, 0.17, -40); const tx = TEX.pavement(); tx.repeat.set(3, 200); sw.material = texMat(tx, {roughness: 0.85}); box(0.35, 0.4, 400, 0xa8a39a, sx * 7.1, 0.2, -40); }
    const palette = [0xe9c46a, 0x8ecae6, 0xf4a261, 0xcdb4db, 0xa8dadc, 0xffcad4, 0xb5e48c, 0xd4a373];
    for (const sx of [-1, 1]) for (let z = 12, i = 0; z > -160; i++) {
      const w = 9 + rnd() * 5, h = 10 + rnd() * 26, d = 10;
      const b = group(sx * (14 + d / 2), 0, z - w / 2); W_.buildings.push(b);
      const col = palette[Math.floor(rnd() * palette.length)];
      const facade = box(d, h, w, col, 0, h / 2, 0, b); if (rnd() < 0.45) { const tx = TEX.brick('#' + new THREE.Color(col).getHexString()); tx.repeat.set(w / 3, h / 3); facade.material = texMat(tx); }
      const fx_ = -sx * (d / 2 + 0.05);
      { const aw = group(fx_ - sx * 0.7, 3.3, 0, b); const awc = [0xe63946, 0x2a9d8f, 0xffb703, 0x1d3557][Math.floor(rnd() * 4)];
        for (let k = 0; k < 6; k++) { const st = box(1.6, 0.12, w * 0.8 / 6, k % 2 ? 0xffffff : awc, 0, 0, -w * 0.4 + (k + 0.5) * w * 0.8 / 6, aw); st.rotation.z = sx * 0.35; }
        const sign = box(0.25, 1.0, w * 0.5, [0xffd23f, 0xff6b9a, 0x8ecae6, 0xffffff][Math.floor(rnd() * 4)], fx_ - sx * 0.12, 4.6, 0, b, {emissive: 0x444444, emissiveIntensity: 0.3});
        box(0.2, 2.6, 1.6, 0x5a3a22, fx_ - sx * 0.05, 1.3, w * 0.25, b); box(0.15, 2.2, 2.4, 0x9fd6ff, fx_ - sx * 0.06, 1.5, -w * 0.15, b, {roughness: 0.05, metalness: 0.3}); }
      for (let y = 6.2; y < h - 3; y += 6.4) { if (rnd() < 0.55) { const bal = group(fx_ - sx * 0.6, y - 0.9, (rnd() - 0.5) * (w - 4), b); box(1.2, 0.15, 2.6, 0xe0e0e0, 0, 0, 0, bal); for (let r = -1.2; r <= 1.2; r += 0.4) cyl(0.03, 0.03, 0.8, 0x444444, -sx * 0.55, 0.45, r, bal, {}, 6); box(0.05, 0.05, 2.6, 0x444444, -sx * 0.55, 0.85, 0, bal); if (rnd() < 0.5) sph(0.3, 0x4caf50, 0, 0.35, 0.7, bal); }
        if (rnd() < 0.4) box(0.6, 0.5, 0.9, 0xdddddd, fx_ - sx * 0.3, y + 1.2, (rnd() - 0.5) * (w - 3), b); }        // balconies, AC units
      if (rnd() < 0.5) { cyl(0.9, 0.9, 1.6, 0x8d6e63, (rnd() - .5) * 3, h + 1.3, (rnd() - .5) * 3, b, {}, 14); } else { cyl(0.04, 0.04, 3, 0x777777, 0, h + 2, 0, b, {}, 6); }   // water tank / antenna
      for (let y = 2.5; y < h - 1.5; y += 3.2) for (let k = -w / 2 + 1.6; k < w / 2 - 1; k += 2.4) { const win = box(0.15, 1.8, 1.4, 0x9fd6ff, -sx * (d / 2 + 0.02), y, k, b, {roughness: 0.08, metalness: 0.3, emissive: 0x335577, emissiveIntensity: 0.1}); W_.lights.push(win); }
      box(d + 0.6, 0.5, w + 0.6, 0xffffff, 0, h + 0.25, 0, b);
      prop(b, 'building', 40); z -= w + 1.5;
    }
    for (let z = 8; z > -120; z -= 14) for (const sx of [-1, 1]) { const lp = group(sx * 7.8, 0, z); cyl(0.12, 0.15, 6, 0x444444, 0, 3, 0, lp, {}, 10); box(1.2, 0.25, 0.5, 0x444444, -sx * 0.5, 6, 0, lp); W_.lights.push(sph(0.25, 0xfff3c4, -sx * 0.9, 5.8, 0, lp, {emissive: 0xffe9a0, emissiveIntensity: 0.2})); prop(lp, 'lamp', 2); }
    for (const z of [-4, -30, -60]) tree(-9.5, z, 0.8), tree(9.5, z - 10, 0.8);
    { const tl = group(-7.4, 0, 6.2); cyl(0.12, 0.14, 4.4, 0x333333, 0, 2.2, 0, tl, {}, 10); box(0.6, 1.6, 0.55, 0x222222, 0, 4.6, 0, tl);
      W_.tlights = [0xff2a2a, 0xffc300, 0x2ecc71].map((c, i) => sph(0.18, c, 0, 5.1 - i * 0.5, 0.3, tl, {emissive: c, emissiveIntensity: 0.1})); prop(tl, 'lamp', 2); }
    for (const [bx, bz] of [[9.2, 1], [-9.2, -14]]) { const bn = group(bx, 0.35, bz); bn.rotation.y = bx > 0 ? -Math.PI / 2 : Math.PI / 2; box(2.4, 0.12, 0.7, 0x8d5a3b, 0, 0.5, 0, bn); box(2.4, 0.6, 0.1, 0x8d5a3b, 0, 0.85, -0.3, bn); for (const lx of [-1, 1]) box(0.1, 0.5, 0.6, 0x333333, lx, 0.25, 0, bn); prop(bn, 'bench', 1); }
    { const hy = group(7.8, 0.35, -3); cyl(0.22, 0.25, 0.8, 0xe63946, 0, 0.4, 0, hy, {}, 14); sph(0.24, 0xe63946, 0, 0.85, 0, hy); for (const sx_ of [-1, 1]) { const n = cyl(0.08, 0.08, 0.25, 0xe63946, sx_ * 0.25, 0.5, 0, hy, {}, 8); n.rotation.z = Math.PI / 2; } prop(hy, 'hydrant', 0.8); }
    { const mh = cyl(0.7, 0.7, 0.04, 0x2b2b2b, 2.5, 0.04, -10, scene, {metalness: 0.6, roughness: 0.5}, 24); mh.castShadow = false; }
    for (let i = 0; i < 6; i++) bird(-5 + rnd() * 10, 16 + rnd() * 6, -10 + rnd() * 10, 0.8);
    // cars run along the road (car length is its local x axis, nose at -x): right-hand traffic,
    // heading away from camera (-z) on the right side, towards camera (+z) on the left; parked ones parallel to the kerb
    const AWAY = -Math.PI / 2, TOWARD = Math.PI / 2;
    car(5.7, -3, AWAY, 0xe63946); car(5.7, -21, AWAY, 0xffb703); car(5.7, -46, AWAY, 0x8338ec);           // parked, right kerb
    car(-5.7, -11, TOWARD, 0x1d70b8); car(-5.7, -32, TOWARD, 0x2a9d8f);                                     // parked, left kerb
    car(2.6, -62, AWAY, 0xffffff); car(-2.6, -80, TOWARD, 0xf4a261);                                        // in traffic, far away
    const kinds = [['bin', 0x2e7d32], ['bottle', 0x7fd1ff], ['phone', 0], ['bin', 0x1565c0], ['bucket', 0xff9f1c]];
    for (let i = 0; i < 10; i++) { const [k, c] = kinds[i % kinds.length]; item(k, (rnd() < .5 ? -1 : 1) * (8.5 + rnd() * 2.5), 8 - rnd() * 30, c); }
    person(-1.5, 9, 0.2, 1, true); person(8.6, 4, -1.2, 0.95); person(-9, -2, 1.4, 0.95); person(9.2, -8, -1.7, 0.95); person(2.5, 5.5, -0.4, 0.9);
    W_.center.set(0, 0, 0);
  }
  function beach() {
    skyU.bot.value = new THREE.Color(0xc6ecff).convertSRGBToLinear(); SKY0.bot.copy(skyU.bot.value);
    const ground = add(new THREE.Mesh(new THREE.PlaneGeometry(500, 500, 80, 80), texMat(TEX.sand(), {roughness: 0.95})), scene, false); ground.rotation.x = -Math.PI / 2; W_.ground = ground;
    { const p = ground.geometry.attributes.position; for (let i = 0; i < p.count; i++) p.setZ(i, Math.sin(p.getX(i) * 0.3) * 0.08 + (rnd() - .5) * 0.06); ground.geometry.computeVertexNormals(); }
    const water = add(new THREE.Mesh(new THREE.PlaneGeometry(600, 300, 120, 60), new THREE.MeshPhysicalMaterial({color: 0x1ca3c9, roughness: 0.08, metalness: 0.1, clearcoat: 1, transparent: true, opacity: 0.92})), scene, false);
    water.rotation.x = -Math.PI / 2; water.position.set(0, 0.25, -158); W_.water = water; water.userData.base = water.geometry.attributes.position.array.slice();
    const foam = add(new THREE.Mesh(new THREE.PlaneGeometry(600, 2.2), M(0xffffff, {transparent: true, opacity: 0.8})), scene, false); foam.rotation.x = -Math.PI / 2; foam.position.set(0, 0.28, -8.5); W_.foam = foam;
    for (const [x, z, s] of [[-11, 2, 1.1], [12, -2, 1.2], [-20, -4, 1.0], [22, 6, 1.3], [-17, 14, 0.9]]) tree(x, z, s, true);
    for (const [x, z, c] of [[-6, 4, 0xff4d6d], [5, 8, 0x3a86ff], [10, 3, 0xffd23f]]) { item('umbrella', x, z, c); const tw = box(1.8, 0.06, 3.2, [0xffffff, 0x06d6a0, 0xff9f1c][Math.floor(rnd() * 3)], x + 1.2, 0.05, z + 1); prop(tw, 'towel', 0.2); }
    for (let i = 0; i < 6; i++) item(['ball', 'bucket', 'bottle'][i % 3], (rnd() - .5) * 20, 2 + rnd() * 10, [0xff4d6d, 0x3a86ff, 0x7fd1ff][i % 3]);
    for (let i = 0; i < 25; i++) { const sh = sph(0.12 + rnd() * 0.1, [0xfff0e0, 0xffc8a0, 0xffffff][i % 3], (rnd() - .5) * 30, 0.08, -6 + rnd() * 20); sh.scale.y = 0.5; prop(sh, 'shell', 0.05); }
    { const boat = group(14, 0.3, -40); box(7, 1.6, 2.6, 0xffffff, 0, 0.8, 0, boat); box(2.6, 1.6, 2, 0x1d3557, 0.6, 2.2, 0, boat); prop(boat, 'boat', 5); W_.vehicles.push(boat); }
    { const lt = group(-14, 0, -3); lt.rotation.y = 0.4; for (const [lx, lz] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) cyl(0.1, 0.12, 3.6, 0xf5f5f5, lx, 1.8, lz, lt, {}, 8);
      box(2.8, 0.2, 2.8, 0xffffff, 0, 3.6, 0, lt); box(2.6, 1.8, 2.6, 0xe63946, 0, 4.6, 0, lt); box(2.0, 0.8, 0.1, 0x9fd6ff, 0, 4.9, 1.32, lt, {roughness: 0.05}); const rf = add(new THREE.Mesh(new THREE.CylinderGeometry(0.01, 2.4, 0.9, 4, 1), M(0xffffff)), lt); rf.rotation.y = Math.PI / 4; rf.position.y = 5.95;
      cyl(0.04, 0.04, 2.2, 0xdddddd, 1.2, 7.1, 1.2, lt, {}, 6); W_.flag = box(1.0, 0.6, 0.03, 0xe63946, 1.72, 7.8, 1.2, lt); prop(lt, 'tower', 8); }
    { const sc = group(3, 0, 12); cyl(1.1, 1.3, 0.8, 0xe8c98e, 0, 0.4, 0, sc); for (let i = 0; i < 4; i++) { const a = i * Math.PI / 2; cyl(0.32, 0.36, 1.0, 0xe8c98e, Math.cos(a) * 1.05, 0.9, Math.sin(a) * 1.05, sc, {}, 10); const tp = add(new THREE.Mesh(new THREE.ConeGeometry(0.38, 0.5, 10), M(0xdcb878)), sc); tp.position.set(Math.cos(a) * 1.05, 1.65, Math.sin(a) * 1.05); }
      cyl(0.5, 0.6, 1.1, 0xe8c98e, 0, 1.35, 0, sc); cyl(0.02, 0.02, 0.8, 0x6b4f3a, 0, 2.3, 0, sc, {}, 6); box(0.35, 0.22, 0.02, 0xff4d6d, 0.18, 2.55, 0, sc); prop(sc, 'sandcastle', 2); }
    for (const [cx, cz, c] of [[-3, 6, 0x06d6a0], [8.5, 7, 0xff9f1c]]) { const ch = group(cx, 0, cz); ch.rotation.y = rnd() - 0.5; box(1.1, 0.08, 1.6, c, 0, 0.55, 0, ch).rotation.x = -0.15; box(1.1, 0.08, 1.1, c, 0, 0.95, -0.95, ch).rotation.x = -1.0; for (const lx of [-0.5, 0.5]) for (const lz of [-0.7, 0.6]) cyl(0.03, 0.03, 0.55, 0xdddddd, lx, 0.27, lz, ch, {}, 6); prop(ch, 'chair', 0.8); }
    { const sb = box(0.7, 0.12, 2.6, 0x3a86ff, -8, 1.2, 10, scene); sb.rotation.x = 1.2; sb.rotation.y = 0.3; prop(sb, 'surfboard', 0.6); }
    { const co = group(5.5, 0, 10); box(1.0, 0.7, 0.7, 0x1d70b8, 0, 0.35, 0, co); box(1.05, 0.12, 0.75, 0xffffff, 0, 0.75, 0, co); prop(co, 'cooler', 0.8); }
    for (let i = 0; i < 6; i++) bird(-8 + rnd() * 16, 12 + rnd() * 5, -6 + rnd() * 8, 1.0);
    person(-2, 9, 0.3, 1, true); person(6, 5, -0.8, 0.95); person(-9, 7, 0.9, 0.9);
    W_.center.set(0, 0, 2);
  }
  ({backyard, street, beach})[PLACES.includes(spec.place) ? spec.place : 'backyard']();

  // ---------------------------------------------------------------- particle helper (instanced spheres)
  function particles(n, color, size, opts = {}) {
    const mesh = new THREE.InstancedMesh(new THREE.SphereGeometry(size, 10, 8), opts.mat || M(color, opts.m || {}), n); mesh.castShadow = !!opts.shadow; scene.add(mesh);
    const d = []; for (let i = 0; i < n; i++) d.push({a: rnd(), b: rnd(), c: rnd(), e: rnd()});
    const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3();
    mesh.userData.set = (fn) => { for (let i = 0; i < n; i++) { const r = fn(d[i], i, p, s); if (r === false) s.setScalar(0); m4.compose(p, q, s); mesh.setMatrixAt(i, m4); } mesh.instanceMatrix.needsUpdate = true; };
    return mesh;
  }

  // ---------------------------------------------------------------- shot focus: what this scene's narration is about
  const SMALL = ['ball', 'pot', 'bucket', 'chair', 'duck', 'bottle', 'bin', 'phone', 'umbrella', 'mailbox', 'shell', 'towel', 'cooler', 'surfboard', 'bench', 'hydrant', 'sandcastle', 'doghouse'];
  const FOCI = ['objects', 'car', 'house', 'trees', 'sky', 'horizon', 'ground', 'crowd', 'person', 'wide'];
  const focus = FOCI.includes(spec.focus) ? spec.focus : null;
  const _ft = {};
  const nearestTo = (list, from) => { let best = null, bd = 1e9; for (const o of list) { const b = o.userData && o.userData.base ? o.userData.base : o.position; const d = b.distanceTo(from); if (d < bd) { bd = d; best = o; } } return best; };
  function focusTarget(f) {
    if (f in _ft) return _ft[f];
    const c = W_.center; let o = null;
    if (f === 'car') o = nearestTo(W_.vehicles, new THREE.Vector3(c.x, 0, c.z + 2));
    else if (f === 'house') o = nearestTo(W_.buildings, new THREE.Vector3(c.x, 0, c.z - 8));
    else if (f === 'trees') o = nearestTo(W_.trees, c);
    else if (f === 'objects') {   // prefer the things the narration is about (glass -> bottles, plastic -> buckets, chairs...)
      const PREF = {glass: ['bottle'], windows: ['bottle'], plastic: ['bucket', 'chair', 'duck', 'bin', 'ball', 'bottle'], metal: ['mailbox', 'bin', 'bench', 'hydrant'], water: ['bucket', 'bottle']};
      const all = W_.props.filter(q => SMALL.includes(q.userData.kind)), pref = all.filter(q => (PREF[String(spec.target || '').toLowerCase()] || []).includes(q.userData.kind));
      o = nearestTo(pref.length ? pref : all, new THREE.Vector3(c.x, 0, c.z + 4)); }
    if (o) { const bb = new THREE.Box3().setFromObject(o), c3 = bb.getCenter(new THREE.Vector3()), sz = bb.getSize(new THREE.Vector3());
      o.userData.fOff = c3.sub(o.getWorldPosition(new THREE.Vector3())); o.userData.fR = Math.min(10, Math.max(0.9, Math.max(sz.x, sz.y, sz.z) / 2)); }
    return (_ft[f] = o);
  }
  // hide whatever stands between the camera and the subject (people, trees, small props), restored next frame
  const _seg = new THREE.Vector3(), _ap = new THREE.Vector3(), _q = new THREE.Vector3();
  function hideOccluders(keep) {
    _seg.subVectors(look, camPos); const L = _seg.length(); _seg.normalize();
    const test = (o, rad, yo) => { if (o === keep || !o.visible) return; o.getWorldPosition(_q); _q.y += yo; _ap.subVectors(_q, camPos); const along = _ap.dot(_seg);
      if (along < 0.3 || along > Math.min(L * 0.92, 40)) return; const d = _ap.addScaledVector(_seg, -along).length(); if (d < rad) { o.visible = false; W_.occl.push(o); } };
    for (const P of W_.people) if (P.g !== keep) test(P.g, 2.1, 1.8);
    for (const tr of W_.trees) test(tr, 2.6, 3.5);
    for (const o of W_.props) if (SMALL.includes(o.userData.kind) || o.userData.kind === 'car' || o.userData.kind === 'lamp' || o.userData.kind === 'tower') test(o, o.userData.kind === 'car' ? 2.4 : 1.1, 0.6);
  }

  // ---------------------------------------------------------------- events
  // each: init() once, update(p, t) per frame. p: 0..1 progress across the video.
  const fx = {shake: 0, wind: 0, tint: null, minY: 0};
  const target = String(spec.target || '').toLowerCase();
  const matches = (o) => !target || target === 'all' || o.userData.kind === target || (target === 'plastic' && ['bucket', 'chair', 'bottle', 'duck', 'bin', 'ball', 'phone'].includes(o.userData.kind)) ||
    (target === 'water' && o === W_.water) || (target === 'trees' && o.userData.kind === 'tree') || (target === 'cars' && o.userData.kind === 'car') || (target === 'metal' && ['car', 'lamp', 'mailbox'].includes(o.userData.kind));
  const ON = 0.15, OFF = 0.92;   // event starts at p=ON, aftermath after p=OFF
  const E = {
    gravity: {
      init() { this.dust = particles(260, 0x8a6d4a, 0.07); this.ring = new THREE.Mesh(new THREE.TorusGeometry(1, 0.12, 12, 64), new THREE.MeshBasicMaterial({color: 0xffffff, transparent: true, opacity: 0})); this.ring.rotation.x = Math.PI / 2; this.ring.position.copy(W_.center).setY(0.3); scene.add(this.ring); },
      update(p, t) {
        const g = clamp((p - ON) / (OFF - ON)) * 9, back = p > OFF ? (p - OFF) / (1 - OFF) * 3 : 0;
        for (const o of W_.props) { const u = o.userData, lift = (u.kind === 'building' || u.kind === 'house' ? 1.5 : u.kind === 'tree' ? 6 : u.kind === 'car' || u.kind === 'boat' ? 5 : 3 + u.rnd * 8) / Math.sqrt(u.mass);
          let up = lift * (1 - Math.exp(-Math.max(0, g - u.rnd * 1.5) * 0.45)) * 2.2; if (back > 0) up *= 1 - Math.min(1, back * back * 2.2);
          o.position.y = u.base.y + up; const r = Math.max(0, g - u.rnd * 1.5) * (back > 0 ? 0 : 1) * 0.35 / Math.sqrt(u.mass);
          o.rotation.set(u.baseRot.x + u.spin.x * r, u.baseRot.y + u.spin.y * r, u.baseRot.z + u.spin.z * r); }
        for (const P of W_.people) { P.mode = g > 0 && back < 0.3 ? 'float' : 'idle'; P.k = clamp(g / 2); P.lift = (2.2 * (1 - Math.exp(-g * 0.35)) + Math.sin(t * 2.3 + P.ph) * 0.15 * P.k) * (back > 0 ? 1 - Math.min(1, back * back * 3) : 1); }
        this.dust.userData.set((d, i, pp, s) => { pp.set(W_.center.x + (d.a - .5) * 40, 0.1 + Math.max(0, g) * (0.5 + d.b * 2.5) * 0.7 * (back > 0 ? Math.max(0, 1 - back * 2) : 1), W_.center.z - 10 + d.c * 25); s.setScalar(g > 0 ? 1 : 0); });
        const rg = (p - ON) * 30; this.ring.scale.setScalar(1 + Math.max(0, rg) * 22); this.ring.material.opacity = rg > 0 && rg < 0.8 ? 0.7 * (1 - rg / 0.8) : 0;
        if (W_.water) { W_.water.position.y = 0.25 + Math.max(0, g) * 0.6 * (back > 0 ? 0 : 1); }
        fx.shake = back > 0 && back < 1 ? (1 - back) * 0.6 : 0;
      }
    },
    vanish: {
      init() { this.poofs = particles(400, 0xffffff, 0.09, {m: {emissive: 0xffffff, emissiveIntensity: 0.6, transparent: true, opacity: 0.9}}); this.list = W_.props.filter(matches);
        if (['glass', 'windows', 'window'].includes(target)) { this.list = []; scene.traverse(m => { if (m.isMesh && m.material && m.material.color && m.material.color.b > 0.8 && m.material.color.r < 0.75 && m.material.roughness < 0.2 && !m.userData.kind) { m.userData = {kind: 'glass', base: m.position.clone(), baseScale: m.scale.clone(), rnd: rnd()}; this.list.push(m); } }); }
        if (!this.list.length && target && !['water', 'oxygen', 'air'].includes(target)) this.list = W_.props.filter(o => !['building', 'house', 'tree'].includes(o.userData.kind));   // unknown target: everyday things vanish
        if (!target) this.list = W_.props.filter(o => !['building', 'house', 'tree'].includes(o.userData.kind)); if (target === 'water' && W_.water) this.list.push(W_.water); this.list.forEach((o, i) => o.userData.vt = ON + 0.05 + (i / Math.max(1, this.list.length)) * 0.45);
        const fo = focus && focusTarget(focus); const p0 = spec.p0 ?? 0, p1 = spec.p1 ?? 1;
        if (fo) {   // what is on screen vanishes on screen: the object itself if it is a target, else its target parts (e.g. a building's windows)
          if (this.list.includes(fo) || !target || target === 'all') { if (!this.list.includes(fo)) this.list.push(fo); fo.userData.vt = Math.max(ON, p0 + 0.45 * (p1 - p0)); }
          else { let i = 0; fo.traverse(m => { if (m !== fo && this.list.includes(m)) m.userData.vt = Math.max(ON, p0 + (0.2 + 0.5 * ((i++ * 0.137) % 1)) * (p1 - p0)); }); } }
        if (focus === 'objects') this.list.filter(o => SMALL.includes(o.userData.kind)).forEach((o, i) => o.userData.vt = Math.max(ON, p0 + (0.25 + 0.12 * (i % 5)) * (p1 - p0))); },
      update(p, t) {
        for (const o of this.list) { const k = clamp((p - (o.userData.vt || ON)) / 0.05); const sc = 1 - ease(k); o.visible = sc > 0.01;
          if (o === W_.water) { o.position.y = 0.25 - ease(clamp((p - ON) / 0.5)) * 6; o.visible = true; continue; }
          o.scale.set(o.userData.baseScale.x * (1 + k * 0.3) * sc + 1e-4, o.userData.baseScale.y * sc + 1e-4, o.userData.baseScale.z * (1 + k * 0.3) * sc + 1e-4); }
        const L = this.list.filter(o => o !== W_.water);
        this.poofs.userData.set((d, i, pp, s) => { const o = L[i % Math.max(1, L.length)]; if (!o) return false; const k = (p - (o.userData.vt || ON)) / 0.12; if (k < 0 || k > 1) return false;
          const a = d.a * 6.28, r = k * (0.6 + d.b * 1.6); pp.set(o.position.x + Math.cos(a) * r, o.userData.base.y + 0.6 + (d.c - 0.3) * 2 * k, o.position.z + Math.sin(a) * r); s.setScalar(1 - k); });
        for (const P of W_.people) { P.mode = p > ON + 0.05 ? 'flail' : 'idle'; P.k = clamp((p - ON) * 6) * 0.7; P.lift = 0; }
        if (target === 'water' || target === 'oxygen' || target === 'air') { const k = ease(clamp((p - ON) / 0.6)); skyU.top.value.lerpColors(SKY0.top, new THREE.Color(0x0a0a1a), target === 'water' ? 0 : k); }
      }
    },
    flood: {
      init() {
        this.water = add(new THREE.Mesh(new THREE.PlaneGeometry(400, 400, 100, 100), new THREE.MeshPhysicalMaterial({color: 0x2a8fbf, roughness: 0.1, clearcoat: 1, transparent: true, opacity: 0.88, side: THREE.DoubleSide})), scene, false);
        this.water.rotation.x = -Math.PI / 2; this.water.position.y = -0.5; this.base = this.water.geometry.attributes.position.array.slice(); this.spray = particles(200, 0xffffff, 0.08, {m: {transparent: true, opacity: 0.8}});
      },
      update(p, t) {
        const lvl = -0.5 + ease(clamp((p - ON) / (0.95 - ON))) * 7.5; this.water.position.y = lvl;
        const a = this.water.geometry.attributes.position; for (let i = 0; i < a.count; i++) a.setZ(i, Math.sin(this.base[i * 3] * 0.15 + t * 1.8) * 0.25 + Math.cos(this.base[i * 3 + 1] * 0.2 + t * 1.3) * 0.2); a.needsUpdate = true; this.water.geometry.computeVertexNormals();
        for (const o of W_.props) { const u = o.userData; const sub = lvl - u.base.y; const fl = ['building', 'house', 'tree', 'lamp', 'fence'].includes(u.kind) ? 0 : 1;
          if (fl && sub > 0.2) { o.position.y = lvl - 0.2 + Math.sin(t * 1.5 + u.rnd * 6) * 0.15; o.position.x = u.base.x + sub * (u.rnd - .5) * 1.5 + Math.sin(t * 0.4 + u.rnd) * 0.5; o.rotation.z = Math.sin(t + u.rnd * 6) * 0.2; } }
        for (const P of W_.people) { const sub = lvl - 0.3; P.mode = sub > 0 ? 'flail' : (p > ON ? 'run' : 'idle'); P.k = clamp((p - ON) * 4); P.lift = Math.max(0, sub - 2); P.run.set(0, 0, p > ON && sub <= 0 ? -(p - ON) * 6 : 0); }
        this.spray.userData.set((d, i, pp, s) => { if (lvl < 0) return false; pp.set((d.a - .5) * 30, lvl + 0.2 + Math.abs(Math.sin(t * 3 + d.b * 6)) * 0.6, -5 + d.c * 25); s.setScalar(0.6 + d.e); });
        fx.wind = clamp((p - ON) * 2) * 0.4; fx.minY = lvl + 1.6;   // camera stays above the water
      }
    },
    quake: {
      init() { this.cracks = []; for (let i = 0; i < 14; i++) { const c = add(new THREE.Mesh(new THREE.BoxGeometry(0.25, 0.05, 3 + rnd() * 5), M(0x2b2118)), scene, false); c.position.set(W_.center.x + (rnd() - .5) * 20, 0.05, W_.center.z + (rnd() - .5) * 16); c.rotation.y = rnd() * 3; c.scale.z = 0.001; c.userData.t = ON + rnd() * 0.5; this.cracks.push(c); }
        this.dust = particles(300, 0xb59b7a, 0.16, {m: {transparent: true, opacity: 0.6}}); },
      update(p, t) {
        const k = clamp((p - ON) / 0.1) * (p > OFF ? Math.max(0, 1 - (p - OFF) * 12) : 1), amp = k * (0.25 + 0.2 * Math.sin(t * 0.7));
        fx.shake = amp * 1.4;
        for (const o of W_.props) { const u = o.userData; const j = amp * (u.kind === 'building' ? 0.08 : 0.25);
          o.position.x = u.base.x + Math.sin(t * 37 + u.rnd * 9) * j; o.position.z = u.base.z + Math.cos(t * 31 + u.rnd * 7) * j;
          const fall = ['lamp', 'tree', 'fence', 'mailbox', 'umbrella', 'bin'].includes(u.kind) ? ease(clamp((p - ON - 0.2 - u.rnd * 0.4) / 0.08)) : 0;
          o.rotation.z = u.baseRot.z + fall * (u.rnd > .5 ? 1.45 : -1.45) + Math.sin(t * 29 + u.rnd) * amp * 0.05; if (u.kind === 'building') o.rotation.z = Math.sin(t * 23 + u.rnd) * amp * 0.015 + ease(clamp((p - 0.6 - u.rnd * 0.3) / 0.2)) * (u.rnd - .5) * 0.25; }
        for (const c of this.cracks) c.scale.z = 0.001 + ease(clamp((p - c.userData.t) / 0.15));
        for (const P of W_.people) { P.mode = p > ON ? 'cover' : 'idle'; P.k = clamp((p - ON) * 8); P.lift = 0; P.g.rotation.x = Math.sin(t * 30 + P.ph) * amp * 0.05; }
        this.dust.userData.set((d, i, pp, s) => { if (k <= 0) return false; pp.set(W_.center.x + (d.a - .5) * 40, (d.b * 3) * k, W_.center.z - 15 + d.c * 30); s.setScalar(0.8 + d.e * 1.5); });
      }
    },
    meteor: {
      init() { this.n = 9; this.rocks = []; for (let i = 0; i < this.n; i++) { const g = group(); const r = sph(0.9 + rnd() * 0.8, 0x5a3a22, 0, 0, 0, g, {roughness: 0.9}); const fire = sph(1.6, 0xff7b00, 0, 0, 0, g, {emissive: 0xff5500, emissiveIntensity: 3, transparent: true, opacity: 0.8}); fire.castShadow = false;
          g.userData = {t: ON + 0.04 + i * (0.7 / this.n) + rnd() * 0.03, to: new THREE.Vector3(W_.center.x + (rnd() - .5) * 40, 0, W_.center.z - 30 - rnd() * 40), from: new THREE.Vector3(60 + rnd() * 60, 140, -200)}; this.rocks.push(g); }
        this.trail = particles(500, 0xff9a3c, 0.35, {m: {emissive: 0xff6a00, emissiveIntensity: 2.5, transparent: true, opacity: 0.85}});
        this.boom = particles(400, 0xffb347, 0.5, {m: {emissive: 0xff7b00, emissiveIntensity: 3, transparent: true, opacity: 0.9}});
        this.light = new THREE.PointLight(0xff7a2a, 0, 200, 1.5); scene.add(this.light); },
      update(p, t) {
        let flash = 0;
        for (const g of this.rocks) { const u = g.userData, k = (p - u.t) / 0.06; g.visible = k > 0 && k < 1; if (g.visible) g.position.lerpVectors(u.from, u.to, k); if (k >= 1 && k < 1.5) flash = Math.max(flash, 1.5 - k); }
        this.trail.userData.set((d, i, pp, s) => { const g = this.rocks[i % this.n], u = g.userData, k = (p - u.t) / 0.06 - d.a * 0.25; if (k < 0 || k > 1) return false; pp.lerpVectors(u.from, u.to, k); pp.x += (d.b - .5) * 2; pp.y += (d.c - .5) * 2; s.setScalar(1 - d.a); });
        this.boom.userData.set((d, i, pp, s) => { const g = this.rocks[i % this.n], u = g.userData, k = ((p - u.t) / 0.06 - 1) * 1.2; if (k < 0 || k > 1) return false; const a = d.a * 6.28, r = k * (8 + d.b * 10); pp.set(u.to.x + Math.cos(a) * r, k * (4 + d.c * 14) - k * k * 6, u.to.z + Math.sin(a) * r); s.setScalar((1 - k) * (1 + d.e * 2)); });
        this.light.intensity = flash * 9000; this.light.position.set(W_.center.x, 30, W_.center.z - 30);
        fx.shake = flash * 1.2; const red = clamp((p - ON) * 2); skyU.top.value.lerpColors(SKY0.top, new THREE.Color(0x6b2d1a).convertSRGBToLinear(), red * 0.6); skyU.bot.value.lerpColors(SKY0.bot, new THREE.Color(0xffa060).convertSRGBToLinear(), red * 0.7); scene.fog.color.lerpColors(SKY0.fog, new THREE.Color(0xd9824a), red * 0.6);
        for (const P of W_.people) { P.mode = p > ON + 0.05 ? 'run' : 'idle'; P.k = clamp((p - ON) * 6); P.lift = 0; P.run.set(Math.sin(P.ph) * 2 * P.k, 0, (p - ON) * 8 * P.k); }
      }
    },
    darkness: {
      init() { this.windows = W_.lights; },
      update(p, t) { const k = ease(clamp((p - ON) / 0.12));
        sun.intensity = SKY0.sun * (1 - k); hemi.intensity = SKY0.hemi * (1 - k * 0.92) + 0.05; sunDisk.visible = k < 0.95; sunDisk.material.color.setHSL(0.12, 1, 0.85 * (1 - k));
        skyU.top.value.lerpColors(SKY0.top, new THREE.Color(0x010208), k); skyU.bot.value.lerpColors(SKY0.bot, new THREE.Color(0x0a0f22), k); skyU.stars.value = k; scene.fog.color.lerpColors(SKY0.fog, new THREE.Color(0x05070f), k);
        const cold = ease(clamp((p - 0.45) / 0.45)); for (const o of W_.lights) if (o.material.emissive) o.material.emissiveIntensity = 0.1 + k * 2.2;
        for (const P of W_.people) { P.mode = cold > 0.2 ? 'shiver' : p > ON ? 'flail' : 'idle'; P.k = clamp((p - ON) * 5); P.lift = 0; }
        if (grass) grass.material.color.setRGB(1 - cold * 0.5, 1 - cold * 0.3, 1 + cold * 0.4);
        clouds.forEach(c => c.visible = k < 0.6); }
    },
    freeze: {
      init() { this.snow = particles(900, 0xffffff, 0.07, {m: {emissive: 0xffffff, emissiveIntensity: 0.4}}); this.ice = []; for (const o of W_.props) o.traverse(m => { if (m.isMesh && m.material && m.material.color) { m.userData.c0 = m.material.color.clone(); this.ice.push(m); } });
        this.frost = add(new THREE.Mesh(new THREE.PlaneGeometry(500, 500), M(0xeaf6ff, {roughness: 0.3, transparent: true, opacity: 0})), scene, false); this.frost.rotation.x = -Math.PI / 2; this.frost.position.y = 0.06; },
      update(p, t) { const k = ease(clamp((p - ON) / (0.85 - ON))); const iceC = new THREE.Color(0xcfe9ff);
        for (const m of this.ice) m.material.color.copy(m.userData.c0).lerp(iceC, k * 0.75);
        this.frost.material.opacity = k * 0.85; if (W_.water) W_.water.material.color.lerpColors(new THREE.Color(0x1ca3c9), new THREE.Color(0xe8f6ff), k), W_.water.material.roughness = 0.08 + k * 0.4;
        if (grass) grass.material.color.lerpColors(new THREE.Color(0xffffff), new THREE.Color(0xdff2ff), k);
        skyU.top.value.lerpColors(SKY0.top, new THREE.Color(0x8fb3c9).convertSRGBToLinear(), k); skyU.bot.value.lerpColors(SKY0.bot, new THREE.Color(0xe6f2fa).convertSRGBToLinear(), k); scene.fog.color.lerpColors(SKY0.fog, new THREE.Color(0xdbe9f2), k); scene.fog.near = lerp(45, 12, k); scene.fog.far = lerp(160, 90, k);
        sun.intensity = SKY0.sun * (1 - k * 0.6);
        this.snow.userData.set((d, i, pp, s) => { if (k <= 0.05) return false; const fall = (t * (1 + d.e) + d.b * 20) % 20; pp.set(W_.center.x + (d.a - .5) * 40 + Math.sin(t + d.c * 6) * 0.8, 20 - fall, W_.center.z - 12 + d.c * 30); s.setScalar(k); });
        for (const P of W_.people) { P.mode = k > 0.1 ? 'shiver' : 'idle'; P.k = k; P.lift = 0; }
        fx.wind = k * 0.3; }
    },
    heat: {
      init() { this.fires = []; for (let i = 0; i < 7; i++) this.fires.push({x: W_.center.x + (rnd() - .5) * 30, z: W_.center.z - 8 - rnd() * 20, t: 0.45 + rnd() * 0.35});
        this.flame = particles(700, 0xff7b00, 0.28, {m: {emissive: 0xff5a00, emissiveIntensity: 2.8, transparent: true, opacity: 0.85}}); this.smoke = particles(300, 0x3a3a3a, 0.9, {m: {transparent: true, opacity: 0.35, roughness: 1}});
        this.tint = []; for (const o of W_.props) o.traverse(m => { if (m.isMesh && m.material && m.material.color) { m.userData.c0 = m.material.color.clone(); this.tint.push(m); } }); },
      update(p, t) { const k = ease(clamp((p - ON) / (0.85 - ON)));
        skyU.top.value.lerpColors(SKY0.top, new THREE.Color(0xc4501a).convertSRGBToLinear(), k); skyU.bot.value.lerpColors(SKY0.bot, new THREE.Color(0xffc070).convertSRGBToLinear(), k); scene.fog.color.lerpColors(SKY0.fog, new THREE.Color(0xf0a060), k); scene.fog.near = lerp(45, 20, k);
        sun.color.lerpColors(new THREE.Color(0xffeccc), new THREE.Color(0xff9a50), k); sunDisk.scale.setScalar(1 + k * 3); sunDisk.material.color.lerpColors(new THREE.Color(0xfff6c8), new THREE.Color(0xff7b2a), k);
        if (grass) grass.material.color.lerpColors(new THREE.Color(0xffffff), new THREE.Color(0xd9b26a), k); if (W_.ground) W_.ground.material.color.lerpColors(new THREE.Color(spec.place === 'beach' ? 0xf0d9a6 : spec.place === 'street' ? 0x8f8f8f : 0x6fbf4a), new THREE.Color(0xc9a25a), k);
        for (const m of this.tint) if (m.parent && W_.trees.some(tr => tr === m.parent)) m.material.color.copy(m.userData.c0).lerp(new THREE.Color(0x8a5a2a), k);
        if (W_.water) W_.water.position.y = 0.25 - k * 3;
        this.flame.userData.set((d, i, pp, s) => { const f = this.fires[i % this.fires.length], kk = clamp((p - f.t) / 0.1); if (kk <= 0) return false; const life = (t * (1.2 + d.e) + d.a * 3) % 1; pp.set(f.x + (d.b - .5) * 2.5 * (1 - life), life * 5 * kk, f.z + (d.c - .5) * 2.5 * (1 - life)); s.setScalar((1 - life) * 1.6 * kk); });
        this.smoke.userData.set((d, i, pp, s) => { const f = this.fires[i % this.fires.length], kk = clamp((p - f.t) / 0.1); if (kk <= 0) return false; const life = (t * 0.3 + d.a) % 1; pp.set(f.x + (d.b - .5) * 3 + life * 6, 4 + life * 18, f.z + (d.c - .5) * 3); s.setScalar(life * 3 * kk); });
        for (const P of W_.people) { P.mode = k > 0.3 ? 'flail' : 'idle'; P.k = k; P.lift = 0; } }
    },
    storm: {
      init() { this.rain = particles(1400, 0xaad4ff, 0.05, {m: {transparent: true, opacity: 0.6}}); this.bolt = new THREE.PointLight(0xdde8ff, 0, 400, 1); scene.add(this.bolt); this.debris = particles(160, 0x6b8f4e, 0.12); },
      update(p, t) { const k = ease(clamp((p - ON) / 0.25)); fx.wind = k * 1.4;
        skyU.top.value.lerpColors(SKY0.top, new THREE.Color(0x1a1f2b), k); skyU.bot.value.lerpColors(SKY0.bot, new THREE.Color(0x4a5566), k); scene.fog.color.lerpColors(SKY0.fog, new THREE.Color(0x3d4450), k); scene.fog.near = lerp(45, 15, k); scene.fog.far = lerp(160, 80, k);
        sun.intensity = SKY0.sun * (1 - k * 0.8); clouds.forEach(c => { c.position.x += 0.4 * k; c.position.y = Math.max(22, c.position.y - 0.02 * k); c.children.forEach(b => b.material.color.setScalar(1 - k * 0.6)); });
        const strike = k > 0.3 && ((t * 0.9) % 2.3) < 0.12; this.bolt.intensity = strike ? 60000 : 0; this.bolt.position.set(W_.center.x + 20, 60, W_.center.z - 40);
        skyU.stars.value = 0; if (strike) skyU.top.value.setRGB(0.6, 0.65, 0.8);
        this.rain.userData.set((d, i, pp, s) => { if (k <= 0) return false; const fall = (t * 25 * (0.8 + d.e * 0.4) + d.b * 30) % 30; pp.set(W_.center.x + (d.a - .5) * 40 + fall * 0.6 * k, 30 - fall, W_.center.z - 12 + d.c * 30); s.set(1, 8, 1); });
        for (const o of W_.props) { const u = o.userData; if (['building', 'house', 'lamp', 'fence'].includes(u.kind)) continue; const blow = clamp((p - ON - 0.15 - u.rnd * 0.3) / 0.4) * (u.kind === 'tree' ? 0 : 1) * (u.kind === 'car' ? 0.15 : 1);
          o.position.x = u.base.x + ease(blow) * (12 + u.rnd * 20); o.position.y = u.base.y + Math.sin(blow * Math.PI) * (2 + u.rnd * 3); o.rotation.z = u.baseRot.z - blow * 6 * u.rnd; if (u.kind === 'tree') o.rotation.z = -k * 0.25 + Math.sin(t * 3 + u.rnd * 6) * 0.06 * k; }
        this.debris.userData.set((d, i, pp, s) => { if (k <= 0) return false; const x = ((t * 12 + d.a * 60) % 60) - 30; pp.set(W_.center.x + x, 1 + d.b * 6 + Math.sin(t * 4 + d.c * 6), W_.center.z - 10 + d.c * 25); s.set(1, 0.3, 0.6); });
        for (const P of W_.people) { P.mode = k > 0.2 ? 'cover' : 'idle'; P.k = k; P.lift = 0; P.g.rotation.z = -k * 0.15; } }
    },
    moon: {
      init() { this.moon = new THREE.Mesh(new THREE.SphereGeometry(10, 64, 48), new THREE.MeshStandardMaterial({color: 0xd9d4c7, roughness: 1, fog: false}));
        const pos = this.moon.geometry.attributes.position, v = new THREE.Vector3(); for (let i = 0; i < pos.count; i++) { v.fromBufferAttribute(pos, i); const n = Math.sin(v.x * 1.3) * Math.cos(v.y * 1.7) * Math.sin(v.z * 1.1); v.multiplyScalar(1 + n * 0.02); pos.setXYZ(i, v.x, v.y, v.z); } this.moon.geometry.computeVertexNormals();
        for (let i = 0; i < 22; i++) { const c = new THREE.Mesh(new THREE.SphereGeometry(0.6 + rnd() * 1.6, 16, 12), new THREE.MeshStandardMaterial({color: 0xa9a396, roughness: 1, fog: false})); const a = rnd() * 6.28, b = (rnd() - .5) * 3; c.position.set(Math.cos(a) * Math.cos(b) * 9.7, Math.sin(b) * 9.7, Math.sin(a) * Math.cos(b) * 9.7); c.scale.z = 0.35; c.lookAt(0, 0, 0); this.moon.add(c); }
        this.moon.position.set(-30, 70, -230); scene.add(this.moon); this.mlight = new THREE.DirectionalLight(0xbfd4ff, 0); this.mlight.position.set(-30, 70, -100); scene.add(this.mlight); },
      update(p, t) { const k = ease(clamp((p - ON) / (0.9 - ON))); this.moon.scale.setScalar(0.6 + k * 9); this.moon.position.set(-30 + k * 25, 60 + k * 50, -230); this.moon.rotation.y = t * 0.03;
        this.mlight.intensity = k * 1.5; sun.intensity = SKY0.sun * (1 - k * 0.5); skyU.top.value.lerpColors(SKY0.top, new THREE.Color(0x0e1a3a), k * 0.85); skyU.bot.value.lerpColors(SKY0.bot, new THREE.Color(0x6f8bb8), k * 0.7); skyU.stars.value = k * 0.7;
        for (const o of W_.props) { const u = o.userData; const lift = ['building', 'house', 'tree', 'car', 'boat'].includes(u.kind) ? 0 : clamp((k - 0.5) * 2) * (1 + u.rnd * 3) / Math.sqrt(u.mass); o.position.y = u.base.y + lift + Math.sin(t * 2 + u.rnd * 6) * 0.1 * lift; }
        if (W_.water) W_.water.position.y = 0.25 + k * 4.5;
        fx.shake = k > 0.6 ? (k - 0.6) * 0.5 : 0;
        for (const P of W_.people) { P.mode = k > 0.25 ? 'flail' : 'idle'; P.k = k; P.lift = clamp((k - 0.6) * 2.5) * 1.2; } }
    },
    giant: {   // something ordinary grows huge (ants, cats, ducks, insects...)
      init() { const g = group(W_.center.x + 6, 0, W_.center.z - 14); this.g = g;
        const kind = target || 'ant';
        if (['cat', 'dog', 'animal'].includes(kind)) { const fur = kind === 'cat' ? 0xf4a261 : 0x8d6e63; cap(1.3, 2.2, fur, 0, 1.6, 0, g).rotation.z = Math.PI / 2; sph(1.05, fur, 2, 2.6, 0, g); for (const s of [-1, 1]) { const e = add(new THREE.Mesh(new THREE.ConeGeometry(0.35, 0.7, 12), M(fur)), g); e.position.set(2.1, 3.6, s * 0.5); } sph(0.2, 0x111111, 2.9, 2.8, 0.4, g); sph(0.2, 0x111111, 2.9, 2.8, -0.4, g); for (const [x, z] of [[-1, 0.7], [-1, -0.7], [1, 0.7], [1, -0.7]]) cap(0.32, 1, fur, x, 0.6, z, g); const tl = cap(0.2, 2, fur, -2.3, 2.4, 0, g); tl.rotation.z = -0.8; }
        else if (kind === 'duck') { sph(1.4, 0xffd23f, 0, 1.4, 0, g); sph(0.9, 0xffd23f, 1.2, 2.8, 0, g); const bk = add(new THREE.Mesh(new THREE.ConeGeometry(0.35, 0.9, 12), M(0xff8c1a)), g); bk.position.set(2.2, 2.7, 0); bk.rotation.z = -Math.PI / 2; sph(0.15, 0x111111, 1.8, 3.1, 0.5, g); sph(0.15, 0x111111, 1.8, 3.1, -0.5, g); }
        else { const c = 0x3b1f12; sph(0.9, c, -1.4, 1.2, 0, g).scale.set(1.3, 1, 1); sph(0.6, c, 0, 1.1, 0, g); sph(0.75, c, 1.2, 1.4, 0, g); sph(0.18, 0x000000, 1.85, 1.6, 0.35, g, {roughness: 0.1}); sph(0.18, 0x000000, 1.85, 1.6, -0.35, g, {roughness: 0.1});
          for (const s of [-1, 1]) { const an = cap(0.05, 1.2, c, 1.7, 2.2, s * 0.35, g); an.rotation.z = -0.6; for (const x of [-0.6, 0, 0.6]) { const l = cap(0.07, 1.4, c, x, 0.7, s * 0.9, g); l.rotation.x = s * 0.9; } } }
        g.scale.setScalar(0.05); g.rotation.y = 0.6; },
      update(p, t) { const k = ease(clamp((p - ON) / (0.85 - ON))); this.g.scale.setScalar(0.05 + k * 4.5); this.g.position.y = Math.abs(Math.sin(t * 3)) * 0.2 * k; this.g.rotation.y = 0.6 + Math.sin(t * 0.8) * 0.15;
        fx.shake = k > 0.4 ? (Math.abs(Math.sin(t * 3)) > 0.95 ? 0.4 * k : 0) : 0;
        for (const P of W_.people) { P.mode = k > 0.25 ? 'run' : 'idle'; P.k = k; P.lift = 0; P.run.set(-k * 3, 0, k * 6); } }
    },
    shrink: {  // you (and people) shrink; the world becomes huge
      init() {},
      update(p, t) { const k = ease(clamp((p - ON) / (0.85 - ON))); for (const P of W_.people) { P.g.scale.setScalar(Math.max(0.06, 1 - k * 0.94)); P.mode = k > 0.2 ? 'flail' : 'idle'; P.k = k; P.lift = 0; } }
    },
  };
  const ev = E[EVENTS.includes(spec.event) ? spec.event : 'gravity']; ev.init();

  // ---------------------------------------------------------------- cameras
  const main = W_.people.find(P => P.main) || W_.people[0];
  const look = new THREE.Vector3(), camPos = new THREE.Vector3(), headW = new THREE.Vector3();
  const ftmp = new THREE.Vector3(), fdir = new THREE.Vector3(); let crowdKeep = null;
  function focusCam(t, k) {
    const cx = W_.center, f = focus;
    const skyTarget = () => spec.event === 'moon' && ev.moon ? ev.moon.position : spec.event === 'meteor' ? ftmp.set(60, 95, -170) : (spec.event === 'heat' || spec.event === 'darkness') ? sunDisk.position : ftmp.set(cx.x + 10, 45, cx.z - 70);
    if (f === 'sky') { camPos.set(cx.x + 2 - k * 2, 1.0, cx.z + 6); look.copy(skyTarget()); look.y += 70 - k * 15; look.x += Math.sin(t * 0.2) * 4; return true; }   // aim above the subject: ground clutter stays out of frame
    if (f === 'horizon') { camPos.set(cx.x - 3 + k * 4, 2.4 + k * 0.6, cx.z + 15 - k * 3); look.set(cx.x, 3 + (spec.event === 'moon' || spec.event === 'meteor' ? 12 : 0), cx.z - 60); return true; }
    if (f === 'ground') { camPos.set(cx.x + 2, 10 - 2.5 * k, cx.z + 9 - k * 2); look.set(cx.x, 0, cx.z - 1); return true; }
    if (f === 'wide') return false;
    if (f === 'crowd') { const others = W_.people.filter(P => !P.main); if (!others.length) return false;
      const P = others.reduce((a, b) => a.base.distanceTo(cx) < b.base.distanceTo(cx) ? a : b); P.g.getWorldPosition(ftmp);   // the nearest bystander, framed like a reaction shot
      fdir.set(cx.x - ftmp.x, 0, cx.z + 12 - ftmp.z).normalize();
      camPos.set(ftmp.x + fdir.x * (7 - k * 1.5), 2.6 + ftmp.y * 0.5, ftmp.z + fdir.z * (7 - k * 1.5)); look.set(ftmp.x, 2.2 + ftmp.y * 0.8, ftmp.z); crowdKeep = P.g; return true; }
    const o = focusTarget(f); if (!o) { focus === f && (camPos.set(cx.x - 3 + k * 4, 2.4, cx.z + 15), look.set(cx.x, 3, cx.z - 60)); return !!0 || true; }
    if (spec.place === 'street' && f === 'house') {   // street facade: film it from the opposite kerb, looking up a little
      o.getWorldPosition(ftmp); const sd = Math.sign(ftmp.x) || 1;
      camPos.set(-sd * 5.5, 1.8 + k * 1.2, ftmp.z + 9 - k * 5); look.set(sd * 9, 6.5 + k * 2, ftmp.z - 1); return true; }
    o.getWorldPosition(ftmp); if (o.userData.fOff) ftmp.add(o.userData.fOff); const r = Math.max(o.userData.fR || 2, f === 'objects' ? 1.8 : 1);
    if (f === 'house') ftmp.y = Math.min(ftmp.y, 7);
    fdir.set(cx.x - ftmp.x, 0, cx.z + 16 - ftmp.z); if (fdir.lengthSq() < 1) fdir.set(0.4, 0, 1); fdir.normalize();
    const ang = Math.sin(t * 0.15) * 0.15 + (k - 0.5) * 0.35, ca = Math.cos(ang), sa = Math.sin(ang), dx = fdir.x * ca - fdir.z * sa, dz = fdir.x * sa + fdir.z * ca;
    const dist = r * (2.6 - 0.45 * k) + 2, lift = r * 0.45 + 0.6;
    camPos.set(ftmp.x + dx * dist, Math.max(0.6, ftmp.y + lift), ftmp.z + dz * dist);
    if (spec.place === 'street') camPos.x = clamp(camPos.x, -6.3, 6.3);   // stay on the road, never inside the opposite buildings
    look.set(ftmp.x, ftmp.y + r * 0.1, ftmp.z);
    if (o.visible === false || (o.scale && o.scale.x < 0.02)) { /* keep framing the empty spot after it vanished */ }
    return true;
  }
  function cameraAt(t, p) {
    if (focus && focus !== 'person' && focusCam(t, ease(t / (spec.dur || 6)))) {
      if (focus !== 'sky') hideOccluders(focus === 'crowd' ? crowdKeep : focusTarget(focus));
      const s = fx.shake; if (s > 0) { camPos.x += Math.sin(t * 90) * s * 0.5; camPos.y += Math.cos(t * 77) * s * 0.5; }
      camPos.y = Math.max(fx.minY || 0.25, camPos.y); if (fx.minY) look.y = Math.max(look.y, fx.minY - 1); camera.position.copy(camPos); camera.lookAt(look); return;
    }
    const c = spec.cam || 'hero', d = spec.dur || 6, k = ease(t / d), mp = main.g.position, cx = W_.center, ms = Math.max(0.12, main.g.scale.x);
    if (c === 'wide') { camPos.set(cx.x - 12 + 6 * k, 14 - 2 * k, cx.z + 34 - 6 * k); look.set(cx.x, 4 + (spec.event === 'moon' || spec.event === 'meteor' ? 10 : 0), cx.z - 10); }
    else if (c === 'low') { camPos.set(mp.x + 3 - 2 * k, 0.8, mp.z + 7); look.set(mp.x - 1, 9 + 5 * k, mp.z - 20); }
    else if (c === 'orbit') { const a = -0.6 + k * 1.2; camPos.set(mp.x + Math.sin(a) * 14, 5 + mp.y * 0.5, mp.z + Math.cos(a) * 14); look.set(mp.x, 2.2 + mp.y, mp.z - 1); }
    else if (c === 'close') { main.g.updateMatrixWorld(true); main.headG.getWorldPosition(headW); camPos.set(headW.x + (1.6 - 0.5 * k) * ms, headW.y + 0.35 * ms, headW.z + (5.6 - 0.8 * k) * ms); look.set(headW.x, headW.y + 0.75 * ms, headW.z); }   // head + shoulders, face below the title/timer overlay
    else { camPos.set(mp.x + (-3.5 + 2 * k) * ms, (3.4 + mp.y * 0.6) * ms, mp.z + (11 - 3 * k) * ms); look.set(mp.x + 0.5 * ms, (2.6 + mp.y * 0.8) * ms + (spec.event === 'moon' || spec.event === 'meteor' ? 3 : 0), mp.z - 4 * ms); }
    const s = fx.shake; if (s > 0) { camPos.x += Math.sin(t * 90) * s * 0.5; camPos.y += Math.cos(t * 77) * s * 0.5; }
    camPos.y = Math.max(fx.minY || 0.25, camPos.y); if (fx.minY) look.y = Math.max(look.y, fx.minY - 1); camera.position.copy(camPos); camera.lookAt(look);
  }

  // ---------------------------------------------------------------- post
  const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(W, H, {samples: msaa, type: THREE.HalfFloatType}));
  composer.addPass(new RenderPass(scene, camera));
  composer.addPass(new UnrealBloomPass(new THREE.Vector2(W / 4, H / 4), 0.18, 0.4, 0.9));
  composer.addPass(new OutputPass()); composer.addPass(new SMAAPass(W, H));

  return {
    frame(t) {
      const p = lerp(spec.p0 ?? 0, spec.p1 ?? 1, clamp(t / (spec.dur || 6)));
      for (const o of W_.occl || []) o.visible = true; W_.occl = [];
      fx.shake = 0; fx.wind = 0; fx.minY = 0;
      ev.update(p, t);
      for (const P of W_.people) animPerson(P, t);
      const panic = p > 0.16 ? 1 : 0;
      for (const tr of W_.trees) if (tr.userData.sway) { tr.userData.sway.rotation.z = Math.sin(t * 1.1 + tr.position.x) * 0.02 * (1 + fx.wind * 6); tr.userData.sway.rotation.x = Math.cos(t * 0.9 + tr.position.z) * 0.012 * (1 + fx.wind * 4); }
      animBirds(t, panic); animDog(t, p > 0.18 ? 1 : 0);
      if (W_.tlights) { const ph = Math.floor((t / 2.2) % 3); W_.tlights.forEach((l, i) => l.material.emissiveIntensity = (2 - ph) === i ? 2.5 : 0.08); }
      if (W_.flag) { W_.flag.rotation.y = Math.sin(t * 6) * 0.25 * (1 + fx.wind * 3); W_.flag.scale.x = 1 + Math.sin(t * 9) * 0.06; }
      if (grass) grass.userData.update(t, fx.wind);
      if (W_.water && spec.event !== 'flood') { const a = W_.water.geometry.attributes.position, b = W_.water.userData.base; for (let i = 0; i < a.count; i++) a.setZ(i, Math.sin(b[i * 3] * 0.12 + t * 1.6) * 0.18 + Math.cos(b[i * 3 + 1] * 0.15 + t * 1.1) * 0.15); a.needsUpdate = true; }
      if (W_.foam) W_.foam.position.z = -8.5 + Math.sin(t * 0.9) * 0.6 + (W_.water ? W_.water.position.y - 0.25 : 0) * -3;
      clouds.forEach(c => c.position.x += 0.02);
      cameraAt(t, p);
      composer.render();
    }
  };
}
