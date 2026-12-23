'use strict';

/* 3D brain point-cloud viewer for a --record-brain run (no external libraries).
 * Data: points.bin (int16 xyz), regions.bin (uint8), activity.bin.gz (bit-packed
 * "spiked this frame" per neuron), meta.json (times / prob / want / active). */

const $ = (id) => document.getElementById(id);
const canvas = $('gl');

const S = {
  meta: null, n: 0, frames: 0,
  actBytes: null, actArr: null,
  frame: 0, playing: true, speed: 1, acc: 0,
  cam: { theta: 0.72, phi: 0.30, radius: 2.3 },
  gl: null, prog: null, loc: {},
};

const VS = `
attribute vec3 aPos;
attribute float aReg;
attribute float aAct;
uniform mat4 uMVP;
uniform float uSize;
varying float vReg;
varying float vAct;
void main() {
  gl_Position = uMVP * vec4(aPos, 1.0);
  gl_PointSize = uSize;
  vReg = aReg;
  vAct = aAct;
}
`;

const FS = `
precision mediump float;
varying float vReg;
varying float vAct;
void main() {
  vec2 d = gl_PointCoord - vec2(0.5);
  float r2 = dot(d, d);
  if (r2 > 0.25) discard;
  vec3 base;
  if (vReg < 0.5) base = vec3(0.30, 0.55, 1.0);
  else if (vReg < 1.5) base = vec3(0.60, 0.48, 1.0);
  else if (vReg < 2.5) base = vec3(0.15, 0.78, 0.88);
  else if (vReg < 3.5) base = vec3(0.94, 0.49, 0.71);
  else base = vec3(0.42, 0.48, 0.58);
  vec3 hot = mix(vec3(1.0, 0.42, 0.05), vec3(1.0, 0.95, 0.70), vAct);
  vec3 c = mix(base * 0.55, hot, vAct);
  float edge = 1.0 - r2 * 4.0;
  gl_FragColor = vec4(c * (0.45 + 0.55 * edge), 0.20 + 0.80 * vAct);
}
`;

/* ---------- small mat4 helpers (column-major) ---------- */
function perspective(fovy, aspect, near, far) {
  const f = 1 / Math.tan(fovy / 2);
  return new Float32Array([
    f / aspect, 0, 0, 0,
    0, f, 0, 0,
    0, 0, (far + near) / (near - far), -1,
    0, 0, (2 * far * near) / (near - far), 0,
  ]);
}

function lookAt(eye, target, up) {
  let zx = eye[0] - target[0], zy = eye[1] - target[1], zz = eye[2] - target[2];
  let l = 1 / Math.hypot(zx, zy, zz); zx *= l; zy *= l; zz *= l;
  let xx = up[1] * zz - up[2] * zy, xy = up[2] * zx - up[0] * zz, xz = up[0] * zy - up[1] * zx;
  l = 1 / Math.hypot(xx, xy, xz); xx *= l; xy *= l; xz *= l;
  const yx = zy * xz - zz * xy, yy = zz * xx - zx * xz, yz = zx * xy - zy * xx;
  return new Float32Array([
    xx, yx, zx, 0,
    xy, yy, zy, 0,
    xz, yz, zz, 0,
    -(xx * eye[0] + xy * eye[1] + xz * eye[2]),
    -(yx * eye[0] + yy * eye[1] + yz * eye[2]),
    -(zx * eye[0] + zy * eye[1] + zz * eye[2]),
    1,
  ]);
}

function mulMat(a, b) {
  const o = new Float32Array(16);
  for (let c = 0; c < 4; c++) {
    for (let r = 0; r < 4; r++) {
      o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] +
                     a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
    }
  }
  return o;
}

/* ---------- WebGL ---------- */
function compileShader(gl, type, src) {
  const sh = gl.createShader(type);
  gl.shaderSource(sh, src);
  gl.compileShader(sh);
  if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
    throw new Error('shader compile: ' + gl.getShaderInfoLog(sh));
  }
  return sh;
}

