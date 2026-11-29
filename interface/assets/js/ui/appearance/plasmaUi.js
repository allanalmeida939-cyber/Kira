// Interface "Orbe de Plasma" (2026-11-11, modelo 1 aprovado pelo Alan na prévia). Liga/desliga por Aparência >
// Interface. Aqui: o céu (Via Láctea desenhada UMA vez, sem custo por quadro) e o orbe de plasma em WebGL, que segue
// o estado da Kira (parada, ouvindo, falando com o nível da voz, trabalhando). O resto do visual é CSS
// (assets/css/kira-ui-plasma.css). A interface Padrão não é tocada.

const TINT = { idle: '#c4b5fd', listening: '#72ddf7', speaking: '#f472b6', thinking: '#fb923c', error: '#fb7185' };
// 2026-11-26: a cor escolhida na aba Aparência vale no orbe e no céu da WPF (antes não mudava nada)
const accent = () => window.kiraOrbAccent || { main: '#a855f7', soft: '#f0abfc', listen: '#72ddf7' };
const SPEED = { idle: 0.35, listening: 0.7, speaking: 0.9, thinking: 2.4, error: 0.3 };
let sky = null;
let orb = null;
let resizeTimer = 0;

function rand(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }

export function paintSky(canvas, width, height) { // tamanho opcional: a interface WPF pede o céu do tamanho da janela dela
  const W = width || canvas.clientWidth || window.innerWidth;
  const H = height || canvas.clientHeight || window.innerHeight;
  const dpr = Math.min(1.5, window.devicePixelRatio || 1);
  canvas.width = Math.round(W * dpr);
  canvas.height = Math.round(H * dpr);
  const g = canvas.getContext('2d');
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  const r = rand(2091);
  g.fillStyle = '#04020a';
  g.fillRect(0, 0, W, H);
  const glow = (x, y, rad, col, a) => { const gr = g.createRadialGradient(x, y, 0, x, y, rad); gr.addColorStop(0, col + a); gr.addColorStop(1, col + '00'); g.fillStyle = gr; g.fillRect(x - rad, y - rad, rad * 2, rad * 2); };
  const k = Math.max(W, H) / 1366;
  g.save(); g.translate(W / 2, H / 2); g.rotate(-14 * Math.PI / 180); g.globalCompositeOperation = 'lighter';
  const ac = accent();
  const cols = [ac.main, ac.listen, ac.main, ac.soft, '#f472b6', ac.main];
  for (let i = 0; i < 150; i++) glow((r() - 0.5) * W * 1.3, (r() - 0.5) * 150 * k * (0.4 + r()), (40 + r() * 170) * k, cols[i % cols.length], i % 7 === 0 ? '26' : '11');
  g.globalCompositeOperation = 'source-over';
  for (let i = 0; i < 26; i++) {
    const x = (r() - 0.5) * W, y = (r() - 0.5) * 50 * k, rad = (30 + r() * 70) * k;
    const gr = g.createRadialGradient(x, y, 0, x, y, rad); gr.addColorStop(0, 'rgba(2,0,6,.55)'); gr.addColorStop(1, 'rgba(2,0,6,0)');
    g.save(); g.translate(x, y); g.scale(2.6, 0.45); g.translate(-x, -y); g.fillStyle = gr; g.fillRect(x - rad, y - rad, rad * 2, rad * 2); g.restore();
  }
  for (let i = 0; i < 2600; i++) { const x = (r() - 0.5) * W * 1.3, y = (r() + r() + r() - 1.5) * 110 * k; g.fillStyle = `rgba(255,255,255,${0.25 + r() * 0.6})`; const s = r() < 0.92 ? 1 : 1.6; g.fillRect(x, y, s, s); }
  g.restore();
  for (let i = 0; i < 900; i++) { g.fillStyle = `rgba(${220 + r() * 35},${210 + r() * 45},255,${0.2 + r() * 0.7})`; const s = r() < 0.95 ? 1 : 2; g.fillRect(r() * W, r() * H, s, s); }
  for (let i = 0; i < 14; i++) {
    const x = r() * W, y = r() * H; glow(x, y, 14, cols[i % cols.length], '88');
    g.strokeStyle = 'rgba(255,255,255,.7)'; g.lineWidth = 0.7; g.beginPath(); g.moveTo(x - 9, y); g.lineTo(x + 9, y); g.moveTo(x, y - 9); g.lineTo(x, y + 9); g.stroke();
  }
  const v = g.createRadialGradient(W / 2, H / 2, H * 0.3, W / 2, H / 2, Math.max(W, H) * 0.75);
  v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, 'rgba(0,0,0,.65)'); g.fillStyle = v; g.fillRect(0, 0, W, H);
}

