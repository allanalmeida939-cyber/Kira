// Widgets da área de trabalho da Kira (2026-11-15, modelos 1 "Vidro" e 4 "Solto" aprovados pelo Alan).
// Botão direito na tela (principal ou segunda janela) -> "Adicionar widget". Cada widget é compacto, arrastável,
// tem botões úteis e lembra posição/estilo neste aparelho (localStorage, por janela).
import { createStatsStream } from './statsStream.js';

const KINDS = [
  ['pc', 'Monitor do PC'],
  ['instagram_meu', 'Meu Instagram'],
  ['instagram', 'Instagram vigiado (nome oculto)'],
  ['casa', 'Casa inteligente'],
  ['lembretes', 'Próximos lembretes'],
  ['clima', 'Clima'],
];
const TITLES = Object.fromEntries(KINDS);
const SKIP = 'input, textarea, select, [contenteditable="true"], .kui-window, .kui-sidebar, .kira-dw, .kira-dw-menu, .drawer, [role="dialog"]';

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const pct = (v) => (Number.isFinite(v) ? `${Math.round(v)}%` : '—');
const tone = (v) => (v >= 85 ? 'hot' : v >= 70 ? 'warm' : '');
const ago = (t) => { const m = Math.round((Date.now() / 1000 - Number(t || 0)) / 60); return !t ? '—' : m < 1 ? 'agora' : m < 60 ? `há ${m} min` : `há ${Math.round(m / 60)} h`; };
const hm = (iso) => { const d = new Date(iso); return Number.isNaN(+d) ? '' : d.toLocaleString('pt-BR', { weekday: 'short', hour: '2-digit', minute: '2-digit' }).replace('.', ''); };
const WEATHER = { 0: 'Céu limpo', 1: 'Poucas nuvens', 2: 'Parcialmente nublado', 3: 'Nublado', 45: 'Neblina', 48: 'Neblina', 51: 'Garoa', 53: 'Garoa', 55: 'Garoa', 61: 'Chuva fraca', 63: 'Chuva', 65: 'Chuva forte', 80: 'Pancadas', 81: 'Pancadas', 82: 'Temporal', 95: 'Trovoada', 96: 'Trovoada', 99: 'Trovoada' };