function initGL(pos, reg) {
  const gl = canvas.getContext('webgl', { antialias: false, alpha: false });
  if (!gl) throw new Error('WebGL is not available in this browser');
  S.gl = gl;

  const prog = gl.createProgram();
  gl.attachShader(prog, compileShader(gl, gl.VERTEX_SHADER, VS));
  gl.attachShader(prog, compileShader(gl, gl.FRAGMENT_SHADER, FS));
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
    throw new Error('program link: ' + gl.getProgramInfoLog(prog));
  }
  gl.useProgram(prog);
  S.prog = prog;
  S.loc = {
    pos: gl.getAttribLocation(prog, 'aPos'),
    reg: gl.getAttribLocation(prog, 'aReg'),
    act: gl.getAttribLocation(prog, 'aAct'),
    mvp: gl.getUniformLocation(prog, 'uMVP'),
    size: gl.getUniformLocation(prog, 'uSize'),
  };

  const mk = (data, usage) => {
    const b = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.bufferData(gl.ARRAY_BUFFER, data, usage || gl.STATIC_DRAW);
    return b;
  };
  const bufPos = mk(pos);
  const bufReg = mk(reg);
  const bufAct = mk(S.actArr, gl.DYNAMIC_DRAW);

  gl.bindBuffer(gl.ARRAY_BUFFER, bufPos);
  gl.enableVertexAttribArray(S.loc.pos);
  gl.vertexAttribPointer(S.loc.pos, 3, gl.FLOAT, false, 0, 0);
  gl.bindBuffer(gl.ARRAY_BUFFER, bufReg);
  gl.enableVertexAttribArray(S.loc.reg);
  gl.vertexAttribPointer(S.loc.reg, 1, gl.FLOAT, false, 0, 0);
  gl.bindBuffer(gl.ARRAY_BUFFER, bufAct);
  gl.enableVertexAttribArray(S.loc.act);
  gl.vertexAttribPointer(S.loc.act, 1, gl.FLOAT, false, 0, 0);

  gl.disable(gl.DEPTH_TEST);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
  S.bufAct = bufAct;
}

function resizeCanvas() {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = Math.round(canvas.clientWidth * dpr);
  const h = Math.round(canvas.clientHeight * dpr);
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
}

function draw() {
  const gl = S.gl;
  if (!gl) return;
  resizeCanvas();
  // draw into the area left of the side panel, so the brain is centred there
  const aside = document.querySelector('aside').getBoundingClientRect();
  const reserve = Math.max(0, canvas.clientWidth - aside.left + 8);
  const dpr = canvas.width / canvas.clientWidth;
  const vw = Math.max(200, Math.round((canvas.clientWidth - reserve) * dpr));
  gl.viewport(0, 0, vw, canvas.height);
  gl.clearColor(0.027, 0.047, 0.086, 1.0);
  gl.clear(gl.COLOR_BUFFER_BIT);
  gl.useProgram(S.prog);

  const c = S.cam;
  const cp = Math.cos(c.phi), sp = Math.sin(c.phi);
  const eye = [c.radius * cp * Math.sin(c.theta), c.radius * sp, c.radius * cp * Math.cos(c.theta)];
  const P = perspective(0.9, vw / canvas.height, 0.01, 100);
  const V = lookAt(eye, [0, 0, 0], [0, 1, 0]);
  gl.uniformMatrix4fv(S.loc.mvp, false, mulMat(P, V));
  gl.uniform1f(S.loc.size, Math.max(1.0, (2.2 * 2.8) / c.radius));
  gl.drawArrays(gl.POINTS, 0, S.n);
}

/* ---------- frame playback ---------- */
function setFrame(f, decay) {
  const m = S.meta;
  f = Math.max(0, Math.min(S.frames - 1, f | 0));
  S.frame = f;
  const row = f * m.bytes_per_frame;
  const a = S.actArr, bytes = S.actBytes, n = S.n;
  if (decay) {
    for (let i = 0; i < n; i++) {
      const bit = (bytes[row + (i >> 3)] >> (i & 7)) & 1;
      a[i] = bit ? 1 : a[i] * 0.62;
    }
  } else {
    for (let i = 0; i < n; i++) {
      a[i] = (bytes[row + (i >> 3)] >> (i & 7)) & 1;
    }
  }
  const gl = S.gl;
  if (gl) {
    gl.bindBuffer(gl.ARRAY_BUFFER, S.bufAct);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, a);
  }
  updateHud();
}

