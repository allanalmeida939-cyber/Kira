// PC "leve como servidor" (2026-11-08): com a janela escondida/minimizada/sem foco, ou com a Kira falando pelo celular
// ou pela TV, o PC para orbe e animações (CSS: html.kira-hidden). Volta quando a Kira está no PC e a janela à vista.
// O celular (KIRA_REMOTE) só pausa quando o app/aba some.
(function () {
  const root = document.documentElement;
  let last = null;
  function apply() {
    const remote = Boolean(window.KIRA_REMOTE);
    const elsewhere = !remote && (root.classList.contains('kira-on-phone') || root.classList.contains('kira-on-tv'));
    const cluster = document.getElementById('kira-core-cluster');
    const busyHere = /speak|think|talk|fala|pens/i.test(String(cluster?.dataset?.sessionState || '') + String(cluster?.dataset?.sphereMode || ''));
    const unfocused = !remote && !busyHere && typeof document.hasFocus === 'function' && !document.hasFocus();
    const paused = document.hidden || elsewhere || unfocused;
    if (paused === last) return;
    last = paused;
    root.classList.toggle('kira-hidden', paused);
    try { window.KiraAppearance && window.KiraAppearance.setPaused && window.KiraAppearance.setPaused(paused); } catch (_) { /* sem orbe */ }
    try { window.kira3D && window.kira3D.hold && window.kira3D.hold('idle', paused); } catch (_) { /* sem globo 3D */ }
  }
  document.addEventListener('visibilitychange', apply);
  window.addEventListener('focus', apply);
  window.addEventListener('blur', apply);
  new MutationObserver(apply).observe(root, { attributes: true, attributeFilter: ['class'] });
  const watchCluster = () => {
    const cluster = document.getElementById('kira-core-cluster');
    if (cluster) new MutationObserver(apply).observe(cluster, { attributes: true, attributeFilter: ['data-session-state', 'data-sphere-mode'] });
    else setTimeout(watchCluster, 1000);
  };
  watchCluster();
  setInterval(apply, 2000);
  apply();
})();