// Sem desfoque ao vivo (o PC desenha sem placa de vídeo): vidro = fundo escuro quase opaco + borda fina.
const CSS = `
.kira-dw-layer{position:fixed;inset:0;pointer-events:none;z-index:40}
.kira-dw{position:absolute;width:224px;pointer-events:auto;color:#efe7ff;font:12px/1.4 "Inter","Segoe UI",system-ui,sans-serif;contain:layout paint}
.kira-dw header{display:flex;align-items:center;gap:6px;cursor:grab;user-select:none;margin-bottom:8px}
.kira-dw header span{flex:1;font:600 10px "Orbitron","Segoe UI",sans-serif;letter-spacing:.12em;text-transform:uppercase;color:#a597c4;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kira-dw.is-drag header{cursor:grabbing}.kira-dw.is-drag{opacity:.85}
.kira-dw .dw-x{opacity:0;background:none;border:0;color:#a597c4;cursor:pointer;font-size:12px;padding:0 2px;transition:opacity .15s}
.kira-dw:hover .dw-x,.kira-dw .dw-x:focus-visible{opacity:1}
.kira-dw button{font:inherit;color:#efe7ff;cursor:pointer}
.kira-dw button:focus-visible{outline:2px solid #72ddf7;outline-offset:1px}
.dw-vidro{background:rgba(16,10,34,.9);border:1px solid rgba(192,132,252,.28);border-radius:14px;padding:10px 12px 12px;box-shadow:0 8px 24px rgba(0,0,0,.35)}
.dw-solto{padding:4px 2px;text-shadow:0 1px 6px #000,0 0 2px #000}
.dw-solto header span{color:#d8ccf5}
.dw-sub{color:#a597c4;font-size:11px;margin:0}
.dw-bar{display:grid;grid-template-columns:40px 1fr 38px;align-items:center;gap:8px;margin:4px 0}
.dw-bar span{color:#a597c4}.dw-bar em{font-style:normal;text-align:right;font-variant-numeric:tabular-nums;font-weight:600}
.dw-bar i{height:5px;border-radius:3px;background:rgba(255,255,255,.1);overflow:hidden;display:block}
.dw-bar b{display:block;height:100%;background:#72ddf7;transform-origin:left;transition:transform .5s ease}
.dw-bar.warm b{background:#fbbf24}.dw-bar.hot b{background:#f87171}
.dw-big{display:flex;flex-wrap:wrap;gap:6px 14px;margin-bottom:6px}.dw-big b{display:block;font-size:20px;font-variant-numeric:tabular-nums;line-height:1.1}
.dw-big span{font-size:10px;letter-spacing:.06em;text-transform:uppercase;color:#a597c4}
.dw-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:5px}
.dw-list li{border-left:2px solid #4ade80;padding-left:7px}.dw-list small{display:block;color:#a597c4;font-size:10px}
.dw-foot{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:8px}
.dw-foot button,.dw-dev button{background:rgba(114,221,247,.12);border:1px solid rgba(114,221,247,.35);border-radius:999px;padding:3px 10px}
.dw-foot button:hover,.dw-dev button:hover{background:rgba(114,221,247,.25)}
.dw-dev{padding:5px 0 7px;border-bottom:1px solid rgba(192,132,252,.12)}.dw-dev:last-of-type{border-bottom:0}
.dw-dev span{display:block;font-weight:600;margin-bottom:5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dw-btns{display:flex;gap:5px}.dw-dev button{flex:1;padding:4px 0;min-width:0}
.dw-temp{display:flex;gap:10px;align-items:center}.dw-temp>b{font-size:30px;font-weight:600;line-height:1}
.dw-temp span{display:block;font-weight:600}.dw-temp small{color:#a597c4;font-size:10px}
.dw-days{display:flex;justify-content:space-between;margin-top:8px;text-align:center}
.dw-days span{display:block;color:#a597c4;font-size:10px;text-transform:capitalize}.dw-days small{color:#a597c4;margin-left:3px}
.kira-dw-menu{position:fixed;z-index:9999;min-width:210px;background:rgba(18,10,38,.98);border:1px solid rgba(192,132,252,.35);border-radius:12px;padding:6px;box-shadow:0 12px 32px rgba(0,0,0,.5);font:13px "Inter","Segoe UI",sans-serif;color:#efe7ff}
.kira-dw-menu small{display:block;padding:4px 10px 4px;color:#a597c4;font-size:10px;letter-spacing:.08em;text-transform:uppercase}
.kira-dw-menu button{display:block;width:100%;text-align:left;background:none;border:0;color:inherit;font:inherit;padding:7px 10px;border-radius:8px;cursor:pointer}
.kira-dw-menu button:hover,.kira-dw-menu button:focus-visible{background:rgba(168,85,247,.25);outline:none}
.kira-dw-menu .dw-ask{display:flex;gap:6px;padding:4px}.kira-dw-menu .dw-ask input{flex:1;min-width:0;background:rgba(0,0,0,.35);border:1px solid rgba(192,132,252,.35);border-radius:8px;color:inherit;padding:6px 8px}
.kira-dw-menu .dw-ask button{width:auto;background:#7c3aed}
#kira-dw-ig{position:fixed;inset:5%;z-index:9998;border-radius:16px;overflow:hidden;border:1px solid rgba(192,132,252,.4);background:#06040f}
#kira-dw-ig iframe{width:100%;height:100%;border:0}#kira-dw-ig>button{position:absolute;top:10px;right:12px;background:rgba(0,0,0,.5);border:0;color:#fff;border-radius:50%;width:30px;height:30px;cursor:pointer}
.kira-dw{display:flex;flex-direction:column;overflow:hidden}.kira-dw .dw-body{flex:1;min-height:0;overflow:auto;scrollbar-width:thin;scrollbar-color:rgba(168,85,247,.5) transparent}
.dw-resize{position:absolute;right:2px;bottom:2px;width:14px;height:14px;cursor:nwse-resize;opacity:0;transition:opacity .15s;background:linear-gradient(135deg,transparent 50%,rgba(192,132,252,.7) 50%,rgba(192,132,252,.7) 60%,transparent 60%,transparent 72%,rgba(192,132,252,.7) 72%,rgba(192,132,252,.7) 82%,transparent 82%)}
.kira-dw:hover .dw-resize{opacity:1}
.dw-big b.g{color:#4ade80}.dw-big b.p{color:#f87171}.dw-list li.lost{border-left-color:#f87171}
@media (hover:none){.kira-dw .dw-x{opacity:.8}.dw-resize{opacity:.7;width:20px;height:20px}}
@media (prefers-reduced-motion:reduce){.dw-bar b{transition:none}}
`;