function updateHud() {
  const m = S.meta, f = S.frame;
  $('time').textContent = (m.times[f] / 1000).toFixed(1) + ' s';
  $('framecount').textContent = 'frame ' + (f + 1) + ' / ' + S.frames + ' · ' + m.fps + ' fps';
  $('active').textContent = Number(m.active[f]).toLocaleString();
  for (let k = 0; k < 3; k++) {
    const p = Math.max(0, Math.min(1, m.prob[f][k]));
    $('b' + k).style.width = (p * 100).toFixed(1) + '%';
    $('v' + k).textContent = p.toFixed(2);
  }
  $('timeline').value = f;
}

function togglePlay() {
  S.playing = !S.playing;
  $('play').textContent = S.playing ? '❚❚' : '▶';
  if (S.playing && S.frame >= S.frames - 1) setFrame(0, false);
}

function wireUi() {
  const q = new URLSearchParams(location.search);
  const slider = $('timeline');
  slider.max = S.frames - 1;
  if (q.has('t')) {
    const ms = parseFloat(q.get('t')) * 1000;
    let best = 0;
    for (let i = 1; i < S.frames; i++) {
      if (Math.abs(S.meta.times[i] - ms) < Math.abs(S.meta.times[best] - ms)) best = i;
    }
    S.frame = best;
  }
  if (q.get('paused') === '1') S.playing = false;
  $('play').textContent = S.playing ? '❚❚' : '▶';

  slider.addEventListener('input', () => setFrame(+slider.value, false));
  $('play').addEventListener('click', togglePlay);
  $('speed').addEventListener('change', (e) => { S.speed = parseFloat(e.target.value); });

  $('active').textContent = '—';
  $('npts').textContent = S.n.toLocaleString();
  $('nall').textContent = S.meta.n_neurons_total.toLocaleString();
  $('sub').textContent = S.meta.subtitle;

  const legend = $('legend');
  for (const r of S.meta.regions) {
    const li = document.createElement('li');
    const dot = document.createElement('i');
    dot.style.background = r.color;
    li.appendChild(dot);
    li.appendChild(document.createTextNode(r.name));
    legend.appendChild(li);
  }

  window.addEventListener('keydown', (e) => {
    if (e.code === 'Space') { e.preventDefault(); togglePlay(); }
  });

  let drag = null;
  canvas.addEventListener('pointerdown', (e) => {
    drag = { x: e.clientX, y: e.clientY };
    canvas.classList.add('drag');
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!drag) return;
    S.cam.theta -= (e.clientX - drag.x) * 0.008;
    S.cam.phi += (e.clientY - drag.y) * 0.006;
    S.cam.phi = Math.max(-1.45, Math.min(1.45, S.cam.phi));
    drag.x = e.clientX; drag.y = e.clientY;
  });
  const endDrag = () => { drag = null; canvas.classList.remove('drag'); };
  canvas.addEventListener('pointerup', endDrag);
  canvas.addEventListener('pointercancel', endDrag);
  canvas.addEventListener('wheel', (e) => {
    e.preventDefault();
    S.cam.radius *= Math.exp(e.deltaY * 0.001);
    S.cam.radius = Math.max(1.1, Math.min(8, S.cam.radius));
  }, { passive: false });
}