/** Céu do plasma sozinho (segunda janela usa o mesmo fundo, sem o orbe). */
export function ensurePlasmaSky() { ensureSky(); window.addEventListener("resize", onResize); }

function ensureSky() {
  if (sky?.isConnected) return;
  sky = document.createElement('canvas');
  sky.id = 'kira-plasma-sky';
  sky.setAttribute('aria-hidden', 'true');
  document.body.prepend(sky);
  paintSky(sky);
}

const NOISE = `vec3 hash3(vec3 p){p=vec3(dot(p,vec3(127.1,311.7,74.7)),dot(p,vec3(269.5,183.3,246.1)),dot(p,vec3(113.5,271.9,124.6)));return -1.0+2.0*fract(sin(p)*43758.5453);}
float noise(vec3 p){vec3 i=floor(p),f=fract(p),u=f*f*(3.0-2.0*f);return mix(mix(mix(dot(hash3(i),f),dot(hash3(i+vec3(1,0,0)),f-vec3(1,0,0)),u.x),mix(dot(hash3(i+vec3(0,1,0)),f-vec3(0,1,0)),dot(hash3(i+vec3(1,1,0)),f-vec3(1,1,0)),u.x),u.y),mix(mix(dot(hash3(i+vec3(0,0,1)),f-vec3(0,0,1)),dot(hash3(i+vec3(1,0,1)),f-vec3(1,0,1)),u.x),mix(dot(hash3(i+vec3(0,1,1)),f-vec3(0,1,1)),dot(hash3(i+vec3(1,1,1)),f-vec3(1,1,1)),u.x),u.y),u.z);}
float fbm(vec3 p){float v=0.0,a=.5;for(int i=0;i<3;i++){v+=a*noise(p);p*=2.02;a*=.5;}return v;}`;

