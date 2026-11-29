using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

namespace KiraWpf;

/// <summary>
/// 2026-11-26: painéis soltos DENTRO da interface da Kira (player de música, conversa do WhatsApp), arrastáveis para
/// qualquer lugar da tela. Antes eram janelas separadas do Windows.
/// </summary>
public static class FloatPanels
{
    static Canvas? _layer;

    public static void Init(Grid root)
    {
        _layer = new Canvas { ClipToBounds = true };
        Panel.SetZIndex(_layer, 950);
        Grid.SetRowSpan(_layer, 99);
        Grid.SetColumnSpan(_layer, 99);
        root.Children.Add(_layer);
    }

    /// <summary>Põe o painel na tela (x/y negativos = a partir da direita/baixo). handle = onde se segura para arrastar.</summary>
    public static void Show(FrameworkElement panel, FrameworkElement handle, double x, double y)
    {
        if (_layer is null) return;
        if (!_layer.Children.Contains(panel))
        {
            _layer.Children.Add(panel);
            panel.Loaded += (_, _) => Place(panel, x, y);
            if (panel.IsLoaded) Place(panel, x, y);
            Point? grab = null;
            handle.MouseLeftButtonDown += (_, e) =>
            {
                if (e.OriginalSource is DependencyObject d && IsButton(d, handle)) return; // botões continuam clicáveis
                grab = e.GetPosition(panel);
                handle.CaptureMouse();
            };
            handle.MouseMove += (_, e) =>
            {
                if (grab is not Point g || e.LeftButton != MouseButtonState.Pressed) return;
                var p = e.GetPosition(_layer);
                Canvas.SetLeft(panel, Math.Clamp(p.X - g.X, 0, Math.Max(0, _layer.ActualWidth - panel.ActualWidth)));
                Canvas.SetTop(panel, Math.Clamp(p.Y - g.Y, 0, Math.Max(0, _layer.ActualHeight - panel.ActualHeight)));
            };
            handle.MouseLeftButtonUp += (_, _) => { grab = null; handle.ReleaseMouseCapture(); };
        }
        panel.Visibility = Visibility.Visible;
    }

    static bool IsButton(DependencyObject d, DependencyObject stop)
    {
        for (var x = d; x is not null && x != stop; x = System.Windows.Media.VisualTreeHelper.GetParent(x))
            if (x is FrameworkElement fe && fe.Cursor == Cursors.Hand) return true;
        return false;
    }

    static void Place(FrameworkElement panel, double x, double y)
    {
        if (_layer is null) return;
        panel.UpdateLayout();
        Canvas.SetLeft(panel, x >= 0 ? x : Math.Max(0, _layer.ActualWidth - panel.ActualWidth + x));
        Canvas.SetTop(panel, y >= 0 ? y : Math.Max(0, _layer.ActualHeight - panel.ActualHeight + y));
    }

    public static void Close(FrameworkElement panel) => _layer?.Children.Remove(panel);
}