/* ---------- boot ---------- */
async function main() {
  if (new URLSearchParams(location.search).get('live') === '1') return mainLive();
  S.meta = await (await fetch('meta.json')).json();
  S.n = S.meta.n_points;
  S.frames = S.meta.frames;

  const pos16 = new Int16Array(await (await fetch('points.bin')).arrayBuffer());
  const pos = new Float32Array(S.n * 3);
  for (let i = 0; i < pos.length; i++) pos[i] = pos16[i] / 32767;

  const regU8 = new Uint8Array(await (await fetch('regions.bin')).arrayBuffer());
  const reg = new Float32Array(S.n);
  for (let i = 0; i < S.n; i++) reg[i] = regU8[i];

  const gz = await (await fetch(S.meta.activity_file)).arrayBuffer();
  const stream = new Blob([gz]).stream().pipeThrough(new DecompressionStream('gzip'));
  const actRaw = await new Response(stream).arrayBuffer();
  S.actBytes = new Uint8Array(actRaw);
  if (S.actBytes.length !== S.frames * S.meta.bytes_per_frame) {
    throw new Error('activity size mismatch: ' + S.actBytes.length);
  }
  S.actArr = new Float32Array(S.n);

  initGL(pos, reg);
  wireUi();
  setFrame(S.frame, false);

  $('loading').classList.add('hidden');

  let prev = performance.now();
  function tick(t) {
    const dt = Math.min(0.1, (t - prev) / 1000);
    prev = t;
    if (S.playing) {
      S.acc += dt * S.speed;
      const step = Math.floor(S.acc * S.meta.fps);
      if (step > 0) {
        S.acc -= step / S.meta.fps;
        setFrame((S.frame + step) % S.frames, true);
      }
    }
    draw();
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

/* ---------- live mode: SSE from brain_clone_loop.py --serve ---------- */
async function mainLive() {
  S.meta = await (await fetch('/live/meta')).json();
  S.n = S.meta.n_points;
  S.frames = 1;

  const pos16 = new Int16Array(await (await fetch('points.bin')).arrayBuffer());
  const pos = new Float32Array(S.n * 3);
  for (let i = 0; i < pos.length; i++) pos[i] = pos16[i] / 32767;
  const regU8 = new Uint8Array(await (await fetch('regions.bin')).arrayBuffer());
  const reg = new Float32Array(S.n);
  for (let i = 0; i < S.n; i++) reg[i] = regU8[i];

  S.actArr = new Float32Array(S.n);
  initGL(pos, reg);
  document.body.classList.add('live');
  wireUi();
  $('framecount').textContent = '● LIVE — 等待数据';
  $('framecount').style.color = '#f87171';
  $('loading').textContent = '等待 live 数据…';

  const es = new EventSource('/live');
  es.onmessage = (ev) => {
    let d;
    try { d = JSON.parse(ev.data); } catch (e) { return; }
    applyLive(d);
  };
  es.onerror = () => { $('err').textContent = 'live connection error (retrying…)'; };

  function raf() { draw(); requestAnimationFrame(raf); }
  requestAnimationFrame(raf);
}

function applyLive(d) {
  const raw = atob(d.bits);
  if (!S._liveScratch || S._liveScratch.length !== raw.length) {
    S._liveScratch = new Uint8Array(raw.length);
  }
  const bytes = S._liveScratch;
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  const a = S.actArr, n = S.n;
  for (let i = 0; i < n; i++) {
    const bit = (bytes[i >> 3] >> (i & 7)) & 1;
    a[i] = bit ? 1 : a[i] * 0.62;
  }
  if (S.gl && S.bufAct) {
    S.gl.bindBuffer(S.gl.ARRAY_BUFFER, S.bufAct);
    S.gl.bufferSubData(S.gl.ARRAY_BUFFER, 0, a);
  }
  $('time').textContent = (d.t / 1000).toFixed(1) + ' s';
  $('framecount').textContent = '● LIVE';
  $('active').textContent = Number(d.active).toLocaleString();
  for (let k = 0; k < 3; k++) {
    const p = Math.max(0, Math.min(1, d.prob[k]));
    $('b' + k).style.width = (p * 100).toFixed(1) + '%';
    $('v' + k).textContent = p.toFixed(2);
  }
  $('loading').classList.add('hidden');
  $('err').textContent = '';
}

main().catch((e) => {
  $('loading').classList.add('hidden');
  $('err').textContent = 'Error: ' + (e && e.stack ? e.stack : e);
  console.error(e);
});
