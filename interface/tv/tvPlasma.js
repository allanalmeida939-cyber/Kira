/* Kira na TV, modelo 6 "Plasma · Centro" (2026-11-16, aprovado pelo Alan): o mesmo céu e o mesmo orbe de plasma da
   tela do PC (assets/js/ui/appearance/plasmaUi.js), sem módulo (navegador da TV: sem ?. nem import). */
(function () {
  'use strict';
  var TINT = { idle: '#c4b5fd', listening: '#72ddf7', speaking: '#f472b6', thinking: '#fb923c', error: '#fb7185' };
  function rand(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }
  const NOISE = `vec3 hash3(vec3 p){p=vec3(dot(p,vec3(127.1,311.7,74.7)),dot(p,vec3(269.5,183.3,246.1)),dot(p,vec3(113.5,271.9,124.6)));return -1.0+2.0*fract(sin(p)*43758.5453);}
float noise(vec3 p){vec3 i=floor(p),f=fract(p),u=f*f*(3.0-2.0*f);return mix(mix(mix(dot(hash3(i),f),dot(hash3(i+vec3(1,0,0)),f-vec3(1,0,0)),u.x),mix(dot(hash3(i+vec3(0,1,0)),f-vec3(0,1,0)),dot(hash3(i+vec3(1,1,0)),f-vec3(1,1,0)),u.x),u.y),mix(mix(dot(hash3(i+vec3(0,0,1)),f-vec3(0,0,1)),dot(hash3(i+vec3(1,0,1)),f-vec3(1,0,1)),u.x),mix(dot(hash3(i+vec3(0,1,1)),f-vec3(0,1,1)),dot(hash3(i+vec3(1,1,1)),f-vec3(1,1,1)),u.x),u.y),u.z);}
float fbm(vec3 p){float v=0.0,a=.5;for(int i=0;i<3;i++){v+=a*noise(p);p*=2.02;a*=.5;}return v;}`;
  function paintSky(canvas) {
  const W = canvas.clientWidth || window.innerWidth;
  const H = canvas.clientHeight || window.innerHeight;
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
  const cols = ['#a855f7', '#72ddf7', '#fb923c', '#c4b5fd', '#f472b6', '#34d399'];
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


  function glowSprite(THREE, color, size) {
    var c = document.createElement('canvas'); c.width = c.height = 128; var g = c.getContext('2d');
    var gr = g.createRadialGradient(64, 64, 0, 64, 64, 64); gr.addColorStop(0, '#fff'); gr.addColorStop(0.3, 'rgba(255,255,255,.4)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
    var s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), color: new THREE.Color(color), blending: THREE.AdditiveBlending, depthWrite: false, transparent: true }));
    s.scale.set(size, size, 1); return s;
  }
  /** Orbe de plasma num canvas de tamanho fixo; draw(estado, nível 0..1, segundos). */
  function makeOrb(canvas) {
    var THREE = window.THREE; if (!THREE) return null;
    var renderer;
    try { renderer = new THREE.WebGLRenderer({ canvas: canvas, alpha: true, antialias: false, powerPreference: 'low-power' }); } catch (e) { return null; }
    renderer.setPixelRatio(1); renderer.setSize(canvas.width, canvas.height, false);
    var scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(40, 1, 0.1, 50); camera.position.z = 4.9;
    var u = { t: { value: 0 }, lev: { value: 0 }, col: { value: new THREE.Color('#a855f7') }, col2: { value: new THREE.Color('#72ddf7') } };
    var ball = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 48), new THREE.ShaderMaterial({ uniforms: u, transparent: true,
      vertexShader: 'varying vec3 vN,vP,vV;void main(){vN=normalize(normalMatrix*normal);vP=position;vec4 mv=modelViewMatrix*vec4(position,1.0);vV=normalize(-mv.xyz);gl_Position=projectionMatrix*mv;}',
      fragmentShader: 'uniform float t,lev;uniform vec3 col,col2;varying vec3 vN,vP,vV;' + NOISE +
        'void main(){float fr=pow(1.0-max(dot(vN,vV),0.0),2.2);vec3 q=vP*1.6;float w=fbm(q+vec3(0.0,t*.35,t*.22));' +
        'float w2=fbm(q*1.8+vec3(t*.4,0.0,-t*.3)+w*1.5);float fil=pow(1.0-abs(w2*2.0),26.0)*(1.1+lev*2.2);float fil2=pow(1.0-abs(fbm(q*2.6-t*.5)*2.0),40.0)*.9;' +
        'vec3 deep=vec3(.06,.02,.14)+col*.18*(1.0-fr);vec3 c=deep+mix(col,col2,w*.5+.5)*(fil*1.3+fil2)+col*fr*1.3+col2*pow(fr,5.0)*.5;' +
        'gl_FragColor=vec4(c,clamp(.55+fr*.4+fil*.3,0.0,1.0));}' }));
    var core = glowSprite(THREE, '#f0abfc', 1.1), halo = glowSprite(THREE, '#a855f7', 3.4);
    var n = 400, pos = new Float32Array(n * 3);
    for (var i = 0; i < n; i++) { var a = Math.random() * 6.283, b = Math.acos(2 * Math.random() - 1), r = 1.02 + Math.random() * 0.25; pos.set([r * Math.sin(b) * Math.cos(a), r * Math.cos(b), r * Math.sin(b) * Math.sin(a)], i * 3); }
    var geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    var sparks = new THREE.Points(geo, new THREE.PointsMaterial({ size: 0.03, color: 0xf0abfc, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
    var root = new THREE.Group(); root.add(halo, core, ball, sparks); scene.add(root);
    var white = new THREE.Color('#ffffff'), last = 0;
    return { draw: function (state, level, t) {
      var tint = new THREE.Color(TINT[state] || TINT.idle), dt = last ? Math.min(0.05, t - last) : 0.016; last = t;
      u.t.value = t; u.lev.value = level;
      u.col.value.copy(new THREE.Color('#a855f7').lerp(tint, state === 'idle' ? 0 : 0.6));
      u.col2.value.copy(new THREE.Color('#72ddf7').lerp(tint, 0.3));
      ball.rotation.y += 0.006; sparks.rotation.y -= 0.008; sparks.rotation.x += 0.004;
      core.scale.setScalar(1 + level * 1.6); core.material.color.copy(new THREE.Color('#f0abfc').lerp(tint, 0.5));
      halo.material.color.copy(new THREE.Color('#a855f7').lerp(tint, 0.55)); halo.scale.setScalar(3.2 + level * 1.4);
      root.scale.setScalar(1 + level * 0.07); sparks.material.color.copy(tint.clone().lerp(white, 0.3));
      renderer.render(scene, camera); void dt;
    }, stop: function () { try { renderer.dispose(); } catch (e) { /* já foi */ } } };
  }
  window.KiraTvPlasma = { sky: paintSky, orb: makeOrb };
})();
