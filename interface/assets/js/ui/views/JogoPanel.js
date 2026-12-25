/** Mesa de jogos da Kira (2026-12-24): a página /jogos dentro do painel; as regras ficam em services/jogos.py. */
export function createJogoPanel() {
  return {
    mount(container) {
      const f = container.ownerDocument.createElement('iframe');
      f.src = '/jogos';
      f.title = 'Jogo com a Kira';
      f.style.cssText = 'border:0;width:100%;height:100%;min-height:420px;flex:1;background:transparent;display:block';
      container.replaceChildren(f);
      return () => f.remove();
    },
  };
}
