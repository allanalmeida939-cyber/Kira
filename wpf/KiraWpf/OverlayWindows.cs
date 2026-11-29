using System.Windows;
using System.Windows.Controls;

namespace KiraWpf;

/// <summary>2026-11-22 (pedido do usuário): painéis só aparecem na janela da Kira. Minimizada ou na bandeja ela não mostra nada
/// (o painel por cima da tela foi removido).</summary>
public partial class MainWindow
{
    private bool MainHidden() => !IsVisible || WindowState == WindowState.Minimized;

    private Panel PanelHostFor(string kind, KiraPanel entry) => KiraPanelLayer;

    private void OverlayPanelClosed() { }
}
