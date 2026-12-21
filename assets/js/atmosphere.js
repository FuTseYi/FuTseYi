/* Multi-source fluid atmosphere (WebGL2 Simplex noise) + ASCII code-art whale ecosystem (Canvas 2D).
   Simplex noise: Copyright (C) 2011 Ashima Arts, MIT; see webgl-noise-LICENSE.txt. */
(() => {
  const layer = document.createElement('div');
  layer.className = 'atmosphere';
  layer.setAttribute('aria-hidden', 'true');

  const stage = document.createElement('div');
  stage.className = 'atmosphere-stage';

  const glCanvas = document.createElement('canvas');
  const asciiCanvas = document.createElement('canvas');
  glCanvas.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;display:block';
  asciiCanvas.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;display:block';
  stage.append(glCanvas, asciiCanvas);
  layer.append(stage);
  document.body.prepend(layer);

  // One seed per page load; a numeric query parameter allows reproducible previews.
  const seedParam = new URLSearchParams(location.search).get('atmosphere-seed');
  const parsedSeed = seedParam === null ? NaN : Number(seedParam);
  const seedValue = Number.isFinite(parsedSeed) ? parsedSeed >>> 0 : crypto.getRandomValues(new Uint32Array(1))[0];
  const seeded = Math.imul(seedValue ^ (seedValue >>> 16), 0x85ebca6b) >>> 0;
  const offset = [seedValue / 4294967295 * 3.8 - 1.9, seeded / 4294967295 * 3.8 - 1.9];

  // Deterministic PRNG for the ASCII ocean layer.
  let rngState = (seedValue || 1) >>> 0;
  const rand = () => {
    rngState = (rngState + 0x6d2b79f5) >>> 0;
    let t = Math.imul(rngState ^ (rngState >>> 15), 1 | rngState);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const range = (lo, hi) => lo + rand() * (hi - lo);
  const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
  const TAU = Math.PI * 2;

  /* --------------------------------------------------------------------------
   * Layer 1: Original WebGL2 multi-source Simplex-noise fluid atmosphere
   * -------------------------------------------------------------------------- */
  const gl = glCanvas.getContext('webgl2', { alpha: false, antialias: false, depth: false, powerPreference: 'low-power' });
  let glReady = false;
  let glUniforms = null;
  if (gl) {
    const shaders = [];
    const compile = (type, source) => {
      const shader = gl.createShader(type);
      shaders.push(shader);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      return gl.getShaderParameter(shader, gl.COMPILE_STATUS) ? shader : null;
    };
    const vertex = compile(gl.VERTEX_SHADER, `#version 300 es
      in vec2 position;
      void main(){gl_Position=vec4(position,0.,1.);}`);
    const fragment = compile(gl.FRAGMENT_SHADER, `#version 300 es
      precision highp float;
      uniform vec2 resolution;
      uniform float time;
      uniform float dark;
      uniform float entrance;
      uniform vec2 seed;
      out vec4 pixel;
      vec3 mod289(vec3 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
      vec4 mod289(vec4 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
      vec4 permute(vec4 x) { return mod289(((x * 34.0) + 1.0) * x); }
      vec4 taylorInvSqrt(vec4 r) { return 1.79284291400159 - 0.85373472095314 * r; }
      float noise(vec3 v) {
        const vec2 C = vec2(1.0 / 6.0, 1.0 / 3.0);
        const vec4 D = vec4(0.0, 0.5, 1.0, 2.0);
        vec3 i  = floor(v + dot(v, C.yyy));
        vec3 x0 = v - i + dot(i, C.xxx);
        vec3 g = step(x0.yzx, x0.xyz);
        vec3 l = 1.0 - g;
        vec3 i1 = min(g.xyz, l.zxy);
        vec3 i2 = max(g.xyz, l.zxy);
        vec3 x1 = x0 - i1 + C.xxx;
        vec3 x2 = x0 - i2 + C.yyy;
        vec3 x3 = x0 - D.yyy;
        i = mod289(i);
        vec4 p = permute(permute(permute(
                   i.z + vec4(0.0, i1.z, i2.z, 1.0))
                 + i.y + vec4(0.0, i1.y, i2.y, 1.0))
                 + i.x + vec4(0.0, i1.x, i2.x, 1.0));
        float n_ = 0.142857142857;
        vec3 ns = n_ * D.wyz - D.xzx;
        vec4 j = p - 49.0 * floor(p * ns.z * ns.z);
        vec4 x_ = floor(j * ns.z);
        vec4 y_ = floor(j - 7.0 * x_);
        vec4 x = x_ * ns.x + ns.yyyy;
        vec4 y = y_ * ns.x + ns.yyyy;
        vec4 h = 1.0 - abs(x) - abs(y);
        vec4 b0 = vec4(x.xy, y.xy);
        vec4 b1 = vec4(x.zw, y.zw);
        vec4 s0 = floor(b0) * 2.0 + 1.0;
        vec4 s1 = floor(b1) * 2.0 + 1.0;
        vec4 sh = -step(h, vec4(0.0));
        vec4 a0 = b0.xzyw + s0.xzyw * sh.xxyy;
        vec4 a1 = b1.xzyw + s1.xzyw * sh.zzww;
        vec3 p0 = vec3(a0.xy, h.x);
        vec3 p1 = vec3(a0.zw, h.y);
        vec3 p2 = vec3(a1.xy, h.z);
        vec3 p3 = vec3(a1.zw, h.w);
        vec4 norm = taylorInvSqrt(vec4(dot(p0,p0), dot(p1,p1), dot(p2,p2), dot(p3,p3)));
        p0 *= norm.x; p1 *= norm.y; p2 *= norm.z; p3 *= norm.w;
        vec4 m = max(0.6 - vec4(dot(x0,x0), dot(x1,x1), dot(x2,x2), dot(x3,x3)), 0.0);
        m = m * m;
        return 42.0 * dot(m * m, vec4(dot(p0,x0), dot(p1,x1), dot(p2,x2), dot(p3,x3)));
      }
      // Ridged multifractal fold: creates crisp, silky 3D light crests instead of muddy blobs.
      float ridgeNoise(vec3 p) {
        float n = 1.0 - abs(noise(p));
        return n * n;
      }
      void main() {
        vec2 uv = gl_FragCoord.xy / resolution;
        float aspect = resolution.x / resolution.y;
        // Centered "cover" framing so ultrawide and narrow screens share the exact same dramatic composition.
        float refAspect = 1.5;
        float cover = max(aspect / refAspect, 1.0);
        vec2 st = vec2(
          (uv.x - 0.5) * (aspect / cover),
          (uv.y - 0.5) / cover
        );
        float t = time * 0.028;

        // Broad diagonal flow field with smooth domain warping.
        vec2 p = vec2(st.x * 1.05 + st.y * 0.35, st.y * 1.25 - st.x * 0.25) + seed * 0.24;
        vec2 warp = vec2(
          noise(vec3(p * 0.65, t)),
          noise(vec3(p * 0.65 + vec2(7.3, 2.9), t * 0.85))
        );
        vec2 q = p + warp * 0.55;

        // Two-octave sculpted silk-aurora ridges + subtle optical dispersion along the brightest crests.
        float r1 = ridgeNoise(vec3(q * 0.95, t * 0.72));
        float r2 = ridgeNoise(vec3(q * 1.85 + vec2(3.1, -2.4), t * 0.55 + 1.7));
        float silk = clamp(r1 * 0.68 + r2 * 0.32, 0.0, 1.0);
        float crest = pow(silk, 2.4);
        float glint = pow(silk, 5.2);
        vec2 dispDir = vec2(0.018, -0.012);
        float rWarm = pow(clamp(ridgeNoise(vec3((q + dispDir) * 0.95, t * 0.72)) * 0.68 + r2 * 0.32, 0.0, 1.0), 4.8);
        float rCool = pow(clamp(ridgeNoise(vec3((q - dispDir) * 0.95, t * 0.72)) * 0.68 + r2 * 0.32, 0.0, 1.0), 4.8);

        // Hero-framing studio light envelope: luminous upper-right & center-top, deep velvety edges.
        vec2 dHero = (uv - vec2(0.68, 0.76)) * vec2(0.85, 1.25);
        float heroGlow = exp(-dot(dHero, dHero) * 1.65);
        vec2 dRim = (uv - vec2(0.22, 0.82)) * vec2(0.95, 1.35);
        float rimGlow = exp(-dot(dRim, dRim) * 2.1);
        float field = clamp(0.26 + 0.78 * heroGlow + 0.42 * rimGlow, 0.0, 1.2);

        float body = smoothstep(0.12, 0.88, silk * field) * entrance;
        float ribbon = crest * (0.55 + 0.75 * heroGlow + 0.35 * rimGlow) * entrance;
        float spec = glint * (0.45 + 0.85 * heroGlow) * entrance;
        float prismEnv = (0.45 + 0.85 * heroGlow) * entrance;

        // Dark mode: deep obsidian -> rich sapphire -> luminous electric ice-blue -> warm champagne-silver crest + subtle prism.
        vec3 darkBase = vec3(0.035, 0.039, 0.050);
        vec3 abyssBlue = vec3(0.065, 0.175, 0.365);
        vec3 sapphire = vec3(0.165, 0.405, 0.715);
        vec3 iceGlow = vec3(0.56, 0.76, 0.96);
        vec3 warmCrest = vec3(0.91, 0.90, 0.87);

        vec3 night = mix(darkBase, abyssBlue, clamp(body * 1.05, 0.0, 1.0));
        night = mix(night, sapphire, clamp(ribbon * 0.92, 0.0, 1.0));
        night = mix(night, iceGlow, clamp(spec * 0.78, 0.0, 0.85));
        night = mix(night, warmCrest, clamp(spec * spec * 0.55, 0.0, 0.52));
        night += vec3(rWarm * 0.11, glint * 0.03, rCool * 0.14) * prismEnv;

        // Subtle film-grain dithering to prevent any 8-bit banding.
        float grain = (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) * 0.008;
        night = clamp(night + grain, 0.0, 1.0);

        // Light mode: crisp gallery white -> luminous sky-cerulean silk ribbons -> refined steel-blue crests.
        vec3 dayBase = vec3(0.996, 0.998, 1.0);
        vec3 dayMist = vec3(0.75, 0.86, 0.97);
        vec3 daySilk = vec3(0.32, 0.57, 0.84);
        vec3 daylight = mix(dayBase, dayMist, clamp(body * 0.72, 0.0, 0.78));
        daylight = mix(daylight, daySilk, clamp(ribbon * 0.34 + spec * 0.22, 0.0, 0.42));

        float fade = 1.0 - smoothstep(0.62, 1.0, 1.0 - uv.y);
        night = mix(vec3(0.039, 0.039, 0.043), night, fade);
        daylight = mix(dayBase, daylight, fade);
        pixel = vec4(mix(daylight, night, dark), 1.0);
      }`);
    const program = gl.createProgram();
    const buffer = gl.createBuffer();
    const release = () => {
      shaders.forEach(s => gl.deleteShader(s));
      gl.deleteProgram(program);
      gl.deleteBuffer(buffer);
    };
    if (vertex && fragment) {
      gl.attachShader(program, vertex);
      gl.attachShader(program, fragment);
      gl.linkProgram(program);
      if (gl.getProgramParameter(program, gl.LINK_STATUS)) {
        gl.useProgram(program);
        gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
        const posAttr = gl.getAttribLocation(program, 'position');
        gl.enableVertexAttribArray(posAttr);
        gl.vertexAttribPointer(posAttr, 2, gl.FLOAT, false, 0, 0);
        glUniforms = Object.fromEntries(['resolution', 'time', 'dark', 'seed', 'entrance'].map(n => [n, gl.getUniformLocation(program, n)]));
        gl.uniform2f(glUniforms.seed, offset[0], offset[1]);
        glReady = true;
      } else {
        release();
      }
    } else {
      release();
    }
  }

  /* --------------------------------------------------------------------------
   * Layer 2: Lightweight Canvas 2D ASCII Code-Art Orca Pod (Realistic Motion)
   * -------------------------------------------------------------------------- */
  const ctx = asciiCanvas.getContext('2d', { alpha: true });
  if (!ctx && !glReady) { layer.remove(); return; }

  const CELL_W = 5.6;
  const CELL_H = 9.4;
  const FONT = '600 9.8px ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace';
  const BODY_GLYPHS = ['.', ':', '-', '/', '=', '+', '*', '#'];
  const LIGHT_GLYPHS = ['.', ':', '-', '=', '+'];

  // Curated 5-orca depth pool (priority order: foreground hero -> distant -> midground -> ultrawide companions).
  const ORCA_POOL = [
    { scale: 1.00, speed: 40, alpha: 1.00, yFrac: 0.42, dorsal: 1.00, phase: 0.15, startFrac: 0.44, dirSign: 1 },
    { scale: 0.56, speed: 24, alpha: 0.52, yFrac: 0.24, dorsal: 0.60, phase: 0.60, startFrac: 0.76, dirSign: -1 },
    { scale: 0.78, speed: 32, alpha: 0.78, yFrac: 0.56, dorsal: 0.85, phase: 2.80, startFrac: 0.18, dirSign: 1 },
    { scale: 0.64, speed: 27, alpha: 0.60, yFrac: 0.34, dorsal: 0.72, phase: 4.10, startFrac: 0.88, dirSign: -1 },
    { scale: 0.84, speed: 35, alpha: 0.84, yFrac: 0.28, dorsal: 0.90, phase: 1.70, startFrac: 0.62, dirSign: 1 }
  ];
  const PALETTES = {
    dark: { orcaDark: '#69a8e2', orcaRim: '#cde7ff', orcaSaddle: '#a6cdf0', orcaLight: '#f8f6f0', spray: '#d8ecff', gain: 1.0 },
    light: { orcaDark: '#123e6d', orcaRim: '#256099', orcaSaddle: '#5685b3', orcaLight: '#f7fbff', spray: '#2c6aa6', gain: 0.96 }
  };
  const podCount = w => (w < 760 ? 2 : clamp(Math.round(w / 580) + 1, 3, ORCA_POOL.length));

  let width = 1, height = 1, dpr = 1, baseSize = 275;
  let elapsed = 0, entranceStart = 0;
  let visible = true, lost = false, frame = 0, last = 0, acc = 0, lastGlDraw = 0;
  const STEP = 1 / 60;
  const MAX_STEPS = 4;

  const orcas = [];
  const droplets = [];
  const profileOut = { d: 0, isPectoral: false };

  const smoothstep = (e0, e1, x) => {
    const t = clamp((x - e0) / (e1 - e0), 0, 1);
    return t * t * (3 - 2 * t);
  };
  const verticalFade = y => 1 - clamp((y / height - 0.62) / 0.38, 0, 1);

  // Emit rising blowhole mist droplets.
  const emitSpout = (x, y, vxBase, scale) => {
    if (droplets.length > 180) return;
    for (let i = 0; i < 3; i++) {
      const fan = (rand() - 0.5) * 2;
      droplets.push({
        x: x + fan * 5,
        y: y + (rand() - 0.5) * 3,
        vx: vxBase + fan * 22 * (0.45 + rand() * 0.75),
        vy: -range(72 * scale, 118 * scale),
        age: 0,
        life: range(0.85, 1.45) * scale * 1.05
      });
    }
  };

  const initOrcas = () => {
    orcas.length = 0;
    droplets.length = 0;
    const baseDir = rand() < 0.5 ? 1 : -1;
    // Sort ascending by scale so painter's order always draws foreground orcas over distant ones.
    const specs = ORCA_POOL.slice(0, podCount(width)).sort((a, b) => a.scale - b.scale);
    specs.forEach((spec, idx) => {
      orcas.push({
        spec,
        dir: baseDir * spec.dirSign,
        x: width * spec.startFrac,
        y: height * spec.yFrac,
        baseY: height * spec.yFrac,
        swimPhase: spec.phase + rand() * TAU,
        glidePhase: spec.phase + rand() * TAU,
        pitch: 0,
        // Continuous blowhole spout emission window (0..0.48s).
        blowTimer: idx === specs.length - 1 ? 1.2 : range(3.0, 6.5),
        blowActive: 0
      });
    });
  };

  const stepWorld = dt => {
    elapsed += dt;
    let hasVisible = false;
    for (let i = 0; i < orcas.length; i++) {
      const o = orcas[i];
      const size = baseSize * o.spec.scale;
      const margin = size * 0.85;
      const invSqrt = 1 / Math.sqrt(o.spec.scale);
      const glideFreq = 0.24 * invSqrt;
      o.glidePhase += dt * glideFreq;
      o.swimPhase += dt * 2.05 * invSqrt;

      // Silky stroke-and-glide surge (±9%) synced to the fluke's dual-stroke cycle.
      const vx = o.spec.speed * (1 + 0.09 * Math.sin(o.swimPhase * 2 - 0.6));
      o.x += o.dir * vx * dt;
      if (o.dir > 0 && o.x > width + margin) {
        o.x = -margin;
        o.blowActive = 0;
      } else if (o.dir < 0 && o.x < -margin) {
        o.x = width + margin;
        o.blowActive = 0;
      }
      const half = size * 0.42;
      if (o.x > -half * 0.6 && o.x < width + half * 0.6) hasVisible = true;

      // Incommensurate dual-harmonic arc: unhurried rise/dive that never repeats on a rigid track.
      const g1 = o.glidePhase;
      const g2 = o.glidePhase * 0.43 + o.spec.phase * 1.7;
      const a1 = 20 * o.spec.scale;
      const a2 = 11 * o.spec.scale;
      const dy = Math.sin(g1) * a1 + Math.sin(g2) * a2;
      const vy = (Math.cos(g1) * a1 + Math.cos(g2) * a2 * 0.43) * glideFreq;
      o.y = o.baseY + dy;
      const targetPitch = clamp(-Math.atan2(vy, vx * 1.15), -0.20, 0.20);
      o.pitch += (targetPitch - o.pitch) * Math.min(1, dt * 4.5);

      // Breath spout triggers naturally only when cresting near the upper arc inside the viewport.
      const inView = o.x > width * 0.14 && o.x < width * 0.86;
      const nearCrest = dy < -10 * o.spec.scale && Math.abs(vy) < 6.5;
      o.blowTimer -= dt;
      if (o.blowTimer <= 0 && inView && nearCrest) {
        o.blowTimer = range(6.5, 11.5);
        o.blowActive = 0.48;
      }

      if (o.blowActive > 0) {
        o.blowActive -= dt;
        const cosP = Math.cos(o.pitch), sinP = Math.sin(o.pitch);
        const bxLocal = (0.21 - 0.5) * size;
        const byLocal = 0.13 * size;
        const blowX = o.x - o.dir * (cosP * bxLocal + sinP * byLocal);
        const blowY = o.y - (-sinP * bxLocal + cosP * byLocal);
        emitSpout(blowX, blowY, o.dir * 10, o.spec.scale);
      }
    }

    // Zero-empty guarantee: if all orcas drift offscreen simultaneously, glide the closest incoming one to the edge.
    if (!hasVisible && orcas.length) {
      let best = orcas[orcas.length - 1];
      let bestDist = Infinity;
      for (let i = 0; i < orcas.length; i++) {
        const o = orcas[i];
        const dist = o.dir > 0 ? (o.x <= 0 ? -o.x : width - o.x + width) : (o.x >= width ? o.x - width : o.x + width);
        if (dist < bestDist) { bestDist = dist; best = o; }
      }
      const edge = baseSize * best.spec.scale * 0.36;
      best.x = best.dir > 0 ? -edge : width + edge;
    }

    // Update blowhole mist droplets with gravity + gentle air drag.
    for (let i = droplets.length - 1; i >= 0; i--) {
      const d = droplets[i];
      d.age += dt;
      if (d.age >= d.life) {
        droplets.splice(i, 1);
        continue;
      }
      d.vx *= 1 - dt * 0.6;
      d.vy += 92 * dt;
      d.x += d.vx * dt;
      d.y += d.vy * dt;
    }
  };

  const ellipseSdf = (px, py, cx, cy, rx, ry, ang) => {
    const dx = px - cx, dy = py - cy;
    const c = Math.cos(ang), s = Math.sin(ang);
    const lx = (c * dx - s * dy) / rx;
    const ly = (s * dx + c * dy) / ry;
    return (Math.hypot(lx, ly) - 1) * Math.min(rx, ry);
  };
  const smin = (a, b, k) => {
    const h = Math.max(k - Math.abs(a - b), 0) / k;
    return Math.min(a, b) - h * h * k * 0.25;
  };
  const segSdf = (px, py, ax, ay, bx, by, r0, r1) => {
    const vx = bx - ax, vy = by - ay;
    const t = clamp(((px - ax) * vx + (py - ay) * vy) / (vx * vx + vy * vy || 1), 0, 1);
    const rad = r0 + (r1 - r0) * t;
    return Math.hypot(px - (ax + vx * t), py - (ay + vy * t)) - rad;
  };

  // Anatomically refined 2D side-profile Orca SDF: x in [0..1] (snout -> tail), y up.
  // Writes into shared profileOut to avoid per-cell allocations on the render hot path.
  const orcaProfile = (px, py, beat, dorsalScale, cS, sS, cT, sT) => {
    // Full-body dorso-ventral travelling wave: subtle at head, strong whip at tail stock.
    const waveEnv = 0.014 + 0.095 * Math.pow(smoothstep(0.14, 0.96, px), 1.45);
    py -= waveEnv * Math.sin(beat - px * 4.4);

    // 1. Sleek torpedo body with rounded melon head & tapered caudal peduncle.
    const nose = clamp(px / 0.14, 0, 1);
    const headRound = Math.sqrt(nose * (2 - nose));
    const tailTaper = 1 - 0.84 * smoothstep(0.36, 0.96, px);
    const span = headRound * tailTaper;
    const backbone = 0.026 * Math.sin(px * 3.6);
    const top = backbone + 0.122 * span + 0.010;
    const bottom = backbone - 0.114 * span - 0.010;
    const body = Math.max(Math.max(-px, px - 0.95), Math.max(py - top, bottom - py));

    // 2. Iconic falcate dorsal fin: convex leading edge, concave trailing edge sweeping backward.
    const dBase = 0.115;
    const dSpan = 0.18 + 0.10 * dorsalScale;
    const fh = clamp((py - dBase) / dSpan, 0, 1);
    const leadX = 0.365 + 0.135 * Math.pow(fh, 0.72);
    const trailX = 0.515 + 0.035 * Math.pow(fh, 1.55);
    const dorsalX = Math.max(leadX - px, px - trailX);
    const dorsal = Math.max(dorsalX, Math.max(dBase - py, py - dBase - dSpan));

    // 3. Broad, dark paddle-shaped pectoral fin with visible rowing/feathering sweep.
    const sx = px - 0.28, sy = py + 0.05;
    const pectoral = ellipseSdf(cS * sx - sS * sy, sS * sx + cS * sy, 0.085, -0.082, 0.118, 0.052, -0.78);

    // 4. Seamless caudal peduncle + expressive flexing crescent tail flukes.
    const tx = px - 0.91, ty = py + 0.008;
    const rx = cT * tx - sT * ty, ry = sT * tx + cT * ty;
    const upperFluke = segSdf(rx, ry, 0.0, 0.0, 0.118, 0.098, 0.032, 0.010);
    const lowerFluke = segSdf(rx, ry, 0.0, 0.0, 0.108, -0.090, 0.030, 0.010);
    const flukes = smin(upperFluke, lowerFluke, 0.028);

    const torso = smin(body, Math.min(dorsal, flukes), 0.024);
    profileOut.d = smin(torso, pectoral, 0.024);
    profileOut.isPectoral = pectoral < body + 0.012;
  };

  // Rasterize a 2D side-profile Orca onto the crisp monospace character grid.
  const drawAsciiOrca = (orca, pal, reveal) => {
    const size = baseSize * orca.spec.scale;
    const halfW = size * 0.72;
    const halfH = size * 0.56;

    const c0 = Math.max(0, Math.floor((orca.x - halfW) / CELL_W));
    const c1 = Math.min(Math.ceil(width / CELL_W), Math.ceil((orca.x + halfW) / CELL_W));
    const r0 = Math.max(0, Math.floor((orca.y - halfH) / CELL_H));
    const r1 = Math.min(Math.ceil(height / CELL_H), Math.ceil((orca.y + halfH) / CELL_H));
    if (c0 > c1 || r0 > r1) return;

    const cosP = Math.cos(orca.pitch), sinP = Math.sin(orca.pitch);
    const beat = orca.swimPhase;
    const sweep = 0.24 * Math.sin(beat - 1.1);
    const stroke = 0.52 * Math.sin(beat - 3.6);
    const cS = Math.cos(sweep), sS = Math.sin(sweep);
    const cT = Math.cos(stroke), sT = Math.sin(stroke);
    const baseAlpha = reveal * orca.spec.alpha;
    const dorsal = orca.spec.dorsal;
    let lastFill = '';

    for (let r = r0; r <= r1; r++) {
      const py = (r + 0.5) * CELL_H;
      const vFade = verticalFade(py);
      if (vFade <= 0.02) continue;

      for (let c = c0; c <= c1; c++) {
        const px = (c + 0.5) * CELL_W;
        const wx = ((px - orca.x) / size) * -orca.dir;
        const wy = -(py - orca.y) / size;
        const qx = cosP * wx - sinP * wy + 0.5;
        const qy = sinP * wx + cosP * wy;
        if (qx < -0.06 || qx > 1.18 || qy < -0.40 || qy > 0.46) continue;

        orcaProfile(qx, qy, beat, dorsal, cS, sS, cT, sT);
        const { d, isPectoral } = profileOut;
        if (d > 0.012) continue;

        const solid = smoothstep(0.012, -0.028, d);
        const rim = smoothstep(0.012, -0.003, d) * (1 - smoothstep(-0.007, -0.022, d));

        // Unmistakable Orca markings: crisp white eye patch, white belly (excluding dark pectoral fin), dorsal saddle patch.
        const eyePatch = 1 - smoothstep(-0.005, 0.008, ellipseSdf(qx, qy, 0.215, 0.052, 0.076, 0.026, 0.14));
        const underside = -0.032 - 0.044 * smoothstep(0.05, 0.46, qx);
        const belly = isPectoral
          ? 0
          : (1 - smoothstep(underside - 0.011, underside + 0.011, qy)) * (1 - smoothstep(0.56, 0.76, qx));
        const saddle = 1 - smoothstep(-0.007, 0.009, ellipseSdf(qx, qy, 0.575, 0.112, 0.066, 0.024, -0.34));

        // Deterministic micro-hash for subtle code-texture variety without flickering.
        const h = ((c * 17 + r * 31) & 3) * 0.08;

        let ch, fill, alpha;
        if (eyePatch > 0.46 || belly > 0.52) {
          ch = LIGHT_GLYPHS[clamp(Math.floor((solid + h) * LIGHT_GLYPHS.length), 0, LIGHT_GLYPHS.length - 1)];
          fill = pal.orcaLight;
          alpha = baseAlpha * vFade * (0.62 + solid * 0.36);
        } else if (saddle > 0.45) {
          ch = solid > 0.5 ? '=' : ':';
          fill = pal.orcaSaddle;
          alpha = baseAlpha * vFade * (0.46 + solid * 0.38);
        } else if (rim >= 0.35) {
          ch = solid > 0.5 ? '/' : ':';
          fill = pal.orcaRim;
          alpha = baseAlpha * vFade * (0.52 + rim * 0.44);
        } else {
          ch = BODY_GLYPHS[clamp(Math.floor(clamp(solid - h, 0, 0.99) * BODY_GLYPHS.length), 0, BODY_GLYPHS.length - 1)];
          fill = pal.orcaDark;
          alpha = baseAlpha * vFade * (0.48 + solid * 0.48);
        }

        if (fill !== lastFill) ctx.fillStyle = lastFill = fill;
        ctx.globalAlpha = alpha;
        ctx.fillText(ch, c * CELL_W, r * CELL_H + CELL_H * 0.84);
      }
    }
  };

  const drawSpray = (pal, reveal) => {
    if (!droplets.length) return;
    ctx.fillStyle = pal.spray;
    for (let i = 0; i < droplets.length; i++) {
      const d = droplets[i];
      const p = d.age / d.life;
      const alpha = reveal * verticalFade(d.y) * Math.sin(Math.min(1, p) * Math.PI) * 0.78;
      if (alpha <= 0.02) continue;
      const ch = p < 0.25 ? '|' : p < 0.5 ? ':' : p < 0.78 ? '\'' : '.';
      ctx.globalAlpha = alpha;
      ctx.fillText(ch, Math.floor(d.x / CELL_W) * CELL_W, Math.floor(d.y / CELL_H) * CELL_H + CELL_H * 0.84);
    }
  };

  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const system = matchMedia('(prefers-color-scheme: dark)');

  const draw = now => {
    if (!entranceStart) entranceStart = performance.now();
    const theme = document.documentElement.dataset.theme;
    const isDark = theme === 'dark' || (theme !== 'light' && system.matches);
    const progress = Math.min((performance.now() - entranceStart) / 1500, 1);
    const reveal = reduced.matches ? 1 : progress * progress * (3 - 2 * progress);

    // Layer 1: WebGL2 fluid atmosphere (throttled to ~30fps since mist moves glacially, zero stutter).
    if (glReady && !lost && (!now || now - lastGlDraw >= 32 || progress < 1)) {
      lastGlDraw = now || performance.now();
      gl.uniform1f(glUniforms.dark, isDark ? 1 : 0);
      gl.uniform1f(glUniforms.time, elapsed);
      gl.uniform1f(glUniforms.entrance, reveal);
      gl.viewport(0, 0, glCanvas.width, glCanvas.height);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }

    // Layer 2: Ultra-minimalist translucent code-art Orca pod + blowhole spray.
    if (ctx) {
      const pal = isDark ? PALETTES.dark : PALETTES.light;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);
      ctx.font = FONT;
      ctx.textBaseline = 'alphabetic';
      for (let i = 0; i < orcas.length; i++) drawAsciiOrca(orcas[i], pal, reveal * pal.gain);
      drawSpray(pal, reveal * pal.gain);
    }

    layer.classList.add('is-ready');
  };

  const tick = now => {
    frame = 0;
    if (!visible || document.hidden || reduced.matches) { last = 0; return; }
    if (last) {
      const dt = Math.min(0.1, (now - last) / 1000);
      acc += dt;
      let steps = 0;
      while (acc >= STEP && steps < MAX_STEPS) {
        stepWorld(STEP);
        acc -= STEP;
        steps++;
      }
      if (steps === MAX_STEPS) acc = 0;
    }
    last = now;
    draw(now);
    frame = requestAnimationFrame(tick);
  };

  const schedule = () => {
    cancelAnimationFrame(frame);
    frame = 0;
    last = 0;
    lastGlDraw = 0;
    if (!visible || document.hidden) return;
    if (reduced.matches) {
      draw(0);
      return;
    }
    draw(0);
    frame = requestAnimationFrame(tick);
  };

  const resize = new ResizeObserver(() => {
    const rect = stage.getBoundingClientRect();
    if (rect.width < 1 || rect.height < 1) return;
    width = rect.width;
    height = rect.height;
    dpr = Math.min(devicePixelRatio || 1, 2);
    baseSize = 275 * clamp(width / 1200, 0.74, 1.06);

    if (glReady && !lost) {
      const glDpr = Math.min(devicePixelRatio || 1, 1.25);
      const scale = Math.min(glDpr, 1100 / width, Math.sqrt(560000 / (width * height)));
      const pw = Math.max(1, Math.floor(width * scale));
      const ph = Math.max(1, Math.floor(height * scale));
      if (glCanvas.width !== pw) glCanvas.width = pw;
      if (glCanvas.height !== ph) glCanvas.height = ph;
      gl.uniform2f(glUniforms.resolution, pw, ph);
    }

    const aw = Math.max(1, Math.round(width * dpr));
    const ah = Math.max(1, Math.round(height * dpr));
    if (asciiCanvas.width !== aw) asciiCanvas.width = aw;
    if (asciiCanvas.height !== ah) asciiCanvas.height = ah;

    if (orcas.length !== podCount(width)) {
      initOrcas();
    } else {
      for (let i = 0; i < orcas.length; i++) {
        orcas[i].baseY = height * orcas[i].spec.yFrac;
      }
    }
    lastGlDraw = 0;
    if (visible && !document.hidden) {
      draw(0);
      if (!reduced.matches && !frame) frame = requestAnimationFrame(tick);
    }
  });

  resize.observe(stage);
  new IntersectionObserver(entries => {
    visible = entries[0].isIntersecting;
    schedule();
  }).observe(layer);
  new MutationObserver(() => { lastGlDraw = 0; draw(0); }).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ['data-theme']
  });
  [reduced, system].forEach(query => query.addEventListener('change', schedule));
  document.addEventListener('visibilitychange', schedule);
  document.addEventListener('swup:page:view', schedule);
  window.addEventListener('pageshow', event => { if (event.persisted) schedule(); });
  glCanvas.addEventListener('webglcontextlost', event => {
    event.preventDefault();
    lost = true;
    glReady = false;
  });
})();
