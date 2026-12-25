/* Objeto 3D no lugar do orbe (2026-12-24). A cena chama montar3D(...) uma vez e passo(t, dt) a cada quadro.
   criando: o orbe se fecha e gira enquanto a legenda conta a etapa de verdade; pronto: o orbe some para dentro e as peças
   sobem uma a uma, na ordem em que ela construiu; esconder: o caminho inverso. */
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { acabamento } from './kira-3d-materiais.js';

export function montar3D({ THREE, renderer, scene, orbe, centro, raio, forma, acorda }) {
  const base = location.hostname === 'kira.local' ? 'http://127.0.0.1:3000' : '';
  const loader = new GLTFLoader();
  const luzes = new THREE.Group(); luzes.visible = false; scene.add(luzes);
  luzes.add(new THREE.HemisphereLight(0xdfe4ff, 0x4a3a6a, .75));
  const sol = new THREE.DirectionalLight(0xfff0dc, 2.3); sol.position.copy(centro).add(new THREE.Vector3(-4, 6, 8)); sol.target.position.copy(centro); luzes.add(sol, sol.target);
  sol.castShadow = true; sol.shadow.mapSize.set(1024, 1024); sol.shadow.bias = -.0006; sol.shadow.normalBias = .012; sol.shadow.radius = 3;
  Object.assign(sol.shadow.camera, { left: -raio * 2.6, right: raio * 2.6, top: raio * 2.6, bottom: -raio * 2.6, near: 1, far: 24 });
  const contra = new THREE.DirectionalLight(0xa98bff, 1.1); contra.position.set(6, 2, -6); luzes.add(contra);
  const suporte = new THREE.Group(); suporte.position.copy(centro); suporte.visible = false; scene.add(suporte);
  const giro = new THREE.Group(); suporte.add(giro);

  // mesa de obra: enquanto ela cria, o orbe some e fica só uma planta de luz girando devagar
  const mesa = new THREE.PolarGridHelper(raio * 1.35, 12, 4, 72, 0xb48cff, 0x5a3fb0); mesa.material.transparent = true; mesa.material.depthWrite = false; mesa.material.opacity = 0;
  mesa.renderOrder = 19; mesa.position.copy(centro); mesa.position.y -= raio * .35; mesa.rotation.x = .34; mesa.visible = false; scene.add(mesa);

  const legenda = document.createElement('div');
  legenda.style.cssText = 'position:fixed;left:50%;transform:translateX(-50%);top:19%;text-align:center;pointer-events:none;opacity:0;transition:opacity .5s;color:#ece8ff;font:500 15px "Segoe UI",system-ui,sans-serif;text-shadow:0 1px 8px #060a1e,0 0 3px #060a1e;z-index:5;text-transform:none;letter-spacing:0';
  legenda.innerHTML = '<div></div><div style="margin:9px auto 0;width:190px;height:3px;border-radius:3px;background:#ffffff26;overflow:hidden"><i style="display:block;height:100%;width:0;background:#b48cff;transition:width .6s"></i></div>';
  document.body.append(legenda);
  const [txt, trilho] = legenda.children, barra = trilho.firstElementChild;

  let est = { seq: -1 }, versao = 0, tamanho = 1, montado = "", obra = 0, pecas = [], nasce = 0, k = 0, alvo = 0, zoom = 1, carregando = 0, passoN = 0, eraHumana = false, arrasto = null, inclina = 0, aberto = 0, livreAte = 0, tempo = 0;
  const suave = x => { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); };

  function solta() {
    giro.traverse(o => { if (o.isMesh) { o.geometry.dispose(); [].concat(o.material).forEach(m => { if (m.map && !m.bumpMap) m.map.dispose(); m.dispose(); }); } });
    giro.clear(); pecas = [];
  }
  let vestir = null;
  async function carrega(e) {
    const vez = ++carregando;
    try {
      const g = await loader.loadAsync(`${base}/api/3d/modelo?nome=${encodeURIComponent(e.modelo)}&v=${e.versao}`);
      let foto = null;
      if (e.textura) {
        const mapa = await new THREE.TextureLoader().loadAsync(`${base}/api/3d/textura?nome=${encodeURIComponent(e.modelo)}&v=${e.versao}`).catch(() => null);
        if (mapa) { mapa.flipY = true; mapa.colorSpace = THREE.SRGBColorSpace; mapa.anisotropy = 4; foto = { mapa, ...e.textura }; }
      }
      if (vez !== carregando) return;
      solta();
      vestir = vestir || acabamento({ THREE, renderer }).veste; renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
      const cx = new THREE.Box3().setFromObject(g.scene), tam = cx.getSize(new THREE.Vector3()), meio = cx.getCenter(new THREE.Vector3());
      tamanho = tam.length();
      g.scene.traverse(o => {
        if (!o.isMesh) return;
        o.renderOrder = 20; o.castShadow = o.receiveShadow = true; if (!Array.isArray(o.material)) { o.material = o.material.clone(); vestir(o, tamanho, foto); }
        [].concat(o.material).forEach(m => { m.depthWrite = !(m.opacity < .99); m.transparent = true; });  // na fila dos transparentes: o fundo da cena também é
        if (o.material.opacity < .99) { o.renderOrder = 21; o.castShadow = false; }
        const c = new THREE.Box3().setFromObject(o).getCenter(new THREE.Vector3()).sub(meio); pecas.push({ o, p: o.position.clone(), s: o.scale.clone(), fora: c });
      });
      const esc = raio * 3.4 / Math.max(.001, tam.length() * .78);
      g.scene.position.copy(meio).multiplyScalar(-esc); g.scene.scale.setScalar(esc);
      giro.add(g.scene);
      const mesma = montado === e.modelo; montado = e.modelo; versao = e.versao;
      obra = Math.max(Math.min(6, pecas.length * .1), (e.plano && e.criando ? e.plano.length * 1.1 : 2.4)); nasce = mesma ? 99 : 0;  // conserto: troca sem erguer tudo de novo
      if (!mesma) { giro.rotation.y = -.35; inclina = 0; zoom = 1; aberto = 0; }
    } catch (_) { versao = 0; setTimeout(() => { if (est.visivel && !versao) carrega(est); }, 4000); }
  }
  const erguendo = () => est.visivel && est.plano && est.plano.length && pecas.length && nasce < obra;
  const frase = s => s.charAt(0).toUpperCase() + s.slice(1);
  let mostrada = -1;
  function recebe(e) {
    if (e.seq === est.seq) return;
    const antes = est; est = e;
    if ((e.criando || e.visivel) && !(antes.criando || antes.visivel)) eraHumana = forma.guarda();
    if (!(e.criando || e.visivel) && (antes.criando || antes.visivel) && eraHumana) { eraHumana = false; forma.volta(); }
    if (e.visivel && e.modelo && e.versao !== versao) carrega(e);
    legenda.style.opacity = e.criando || erguendo() ? 1 : 0;
    if (e.etapa && !erguendo()) txt.textContent = e.etapa.charAt(0).toUpperCase() + e.etapa.slice(1);
    barra.style.width = (e.passos ? Math.round(e.passo / e.passos * 100) : 6) + '%';
    acorda();
  }
  async function consulta() {
    if (!document.hidden) { try { recebe(await (await fetch(base + '/api/3d/estado', { cache: 'no-store' })).json()); } catch (_) { /* servidor subindo */ } }
    setTimeout(consulta, est.criando ? 700 : 1600);
  }
  if (!new URLSearchParams(location.search).has('sem3d')) consulta();

  addEventListener('pointerdown', ev => { if (suporte.visible) arrasto = [ev.clientX, ev.clientY]; });
  addEventListener('pointerup', () => { arrasto = null; });
  addEventListener('pointermove', ev => {
    if (!arrasto || !ev.buttons) return;
    giro.rotation.y += (ev.clientX - arrasto[0]) * .01; inclina = Math.max(-1.9, Math.min(1.23, inclina + (ev.clientY - arrasto[1]) * .008));  // de baixo até bem de cima
    arrasto = [ev.clientX, ev.clientY]; livreAte = tempo + 5;
  });
  addEventListener('wheel', ev => { if (suporte.visible) zoom = Math.max(.5, Math.min(2.6, zoom * (ev.deltaY < 0 ? 1.1 : .9))); }, { passive: true });

  // janela WPF: a cena não recebe o mouse; a camada de cima (Mexe3D) repassa por aqui
  window.kira3dMouse = (tipo, dx, dy) => {
    if (tipo === 'roda') { zoom = Math.max(.5, Math.min(2.6, zoom * (dy < 0 ? 1.1 : .9))); return; }
    giro.rotation.y += dx * .01; inclina = Math.max(-1.9, Math.min(1.23, inclina + dy * .008)); livreAte = tempo + 5;
  };
  let avisado = false;
  const avisaJanela = v => { if (v !== avisado) { avisado = window.kira3dAtivo = v; try { window.chrome.webview.postMessage('tresd:' + (v ? 1 : 0)); } catch (_) { /* fora da WPF */ } } };

  // chamado depois do aplica(): só mexe na escala do grupo do orbe, que ninguém mais usa
  function passo(t, dt) {
    tempo = t; avisaJanela(suporte.visible);
    alvo = est.criando || est.visivel && pecas.length ? 1 : 0;
    k += (alvo - k) * Math.min(1, dt * 3.2); if (Math.abs(alvo - k) < .002) k = alvo;
    orbe.scale.setScalar(Math.max(.001, (1 - k) * (1 - k * .3))); orbe.rotation.z = k * 2.2;
    if (k > .97) orbe.visible = false;  // some por completo, sem resto pulsando
    const luz = est.criando && !(est.visivel && pecas.length) ? .55 * k : 0;
    mesa.material.opacity += (luz - mesa.material.opacity) * Math.min(1, dt * 4); mesa.visible = mesa.material.opacity > .01; mesa.rotation.y += dt * .5;
    const some = !(est.visivel && pecas.length);
    if (some && suporte.visible) { suporte.scale.multiplyScalar(Math.max(0, 1 - dt * 5)); if (suporte.scale.x < .02) { suporte.visible = luzes.visible = false; solta(); versao = 0; montado = ''; } return; }
    if (some) return;
    if (k < .8 && !suporte.visible) return;  // primeiro o orbe se fecha
    suporte.visible = luzes.visible = true; nasce += dt;
    zoom += ((est.zoom || 1) - zoom) * (passoN !== est.zoom ? 1 : 0); passoN = est.zoom;
    suporte.scale.setScalar(zoom); suporte.rotation.x = .34 + inclina;
    if (est.girar !== false && !arrasto && t > livreAte) giro.rotation.y += dt * .32;
    const intervalo = obra / pecas.length;
    if (erguendo()) { // a legenda acompanha a obra subindo
      const n = est.plano.length, i = Math.min(n - 1, Math.floor(nasce / obra * n));
      if (i !== mostrada) { mostrada = i; legenda.style.opacity = 1; txt.textContent = frase(est.plano[i]); }
      barra.style.width = Math.round(nasce / obra * 100) + '%';
    } else if (mostrada >= 0) { mostrada = -1; legenda.style.opacity = est.criando ? 1 : 0; if (est.etapa) txt.textContent = frase(est.etapa); }
    if (nasce < obra + 1.4 || nasce > 98 && nasce < 99.5) for (let i = 0; i < pecas.length; i++) {
      const p = pecas[i], a = suave((nasce - i * intervalo) / .7); p.o.visible = a > 0;
      p.o.scale.copy(p.s).multiplyScalar(Math.max(.001, a)); p.o.position.y = p.p.y + p.fora.y * aberto + (1 - a) * tamanho * .12;
    }
    // 'separa as peças': cada uma se afasta do centro para dar para ver uma por uma
    const abrir = est.separado ? .85 : 0;
    if (Math.abs(abrir - aberto) > .002) { aberto += (abrir - aberto) * Math.min(1, dt * 3); if (nasce > obra + 1.4) for (const p of pecas) p.o.position.copy(p.p).addScaledVector(p.fora, aberto); }
  }
  return { passo, recebe };
}