function glowSprite(THREE, color, size) {
  const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d');
  const gr = g.createRadialGradient(64, 64, 0, 64, 64, 64); gr.addColorStop(0, '#fff'); gr.addColorStop(0.3, 'rgba(255,255,255,.4)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), color: new THREE.Color(color), blending: THREE.AdditiveBlending, depthWrite: false, transparent: true }));
  s.scale.set(size, size, 1); return s;
}

function makeOrb(getState) {
  const THREE = window.THREE;
  const wrapper = document.querySelector('.orb-wrapper');
  if (!THREE || !wrapper) return null;
  const canvas = document.createElement('canvas');
  canvas.className = 'kira-plasma-orb';
  canvas.setAttribute('aria-hidden', 'true');
  wrapper.appendChild(canvas);
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: false, powerPreference: 'low-power' });
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 50); camera.position.z = 4.9;
  const u = { t: { value: 0 }, lev: { value: 0 }, col: { value: new THREE.Color('#a855f7') }, col2: { value: new THREE.Color('#72ddf7') } };
  const ball = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 48), new THREE.ShaderMaterial({ uniforms: u, transparent: true,
    vertexShader: 'varying vec3 vN,vP,vV;void main(){vN=normalize(normalMatrix*normal);vP=position;vec4 mv=modelViewMatrix*vec4(position,1.0);vV=normalize(-mv.xyz);gl_Position=projectionMatrix*mv;}',
    fragmentShader: `uniform float t,lev;uniform vec3 col,col2;varying vec3 vN,vP,vV;${NOISE}
      void main(){float fr=pow(1.0-max(dot(vN,vV),0.0),2.2);vec3 q=vP*1.6;float w=fbm(q+vec3(0.0,t*.35,t*.22));
        float w2=fbm(q*1.8+vec3(t*.4,0.0,-t*.3)+w*1.5);
        float fil=pow(1.0-abs(w2*2.0),26.0)*(1.1+lev*2.2);float fil2=pow(1.0-abs(fbm(q*2.6-t*.5)*2.0),40.0)*.9;
        vec3 deep=vec3(.06,.02,.14)+col*.18*(1.0-fr);
        vec3 c=deep+mix(col,col2,w*.5+.5)*(fil*1.3+fil2)+col*fr*1.3+col2*pow(fr,5.0)*.5;
        gl_FragColor=vec4(c,clamp(.55+fr*.4+fil*.3,0.0,1.0));}` }));
  const core = glowSprite(THREE, '#f0abfc', 1.1);
  const halo = glowSprite(THREE, '#a855f7', 3.4);
  const n = 400, pos = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) { const a = Math.random() * 6.283, b = Math.acos(2 * Math.random() - 1), r = 1.02 + Math.random() * 0.25; pos.set([r * Math.sin(b) * Math.cos(a), r * Math.cos(b), r * Math.sin(b) * Math.sin(a)], i * 3); }
  const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const sparks = new THREE.Points(geo, new THREE.PointsMaterial({ size: 0.03, color: 0xf0abfc, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
  const root = new THREE.Group(); root.add(halo, core, ball, sparks); scene.add(root);
  const fit = () => {
    const box = wrapper.getBoundingClientRect();
    const size = Math.min(320, Math.max(120, Math.min(box.width, box.height) * 0.92)); // "um pouco menor" que o globo de antes
    renderer.setPixelRatio(1); // sem GPU de verdade, cada pixel a mais é processador
    renderer.setSize(size, size, false);
    canvas.style.width = `${size}px`; canvas.style.height = `${size}px`;
  };
  fit();
  const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(fit) : null;
  ro?.observe(wrapper);
  let raf = 0, last = 0, level = 0, speed = 0.35, t = 0;
  const white = new THREE.Color('#ffffff');
  const frame = (now) => {
    raf = 0;
    if (document.hidden) return;
    const st = getState();
    const busy = st.state !== 'idle';
    // parada: 30 quadros/s bastam; falando/ouvindo/trabalhando: quadro cheio
    if (now - last < (busy ? 33 : 66)) { raf = requestAnimationFrame(frame); return; } // 2026-11-14: 15 q/s parada, 30 ativa (era 30/60)
    const dt = last ? Math.min(0.05, (now - last) / 1000) : 0.016;
    last = now;
    const target = st.state === 'speaking' ? 0.3 + Math.min(1, st.voice) * 0.7 : st.state === 'listening' ? 0.32 + 0.12 * Math.sin(now / 450) : st.state === 'thinking' ? 0.25 : 0.04 * Math.sin(now / 800);
    level += (target - level) * 0.18;
    speed += ((SPEED[st.state] || 0.35) - speed) * 0.06;
    t += dt * (st.state === 'thinking' ? 2.4 : st.state === 'speaking' ? 1.5 : 1);
    const tint = new THREE.Color(st.state === 'idle' ? accent().soft : (TINT[st.state] || TINT.idle));
    u.t.value = t; u.lev.value = level;
    const ac = accent();
    u.col.value.copy(new THREE.Color(ac.main).lerp(tint, st.state === 'idle' ? 0 : 0.6));
    u.col2.value.copy(new THREE.Color(ac.listen).lerp(tint, 0.3));
    ball.rotation.y += 0.006 * speed; sparks.rotation.y -= 0.008 * speed; sparks.rotation.x += 0.004 * speed;
    core.scale.setScalar(1 + level * 1.6); core.material.color.copy(new THREE.Color(ac.soft).lerp(tint, 0.5));
    halo.material.color.copy(new THREE.Color(ac.main).lerp(tint, 0.55)); halo.scale.setScalar(3.2 + level * 1.4);
    root.scale.setScalar(1 + level * 0.07);
    sparks.material.color.copy(tint.clone().lerp(white, 0.3));
    renderer.render(scene, camera);
    raf = requestAnimationFrame(frame);
  };
  const kick = () => { if (!raf && !document.hidden) raf = requestAnimationFrame(frame); };
  document.addEventListener('visibilitychange', kick);
  kick();
  return {
    stop() {
      if (raf) cancelAnimationFrame(raf);
      raf = 0;
      document.removeEventListener('visibilitychange', kick);
      ro?.disconnect();
      renderer.dispose();
      canvas.remove();
    },
  };
}

function onResize() {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { if (sky?.isConnected) paintSky(sky); }, 250); // pinta de novo só quando a janela para de mudar
}

export function startPlasmaUi({ getState }) {
  ensureSky();
  if (!orb) orb = makeOrb(getState);
  if (!orb) setTimeout(() => { if (!orb && document.documentElement.dataset.kiraUi === 'plasma') orb = makeOrb(getState); }, 1500);
  window.addEventListener('resize', onResize);
}

export function stopPlasmaUi() {
  orb?.stop();
  orb = null;
  sky?.remove();
  sky = null;
  window.removeEventListener('resize', onResize);
}
