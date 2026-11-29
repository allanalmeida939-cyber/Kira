// App Android da Kira (pasta android/): a página é a mesma do site, mas dentro do app existe window.KiraAndroid (ponte
// nativa). Aqui: promessas para as chamadas demoradas, a ficha do aparelho para a Kira e o botão Voltar. 2026-11-07
(function () {
  const bridge = window.KiraAndroid;
  if (!bridge) return;
  document.documentElement.classList.add('kira-app');

  const waiting = new Map();
  let seq = 0;
  window.KiraAndroidResult = (id, data) => {
    const done = waiting.get(id);
    if (done) { waiting.delete(id); done(data); }
  };
  const later = (start, timeoutMs = 15000) => new Promise((resolve) => {
    const id = `k${Date.now()}_${seq += 1}`;
    waiting.set(id, resolve);
    setTimeout(() => { if (waiting.delete(id)) resolve({ ok: false, error: 'tempo_esgotado' }); }, timeoutMs);
    start(id);
  });
  const parse = (text) => { try { return JSON.parse(text); } catch (_) { return { ok: false, error: 'resposta_invalida' }; } };

  // Mesmos nomes que o backend usa em services/phone_rpc.py (alvo "native")
  window.KiraNative = {
    deviceInfo: () => parse(bridge.deviceInfo()),
    scanTvs: () => later((id) => bridge.scanTvs(id), 20000),
    irSend: (args = {}) => parse(bridge.irTransmit(Number(args.frequencia || args.frequency || 38000), String(args.padrao || args.pattern || ''))),
    lan: (args = {}) => later((id) => bridge.lanRequest(id, String(args.metodo || args.method || 'GET'), String(args.url || ''),
      typeof args.body === 'string' ? args.body : (args.body ? JSON.stringify(args.body) : ''), JSON.stringify(args.headers || {}))),
    contacts: () => (typeof bridge.contacts === 'function' ? later((id) => bridge.contacts(id), 20000) : Promise.resolve({ ok: false, error: 'app_antigo' })),
    vibrate: (ms = 30) => bridge.vibrate(ms),
  };

  // a Kira passa a saber em que aparelho está (modelo, sensores, infravermelho)
  const report = () => {
    const info = window.KiraNative.deviceInfo();
    if (!info || !info.ok) return;
    fetch('/api/phone/app-device', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(info) }).catch(() => {});
  };
  if (document.readyState === 'complete') report(); else addEventListener('load', report);

  // Botão Voltar do Android: fecha o que estiver aberto por cima (menu, configurações, painel) antes de sair do app
  window.kiraAppBack = () => {
    const open = (sel) => document.querySelector(sel);
    const menu = open('.kui-sidebar.is-open');
    if (menu) { document.querySelector('.kui-hamburger')?.click(); return true; }
    const drawer = open('.drawer.open, .drawer.is-open, #config-drawer.open, #whatsapp-drawer.open');
    if (drawer) { drawer.querySelector('[data-close], .drawer-close, .close-btn')?.click(); return true; }
    const wins = [...document.querySelectorAll('.kui-window:not(.is-closing)')];
    if (wins.length) {
      const top = wins.sort((a, b) => (Number(b.style.zIndex) || 0) - (Number(a.style.zIndex) || 0))[0];
      top.querySelector('[data-action="close"], .kui-window-close, button[aria-label*="Fechar"]')?.click();
      return true;
    }
    return false;
  };
})();
