// Painel "Kira trabalhando" (2026-11-16, aprovado pelo usuário: cartão + vidro, dentro da interface, canto de baixo à
// direita). Mostra o passo atual em destaque e o histórico; pronto = relatório (fica até fechar; volta após reiniciar).
(function () {
  if (window.KIRA_REMOTE || window.KiraAndroid) return;
  const css = `
#kira-coder{position:fixed;right:22px;bottom:22px;width:340px;max-width:calc(100vw - 44px);z-index:900;border-radius:16px;overflow:hidden;
 font:12.5px Inter,"Segoe UI",system-ui,sans-serif;color:#ece8ff;background:linear-gradient(160deg,#a26bff26,#4fd6ff12),#0b0814d9;
 backdrop-filter:blur(14px);border:1px solid #ffffff1f;box-shadow:inset 0 2px 0 #a26bff,0 18px 40px #000a;
 transition:opacity .3s,transform .3s}
#kira-coder[hidden]{display:none!important}#kira-coder.out{opacity:0;transform:translateY(12px)}
#kira-coder .hd{display:flex;align-items:center;gap:9px;padding:10px 12px 8px;cursor:grab;user-select:none;touch-action:none}#kira-coder.drag .hd{cursor:grabbing}
#kira-coder .ai{display:inline-block;margin-top:2px;padding:1px 7px;border-radius:9px;background:#a26bff26;border:1px solid #a26bff55;color:#d8c4ff;font-size:10.5px}
#kira-coder .hd img{width:22px;height:22px;filter:drop-shadow(0 0 4px #a26bff)}
#kira-coder .hd b{display:block;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:230px}
#kira-coder .hd small{color:#8f88ad;font-size:11px}
#kira-coder .ring{width:18px;height:18px;border-radius:50%;border:2px solid #ffffff22;border-top-color:#4fff8a;margin-left:auto;animation:kc-spin 1s linear infinite;flex-shrink:0}
#kira-coder.done .ring{border-color:#4fff8a;animation:none}#kira-coder.err .ring{border-color:#ff4f6d;animation:none}
@keyframes kc-spin{to{transform:rotate(360deg)}}
#kira-coder .cur{margin:0 12px 8px;padding:9px 11px;border-radius:10px;background:#ffffff0d;line-height:1.4}
#kira-coder.done .cur{color:#4fff8a;font-weight:600}#kira-coder.err .cur{color:#ff8a9c}
#kira-coder .hist{display:flex;flex-direction:column;gap:3px;padding:0 12px 9px;max-height:96px;overflow:hidden}
#kira-coder .hist div{color:#8f88ad;font-size:11px;padding-left:11px;position:relative;line-height:1.35;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#kira-coder .hist div::before{content:"";position:absolute;left:1px;top:6px;width:4px;height:4px;border-radius:50%;background:#5b4d86}
#kira-coder .ft{display:flex;justify-content:space-between;align-items:center;padding:7px 12px;border-top:1px solid #ffffff14;color:#8f88ad;font-size:11px}
#kira-coder button{background:#ffffff0f;border:1px solid #ffffff22;color:#ece8ff;border-radius:7px;padding:3px 10px;cursor:pointer;font:inherit}
#kira-coder button:hover{border-color:#a26bff}
#kira-coder .rep{padding:0 12px 9px;max-height:300px;overflow-y:auto;display:flex;flex-direction:column;gap:7px;scrollbar-width:thin}
#kira-coder .rep .dur{font-size:12px;font-weight:600;color:#4fff8a;margin:0 0 2px}
#kira-coder .rep h4{margin:2px 0 0;font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:#a99be0}
#kira-coder .rep p{margin:0;font-size:11.5px;line-height:1.4;padding-left:11px;position:relative}
#kira-coder .rep p::before{content:"";position:absolute;left:1px;top:6px;width:5px;height:5px;border-radius:50%;background:var(--c,#a26bff)}
#kira-coder .prev{margin:0 12px 8px;padding:8px 10px;border-radius:10px;border:1px dashed #a26bff99;background:#a26bff14;font-size:11.5px;line-height:1.4}
#kira-coder .prev b{display:block;font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:#d8c4ff;margin-bottom:3px}
#kira-coder .ask{margin:0 12px 8px;padding:8px 10px;border-radius:10px;border:1px solid #ffb84f88;background:#ffb84f17;font-size:12px;line-height:1.4}
#kira-coder .ask b{display:block;font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:#ffcf85;margin-bottom:3px}
#kira-coder.wait .ring{border-color:#ffb84f;animation:none}
#kira-coder.has-rep{width:380px}#kira-coder.has-rep .hist{display:none}`;
  const style = document.createElement('style');
  style.textContent = css;
  document.head.appendChild(style);
  const box = document.createElement('section');
  box.id = 'kira-coder';
  box.hidden = true;
  box.setAttribute('aria-live', 'polite');
  box.innerHTML = '<div class="hd"><img src="/assets/ui/kira_fox_bar.png" alt=""><div><b id="kc-title"></b><small id="kc-sub"></small><br><span class="ai" id="kc-ai" hidden></span></div><span class="ring"></span></div>'
    + '<div class="cur" id="kc-cur"></div><div class="hist" id="kc-hist"></div>'
    + '<div class="ft"><span id="kc-time">0:00</span><button type="button" id="kc-btn">Parar</button></div>';
  const mount = () => document.body.appendChild(box);
  if (document.body) mount(); else document.addEventListener('DOMContentLoaded', mount);
  const $ = (id) => box.querySelector('#' + id);
  const WHAT = { projeto: 'Fazendo', apk: 'APK novo', kira: 'Mexendo em mim', entender: 'Olhando', editar: 'Mexendo em' };
  let jobId = '', lines = [], state = '', started = 0, finished = 0, dismissed = '';
  // 2026-11-17: 'esperando' = o trabalho parou numa dúvida; a Kira pergunta por voz e continua com a resposta
  const running = () => state === 'rodando' || state === 'na fila' || state === 'esperando';
  function drawQuestion(text) {
    let el = box.querySelector('.ask');
    if (!text) { el?.remove(); return; }
    if (!el) { el = document.createElement('div'); el.className = 'ask'; box.querySelector('.cur').before(el); }
    if (el.dataset.t === text) return;
    el.dataset.t = text;
    el.replaceChildren(Object.assign(document.createElement('b'), { textContent: 'Preciso da sua resposta' }), document.createTextNode(text));
  }
  function draw() {
    const cur = [...lines].reverse().find((l) => l.tipo !== 'passo') || lines[lines.length - 1];
    $('kc-cur').textContent = cur ? cur.txt : 'Começando…';
    $('kc-hist').replaceChildren(...lines.filter((l) => l !== cur).slice(-5).reverse().map((l) => {
      const d = document.createElement('div'); d.textContent = l.txt; return d;
    }));
  }
  const REP = [['fiz', 'O que fiz', '#4fff8a'], ['problema', 'Problemas que tinha', '#ffb84f'], ['caminho', 'No caminho', '#ff8a9c'],
    ['testei', 'Como testei', '#4fd6ff'], ['conferir', 'Para você conferir', '#d8c4ff']];
  let repKey = '';
  function drawReport(rep) {
    // 2026-11-17: tempo que o trabalho demorou (minutos) no topo do relatório
    const mins = finished && started ? Math.max(1, Math.round((finished - started) / 60)) : 0;
    const key = JSON.stringify(rep) + '|' + mins;
    if (key === repKey) return;
    repKey = key;
    box.querySelector('.rep')?.remove();
    box.classList.toggle('has-rep', rep.length > 0);
    if (!rep.length) return;
    const wrap = document.createElement('div'); wrap.className = 'rep';
    if (mins) { const d = document.createElement('div'); d.className = 'dur'; d.textContent = `Demorou ${mins} ${mins === 1 ? 'minuto' : 'minutos'}`; wrap.appendChild(d); }
    for (const [tipo, titulo, cor] of REP) {
      const items = rep.filter((r) => r.tipo === tipo);
      if (!items.length) continue;
      const h = document.createElement('h4'); h.textContent = titulo; wrap.appendChild(h);
      for (const it of items) { const p = document.createElement('p'); p.style.setProperty('--c', cor); p.textContent = it.txt; wrap.appendChild(p); }
    }
    box.querySelector('.ft').before(wrap);
  }
  function drawPreview(text) {
    let el = box.querySelector('.prev');
    if (!text) { el?.remove(); return; }
    if (!el) { el = document.createElement('div'); el.className = 'prev'; box.querySelector('.cur').before(el); }
    if (el.dataset.t === text) return;
    el.dataset.t = text;
    el.replaceChildren(Object.assign(document.createElement('b'), { textContent: 'Vai ficar assim' }), document.createTextNode(text));
  }
  async function tick() {
    try {
      const r = await (await fetch(`/api/coder/current?since=${jobId ? lines.length : 0}`, { cache: 'no-store' })).json();
      const j = r.job;
      if (!j) return;
      if (j.id !== jobId) { jobId = j.id; lines = []; if (j.total) return tick(); }
      lines.push(...j.linhas);
      state = j.estado; started = j.inicio; finished = j.fim || 0;
      // 2026-11-17: pronto com relatório fica até ele fechar (e volta depois do reinício); sem relatório, 40 s
      const rep = Array.isArray(j.relatorio) ? j.relatorio : [];
      if (!dismissed) { try { dismissed = localStorage.getItem('kiraCoderDismissed') || ''; } catch (_) { /* sem guardar */ } }
      const recent = running() || (finished && Date.now() / 1000 - finished < (rep.length ? 6 * 3600 : 40));
      box.hidden = !recent || dismissed === j.id;
      drawReport(rep);
      drawPreview(String(j.previa || ''));
      drawQuestion(j.estado === 'esperando' ? String(j.pergunta || '') : '');
      if (box.hidden) return;
      avoidCorner();
      box.classList.toggle('wait', j.estado === 'esperando');
      $('kc-title').textContent = `${WHAT[j.tipo] || 'Fazendo'}: ${j.titulo}`;
      $('kc-sub').textContent = j.estado === 'rodando' ? 'trabalhando…' : j.estado === 'esperando' ? 'esperando sua resposta' : j.estado === 'na fila' ? 'na fila' : j.estado === 'pronto' ? 'pronto!' : j.estado === 'cancelado' ? 'parado' : 'não terminou';
      const ai = [j.modelo, j.nivel ? `nível ${j.nivel}` : ''].filter(Boolean).join(' · ');
      $('kc-ai').textContent = ai; $('kc-ai').hidden = !ai;
      box.classList.toggle('done', j.estado === 'pronto');
      box.classList.toggle('err', j.estado === 'erro' || j.estado === 'cancelado');
      $('kc-btn').textContent = running() ? 'Parar' : 'Fechar relatório';
      draw();
    } catch (_) { /* servidor reiniciando */ }
  }
  setInterval(() => {
    if (box.hidden || !started) return;
    const s = Math.max(0, Math.floor((running() ? Date.now() / 1000 : finished || started) - started));
    $('kc-time').textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  }, 1000);
  // 2026-12-23: sem trabalho rodando, pergunta a cada 6 s (era 1,2 s o tempo todo)
  let idleTicks = 0;
  setInterval(() => {
    if (document.hidden) return;
    if (running() || !box.hidden) { idleTicks = 0; tick(); return; }
    if (++idleTicks >= 5) { idleTicks = 0; tick(); }
  }, 1200);
  tick();
  // 2026-11-16: no canto padrão, desvia dos botões redondos da direita (música) e da engrenagem
  let userMoved = false;
  function avoidCorner() {
    if (userMoved || box.hidden) return;
    const W = innerWidth, H = innerHeight, bw = box.offsetWidth || 340, bh = box.offsetHeight || 200;
    let right = 22;
    for (let pass = 0; pass < 3; pass++) {
      const L = W - right - bw, T = H - 22 - bh;
      let need = right;
      document.querySelectorAll('button,[role="button"],a,.kui-music-dock,[class*="fab"]').forEach((el) => {
        if (box.contains(el)) return;
        const r = el.getBoundingClientRect();
        if (r.width < 8 || r.height < 8 || r.width > 160 || r.height > 160) return;
        const cs = getComputedStyle(el);
        if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) return;
        if (r.right > L && r.left < W - right && r.bottom > T && r.top < H - 22) need = Math.max(need, W - r.left + 12);
      });
      if (need === right) break;
      right = need;
    }
    right = Math.min(right, Math.max(22, W - bw - 22));
    box.style.right = right + 'px';
  }
  addEventListener('resize', avoidCorner);
  // arrastar pelo topo (2026-11-16): a posição fica guardada
  try { const pos = JSON.parse(localStorage.getItem('kiraCoderPos') || 'null'); if (pos) userMoved = true; if (pos) Object.assign(box.style, { left: pos.x + 'px', top: pos.y + 'px', right: 'auto', bottom: 'auto' }); } catch (_) { /* sem posição */ }
  box.querySelector('.hd').addEventListener('pointerdown', (e) => {
    const r = box.getBoundingClientRect(), dx = e.clientX - r.left, dy = e.clientY - r.top;
    box.classList.add('drag'); e.currentTarget.setPointerCapture(e.pointerId);
    const move = (ev) => {
      const x = Math.max(0, Math.min(innerWidth - r.width, ev.clientX - dx)), y = Math.max(0, Math.min(innerHeight - 40, ev.clientY - dy));
      Object.assign(box.style, { left: x + 'px', top: y + 'px', right: 'auto', bottom: 'auto' });
    };
    const up = () => {
      userMoved = true; box.classList.remove('drag'); removeEventListener('pointermove', move); removeEventListener('pointerup', up);
      try { localStorage.setItem('kiraCoderPos', JSON.stringify({ x: parseInt(box.style.left, 10), y: parseInt(box.style.top, 10) })); } catch (_) { /* ok */ }
    };
    addEventListener('pointermove', move); addEventListener('pointerup', up);
  });
  box.addEventListener('click', async (e) => {
    if (e.target.id !== 'kc-btn') return;
    if (running()) await fetch('/api/coder/cancel', { method: 'POST' });
    else { dismissed = jobId; box.hidden = true; try { localStorage.setItem('kiraCoderDismissed', jobId); } catch (_) { /* ok */ } }
  });
})();
