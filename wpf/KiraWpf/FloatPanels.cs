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
    static readonly HashSet<FrameworkElement> _wired = new();
    static readonly Dictionary<FrameworkElement, double[]> _anchors = new();

    public static void Init(Grid root)
    {
        _layer = new Canvas { ClipToBounds = true };
        Panel.SetZIndex(_layer, 950);
        Grid.SetRowSpan(_layer, 99);
        Grid.SetColumnSpan(_layer, 99);
        root.Children.Add(_layer);
    }

    /// <summary>
    /// Põe o painel na tela (x/y negativos = a partir da direita/baixo). handle = onde se segura para arrastar.
    /// saveKey: guarda a posição (canto + distância) entre aberturas. snap: solto perto de uma borda, encaixa nela e
    /// continua preso àquele canto mesmo quando o painel muda de tamanho (ex.: player mostrando/escondendo o vídeo).
    /// </summary>
    public static void Show(FrameworkElement panel, FrameworkElement handle, double x, double y, string? saveKey = null, bool snap = false)
    {
        if (_layer is null) return;
        if (!_layer.Children.Contains(panel) && _wired.Contains(panel))
        {
            // reaberto (ex.: player parado e tocado de novo): os eventos já estão ligados; só volta para a posição guardada
            _layer.Children.Add(panel);
            if (saveKey is not null && LoadPos(saveKey) is (double rx, double ry)) { x = rx; y = ry; }
            if (_anchors.TryGetValue(panel, out var a0)) { if (saveKey is not null) { a0[0] = x; a0[1] = y; } Place(panel, a0[0], a0[1]); }
            else Place(panel, x, y);
        }
        else if (!_layer.Children.Contains(panel))
        {
            if (saveKey is not null) _wired.Add(panel); // só os reaproveitados (player); os demais são recriados a cada abertura
            if (saveKey is not null && LoadPos(saveKey) is (double sx, double sy)) { x = sx; y = sy; }
            var anchor = new double[] { x, y }; // >= 0: distância da esquerda/topo; < 0: -(distância da direita/baixo)
            if (saveKey is not null) _anchors[panel] = anchor;
            _layer.Children.Add(panel);
            panel.Loaded += (_, _) => Place(panel, anchor[0], anchor[1]);
            if (panel.IsLoaded) Place(panel, anchor[0], anchor[1]);
            if (snap)
            {
                panel.SizeChanged += (_, _) => Place(panel, anchor[0], anchor[1]);
                _layer.SizeChanged += (_, _) => { if (_layer.Children.Contains(panel)) Place(panel, anchor[0], anchor[1]); };
            }
            Point? grab = null;
            var moved = false;
            handle.MouseLeftButtonDown += (_, e) =>
            {
                if (e.OriginalSource is DependencyObject d && IsButton(d, handle)) return; // botões continuam clicáveis
                grab = e.GetPosition(panel);
                moved = false;
                handle.CaptureMouse();
                e.Handled = true;
            };
            handle.MouseMove += (_, e) =>
            {
                if (grab is not Point g) return;
                if (e.LeftButton != MouseButtonState.Pressed) { grab = null; handle.ReleaseMouseCapture(); return; }
                var p = e.GetPosition(_layer);
                moved = true;
                Canvas.SetLeft(panel, Math.Clamp(p.X - g.X, 0, Math.Max(0, _layer.ActualWidth - panel.ActualWidth)));
                Canvas.SetTop(panel, Math.Clamp(p.Y - g.Y, 0, Math.Max(0, _layer.ActualHeight - panel.ActualHeight)));
            };
            void Drop()
            {
                if (grab is null) return;
                grab = null;
                handle.ReleaseMouseCapture();
                if (!moved || !snap) return;
                const double Margin = 12, Near = 56;
                double l = Canvas.GetLeft(panel), t = Canvas.GetTop(panel);
                double r = _layer.ActualWidth - panel.ActualWidth - l, b = _layer.ActualHeight - panel.ActualHeight - t;
                // fica preso ao lado mais perto (horizontal e vertical); perto da borda encaixa com margem fixa
                double ax = l <= r ? Math.Max(0, l < Near ? Margin : l) : -(r < Near ? Margin : Math.Max(0.01, r));
                double ay = t <= b ? Math.Max(0, t < Near ? Margin : t) : -(b < Near ? Margin : Math.Max(0.01, b));
                anchor[0] = ax; anchor[1] = ay;
                Place(panel, ax, ay);
                if (saveKey is not null) SavePos(saveKey, ax, ay);
            }
            handle.MouseLeftButtonUp += (_, _) => Drop();
            handle.LostMouseCapture += (_, _) => Drop();
        }
        panel.Visibility = Visibility.Visible;
    }

    static string PosFile(string key) => System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "pos-" + key + ".txt");

    static (double, double)? LoadPos(string key)
    {
        try
        {
            var parts = System.IO.File.ReadAllText(PosFile(key)).Split(';');
            var ic = System.Globalization.CultureInfo.InvariantCulture;
            if (parts.Length == 2 && double.TryParse(parts[0], System.Globalization.NumberStyles.Float, ic, out var a) && double.TryParse(parts[1], System.Globalization.NumberStyles.Float, ic, out var b)) return (a, b);
        }
        catch (Exception) { }
        return null;
    }

    static void SavePos(string key, double x, double y)
    {
        try
        {
            var f = PosFile(key);
            System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(f)!);
            var ic = System.Globalization.CultureInfo.InvariantCulture;
            System.IO.File.WriteAllText(f, x.ToString(ic) + ";" + y.ToString(ic));
        }
        catch (Exception) { }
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
        var maxL = Math.Max(0, _layer.ActualWidth - panel.ActualWidth);
        var maxT = Math.Max(0, _layer.ActualHeight - panel.ActualHeight);
        Canvas.SetLeft(panel, Math.Clamp(x >= 0 ? x : _layer.ActualWidth - panel.ActualWidth + x, 0, maxL));
        Canvas.SetTop(panel, Math.Clamp(y >= 0 ? y : _layer.ActualHeight - panel.ActualHeight + y, 0, maxT));
    }

    public static void Close(FrameworkElement panel) => _layer?.Children.Remove(panel);
}
