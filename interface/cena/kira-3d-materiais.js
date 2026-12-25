/* Acabamento do objeto 3D (2026-12-24): reflexo de estúdio, textura pelo NOME do material (tijolo, madeira, reboco, metal...)
   e, nos objetos recortados de uma foto, a própria foto nas peças. Tudo desenhado aqui: nada para baixar. */
export function acabamento({ THREE, renderer }) {
  // estúdio de luz: sem isto, metal não tem o que refletir e vira um borrão preto
  const palco = new THREE.Scene(), pm = new THREE.PMREMGenerator(renderer);
  palco.add(new THREE.Mesh(new THREE.SphereGeometry(20, 24, 16), new THREE.MeshBasicMaterial({ color: 0x232036, side: THREE.BackSide })));
  for (const [x, y, z, l, a, cor] of [[0, 14, 0, 16, 16, 0xffffff], [-15, 5, 6, 8, 12, 0xfff1de], [15, 3, 4, 5, 12, 0xb9a4ff], [0, 3, 17, 14, 3, 0xe6ecff]]) {
    const p = new THREE.Mesh(new THREE.PlaneGeometry(l, a), new THREE.MeshBasicMaterial({ color: new THREE.Color(cor).multiplyScalar(2.6), side: THREE.DoubleSide }));
    p.position.set(x, y, z); p.lookAt(0, 0, 0); palco.add(p);
  }
  const estudio = pm.fromScene(palco, .03).texture; pm.dispose();

  let semente = 7; const rnd = () => (semente = semente * 16807 % 2147483647) / 2147483647;
  const L = 256;
  function tela(pinta) {
    const c = document.createElement('canvas'); c.width = c.height = L; const g = c.getContext('2d');
    semente = 7; g.fillStyle = '#f4f4f4'; g.fillRect(0, 0, L, L); pinta(g);
    const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
  }
  const graos = (g, n, forca, tam = 2) => { for (let i = 0; i < n; i++) { g.fillStyle = `rgba(${rnd() < .5 ? '0,0,0' : '255,255,255'},${rnd() * forca})`; g.fillRect(rnd() * L, rnd() * L, 1 + rnd() * tam, 1 + rnd() * tam); } };
  const manchas = (g, n, forca) => { for (let i = 0; i < n; i++) { const x = rnd() * L, y = rnd() * L, r = 14 + rnd() * 46; for (const dx of [-L, 0, L]) for (const dy of [-L, 0, L]) { const q = g.createRadialGradient(x + dx, y + dy, 0, x + dx, y + dy, r); q.addColorStop(0, `rgba(0,0,0,${forca * rnd()})`); q.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = q; g.fillRect(0, 0, L, L); } } };
  const grade = (g, col, lin, junta, desloca, varia) => {
    const w = L / col, h = L / lin;
    g.fillStyle = '#8d8d8d'; g.fillRect(0, 0, L, L);
    for (let j = 0; j < lin; j++) for (let i = -1; i <= col; i++) { const v = 255 - rnd() * varia | 0; g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect((i + (j % 2 ? desloca : 0)) * w + junta / 2, j * h + junta / 2, w - junta, h - junta); }
  };
  // [palavras no nome, metros que um quadro cobre, relevo, desenho]
  const TIPOS = [
    [/tijol|brick/, .84, .5, g => { grade(g, 4, 12, 3, .5, 60); graos(g, 5000, .13); }],
    [/azulej|ceramic|ladrilh|piso|porcelan/, 1.2, .25, g => { grade(g, 4, 4, 3, 0, 18); manchas(g, 5, .06); }],
    [/madeir|tronco|maple|wood|ripa|deck|carvalho|mogno/, .7, .3, g => { for (let i = 0; i < 130; i++) { const x = rnd() * L, f = rnd() * 5; g.strokeStyle = `rgba(0,0,0,${.05 + rnd() * .2})`; g.lineWidth = .6 + rnd() * 2; g.beginPath(); for (let y = 0; y <= L; y += 16) g.lineTo(x + Math.sin(y / L * 6.283) * f, y); g.stroke(); } }],
    [/telha/, .5, .4, g => { manchas(g, 14, .3); graos(g, 5000, .16); }],
    [/grama|copa|folhag|arbust|\bmato|plantas?\b/, .6, .8, g => { manchas(g, 24, .4); graos(g, 9000, .4, 4); }],
    [/pedra|rocha|asfalt/, .9, .7, g => { manchas(g, 22, .35); graos(g, 9000, .3, 3); }],
    [/rebo|ciment|concret|calcad|mur|pared|gesso|laje|areia|terra|chao/, 1.6, .35, g => { manchas(g, 16, .15); graos(g, 7000, .13); }],
    [/tecid|couro|borrach|pneu|estof|lona|tapete|polimero|grafite/, .12, .3, g => graos(g, 14000, .24)],
    [/aco|metal|ferro|cromad|alumin|inox|latao|cano|grade|portao/, .4, .06, g => { for (let i = 0; i < 260; i++) { g.fillStyle = `rgba(0,0,0,${rnd() * .07})`; g.fillRect(0, rnd() * L, L, 1); } manchas(g, 5, .07); }],
  ];
  const prontas = new Map();
  const textura = i => { if (!prontas.has(i)) prontas.set(i, tela(TIPOS[i][3])); return prontas.get(i); };

  // projeta o desenho pela direção de cada face; madeira segue o lado comprido da peça
  function uvCaixa(geo, metros, veio) {
    const p = geo.attributes.position, n = geo.attributes.normal, uv = new Float32Array(p.count * 2);
    geo.computeBoundingBox(); const t = geo.boundingBox.getSize(new THREE.Vector3()), eixo = t.x >= t.y && t.x >= t.z ? 0 : t.y >= t.z ? 1 : 2;
    for (let i = 0; i < p.count; i++) {
      const v = [p.getX(i), p.getY(i), p.getZ(i)], a = [Math.abs(n.getX(i)), Math.abs(n.getY(i)), Math.abs(n.getZ(i))];
      let [q, w] = a[1] > a[0] && a[1] > a[2] ? [0, 2] : a[0] > a[2] ? [2, 1] : [0, 1];
      if (veio && q === eixo) [q, w] = [w, q];
      uv[i * 2] = v[q] / metros; uv[i * 2 + 1] = v[w] / metros;
    }
    geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  }
  const claro = new THREE.Color(0xc9ccdd);

  /** foto = { mapa, comp, alt, partes } quando o objeto veio de uma foto de lado. */
  function veste(o, tamanho, foto) {
    const m = o.material, nome = `${m.name} ${o.name}`.toLowerCase();
    m.envMap = estudio; m.envMapIntensity = .5; m.metalness = Math.min(m.metalness, .75);
    if (foto && foto.partes.includes(o.name)) {
      const p = o.geometry.attributes.position, uv = new Float32Array(p.count * 2);
      for (let i = 0; i < p.count; i++) { uv[i * 2] = p.getX(i) / foto.comp; uv[i * 2 + 1] = p.getY(i) / foto.alt; }
      o.geometry.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
      m.map = foto.mapa; m.color.set(0xffffff).multiplyScalar(.9); m.metalness = Math.min(m.metalness, .25); m.roughness = Math.max(m.roughness, .5); m.needsUpdate = true;
      return;
    }
    if (m.color.r + m.color.g + m.color.b < .5) m.color.lerp(claro, .07);  // peça escura em fundo escuro
    if (m.opacity < .99) { m.roughness = Math.min(m.roughness, .12); m.envMapIntensity = 1.3; return; }  // vidro
    const i = TIPOS.findIndex(t => t[0].test(nome));
    if (i < 0 || !o.geometry.attributes.normal) return;
    uvCaixa(o.geometry, TIPOS[i][1] * Math.min(1, Math.max(.12, tamanho / 6)), i === 2);  // objeto pequeno, desenho miúdo
    m.map = textura(i); m.bumpMap = m.map; m.bumpScale = TIPOS[i][2] * 2; m.needsUpdate = true;
  }
  return { veste };
}