export function installDeskWidgets({ windowId = 'w1', documentRef = globalThis.document, windowRef = globalThis.window } = {}) {
  const doc = documentRef;
  const win = windowRef;
  if (!doc?.body || doc.body.__kiraDeskWidgets) return null;
  doc.body.__kiraDeskWidgets = true;
  const KEY = `kira_desk_widgets_${windowId}`;
  const stats = createStatsStream({ documentRef: doc });
  let items = [];
  try { items = JSON.parse(win.localStorage.getItem(KEY) || '[]').filter((w) => TITLES[w.kind]); } catch (_) { items = []; }
  const save = () => { try { win.localStorage.setItem(KEY, JSON.stringify(items)); } catch (_) { /* vale até fechar */ } };

  const style = doc.createElement('style');
  style.textContent = CSS;
  doc.head.appendChild(style);
  const layer = doc.createElement('div');
  layer.className = 'kira-dw-layer';
  doc.body.appendChild(layer);
  const menu = doc.createElement('div');
  menu.className = 'kira-dw-menu';
  menu.hidden = true;
  menu.setAttribute('role', 'menu');
  doc.body.appendChild(menu);
  const live = new Map(); // id -> { node, stop }

  const getJson = async (url) => { const r = await win.fetch(url, { cache: 'no-store' }); return r.json(); };
  const post = (url, body) => win.fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then((r) => r.json()).catch(() => ({ ok: false }));
  const every = (fn, ms) => { let id = 0; const tick = () => { if (!doc.hidden) fn(); }; fn(); id = win.setInterval(tick, ms); return () => win.clearInterval(id); };

  function openInstagram() {
    if (typeof win.KiraOpenInstagram === 'function') { win.KiraOpenInstagram(); return; }
    let box = doc.getElementById('kira-dw-ig');
    if (!box) {
      box = doc.createElement('div');
      box.id = 'kira-dw-ig';
      box.innerHTML = '<button type="button" aria-label="Fechar Instagram">✕</button><iframe src="/instagram" title="Instagram"></iframe>';
      box.querySelector('button').onclick = () => box.remove();
      doc.body.appendChild(box);
    }
  }

  // ---------- cada tipo: devolve a função que para as atualizações ----------
  const BUILD = {
    pc(body) {
      body.innerHTML = '<div class="dw-bars"></div><div class="dw-sub" data-top></div>';
      const bars = body.querySelector('.dw-bars');
      const top = body.querySelector('[data-top]');
      const row = (label, v, extra = '') => `<div class="dw-bar ${tone(v)}"><span>${label}</span><i><b style="transform:scaleX(${Math.min(Math.max(v || 0, 0), 100) / 100})"></b></i><em>${pct(v)}${extra}</em></div>`;
      return stats.subscribe((p) => {
        const gpu = Number.isFinite(p.gpu?.percent) ? p.gpu.percent : p.gpu_percent;
        bars.innerHTML = row('CPU', p.cpu_percent) + row('RAM', p.ram_percent) + row('Disco', p.disk?.percent) + (Number.isFinite(gpu) ? row('GPU', gpu) : '');
        const heavy = (p.top || p.processes || [])[0];
        top.textContent = heavy?.name ? `Mais pesado: ${heavy.name}` : '';
      }, { top: true });
    },
    instagram(body, w) {
      const draw = (p) => {
        if (!p) { body.innerHTML = '<p class="dw-sub">Nenhum perfil sendo vigiado.</p>'; return; }
        const name = w.label || 'Perfil vigiado';
        const t = p.totais || {};
        const evs = (p.eventos || []).slice(0, 3).map((e) => `<li>${esc(String(e.txt).replaceAll(`@${p.perfil}`, name).replace(/\.$/, ''))}<small>${ago(e.t)}</small></li>`).join('');
        body.innerHTML = `<div class="dw-big"><div><b>${t.followers ?? '—'}</b><span>seguidores</span></div><div><b>${t.following ?? '—'}</b><span>seguindo</span></div></div>
          <ul class="dw-list">${evs || '<li class="dw-sub">Nenhuma novidade ainda.</li>'}</ul>
          <div class="dw-foot"><span class="dw-sub">${p.bloqueado_ate && p.bloqueado_ate * 1000 > Date.now() ? '⏸ Instagram pediu pausa' : p.ultimo_ok === false ? '⚠ última leitura incompleta' : `olhou ${ago(p.checked)}`}</span><button type="button" data-act="abrir">Abrir</button></div>`;
        body.querySelector('[data-act=abrir]').onclick = openInstagram;
      };
      return every(() => getJson('/api/instagram/painel').then((j) => {
        const list = j.perfis || [];
        draw(list.find((p) => p.perfil === w.perfil) || list[0]);
      }).catch(() => { body.innerHTML = '<p class="dw-sub">Kira fora do ar.</p>'; }), 60000);
    },
    casa(body) {
      const load = () => getJson('/api/casa/dispositivos').then((j) => {
        const mine = (j.meus || []).filter((d) => d.control).slice(0, 3); // só o que a Kira controla
        if (!mine.length) { body.innerHTML = '<p class="dw-sub">Nenhum aparelho controlável ainda. Adicione na aba Casa.</p>'; return; }
        body.innerHTML = mine.map((d) => `<div class="dw-dev" data-ip="${esc(d.ip)}"><span>${esc(d.label || d.nome || d.ip)}</span><div class="dw-btns">
          ${d.control === 'lgtv' ? '<button data-a="diminuir" title="Abaixar volume">−</button><button data-a="aumentar" title="Aumentar volume">+</button>' : ''}
          ${d.control ? '<button data-a="pausar" title="Pausar">❚❚</button><button data-a="tocar" title="Continuar">▶</button>' : ''}
          ${d.control === 'lgtv' ? '<button data-a="desligar" title="Desligar">⏻</button>' : ''}</div></div>`).join('') + '<p class="dw-sub" data-msg></p>';
      }).catch(() => { body.innerHTML = '<p class="dw-sub">Kira fora do ar.</p>'; });
      body.onclick = async (e) => {
        const b = e.target.closest('button[data-a]');
        if (!b) return;
        const msg = body.querySelector('[data-msg]');
        b.disabled = true;
        const r = await post('/api/casa/comando', { ip: b.closest('[data-ip]').dataset.ip, acao: b.dataset.a });
        b.disabled = false;
        if (msg) msg.textContent = r.ok ? 'Feito.' : (r.message || 'Não respondeu.');
      };
      return every(load, 60000);
    },
    instagram_meu(body) {
      const load = () => getJson('/api/instagram/meu').then((m) => {
        if (!m.ok) { body.innerHTML = `<p class="dw-sub">${esc(m.erro || 'Indisponível agora.')}</p>`; return; }
        const t = m.totais || {};
        const evs = [...(m.novos || []).slice(0, 2).map((u) => `<li>@${esc(u)} começou a te seguir</li>`),
          ...(m.perdidos || []).slice(0, 2).map((u) => `<li class="lost">@${esc(u)} deixou de te seguir</li>`)].join('');
        body.innerHTML = `<div class="dw-big"><div><b>${t.followers ?? '—'}</b><span>seguidores</span></div><div><b>${t.following ?? '—'}</b><span>seguindo</span></div><div><b class="g">+${(m.novos || []).length}</b><span>ganhou</span></div><div><b class="p">−${(m.perdidos || []).length}</b><span>perdeu</span></div></div>
          <ul class="dw-list">${evs || '<li class="dw-sub">Nada novo.</li>'}</ul>
          <div class="dw-foot"><span class="dw-sub">${(m.nao_seguem || []).length} não seguem de volta</span><button type="button" data-act="abrir">Abrir</button></div>`;
        body.querySelector('[data-act=abrir]').onclick = openInstagram;
      }).catch(() => { body.innerHTML = '<p class="dw-sub">Kira fora do ar.</p>'; });
      return every(load, 120000);
    },
    lembretes(body) {
      const load = () => getJson('/api/reminders').then((j) => {
        const next = (j.items || []).filter((r) => r.status === 'scheduled').sort((a, b) => String(a.due_at).localeCompare(String(b.due_at))).slice(0, 3);
        body.innerHTML = `<ul class="dw-list">${next.map((r) => `<li>${esc(r.text)}<small>${hm(r.due_at)}</small></li>`).join('') || '<li class="dw-sub">Nada agendado.</li>'}</ul>
          <div class="dw-foot"><span></span><button type="button" data-act="novo">+ Novo</button></div>`;
        body.querySelector('[data-act=novo]').onclick = () => { if (typeof win.toggleDrawer === 'function') win.toggleDrawer('reminders'); };
      }).catch(() => { body.innerHTML = '<p class="dw-sub">Kira fora do ar.</p>'; });
      return every(load, 30000);
    },
    clima(body, w) {
      const city = w.city || 'Fortaleza';
      const load = () => getJson(`/api/ui/widgets/weather?city=${encodeURIComponent(city)}`).then((j) => {
        const c = j.current || {};
        const d = j.daily || {};
        const days = (d.time || []).slice(1, 4).map((t, i) => `<div><span>${new Date(`${t}T12:00`).toLocaleDateString('pt-BR', { weekday: 'short' }).replace('.', '')}</span><b>${Math.round(d.temperature_2m_max[i + 1])}°</b><small>${Math.round(d.temperature_2m_min[i + 1])}°</small></div>`).join('');
        body.innerHTML = `<div class="dw-temp"><b>${Math.round(c.temperature_2m ?? 0)}°</b><div><span>${esc(WEATHER[c.weather_code] || '')}</span><small>${esc(j.city || city)} · sensação ${Math.round(c.apparent_temperature ?? 0)}° · umidade ${c.relative_humidity_2m ?? '—'}%</small></div></div><div class="dw-days">${days}</div>`;
      }).catch(() => { body.innerHTML = '<p class="dw-sub">Clima indisponível agora.</p>'; });
      return every(load, 15 * 60000);
    },
  };

  function mount(w) {
    const node = doc.createElement('section');
    node.className = `kira-dw dw-${w.style === 'solto' ? 'solto' : 'vidro'}`;
    node.dataset.id = w.id;
    node.style.left = `${w.x}%`;
    node.style.top = `${w.y}%`;
    if (w.w) node.style.width = `${w.w}px`;
    if (w.h) node.style.height = `${w.h}px`;
    node.innerHTML = `<header><span>${esc(w.kind === 'instagram' ? (w.label || 'Instagram') : w.kind === 'instagram_meu' ? 'Meu Instagram' : (w.kind === 'clima' ? `Clima · ${w.city || 'Fortaleza'}` : TITLES[w.kind]))}</span><button type="button" class="dw-x" aria-label="Remover widget">✕</button></header><div class="dw-body"><p class="dw-sub">Carregando…</p></div><i class="dw-resize" title="Arraste para mudar o tamanho"></i>`;
    layer.appendChild(node);
    node.querySelector('.dw-x').onclick = () => remove(w.id);
    drag(node, w);
    resize(node, w);
    const stop = BUILD[w.kind](node.querySelector('.dw-body'), w);
    live.set(w.id, { node, stop });
  }
  function unmount(id) { const l = live.get(id); if (!l) return; try { l.stop?.(); } catch (_) { /* nada */ } l.node.remove(); live.delete(id); }
  function remove(id) { unmount(id); items = items.filter((w) => w.id !== id); save(); }
  function refresh(w) { unmount(w.id); mount(w); save(); }

  // canto de baixo à direita: muda o tamanho (o conteúdo acompanha; a Kira lembra)
  function resize(node, w) {
    const grip = node.querySelector('.dw-resize');
    grip.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      e.stopPropagation();
      const r = node.getBoundingClientRect();
      grip.setPointerCapture(e.pointerId);
      const move = (ev) => {
        node.style.width = `${Math.max(170, Math.min(560, r.width + ev.clientX - e.clientX))}px`;
        node.style.height = `${Math.max(90, Math.min(560, r.height + ev.clientY - e.clientY))}px`;
      };
      const up = () => {
        grip.removeEventListener('pointermove', move);
        w.w = Math.round(parseFloat(node.style.width));
        w.h = Math.round(parseFloat(node.style.height));
        save();
      };
      grip.addEventListener('pointermove', move);
      grip.addEventListener('pointerup', up, { once: true });
    });
  }

  function drag(node, w) {
    const head = node.querySelector('header');
    head.addEventListener('pointerdown', (e) => {
      if (e.button !== 0 || e.target.closest('button')) return;
      const r = node.getBoundingClientRect();
      const dx = e.clientX - r.left;
      const dy = e.clientY - r.top;
      head.setPointerCapture(e.pointerId);
      node.classList.add('is-drag');
      const move = (ev) => {
        const x = Math.min(Math.max(ev.clientX - dx, 0), win.innerWidth - r.width);
        const y = Math.min(Math.max(ev.clientY - dy, 0), win.innerHeight - r.height);
        node.style.left = `${(x / win.innerWidth) * 100}%`;
        node.style.top = `${(y / win.innerHeight) * 100}%`;
      };
      const up = () => {
        head.removeEventListener('pointermove', move);
        node.classList.remove('is-drag');
        w.x = parseFloat(node.style.left);
        w.y = parseFloat(node.style.top);
        save();
      };
      head.addEventListener('pointermove', move);
      head.addEventListener('pointerup', up, { once: true });
    });
  }

  // ---------- menu do botão direito ----------
  const hideMenu = () => { menu.hidden = true; };
  function showMenu(x, y, entries) {
    menu.innerHTML = entries.map((e, i) => (e.title ? `<small>${esc(e.title)}</small>` : e.html || `<button type="button" role="menuitem" data-i="${i}">${esc(e.label)}</button>`)).join('');
    menu.hidden = false;
    const mw = menu.offsetWidth || 220;
    const mh = menu.offsetHeight || 240;
    menu.style.left = `${Math.max(8, Math.min(x, win.innerWidth - mw - 8))}px`;
    menu.style.top = `${Math.max(8, Math.min(y, win.innerHeight - mh - 8))}px`;
    menu.onclick = (ev) => { const b = ev.target.closest('button[data-i]'); if (!b) return; hideMenu(); entries[+b.dataset.i].run(); };
    menu.querySelector('button')?.focus();
  }
  function ask(x, y, label, value, done) {
    showMenu(x, y, [{ title: label }, { html: `<form class="dw-ask"><input value="${esc(value)}" aria-label="${esc(label)}"><button>OK</button></form>` }]);
    const form = menu.querySelector('form');
    const input = form.querySelector('input');
    input.focus();
    input.select();
    form.onsubmit = (e) => { e.preventDefault(); hideMenu(); done(input.value.trim()); };
  }

  // ---------- menus próprios (fora dos widgets) ----------
  const call = (name, ...args) => { try { return typeof win[name] === 'function' ? win[name](...args) : undefined; } catch (_) { return undefined; } };
  function contextFor(target) {
    const panel = target.closest?.('.kui-window');
    const wm = win.KiraWindowManager;
    if (panel && wm) {
      const id = panel.dataset.kuiWindowId;
      const title = panel.querySelector('.kui-window-title, h2, header')?.textContent?.trim() || 'Painel';
      return [{ title: title.slice(0, 40) },
        { label: 'Tela cheia / voltar', run: () => wm.toggleMax(id) },
        { label: 'Fixar / soltar', run: () => wm.togglePin(id) },
        { label: 'Minimizar', run: () => wm.minimize(id) },
        { label: 'Fechar', run: () => wm.close(id) }];
    }
    if (target.closest?.('#kira-transcript-panel')) {
      return [{ title: 'Transcrição' },
        { label: 'Encaixar no lugar', run: () => win.KiraPanelDrag?.resetOne?.('transcript') },
        { label: 'Limpar a tela', run: () => call('clearTranscriptFeed') },
        { label: 'Esconder transcrição', run: () => call('toggleTranscriptMode') }];
    }
    if (target.closest?.('#kira-session-status-panel')) {
      return [{ title: 'Status da Kira' }, { label: 'Encaixar no lugar', run: () => win.KiraPanelDrag?.resetOne?.('apis') }];
    }
    if (target.closest?.('#header-clock')) {
      return [{ title: 'Relógio' }, { label: 'Encaixar no lugar', run: () => win.KiraPanelDrag?.resetOne?.('clock') }];
    }
    if (target.closest?.('.side-drawer.open, .side-drawer[aria-hidden="false"], #config-drawer')) {
      return [{ title: 'Aba aberta' }, { label: 'Fechar aba', run: () => call('closeDrawers') }];
    }
    if (target.closest?.('#kui-chat')) {
      return [{ title: 'Chat' }, { label: 'Nova conversa', run: () => doc.querySelector('.kui-chat-new')?.click() },
        { label: 'Voltar à tela principal', run: () => doc.querySelector('.kui-sidebar-action')?.click() }];
    }
    if (target.closest?.('.kui-sidebar, #kira-ig-watch, [role="dialog"]')) return 'skip';
    return null;
  }
  const addEntries = (px, py) => [{ title: 'Adicionar widget' }, ...KINDS.map(([kind, label]) => ({
    label,
    run: () => {
      const w = { id: `${kind}-${Date.now().toString(36)}`, kind, x: Math.min(px, 80), y: Math.min(py, 78), style: 'vidro' };
      if (kind === 'instagram') w.label = 'Perfil vigiado';
      items.push(w);
      save();
      mount(w);
    },
  }))];

  doc.addEventListener('contextmenu', (e) => {
    const onWidget = e.target.closest?.('.kira-dw');
    // toque longo sem coordenadas (alguns celulares): abre no meio da tela
    const x = Number.isFinite(e.clientX) ? e.clientX : win.innerWidth / 2 - 100;
    const y = Number.isFinite(e.clientY) ? e.clientY : win.innerHeight / 3;
    // menu próprio de cada coisa da tela (2026-11-15): painel, transcrição, status, aba aberta; campos de texto ficam com o do sistema
    if (!onWidget && e.target.closest?.('input, textarea, select, [contenteditable="true"], .kira-dw-menu')) return;
    const own = !onWidget && contextFor(e.target);
    if (own === 'skip') return;
    if (own) { e.preventDefault(); showMenu(x, y, own); return; }
    if (!onWidget && e.target.closest?.(SKIP)) return;
    e.preventDefault();
    if (onWidget) {
      const w = items.find((it) => it.id === onWidget.dataset.id);
      if (!w) return;
      const entries = [{ title: TITLES[w.kind] },
        { label: w.style === 'solto' ? 'Estilo: Vidro' : 'Estilo: Solto (sem caixa)', run: () => { w.style = w.style === 'solto' ? 'vidro' : 'solto'; refresh(w); } }];
      if (w.kind === 'instagram') entries.push({ label: 'Renomear (esconder o @)', run: () => ask(x, y, 'Nome mostrado no widget', w.label || '', (v) => { w.label = v; refresh(w); }) });
      if (w.kind === 'clima') entries.push({ label: 'Trocar cidade', run: () => ask(x, y, 'Cidade', w.city || 'Fortaleza', (v) => { if (v) { w.city = v; refresh(w); } }) });
      if (w.w || w.h) entries.push({ label: 'Tamanho padrão', run: () => { delete w.w; delete w.h; refresh(w); } });
      entries.push({ label: 'Remover', run: () => remove(w.id) });
      showMenu(x, y, entries);
      return;
    }
    const px = (x / win.innerWidth) * 100;
    const py = (y / win.innerHeight) * 100;
    showMenu(x, y, addEntries(px, py));
  });
  doc.addEventListener('pointerdown', (e) => { if (!menu.hidden && !e.target.closest('.kira-dw-menu')) hideMenu(); }, true);
  doc.addEventListener('keydown', (e) => { if (e.key === 'Escape') hideMenu(); });

  items.forEach(mount);
  return { list: () => items.slice(), remove };
}
