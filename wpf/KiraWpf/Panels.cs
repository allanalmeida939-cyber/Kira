using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Effects;
using System.Windows.Shapes;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// As abas da Kira em WPF (2026-11-20), com o mesmo conteúdo e a mesma organização da interface web. Só visual:
/// os números e listas são de exemplo (iguais aos prints), nada liga ferramenta nenhuma.
/// </summary>
internal static class FactoryExt
{
    public static FrameworkElementFactory Also(this FrameworkElementFactory f, Action<FrameworkElementFactory> a) { a(f); return f; }
}

public static partial class Views
{
    /// <summary>Modo Kira: manda o texto digitado para a Kira (definido pela tela principal).</summary>
    public static Action<string>? SendText;
    /// <summary>Mensagem nova (papel, texto) para a tela de chat aberta.</summary>
    public static Action<string, string>? AddChat;

    // ---------------- moldura comum ----------------

    /// <summary>Cabeçalho dos painéis: ícone em degradê, título em Orbitron, subtítulo, botões e a linha de luz embaixo.</summary>
    public static Border Chrome(string icon, string c1, string c2, string title, string? subtitle, Action close, UIElement content,
        double width, double height, UIElement? headerRight = null, bool windowButtons = false, double radius = 22)
    {
        var panel = Glass(radius, 0xC8, c1, 0x55);
        panel.Width = width;
        panel.Height = height;
        panel.Effect = new DropShadowEffect { Color = C(c1), BlurRadius = 40, ShadowDepth = 0, Opacity = 0.22 };
        var dock = new DockPanel();
        var head = new DockPanel { Margin = new Thickness(18, 14, 14, 0), LastChildFill = true };
        var right = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
        if (headerRight is not null)
            right.Children.Add(headerRight);
        if (windowButtons)
            foreach (var ic in new[] { Ic.Minus, Ic.Square, Ic.Move })
            {
                var b = RoundIcon(ic, "#E9E3FF", 30);
                b.CornerRadius = new CornerRadius(9);
                b.Margin = new Thickness(6, 0, 0, 0);
                right.Children.Add(b);
            }
        var x = RoundIcon(Ic.Close, "#FDA4AF", windowButtons ? 30 : 32, "#F43F5E", close);
        if (windowButtons)
            x.CornerRadius = new CornerRadius(9);
        x.Margin = new Thickness(8, 0, 0, 0);
        right.Children.Add(x);
        DockPanel.SetDock(right, Dock.Right);
        head.Children.Add(right);
        var tile = new Border
        {
            Width = 38, Height = 38, CornerRadius = new CornerRadius(19), Background = new LinearGradientBrush(C(c1), C(c2), 45),
            Child = Glyph(icon, Brushes.White, 18, 2), Margin = new Thickness(0, 0, 12, 0),
            Effect = new DropShadowEffect { Color = C(c1), BlurRadius = 16, ShadowDepth = 0, Opacity = 0.7 },
        };
        head.Children.Add(tile);
        var titles = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        titles.Children.Add(Title(title, 15, "#FFFFFF"));
        if (subtitle is not null)
            titles.Children.Add(T(subtitle, 11.5, "#A99BD6"));
        head.Children.Add(titles);
        DockPanel.SetDock(head, Dock.Top);
        dock.Children.Add(head);
        Draggable(panel, head, "p:" + title);  // 2026-11-24: lembra onde e de que tamanho ficou
        Resizable(panel, key: "p:" + title);
        var line = new Border
        {
            Height = 2, Margin = new Thickness(16, 12, 16, 0), CornerRadius = new CornerRadius(1),
            Background = new LinearGradientBrush(new GradientStopCollection { new(C(c1), 0), new(C(c2), 0.6), new(A(c2, 0x30), 1) }, 0),
        };
        DockPanel.SetDock(line, Dock.Top);
        dock.Children.Add(line);
        dock.Children.Add(content);
        panel.Child = dock;
        return panel;
    }

    /// <summary>
    /// Arrastar o painel pelo cabeçalho (qualquer painel: lembretes, avisos, casa, janelas...). Os botões do cabeçalho
    /// continuam clicáveis; o painel só começa a andar depois de 4 px de movimento.
    /// </summary>
    public static void Draggable(FrameworkElement panel, FrameworkElement head, string? key = null)
    {
        head.Cursor = Cursors.SizeAll;
        if (PanelLayout.Get(key) is { } saved && !double.IsNaN(saved.X))
        {
            panel.HorizontalAlignment = HorizontalAlignment.Left;
            panel.VerticalAlignment = VerticalAlignment.Top;
            panel.Margin = new Thickness(Math.Max(0, saved.X), Math.Max(0, saved.Y), 0, 0);
        }
        if (head is Panel p && p.Background is null) p.Background = Brushes.Transparent;
        Point? start = null;
        Thickness origin = default;
        var moving = false;
        head.MouseLeftButtonDown += (_, e) =>
        {
            for (var d = e.OriginalSource as DependencyObject; d is not null && d != head; d = VisualTreeHelper.GetParent(d))
                if (d is FrameworkElement fe && fe.Cursor == Cursors.Hand)
                    return;  // clique num botão do cabeçalho
            if (panel.Parent is not FrameworkElement parent)
                return;
            start = e.GetPosition(parent);
            moving = false;
            head.CaptureMouse();
        };
        head.MouseMove += (_, e) =>
        {
            if (start is not Point s0 || panel.Parent is not FrameworkElement parent)
                return;
            var now = e.GetPosition(parent);
            if (!moving)
            {
                if (Math.Abs(now.X - s0.X) + Math.Abs(now.Y - s0.Y) < 4)
                    return;
                moving = true;
                panel.BeginAnimation(UIElement.OpacityProperty, null);
                panel.RenderTransform = Transform.Identity;
                var at = panel.TranslatePoint(new Point(0, 0), parent);
                panel.HorizontalAlignment = HorizontalAlignment.Left;
                panel.VerticalAlignment = VerticalAlignment.Top;
                origin = new Thickness(at.X, at.Y, 0, 0);
                panel.Margin = origin;
            }
            var x = Math.Clamp(origin.Left + now.X - s0.X, -panel.ActualWidth * 0.6, parent.ActualWidth - 80);
            var y = Math.Clamp(origin.Top + now.Y - s0.Y, 0, parent.ActualHeight - 60);
            panel.Margin = new Thickness(x, y, 0, 0);
        };
        head.MouseLeftButtonUp += (_, _) =>
        {
            if (start is not null && moving) PanelLayout.Pos(key, panel.Margin.Left, panel.Margin.Top);
            start = null;
            head.ReleaseMouseCapture();
        };
    }

    /// <summary>
    /// Alça no canto de baixo à direita: arrastar muda o tamanho do painel (o conteúdo se reorganiza sozinho, porque
    /// os painéis são feitos de colunas e listas que acompanham a largura).
    /// </summary>
    static readonly System.Runtime.CompilerServices.ConditionalWeakTable<Border, object> _resizableTable = new();

    public static void Resizable(Border panel, double minW = 320, double minH = 220, string? key = null)
    {
        if (PanelLayout.Get(key) is { } saved && !double.IsNaN(saved.W))
        {
            panel.Width = Math.Max(minW, saved.W);
            panel.Height = Math.Max(minH, saved.H);
        }
        panel.Loaded += (_, _) =>
        {
            // 2026-11-29: os painéis grandes (Ajustes, WhatsApp, Internet, Música) chegam aqui já embrulhados numa Grid:
            // antes só aceitava DockPanel e as alças nunca entravam. Agora embrulha qualquer conteúdo (uma vez só).
            if (panel.Child is not UIElement dock || !_resizableTable.TryAdd(panel, new object()))
                return;
            var grip = new Thumb { Width = 18, Height = 18, Cursor = Cursors.SizeNWSE, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Bottom, Opacity = 0.75 };
            grip.Template = new ControlTemplate(typeof(Thumb))
            {
                VisualTree = new FrameworkElementFactory(typeof(Path)).Also(f =>
                {
                    f.SetValue(Path.DataProperty, Geometry.Parse("M16,4 L4,16 M16,9 L9,16 M16,14 L14,16"));
                    f.SetValue(Path.StrokeProperty, BA("#C4B5FD", 0xCC));
                    f.SetValue(Path.StrokeThicknessProperty, 1.6);
                    f.SetValue(Path.StrokeStartLineCapProperty, PenLineCap.Round);
                    f.SetValue(Path.StrokeEndLineCapProperty, PenLineCap.Round);
                    f.SetValue(FrameworkElement.MarginProperty, new Thickness(0, 0, 4, 4));
                    f.SetValue(Shape.FillProperty, Brushes.Transparent);
                }),
            };
            grip.DragDelta += (_, e) => ResizeBy(panel, minW, minH, e.HorizontalChange, e.VerticalChange, false, false);
            grip.DragCompleted += (_, _) => SaveSize(panel, key);
            // a alça fica por cima de tudo (último filho de uma grade em volta do conteúdo)
            panel.Child = null;
            var host = new System.Windows.Controls.Grid();
            host.Children.Add(dock);
            // 2026-11-29: também pelas bordas (esquerda, direita, cima, baixo) e pelos 4 cantos
            Thumb Edge(HorizontalAlignment h, VerticalAlignment v, Cursor cur, int dx, int dy)
            {
                var th = new Thumb
                {
                    Cursor = cur, HorizontalAlignment = h, VerticalAlignment = v, Opacity = 0,
                    Width = h == HorizontalAlignment.Stretch ? double.NaN : 8, Height = v == VerticalAlignment.Stretch ? double.NaN : 8,
                    Margin = new Thickness(h == HorizontalAlignment.Stretch ? 14 : 0, v == VerticalAlignment.Stretch ? 14 : 0, h == HorizontalAlignment.Stretch ? 14 : 0, v == VerticalAlignment.Stretch ? 14 : 0),
                };
                th.Template = new ControlTemplate(typeof(Thumb)) { VisualTree = new FrameworkElementFactory(typeof(Border)).Also(fb => fb.SetValue(Border.BackgroundProperty, Brushes.Transparent)) };
                th.DragDelta += (_, e) => ResizeBy(panel, minW, minH, dx * e.HorizontalChange, dy * e.VerticalChange, dx < 0, dy < 0);
                th.DragCompleted += (_, _) => SaveSize(panel, key);
                return th;
            }
            host.Children.Add(Edge(HorizontalAlignment.Left, VerticalAlignment.Stretch, Cursors.SizeWE, -1, 0));
            host.Children.Add(Edge(HorizontalAlignment.Right, VerticalAlignment.Stretch, Cursors.SizeWE, 1, 0));
            host.Children.Add(Edge(HorizontalAlignment.Stretch, VerticalAlignment.Top, Cursors.SizeNS, 0, -1));
            host.Children.Add(Edge(HorizontalAlignment.Stretch, VerticalAlignment.Bottom, Cursors.SizeNS, 0, 1));
            Thumb Big(Thumb x) { x.Width = 14; x.Height = 14; return x; }
            host.Children.Add(Big(Edge(HorizontalAlignment.Left, VerticalAlignment.Top, Cursors.SizeNWSE, -1, -1)));
            host.Children.Add(Big(Edge(HorizontalAlignment.Right, VerticalAlignment.Top, Cursors.SizeNESW, 1, -1)));
            host.Children.Add(Big(Edge(HorizontalAlignment.Left, VerticalAlignment.Bottom, Cursors.SizeNESW, -1, 1)));
            host.Children.Add(grip);
            panel.Child = host;
        };
    }

    /// <summary>Muda o tamanho; puxando pela esquerda/cima, o painel anda junto para a borda oposta ficar parada.</summary>
    static void ResizeBy(Border panel, double minW, double minH, double dw, double dh, bool fromLeft, bool fromTop)
    {
        var scale = panel.LayoutTransform is ScaleTransform st ? st.ScaleX : 1.0;
        if (panel.Parent is Canvas)
        {
            // painel solto numa Canvas (transcrição): a posição é Canvas.Left/Top, não margem
            var cw = Math.Max(minW, panel.ActualWidth + dw);
            var ch = Math.Max(minH, panel.ActualHeight + dh);
            if (fromLeft) Canvas.SetLeft(panel, (double.IsNaN(Canvas.GetLeft(panel)) ? 0 : Canvas.GetLeft(panel)) - (cw - panel.ActualWidth) * scale);
            if (fromTop) Canvas.SetTop(panel, Math.Max(0, (double.IsNaN(Canvas.GetTop(panel)) ? 0 : Canvas.GetTop(panel)) - (ch - panel.ActualHeight) * scale));
            panel.Width = cw;
            panel.Height = ch;
            return;
        }
        if (panel.Parent is FrameworkElement parent && (panel.HorizontalAlignment != HorizontalAlignment.Left || panel.VerticalAlignment != VerticalAlignment.Top))
        {
            // centralizado: passa a ficar preso pelo canto de cima/esquerda (senão cresce para os dois lados)
            panel.BeginAnimation(UIElement.OpacityProperty, null);
            panel.RenderTransform = Transform.Identity;
            var at = panel.TranslatePoint(new Point(0, 0), parent);
            panel.HorizontalAlignment = HorizontalAlignment.Left;
            panel.VerticalAlignment = VerticalAlignment.Top;
            panel.Margin = new Thickness(at.X, at.Y, 0, 0);
        }
        var w = Math.Max(minW, panel.ActualWidth + dw);
        var h = Math.Max(minH, panel.ActualHeight + dh);
        var m = panel.Margin;
        if (fromLeft) m.Left -= (w - panel.ActualWidth) * scale;
        if (fromTop) m.Top = Math.Max(0, m.Top - (h - panel.ActualHeight) * scale);
        panel.Width = w;
        panel.Height = h;
        panel.Margin = m;
    }

    static void SaveSize(Border panel, string? key)
    {
        PanelLayout.Size(key, panel.Width, panel.Height);
        if (panel.Parent is Canvas) PanelLayout.Pos(key, Canvas.GetLeft(panel), Canvas.GetTop(panel));
        else if (panel.HorizontalAlignment == HorizontalAlignment.Left) PanelLayout.Pos(key, panel.Margin.Left, panel.Margin.Top);
    }
    /// <summary>Cartões em colunas (as linhas crescem conforme o maior cartão).</summary>
    static StackPanel Columns(int n, params UIElement[] cards)
    {
        // 2026-11-29: em tela menor (1366x768) 3 colunas espremiam os cartões e cortavam o texto: cada coluna precisa de
        // pelo menos ~300 px; com menos espaço, menos colunas (relayout quando a janela muda de tamanho)
        var stack = new StackPanel();
        var current = -1;
        void Layout(int cols)
        {
            if (cols == current) return;
            current = cols;
            foreach (var g in stack.Children.OfType<System.Windows.Controls.Grid>()) g.Children.Clear();
            stack.Children.Clear();
            for (var i = 0; i < cards.Length; i += cols)
            {
                var row = new System.Windows.Controls.Grid { Margin = new Thickness(0, 0, 0, 14) };
                for (var c = 0; c < cols; c++)
                    row.ColumnDefinitions.Add(new ColumnDefinition());
                for (var c = 0; c < cols && i + c < cards.Length; c++)
                {
                    var el = (FrameworkElement)cards[i + c];
                    el.Margin = new Thickness(c == 0 ? 0 : 7, 0, c == cols - 1 ? 0 : 7, 0);
                    System.Windows.Controls.Grid.SetColumn(el, c);
                    row.Children.Add(el);
                }
                stack.Children.Add(row);
            }
        }
        Layout(n);
        stack.SizeChanged += (_, e) =>
        {
            if (e.NewSize.Width < 10) return;
            var fit = Math.Max(1, Math.Min(n, (int)(e.NewSize.Width / 300)));
            if (fit != current) stack.Dispatcher.BeginInvoke(() => Layout(fit));
        };
        return stack;
    }

    static TextBlock Note(string text) { var t = T(text, 11, "#8F86B8"); t.Margin = new Thickness(0, 4, 0, 4); return t; }

    static TextBlock Label(string text) { var t = T(text.ToUpperInvariant(), 10.5, "#C4B5FD", FontWeights.Bold, Orbitron); t.Margin = new Thickness(0, 10, 0, 6); return t; }

    static UIElement Add(this Panel p, params UIElement[] items) { foreach (var i in items) p.Children.Add(i); return p; }

    static Border Swatches(params string[] colors)
    {
        var w = new WrapPanel();
        for (var i = 0; i < colors.Length; i++)
        {
            var e = new Border
            {
                Width = 26, Height = 26, CornerRadius = new CornerRadius(13), Margin = new Thickness(0, 0, 8, 6), Background = B(colors[i]), Cursor = Cursors.Hand,
                BorderThickness = new Thickness(i == 0 ? 2 : 0), BorderBrush = Brushes.White, Effect = new DropShadowEffect { Color = C(colors[i]), BlurRadius = 10, ShadowDepth = 0, Opacity = 0.7 },
            };
            w.Children.Add(e);
        }
        return new Border { Child = w };
    }

    // ---------------- Chat (tela inteira) ----------------

    public static FrameworkElement Chat()
    {
        var root = new System.Windows.Controls.Grid { Background = new LinearGradientBrush(A("#1C0E36", 0xD8), A("#08050F", 0xE8), 90) };
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        root.RowDefinitions.Add(new RowDefinition());
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        var top = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 14, 18, 0) };
        var ready = new Border { CornerRadius = new CornerRadius(15), Padding = new Thickness(12, 6, 12, 6), Background = BA("#05030C", 0xAA), BorderBrush = BA("#A78BFA", 0x40), BorderThickness = new Thickness(1), Margin = new Thickness(0, 0, 10, 0) };
        var rp = new StackPanel { Orientation = Orientation.Horizontal };
        rp.Add(new Ellipse { Width = 7, Height = 7, Fill = B("#34D399"), Margin = new Thickness(0, 0, 7, 0), Effect = new DropShadowEffect { Color = C("#34D399"), BlurRadius = 8, ShadowDepth = 0 } }, T("Kira pronta", 12, "#E9E3FF", FontWeights.Bold, Orbitron));
        ready.Child = rp;
        top.Add(ready, Pill("Nova conversa", "#A855F7"));
        root.Children.Add(top);

        var welcome = Glass(18, 0xB0, "#A78BFA", 0x40);
        welcome.Width = 380;
        welcome.Padding = new Thickness(24, 20, 24, 20);
        welcome.HorizontalAlignment = HorizontalAlignment.Center;
        welcome.VerticalAlignment = VerticalAlignment.Top;
        welcome.Margin = new Thickness(0, 40, 0, 0);
        var w = new StackPanel();
        var fox = Img("raposa.png", 58, 58);
        fox.Effect = new DropShadowEffect { Color = C("#A855F7"), BlurRadius = 22, ShadowDepth = 0, Opacity = 0.9 };
        var name = new TextBlock
        {
            Text = "KIRA", FontFamily = Orbitron, FontWeight = FontWeights.Black, FontSize = 34, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 6, 0, 4),
            Foreground = new LinearGradientBrush(C("#E9D5FF"), C("#F472B6"), 0), Effect = new DropShadowEffect { Color = C("#C084FC"), BlurRadius = 18, ShadowDepth = 0, Opacity = 0.8 },
        };
        var sub = T("A Kira lembra de tudo da sessão, mas aqui só aparece o que você escrever.", 12, "#A99BD6");
        sub.TextAlignment = TextAlignment.Center;
        w.Add(fox, name, sub);
        welcome.Child = w;
        System.Windows.Controls.Grid.SetRow(welcome, 1);
        root.Children.Add(welcome);

        // mensagens (as da Kira e as suas); o cartão de boas-vindas some quando a conversa começa
        var list = new StackPanel { Margin = new Thickness(0, 0, 0, 12) };
        var scroll = new ScrollViewer { Content = list, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Margin = new Thickness(80, 20, 80, 0), MaxWidth = 1140, Visibility = Visibility.Collapsed };
        System.Windows.Controls.Grid.SetRow(scroll, 1);
        root.Children.Add(scroll);
        void Bubble(string role, string text)
        {
            welcome.Visibility = Visibility.Collapsed;
            scroll.Visibility = Visibility.Visible;
            var mine = role == "user";
            var t = T(text, 13.5, "#FFFFFF");
            var b = new Border
            {
                Child = t, MaxWidth = 620, Padding = new Thickness(14, 9, 14, 9), Margin = new Thickness(0, 0, 0, 10),
                CornerRadius = mine ? new CornerRadius(16, 16, 4, 16) : new CornerRadius(16, 16, 16, 4),
                HorizontalAlignment = mine ? HorizontalAlignment.Right : HorizontalAlignment.Left,
                Background = mine ? new LinearGradientBrush(C("#7B4DFF"), C("#C026D3"), 0) : (Brush)BA("#1A1330", 0xD8),
                BorderBrush = BA("#A78BFA", 0x40), BorderThickness = new Thickness(mine ? 0 : 1),
            };
            list.Children.Add(b);
            Stagger(new UIElement[] { b }, 0);
            scroll.ScrollToEnd();
        }
        AddChat = Bubble;
        root.Unloaded += (_, _) => { if (AddChat == Bubble) AddChat = null; };

        var bottom = new StackPanel { Margin = new Thickness(80, 0, 80, 22), MaxWidth = 1140 };
        var chips = new WrapPanel();
        foreach (var s in new[] { "Coloca minha série", "Pausa a TV", "Print da TV", "Resumo do dia" })
            chips.Children.Add(Pill(s, "#A855F7"));
        bottom.Children.Add(chips);
        var bar = Glass(18, 0xC0, "#A78BFA", 0x55);
        bar.Height = 62;
        bar.Padding = new Thickness(18, 0, 8, 0);
        var bd = new DockPanel();
        var send = new Border
        {
            Width = 124, Height = 44, CornerRadius = new CornerRadius(14), Background = new LinearGradientBrush(C("#A855F7"), C("#C026D3"), 0), Cursor = Cursors.Hand,
            Effect = new DropShadowEffect { Color = C("#A855F7"), BlurRadius = 18, ShadowDepth = 0, Opacity = 0.7 },
        };
        var sp = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center };
        sp.Add(Glyph(Ic.Send, Brushes.White, 15, 2), new TextBlock { Text = "ENVIAR", Margin = new Thickness(8, 0, 0, 0), Foreground = Brushes.White, FontFamily = Orbitron, FontWeight = FontWeights.Bold, FontSize = 13, VerticalAlignment = VerticalAlignment.Center });
        send.Child = sp;
        DockPanel.SetDock(send, Dock.Right);
        var mic = RoundIcon(Ic.Mic, "#C4B5FD", 44);
        mic.CornerRadius = new CornerRadius(14);
        mic.Margin = new Thickness(0, 0, 10, 0);
        DockPanel.SetDock(mic, Dock.Right);
        var field = Field("Fale com a Kira...", 44);
        field.BorderThickness = new Thickness(0);
        field.Background = Brushes.Transparent;
        bd.Add(send, mic, field);
        var box = (TextBox)((System.Windows.Controls.Grid)field.Child).Children[1];
        void Go()
        {
            var text = box.Text.Trim();
            if (text.Length == 0) return;
            box.Text = "";
            if (SendText is null) Bubble("user", text); else SendText(text);
        }
        send.MouseLeftButtonUp += (_, _) => Go();
        box.KeyDown += (_, e) => { if (e.Key == Key.Enter) Go(); };
        foreach (var chip in chips.Children.OfType<Border>())
            chip.MouseLeftButtonUp += (_, _) => { box.Text = ((TextBlock)chip.Child).Text; Go(); };
        bar.Child = bd;
        bottom.Children.Add(bar);
        System.Windows.Controls.Grid.SetRow(bottom, 2);
        root.Children.Add(bottom);
        Stagger(new UIElement[] { top, welcome, chips, bar }, 120, 70);
        return root;
    }

    // ---------------- Lembretes e alarmes (painel) ----------------

    public static Border Lembretes(Action close)
    {
        var s = new StackPanel { Margin = new Thickness(18, 4, 18, 18) };
        var what = Field("Ex.: beber água", 42);
        var whatBox = BoxOf(what);
        s.Add(Label("O que devo lembrar"), what);
        var counter = T("0/200", 10.5, "#7F78A0");
        counter.HorizontalAlignment = HorizontalAlignment.Right;
        whatBox.TextChanged += (_, _) => counter.Text = $"{whatBox.Text.Length}/200";
        var when = Field("dd/mm/aaaa hh:mm", 42);
        var whenBox = BoxOf(when);
        whenBox.Text = DateTime.Now.AddMinutes(5).ToString("dd/MM/yyyy HH:mm");
        s.Add(counter, Label("Data e hora"), when);
        var quick = new WrapPanel { Margin = new Thickness(0, 8, 0, 0) };
        foreach (var (q, min) in new[] { ("em 5 min", 5), ("em 30 min", 30), ("em 1 h", 60) })
        {
            var pill = Pill(q, "#A855F7", size: 11);
            pill.MouseLeftButtonUp += (_, _) => whenBox.Text = DateTime.Now.AddMinutes(min).ToString("dd/MM/yyyy HH:mm");
            quick.Children.Add(pill);
        }
        s.Children.Add(quick);
        var two = new System.Windows.Controls.Grid();
        two.ColumnDefinitions.Add(new ColumnDefinition());
        two.ColumnDefinitions.Add(new ColumnDefinition());
        var a = new StackPanel { Margin = new Thickness(0, 0, 6, 0) };
        var kind = Segmented("#A855F7", 0, "Lembrete", "Alarme");
        a.Add(Label("Tipo"), kind);
        var b = new StackPanel { Margin = new Thickness(6, 0, 0, 0) };
        var repeat = Segmented("#A855F7", 0, "Não", "Todo dia", "Toda semana");
        b.Add(Label("Repetir"), repeat);
        System.Windows.Controls.Grid.SetColumn(b, 1);
        two.Add(a, b);
        s.Children.Add(two);
        var where = Segmented("#A855F7", 0, "Onde eu estiver", "Celular", "PC (voz)", "TV");
        s.Add(Label("Avisar em"), where);
        var status = T("", 12, "#86EFAC");
        status.Margin = new Thickness(0, 10, 0, 0);
        var go = new Border
        {
            Height = 44, Margin = new Thickness(0, 16, 0, 0), CornerRadius = new CornerRadius(12), Cursor = Cursors.Hand,
            Background = new LinearGradientBrush(C("#9333EA"), C("#C026D3"), 0), BorderBrush = BA("#E9D5FF", 0x55), BorderThickness = new Thickness(1),
            Effect = new DropShadowEffect { Color = C("#A855F7"), BlurRadius = 20, ShadowDepth = 0, Opacity = 0.6 },
            Child = new TextBlock { Text = "AGENDAR", FontFamily = Orbitron, FontWeight = FontWeights.Bold, FontSize = 14, Foreground = Brushes.White, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center },
        };
        s.Children.Add(go);
        s.Children.Add(status);
        go.MouseLeftButtonUp += async (_, _) =>
        {
            var text = whatBox.Text.Trim();
            if (text.Length == 0) { status.Foreground = B("#FDA4AF"); status.Text = "Escreva o que lembrar."; return; }
            if (!DateTime.TryParseExact(whenBox.Text.Trim(), "dd/MM/yyyy HH:mm", System.Globalization.CultureInfo.InvariantCulture, System.Globalization.DateTimeStyles.None, out var due))
            { status.Foreground = B("#FDA4AF"); status.Text = "Data no formato dd/mm/aaaa hh:mm."; return; }
            if (!Api.Live) { status.Foreground = B("#FCD34D"); status.Text = "Prévia: com a Kira ligada, o lembrete é criado de verdade."; return; }
            var body = new
            {
                text, due_at = new DateTimeOffset(due).ToString("o"),
                kind = (int)kind.Tag == 1 ? "alarm" : "reminder",
                repeat = new[] { "none", "daily", "weekly" }[(int)repeat.Tag],
                avisar = new[] { "auto", "celular", "pc", "tv" }[(int)where.Tag],
            };
            var r = await Api.Send("/api/reminders", body);
            var ok = r.At("success").Bool(true) && r is not null;
            status.Foreground = B(ok ? "#86EFAC" : "#FDA4AF");
            status.Text = ok ? $"Agendado para {due:dd/MM 'às' HH:mm}." : "Não consegui agendar agora.";
            if (ok) whatBox.Text = "";
        };
        Stagger(s.Children.Cast<UIElement>().ToArray(), 200, 30);
        return Chrome(Ic.Spark, "#A855F7", "#F472B6", "Lembretes e alarmes", null, close, Scroll(s), 440, 520);
    }

    /// <summary>A caixa de texto de dentro de um Field().</summary>
    public static TextBox BoxOf(Border field) => (TextBox)((System.Windows.Controls.Grid)field.Child).Children[1];

    /// <summary>Botões juntos numa barra (como "Lembrete | Alarme").</summary>
    static Border Segmented(string accent, int selected, params string[] opts)
    {
        var g = new UniformGrid { Rows = 1 };
        var items = new List<Border>();
        Border box = null!;
        for (var i = 0; i < opts.Length; i++)
        {
            var idx = i;
            var cell = new Border { CornerRadius = new CornerRadius(9), Margin = new Thickness(2), Padding = new Thickness(6, 7, 6, 7), Cursor = Cursors.Hand };
            var t = T(opts[i], 11.5, "#E9E3FF", FontWeights.SemiBold);
            t.HorizontalAlignment = HorizontalAlignment.Center;
            t.TextAlignment = TextAlignment.Center;
            cell.Child = t;
            items.Add(cell);
            g.Children.Add(cell);
            cell.MouseLeftButtonUp += (_, _) => { selected = idx; Paint(); };
        }
        box = new Border { CornerRadius = new CornerRadius(12), BorderThickness = new Thickness(1), BorderBrush = BA("#A78BFA", 0x40), Background = BA("#05030C", 0x80), Child = g, Tag = selected };
        void Paint()
        {
            box.Tag = selected;
            for (var i = 0; i < items.Count; i++)
                items[i].Background = i == selected ? new LinearGradientBrush(C(accent), A(accent, 0xA0), 0) : Brushes.Transparent;
        }
        Paint();
        return box;
    }

    // ---------------- Instagram (tela inteira) ----------------

    public static FrameworkElement Instagram()
    {
        var root = new DockPanel { Margin = new Thickness(18, 10, 18, 18), Background = Brushes.Transparent };
        var tabs = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 14) };
        var host = new ContentControl();
        var underline = new Border { Height = 2, Width = 110, HorizontalAlignment = HorizontalAlignment.Left, Background = new LinearGradientBrush(C("#F472B6"), C("#FB7185"), 0), CornerRadius = new CornerRadius(1) };
        var lineShift = new TranslateTransform();
        underline.RenderTransform = lineShift;
        var t1 = TabText("Meu Instagram");
        var t2 = TabText("Vigia · 1 perfil");
        tabs.Add(t1, t2);
        var head = new StackPanel();
        head.Add(tabs, underline, new Border { Height = 1, Background = BA("#A78BFA", 0x30), Margin = new Thickness(0, 0, 0, 14) });
        DockPanel.SetDock(head, Dock.Top);
        root.Children.Add(head);
        root.Children.Add(host);
        void Show(int i)
        {
            host.Content = i == 0 ? MyInstagram() : InstagramWatch();
            t1.Foreground = B(i == 0 ? "#FFFFFF" : "#A99BD6");
            t2.Foreground = B(i == 1 ? "#FFFFFF" : "#A99BD6");
            var x = i == 0 ? 0 : t1.ActualWidth + 28;
            lineShift.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(x, TimeSpan.FromMilliseconds(420)) { EasingFunction = new BackEase { Amplitude = 0.4, EasingMode = EasingMode.EaseOut } });
            underline.BeginAnimation(FrameworkElement.WidthProperty, new DoubleAnimation((i == 0 ? t1 : t2).ActualWidth + 12, TimeSpan.FromMilliseconds(300)));
            if (host.Content is FrameworkElement fe)
                RouteIn(fe);
        }
        t1.MouseLeftButtonUp += (_, _) => Show(0);
        t2.MouseLeftButtonUp += (_, _) => Show(1);
        host.Content = MyInstagram();
        return Backdrop(root);
    }

    static Border Backdrop(UIElement content) => new()
    {
        Background = new LinearGradientBrush(A("#120A26", 0xD8), A("#06040C", 0xE6), 90), Child = content,
    };

    static TextBlock TabText(string text)
    {
        var t = T(text, 13.5, "#A99BD6", FontWeights.SemiBold);
        t.Margin = new Thickness(6, 0, 22, 8);
        t.Cursor = Cursors.Hand;
        return t;
    }

    static Border ProfileHeader(string name, string handle, string letter, string followers, string following, string updated)
    {
        var d = new DockPanel();
        var right = new StackPanel { Orientation = Orientation.Horizontal };
        right.Add(Num(followers, "SEGUIDORES"), Num(following, "SEGUINDO"));
        var upd = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(20, 0, 0, 0), VerticalAlignment = VerticalAlignment.Top };
        upd.Add(new Ellipse { Width = 7, Height = 7, Fill = B("#34D399"), Margin = new Thickness(0, 0, 6, 0) }, T("Atualizado em ", 11.5, "#A99BD6"), T(updated, 11.5, "#67E8F9", FontWeights.Bold));
        right.Children.Add(upd);
        DockPanel.SetDock(right, Dock.Right);
        d.Children.Add(right);
        var ring = new Border { Width = 54, Height = 54, CornerRadius = new CornerRadius(27), Padding = new Thickness(3), Background = new LinearGradientBrush(C("#F59E0B"), C("#DB2777"), 45), Child = Avatar(letter, "#7C3AED", 48), Margin = new Thickness(0, 0, 14, 0) };
        d.Children.Add(ring);
        var n = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        n.Add(T(name, 15, "#FFFFFF", FontWeights.Bold), T(handle, 12, "#A99BD6"));
        d.Children.Add(n);
        return new Border { Child = d, Margin = new Thickness(0, 0, 0, 14) };
    }

    static StackPanel Num(string v, string l)
    {
        var s = new StackPanel { Margin = new Thickness(22, 0, 0, 0) };
        s.Add(T(v, 18, "#FFFFFF", FontWeights.Bold), T(l, 10, "#A99BD6"));
        return s;
    }

    static Border ListBox(IEnumerable<(string Text, string? Badge)> rows, double height)
    {
        var s = new StackPanel();
        foreach (var (text, badge) in rows)
        {
            var d = new DockPanel { Margin = new Thickness(0, 0, 0, 0) };
            if (badge is not null)
            {
                var bdg = new Border { CornerRadius = new CornerRadius(9), Padding = new Thickness(8, 2, 8, 2), Background = BA("#34D399", 0x22), BorderBrush = BA("#34D399", 0x55), BorderThickness = new Thickness(1), Child = T(badge, 10.5, "#6EE7B7", FontWeights.SemiBold) };
                DockPanel.SetDock(bdg, Dock.Right);
                d.Children.Add(bdg);
            }
            d.Children.Add(T(text, 13, "#E9E3FF"));
            s.Children.Add(new Border { Child = d, Padding = new Thickness(4, 8, 4, 8), BorderBrush = BA("#A78BFA", 0x1A), BorderThickness = new Thickness(0, 0, 0, 1) });
        }
        return new Border { Height = height, Child = Scroll(s) };
    }

    static StackPanel Novidades(IEnumerable<(string Text, string? When)> items, string accent)
    {
        var s = new StackPanel();
        foreach (var (text, when) in items)
        {
            var inner = new StackPanel();
            inner.Add(T(text, 12.5, "#F3EFFF"));
            if (when is not null)
                inner.Add(T(when, 10.5, "#67E8F9"));
            s.Children.Add(new Border
            {
                Child = inner, Padding = new Thickness(14, 10, 14, 10), Margin = new Thickness(0, 0, 0, 8), CornerRadius = new CornerRadius(12),
                Background = BA("#0B0818", 0xCC), BorderBrush = B(accent), BorderThickness = new Thickness(3, 0, 0, 0),
            });
        }
        return s;
    }

    static FrameworkElement MyInstagram()
    {
        var card = Glass(18, 0x9C, "#A78BFA", 0x40);
        card.Padding = new Thickness(18);
        var s = new StackPanel();
        s.Children.Add(ProfileHeader("Seu Nome", "@seu_perfil", "A", "610", "484", "20/11/2026 às 04:46"));
        var tiles = new WrapPanel { Margin = new Thickness(0, 0, 0, 14) };
        foreach (var (v, l, c) in new[] { ("+0", "GANHOU", "#34D399"), ("−3", "PERDEU", "#FB7185"), ("0", "MENSAGENS NOVAS", "#67E8F9"), ("0", "CURTIDAS HOJE", "#F472B6"), ("195", "NÃO SEGUEM DE VOLTA", "#FFFFFF") })
        {
            var t = new StackPanel();
            t.Add(T(v, 17, c, FontWeights.Bold), T(l, 10, "#A99BD6"));
            tiles.Children.Add(new Border { Child = t, Width = 118, Padding = new Thickness(12, 8, 12, 8), Margin = new Thickness(0, 0, 10, 0), CornerRadius = new CornerRadius(12), BorderBrush = BA("#A78BFA", 0x35), BorderThickness = new Thickness(1), Background = BA("#0B0818", 0x99) });
        }
        s.Children.Add(tiles);
        var cols = new System.Windows.Controls.Grid();
        cols.ColumnDefinitions.Add(new ColumnDefinition());
        cols.ColumnDefinitions.Add(new ColumnDefinition());
        var left = new StackPanel { Margin = new Thickness(0, 0, 12, 0) };
        left.Add(Title("Novidades", 12, "#C4B5FD"), Novidades(new (string, string?)[] { ("@laysr._ deixou de te seguir", null), ("@cf.daaliii deixou de te seguir", null), ("@rluara_64 deixou de te seguir", null) }, "#FB7185"));
        ((FrameworkElement)left.Children[0]).Margin = new Thickness(0, 0, 0, 10);
        var right = new StackPanel { Margin = new Thickness(12, 0, 0, 0) };
        right.Add(Title("Quem não te segue de volta", 12, "#C4B5FD"), ListBox(new[] { "@10dsup_exercito", "@10rm_exercito", "@16ciape_exercito", "@23bc_exercito", "@88bier", "@__marcospaulo_rodrigues_", "@_maxg19", "@_olucasbrandao", "@_pakau_", "@_rodrigues764", "@albbinoficial" }.Select(x => (x, (string?)null)), 360));
        ((FrameworkElement)right.Children[0]).Margin = new Thickness(0, 0, 0, 10);
        System.Windows.Controls.Grid.SetColumn(right, 1);
        cols.Add(left, right);
        s.Children.Add(cols);
        s.Children.Add(T("Pergunte: Kira, quem deixou de me seguir? · tem mensagem no Instagram?", 11.5, "#A99BD6"));
        card.Child = s;
        Stagger(new UIElement[] { card }, 60);
        Stagger(tiles.Children.Cast<UIElement>().ToArray(), 160, 50);
        return card;
    }

    static FrameworkElement InstagramWatch()
    {
        var s = new StackPanel();
        var bar = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 12) };
        var chip = new Border { CornerRadius = new CornerRadius(16), Padding = new Thickness(12, 6, 10, 6), Background = BA("#67E8F9", 0x22), BorderBrush = B("#67E8F9"), BorderThickness = new Thickness(1) };
        var cp = new StackPanel { Orientation = Orientation.Horizontal };
        cp.Add(T("@perfil_exemplo", 12.5, "#FFFFFF", FontWeights.SemiBold), Glyph(Ic.Close, B("#A5F3FC"), 10, 2));
        ((FrameworkElement)cp.Children[1]).Margin = new Thickness(8, 0, 0, 0);
        chip.Child = cp;
        var input = Field("@outro perfil", 32);
        input.Width = 200;
        input.Margin = new Thickness(8, 0, 8, 0);
        var go = Pill("Vigiar", "#67E8F9", true);
        go.Margin = new Thickness(0);
        bar.Add(chip, input, go);
        s.Children.Add(bar);
        var card = Glass(18, 0x9C, "#A78BFA", 0x40);
        card.Padding = new Thickness(18);
        var c = new StackPanel();
        c.Children.Add(ProfileHeader("Perfil Exemplo", "@perfil_exemplo", "D", "966", "168", "20/11/2026 às 04:46"));
        var cols = new System.Windows.Controls.Grid();
        cols.ColumnDefinitions.Add(new ColumnDefinition());
        cols.ColumnDefinitions.Add(new ColumnDefinition());
        var left = new StackPanel { Margin = new Thickness(0, 0, 12, 0) };
        left.Add(Segmented("#67E8F9", 0, "Seguindo · 140 lidos", "Seguidores · 770 lidos"));
        var search = Field("Procurar @ na lista", 34);
        search.Margin = new Thickness(0, 8, 0, 6);
        left.Children.Add(search);
        left.Children.Add(ListBox(new (string, string?)[] { ("@085.brunaaa", null), ("@2joaovitor", "novo"), ("@30denovembro30", null), ("@__002dimaria", "novo"), ("@__bnxz7_", "novo"), ("@__cmariaaa", null), ("@__mais4", null), ("@_amandanobre_", null), ("@_breno_martins12", "novo") }, 300));
        var right = new StackPanel { Margin = new Thickness(12, 0, 0, 0) };
        var nt = Title("Novidades", 12, "#C4B5FD");
        nt.Margin = new Thickness(0, 0, 0, 10);
        right.Children.Add(nt);
        right.Children.Add(new Border { Height = 340, Child = Scroll(Novidades(new (string, string?)[] { ("@fulano deixou de seguir @perfil_exemplo.", "19/11/2026 às 19:31"), ("@luank.inz deixou de seguir @perfil_exemplo.", "19/11/2026 às 19:31"), ("@vtzim.077 deixou de seguir @perfil_exemplo.", "19/11/2026 às 13:28"), ("@fe.em.deus.2004 deixou de seguir @perfil_exemplo.", "19/11/2026 às 13:28"), ("@paloma_fernandes.0 deixou de seguir @perfil_exemplo.", "19/11/2026 às 13:28") }, "#34D399")) });
        System.Windows.Controls.Grid.SetColumn(right, 1);
        cols.Add(left, right);
        c.Children.Add(cols);
        c.Children.Add(T("Próxima olhada perto de 04:51 · 418 verificações feitas · o Instagram só mostra os 770 seguidores e 140 seguindo mais recentes de perfis que não são seus", 11, "#8F86B8"));
        card.Child = c;
        s.Children.Add(card);
        return s;
    }

    // ---------------- Casa inteligente (painel) ----------------

    public static Border Casa(Action close)
    {
        var g = new System.Windows.Controls.Grid { Margin = new Thickness(16, 12, 16, 16) };
        g.ColumnDefinitions.Add(new ColumnDefinition());
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(262) });
        var left = new StackPanel { Margin = new Thickness(0, 0, 14, 0) };
        var lh = new DockPanel { Margin = new Thickness(0, 0, 0, 12) };
        var add = Pill("+ Adicionar aparelho", "#A855F7");
        add.Margin = new Thickness(0);
        DockPanel.SetDock(add, Dock.Right);
        var ttl = new StackPanel { Orientation = Orientation.Horizontal };
        ttl.Add(Title("Meus aparelhos", 14), T("  3 aparelhos", 11, "#A99BD6"));
        lh.Add(add, ttl);
        left.Children.Add(lh);
        var devs = new UniformGrid { Columns = 2 };
        foreach (var (n, sub, ic, on) in new[] { ("Roteador Kira", "roteador / Wi-Fi", Ic.Wifi, false), ("TV da Sala", "TV LG · LG · 192.168…", Ic.Tv, true), ("(LG) webOS TV", "roteador / Wi-Fi", Ic.Wifi, false) })
        {
            var d = new DockPanel();
            var dot = new Ellipse { Width = 9, Height = 9, Fill = B(on ? "#34D399" : "#6B7280"), VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(6, 4, 0, 0) };
            if (on) dot.Effect = new DropShadowEffect { Color = C("#34D399"), BlurRadius = 8, ShadowDepth = 0 };
            DockPanel.SetDock(dot, Dock.Right);
            var tile = new Border { Width = 44, Height = 44, CornerRadius = new CornerRadius(12), Background = new LinearGradientBrush(C("#6366F1"), C("#8B5CF6"), 45), Child = Glyph(ic, Brushes.White, 20), Margin = new Thickness(0, 0, 10, 0) };
            var tx = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            tx.Add(T(n, 13, "#FFFFFF", FontWeights.Bold), T(sub, 11, "#A99BD6"));
            d.Add(dot, tile, tx);
            var card = new Border { Child = d, Height = 92, Padding = new Thickness(14), Margin = new Thickness(0, 0, 10, 10), CornerRadius = new CornerRadius(14), BorderThickness = new Thickness(1), BorderBrush = BA("#67E8F9", 0x55), Background = BA("#2A1A52", 0x99), Cursor = Cursors.Hand };
            HoverLift(card, "#67E8F9");
            devs.Children.Add(card);
        }
        left.Children.Add(devs);
        g.Children.Add(left);
        var remote = Remote();
        System.Windows.Controls.Grid.SetColumn(remote, 1);
        g.Children.Add(remote);
        Stagger(devs.Children.Cast<UIElement>().Append(remote).ToArray(), 220, 60);
        return Chrome(Ic.Spark, "#A855F7", "#67E8F9", "Casa inteligente", null, close, g, 740, 570);
    }

    static Border Btn(string text, string color = "#FFFFFF", string? bg = null, double w = double.NaN, double h = 24, double size = 11)
    {
        var t = T(text, size, color, FontWeights.Bold);
        t.HorizontalAlignment = HorizontalAlignment.Center;
        var b = new Border { Child = t, Width = w, Height = h, CornerRadius = new CornerRadius(h / 2), Margin = new Thickness(2), Cursor = Cursors.Hand, BorderThickness = new Thickness(1), BorderBrush = BA("#A78BFA", 0x40), Background = bg is null ? BA("#FFFFFF", 0x10) : B(bg) };
        HoverLift(b, "#67E8F9");
        return b;
    }

    static Border Remote()
    {
        var s = new StackPanel { Margin = new Thickness(10) };
        var top = new UniformGrid { Columns = 5 };
        // 2026-11-22: um botão só de ligar/desligar, com o símbolo desenhado (a fonte mostrava um quadrado)
        var power = Btn("", "#F87171");
        power.Child = Glyph(Ic.Power, Brushes.White, 15);
        power.Tag = "energia";
        power.ToolTip = "Ligar / desligar";
        top.Columns = 4;
        top.Add(power, Btn("TV"), Btn("⌂"), Btn("Lista"));
        var pad = new UniformGrid { Columns = 3, Margin = new Thickness(0, 4, 0, 4) };
        foreach (var k in new[] { "1", "2", "3", "4", "5", "6", "7", "8", "9", "Info", "0", "Sair" })
            pad.Children.Add(Btn(k, h: 20));
        var mid = new System.Windows.Controls.Grid { Height = 110, Margin = new Thickness(0, 4, 0, 4) };
        mid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(42) });
        mid.ColumnDefinitions.Add(new ColumnDefinition());
        mid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(42) });
        StackPanel Rocker(string label)
        {
            var r = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            r.Add(Btn("+", w: 30, h: 30), T(label, 9, "#C4B5FD", FontWeights.Bold), Btn("−", w: 30, h: 30));
            ((FrameworkElement)r.Children[1]).HorizontalAlignment = HorizontalAlignment.Center;
            return r;
        }
        var dpad = new System.Windows.Controls.Grid { Width = 92, Height = 92 };
        dpad.Children.Add(new Ellipse { Stroke = BA("#A78BFA", 0x66), StrokeThickness = 1.5, Fill = BA("#FFFFFF", 0x08) });
        var ok = new Border { Width = 40, Height = 40, CornerRadius = new CornerRadius(20), Background = new LinearGradientBrush(C("#7C3AED"), C("#A855F7"), 45), Child = T("OK", 12, "#FFFFFF", FontWeights.Bold), Effect = new DropShadowEffect { Color = C("#A855F7"), BlurRadius = 14, ShadowDepth = 0 } };
        ((TextBlock)ok.Child).HorizontalAlignment = HorizontalAlignment.Center;
        dpad.Children.Add(ok);
        foreach (var (arrow, ha, va) in new[] { ("▲", HorizontalAlignment.Center, VerticalAlignment.Top), ("▼", HorizontalAlignment.Center, VerticalAlignment.Bottom), ("◀", HorizontalAlignment.Left, VerticalAlignment.Center), ("▶", HorizontalAlignment.Right, VerticalAlignment.Center) })
            dpad.Children.Add(new TextBlock { Text = arrow, Foreground = Brushes.White, FontSize = 11, HorizontalAlignment = ha, VerticalAlignment = va, Margin = new Thickness(8) });
        var vol = Rocker("VOL");
        var ch = Rocker("CH");
        System.Windows.Controls.Grid.SetColumn(dpad, 1);
        System.Windows.Controls.Grid.SetColumn(ch, 2);
        mid.Add(vol, dpad, ch);
        var media = new UniformGrid { Columns = 4 };
        media.Add(Btn("◀◀"), Btn("↩"), Btn("▶❚"), Btn("❚❚"));
        var apps = new UniformGrid { Columns = 3, Margin = new Thickness(0, 4, 0, 4) };
        foreach (var (n, c) in new[] { ("Netflix", "#B91C1C"), ("Prime Video", "#0EA5E9"), ("Disney+", "#1D4ED8"), ("Globoplay", "#F97316"), ("YouTube", "#DC2626"), ("Prime IPTV", "#7C3AED"), ("LG Channels", "#BE123C"), ("Alexa", "#0891B2") })
            apps.Children.Add(Btn(n, bg: c, h: 22, size: 10));
        var search = new DockPanel { Margin = new Thickness(0, 4, 0, 6) };
        var appsBtn = Btn("Apps", w: 56, h: 28);
        DockPanel.SetDock(appsBtn, Dock.Right);
        var f = Field("Buscar no YouTube da TV...", 28);
        search.Add(appsBtn, f);
        var name = T("TV da Sala", 11, "#67E8F9", FontWeights.SemiBold);
        name.HorizontalAlignment = HorizontalAlignment.Center;
        s.Add(top, pad, mid, media, apps, search, name);
        return new Border { Child = s, CornerRadius = new CornerRadius(18), BorderThickness = new Thickness(1.5), BorderBrush = BA("#67E8F9", 0x88), Background = BA("#120A26", 0xCC), Effect = new DropShadowEffect { Color = C("#67E8F9"), BlurRadius = 18, ShadowDepth = 0, Opacity = 0.3 } };
    }

    // ---------------- Estudos (tela inteira) ----------------

    public static FrameworkElement Estudos()
    {
        var root = new DockPanel { Margin = new Thickness(26, 14, 22, 0) };
        var head = new DockPanel { Margin = new Thickness(0, 0, 0, 10) };
        var tools = new StackPanel { Orientation = Orientation.Horizontal };
        var sel = Select("PMCE");
        sel.Width = 270;
        sel.Margin = new Thickness(0);
        var refresh = RoundIcon(Ic.Refresh, "#C4B5FD", 36);
        refresh.CornerRadius = new CornerRadius(10);
        refresh.Margin = new Thickness(10, 0, 0, 0);
        tools.Add(sel, refresh);
        DockPanel.SetDock(tools, Dock.Right);
        var titles = new StackPanel();
        titles.Add(T("KIRA // NÚCLEO PEDAGÓGICO", 10.5, "#C084FC", FontWeights.Bold, Orbitron), T("Estudos", 22, "#FFFFFF", FontWeights.Bold));
        head.Add(tools, titles);
        DockPanel.SetDock(head, Dock.Top);
        var line = new Border { Height = 2, Margin = new Thickness(0, 0, 0, 14), Background = new LinearGradientBrush(new GradientStopCollection { new(C("#A855F7"), 0), new(C("#22D3EE"), 0.35), new(C("#F472B6"), 0.7), new(C("#FBBF24"), 1) }, 0) };
        DockPanel.SetDock(line, Dock.Top);
        root.Add(head, line);
        var nav = new StackPanel { Width = 156, Margin = new Thickness(0, 0, 22, 0) };
        var content = new ContentControl();
        var items = new[] { ("Painel", Ic.Home, "#F472B6"), ("Cursos", Ic.Target, "#F87171"), ("Plano", Ic.Edu, "#60A5FA"), ("Aulas", Ic.User, "#FBBF24"), ("Fontes", Ic.Bars, "#34D399"), ("Simulados", Ic.Spark, "#A78BFA"), ("Revisões", Ic.Refresh, "#22D3EE"), ("Desempenho", Ic.Chart, "#F472B6") };
        var navButtons = new List<Border>();
        foreach (var (name, ic, col) in items)
        {
            var row = new StackPanel { Orientation = Orientation.Horizontal };
            row.Add(Glyph(ic, B(col), 16), T(name, 14, "#F3EFFF", FontWeights.Bold));
            ((FrameworkElement)row.Children[1]).Margin = new Thickness(12, 0, 0, 0);
            var b = new Border { Child = row, Height = 38, Padding = new Thickness(14, 0, 10, 0), Margin = new Thickness(0, 0, 0, 6), CornerRadius = new CornerRadius(12), Cursor = Cursors.Hand, BorderThickness = new Thickness(1) };
            navButtons.Add(b);
            nav.Children.Add(b);
            var n = name;
            b.MouseLeftButtonUp += (_, _) => Pick(n);
        }
        DockPanel.SetDock(nav, Dock.Left);
        root.Add(nav, content);
        void Pick(string name)
        {
            for (var i = 0; i < items.Length; i++)
            {
                var on = items[i].Item1 == name;
                navButtons[i].Background = on ? new LinearGradientBrush(A("#A855F7", 0x55), A("#A855F7", 0x18), 0) : Brushes.Transparent;
                navButtons[i].BorderBrush = on ? BA("#C084FC", 0xAA) : Brushes.Transparent;
            }
            var view = name == "Painel" ? StudyOverview() : StudySection?.Invoke(name) ?? (FrameworkElement)Placeholder(name);
            content.Content = view;
            RouteIn(view);
        }
        Pick("Painel");
        return Backdrop(root);
    }

    /// <summary>Partes de Estudos com dados reais (preenchido por EstudosLive).</summary>
    static Func<string, FrameworkElement?>? StudySection;

    static FrameworkElement Placeholder(string name)
    {
        var s = new StackPanel();
        s.Add(T(name, 22, "#FFFFFF", FontWeights.Bold), Note("Esta parte vem na próxima rodada da prévia."));
        return s;
    }

    static FrameworkElement StudyOverview()
    {
        var s = new StackPanel { Margin = new Thickness(0, 0, 8, 20) };
        s.Add(T("Visão geral", 22, "#FFFFFF", FontWeights.Bold), Note("Dados persistidos de PMCE."));
        var tiles = new WrapPanel { Margin = new Thickness(0, 6, 0, 10) };
        foreach (var (l, v, sub, c) in new[] { ("Cursos ativos", "1", "", "#A78BFA"), ("Horas estudadas", "0,0", "sessões encerradas", "#22D3EE"), ("Aulas concluídas", "0", "", "#34D399"), ("Simulados concluídos", "1", "", "#FBBF24"), ("Média", "2,0", "de 10", "#F472B6"), ("Acurácia", "20,0%", "", "#FB7185"), ("Sequência", "0 dia(s)", "", "#A78BFA"), ("Revisões para hoje", "0", "", "#22D3EE") })
        {
            var t = new StackPanel();
            t.Add(T(l, 11.5, "#E9E3FF", FontWeights.SemiBold), T(v, 22, c, FontWeights.Bold));
            ((FrameworkElement)t.Children[1]).Margin = new Thickness(0, 10, 0, 0);
            if (sub.Length > 0) t.Children.Add(T(sub, 10.5, "#A99BD6"));
            var card = new Border { Child = t, Width = 142, Height = 96, Padding = new Thickness(14, 12, 14, 12), Margin = new Thickness(0, 0, 10, 10), CornerRadius = new CornerRadius(14), BorderThickness = new Thickness(1, 3, 1, 1), BorderBrush = B(c), Background = BA("#0B0818", 0xB0) };
            card.BorderBrush = new LinearGradientBrush(new GradientStopCollection { new(C(c), 0), new(A(c, 0x30), 0.12), new(A("#A78BFA", 0x30), 1) }, 90);
            tiles.Children.Add(card);
        }
        s.Children.Add(tiles);
        var two = new System.Windows.Controls.Grid();
        two.ColumnDefinitions.Add(new ColumnDefinition());
        two.ColumnDefinitions.Add(new ColumnDefinition());
        var dom = Glass(16, 0xA0, "#A78BFA", 0x35);
        dom.Padding = new Thickness(18);
        dom.Margin = new Thickness(0, 0, 8, 0);
        var ds = new StackPanel();
        ds.Children.Add(T("Domínio por disciplina", 15, "#FFFFFF", FontWeights.Bold));
        // 2026-11-22: eram números de exemplo fixos (Ortografia 100% sem curso nenhum); sem dados reais, fica vazio
        var subjects = Array.Empty<(string, double)>();
        if (subjects.Length == 0) ds.Children.Add(T("Nenhuma disciplina estudada ainda.", 12, "#8F86B8"));
        foreach (var (n, v) in subjects)
        {
            var r = new DockPanel { Margin = new Thickness(0, 12, 0, 4) };
            var pct = T($"{v * 100:0.0}%".Replace('.', ','), 11, "#E9D5FF", FontWeights.Bold);
            DockPanel.SetDock(pct, Dock.Right);
            r.Add(pct, T(n, 12, "#E9E3FF"));
            var bar = new System.Windows.Controls.Grid { Height = 6 };
            bar.Children.Add(new Border { CornerRadius = new CornerRadius(3), Background = BA("#FFFFFF", 0x14) });
            var fill = new Border { CornerRadius = new CornerRadius(3), HorizontalAlignment = HorizontalAlignment.Left, Background = new LinearGradientBrush(new GradientStopCollection { new(C("#F43F5E"), 0), new(C("#F59E0B"), 0.3), new(C("#14B8A6"), 0.6), new(C("#22C55E"), 1) }, 0) };
            bar.Children.Add(fill);
            bar.SizeChanged += (_, _) => fill.BeginAnimation(FrameworkElement.WidthProperty, new DoubleAnimation(0, bar.ActualWidth * v, TimeSpan.FromMilliseconds(900)) { BeginTime = TimeSpan.FromMilliseconds(400), EasingFunction = new QuinticEase { EasingMode = EasingMode.EaseOut } });
            ds.Add(r, bar);
        }
        dom.Child = ds;
        var next = Glass(16, 0xA0, "#A78BFA", 0x35);
        next.Padding = new Thickness(18);
        next.Margin = new Thickness(8, 0, 0, 0);
        var ns = new StackPanel();
        ns.Add(T("Próximas atividades", 15, "#FFFFFF", FontWeights.Bold), Note("Nenhuma atividade ou revisão agendada. Gere um plano para começar."));
        next.Child = ns;
        System.Windows.Controls.Grid.SetColumn(next, 1);
        two.Add(dom, next);
        s.Children.Add(two);
        Stagger(tiles.Children.Cast<UIElement>().Concat(new UIElement[] { dom, next }).ToArray(), 120, 40);
        return Scroll(s);
    }

    // ---------------- WhatsApp (janela) ----------------

    public static Border WhatsApp(Action close)
    {
        const string g = "#22C55E";
        var conta = Card(g, Ic.User, "Conta", "Conexão direta, sem navegador (fica salva).", out var cb);
        var acc = new Border { CornerRadius = new CornerRadius(12), Background = BA("#22C55E", 0x14), Padding = new Thickness(10), Margin = new Thickness(0, 0, 0, 8) };
        var ad = new StackPanel { Orientation = Orientation.Horizontal };
        var wa = new Border { Width = 38, Height = 38, CornerRadius = new CornerRadius(19), Background = B(g), Child = Glyph(Ic.Wa, Brushes.White, 18, 2), Effect = new DropShadowEffect { Color = C(g), BlurRadius = 12, ShadowDepth = 0 } };
        var at = new StackPanel { Margin = new Thickness(10, 0, 0, 0) };
        at.Add(T("Conectado como +55 85 9---- --87", 12.5, "#FFFFFF", FontWeights.Bold), T("CONECTADO", 10.5, "#4ADE80", FontWeights.Bold, Orbitron));
        ad.Add(wa, at);
        acc.Child = ad;
        cb.Add(acc, Note("WhatsApp ativo e conectado."), Row("Serviço", "Quando desligado, nada do WhatsApp carrega.", Toggle(true, g)), Pill("Desconectar conta", g, true));
        var hoje = Card(g, Ic.Chart, "Hoje", "Desde que a Kira abriu.", out var hb);
        hb.Children.Add(Cols(3, Stat("5", "recebidas", "#86EFAC"), Stat("0", "enviadas", "#86EFAC"), Stat("3", "conversas", "#86EFAC")));
        var modo = Card(g, Ic.Target, "Modo da Kira", "Como ela cuida das mensagens.", out var mb);
        mb.Add(Chips(g, 1, "Silencioso", "Assistente", "Secretária"), Note("Assistente: por voz, a Kira lê, responde e manda mensagens quando você pede. Ela não responde ninguém sozinha."));
        var envio = Card(g, Ic.Send, "Enviar rápido", "Você confirma antes de sair.", out var eb);
        var eg = new System.Windows.Controls.Grid();
        eg.ColumnDefinitions.Add(new ColumnDefinition());
        eg.ColumnDefinitions.Add(new ColumnDefinition());
        var el = new StackPanel { Margin = new Thickness(0, 0, 8, 0) };
        el.Add(Select("Para quem?", g), Chips(g, -1, "Tô chegando", "Já te ligo", "Em reunião, falo depois", "Ok! 👍", "Bom dia!"));
        var er = new StackPanel { Margin = new Thickness(8, 0, 0, 0) };
        er.Add(Field("Mensagem", 118, true), Pill("Preparar envio", g, true));
        ((FrameworkElement)er.Children[1]).Margin = new Thickness(0, 8, 0, 0);
        System.Windows.Controls.Grid.SetColumn(er, 1);
        eg.Add(el, er);
        eb.Children.Add(eg);
        var contatos = Card(g, Ic.User, "Contatos da Kira  1", "Ela entende \"manda pra Mãe\"; a Secretária só responde a eles.", out var kb);
        var ct = new DockPanel();
        var mode = Select("Automático", g);
        mode.Width = 130;
        mode.Margin = new Thickness(0);
        DockPanel.SetDock(mode, Dock.Right);
        var who = new StackPanel { Orientation = Orientation.Horizontal };
        var whoT = new StackPanel { Margin = new Thickness(10, 0, 0, 0) };
        whoT.Add(T("Ana", 12.5, "#FFFFFF", FontWeights.Bold), T("+55 85 9---- --57", 10.5, "#A99BD6"));
        who.Add(Avatar("L", "#16A34A", 32), whoT);
        ct.Add(mode, who);
        kb.Children.Add(new Border { Child = ct, Padding = new Thickness(10), CornerRadius = new CornerRadius(12), Background = BA("#FFFFFF", 0x0A) });
        var grid = new System.Windows.Controls.Grid { Margin = new Thickness(18, 14, 18, 18) };
        grid.ColumnDefinitions.Add(new ColumnDefinition());
        grid.ColumnDefinitions.Add(new ColumnDefinition());
        grid.ColumnDefinitions.Add(new ColumnDefinition());
        grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        grid.RowDefinitions.Add(new RowDefinition());
        void Put(FrameworkElement e, int r, int c, int span = 1) { e.Margin = new Thickness(c == 0 ? 0 : 7, r == 0 ? 0 : 14, c + span >= 3 ? 0 : 7, 0); System.Windows.Controls.Grid.SetRow(e, r); System.Windows.Controls.Grid.SetColumn(e, c); System.Windows.Controls.Grid.SetColumnSpan(e, span); grid.Children.Add(e); }
        Put(conta, 0, 0); Put(hoje, 0, 1); Put(modo, 0, 2); Put(envio, 1, 0, 2); Put(contatos, 1, 2);
        Stagger(new UIElement[] { conta, hoje, modo, envio, contatos }, 260, 60);
        return Chrome(Ic.Wa, "#22C55E", "#16A34A", "WhatsApp", "Contatos, modos e notificações da Kira", close, grid, 980, 630, Toggle(true, g));
    }

    // ---------------- Internet (janela) ----------------

    public static Border Internet(Action close)
    {
        var s = new DockPanel { Margin = new Thickness(16, 10, 16, 16) };
        var nav = new DockPanel { Margin = new Thickness(0, 0, 0, 12) };
        var btns = new StackPanel { Orientation = Orientation.Horizontal };
        foreach (var ic in new[] { Ic.Back, Ic.Fwd, Ic.Reload })
        {
            var b = RoundIcon(ic, "#E9E3FF", 32);
            b.CornerRadius = new CornerRadius(10);
            b.Margin = new Thickness(0, 0, 6, 0);
            btns.Children.Add(b);
        }
        DockPanel.SetDock(btns, Dock.Left);
        nav.Add(btns, Field("Digite um site ou pesquise...", 32));
        DockPanel.SetDock(nav, Dock.Top);
        var page = new Border { CornerRadius = new CornerRadius(14), Background = BA("#05030C", 0xB0), BorderBrush = BA("#22D3EE", 0x30), BorderThickness = new Thickness(1) };
        var center = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, MaxWidth = 720 };
        var h = Title("Para onde vamos?", 22, "#FFFFFF");
        h.HorizontalAlignment = HorizontalAlignment.Center;
        var d = T("Toque num atalho, digite acima ou peça por voz (\"abre o site do Detran\", \"preenche o formulário de contato…\"). Você vê tudo aqui e pode clicar e digitar.", 12.5, "#A99BD6");
        d.TextAlignment = TextAlignment.Center;
        d.Margin = new Thickness(0, 8, 0, 22);
        var tiles = new UniformGrid { Columns = 4 };
        foreach (var (n, c) in new[] { ("Google", "#3B82F6"), ("YouTube", "#EF4444"), ("Gmail", "#F59E0B"), ("G1", "#DC2626"), ("WhatsApp", "#22C55E"), ("ChatGPT", "#10B981"), ("Detran-CE", "#6366F1"), ("Mercado Livre", "#FACC15") })
        {
            var tile = new StackPanel();
            var circle = new Border { Width = 44, Height = 44, CornerRadius = new CornerRadius(14), Background = new LinearGradientBrush(C(c), A(c, 0x80), 45), Child = T(n[..1], 18, "#FFFFFF", FontWeights.Black, Orbitron), HorizontalAlignment = HorizontalAlignment.Center, Effect = new DropShadowEffect { Color = C(c), BlurRadius = 14, ShadowDepth = 0, Opacity = 0.6 } };
            ((TextBlock)circle.Child).HorizontalAlignment = HorizontalAlignment.Center;
            var nm = T(n, 12, "#E9E3FF", FontWeights.SemiBold);
            nm.HorizontalAlignment = HorizontalAlignment.Center;
            nm.Margin = new Thickness(0, 8, 0, 0);
            tile.Add(circle, nm);
            var card = new Border { Child = tile, Margin = new Thickness(6), Padding = new Thickness(10, 14, 10, 12), CornerRadius = new CornerRadius(14), Background = BA("#FFFFFF", 0x08), BorderBrush = BA("#22D3EE", 0x30), BorderThickness = new Thickness(1), Cursor = Cursors.Hand };
            HoverLift(card, "#22D3EE");
            tiles.Children.Add(card);
        }
        center.Add(h, d, tiles);
        page.Child = center;
        s.Children.Add(nav);
        s.Children.Add(page);
        Stagger(tiles.Children.Cast<UIElement>().ToArray(), 300, 40);
        return Chrome(Ic.Globe, "#22D3EE", "#3B82F6", "Internet", "Navegador da Kira", close, s, 1180, 620);
    }

    // ---------------- Música · Vídeos (janela) ----------------

    public static Border Musica(Action close)
    {
        var root = new DockPanel { Margin = new Thickness(14, 12, 14, 14) };
        var player = PlayerBar();
        DockPanel.SetDock(player, Dock.Bottom);
        root.Children.Add(player);
        var lib = Glass(14, 0xA0, "#A78BFA", 0x30);
        lib.Width = 250;
        lib.Padding = new Thickness(14);
        lib.Margin = new Thickness(0, 0, 12, 12);
        var ls = new StackPanel();
        var lh = new DockPanel { Margin = new Thickness(0, 10, 0, 10) };
        var np = Pill("+ Nova playlist", "#A855F7");
        np.Margin = new Thickness(0);
        DockPanel.SetDock(np, Dock.Right);
        lh.Add(np, T("≡ PLAYLISTS", 13, "#FFFFFF", FontWeights.Black));
        var item = new Border { CornerRadius = new CornerRadius(12), Padding = new Thickness(8), BorderThickness = new Thickness(2, 0, 0, 0), BorderBrush = B("#C084FC"), Background = BA("#A855F7", 0x30) };
        var it = new DockPanel();
        var dots = RoundIcon(Ic.Dots, "#E9E3FF", 22);
        DockPanel.SetDock(dots, Dock.Right);
        var cover = new Border { Width = 32, Height = 32, CornerRadius = new CornerRadius(8), Background = new LinearGradientBrush(C("#334155"), C("#0F172A"), 45), Margin = new Thickness(0, 0, 10, 0) };
        var itx = new StackPanel { Orientation = Orientation.Horizontal };
        itx.Add(T("Funk", 12.5, "#FFFFFF", FontWeights.Bold), T("   1 faixas", 10.5, "#A99BD6"));
        it.Add(dots, cover, itx);
        item.Child = it;
        ls.Add(T("Sua biblioteca", 13, "#FFFFFF", FontWeights.Bold), lh, item);
        lib.Child = ls;
        DockPanel.SetDock(lib, Dock.Left);
        root.Children.Add(lib);
        var main = Glass(14, 0x90, "#A855F7", 0x30);
        main.Margin = new Thickness(0, 0, 0, 12);
        main.Padding = new Thickness(18);
        main.Background = new LinearGradientBrush(A("#3B1A6B", 0x99), A("#0B0818", 0xCC), 90);
        var ms = new StackPanel();
        var search = new DockPanel { Margin = new Thickness(0, 0, 0, 14) };
        var bb = Pill("Buscar", "#A855F7");
        bb.Margin = new Thickness(8, 0, 0, 0);
        DockPanel.SetDock(bb, Dock.Right);
        var sf = Field("Buscar música, artista ou álbum...", 36);
        sf.MaxWidth = 460;
        sf.HorizontalAlignment = HorizontalAlignment.Left;
        search.Add(bb, sf);
        bb.HorizontalAlignment = HorizontalAlignment.Left;
        var hero = new Border { CornerRadius = new CornerRadius(16), Padding = new Thickness(16), BorderBrush = BA("#A78BFA", 0x40), BorderThickness = new Thickness(1), Background = new LinearGradientBrush(A("#4C1D95", 0x88), A("#1E1B2E", 0x55), 0) };
        var hd = new StackPanel { Orientation = Orientation.Horizontal };
        var art = new Border { Width = 112, Height = 112, CornerRadius = new CornerRadius(12), Background = new LinearGradientBrush(C("#1F2937"), C("#4B5563"), 45), Child = Glyph(Ic.Music, BA("#FFFFFF", 0x88), 40) };
        var ht = new StackPanel { Margin = new Thickness(18, 4, 0, 0) };
        var play = new Border { CornerRadius = new CornerRadius(18), Background = Brushes.White, Padding = new Thickness(18, 8, 18, 8), Margin = new Thickness(0, 12, 0, 0), HorizontalAlignment = HorizontalAlignment.Left, Cursor = Cursors.Hand, Child = T("▶  Tocar", 14, "#000000", FontWeights.Bold) };
        ht.Add(T("CONTINUE OUVINDO", 10.5, "#C4B5FD", FontWeights.Bold, Orbitron), T("Funk", 26, "#FFFFFF", FontWeights.Black, Orbitron), T("1 faixas · sua playlist", 12, "#C4B5FD"), play);
        hd.Add(art, ht);
        hero.Child = hd;
        var rec = new DockPanel { Margin = new Thickness(0, 18, 0, 0) };
        var rc = T("0 recentes", 11, "#A99BD6");
        DockPanel.SetDock(rc, Dock.Right);
        rec.Add(rc, T("◷  TOCADAS RECENTES", 14, "#FFFFFF", FontWeights.Black));
        var empty = T("Nenhuma música tocada ainda.", 12, "#7F78A0");
        empty.FontStyle = FontStyles.Italic;
        empty.HorizontalAlignment = HorizontalAlignment.Center;
        empty.Margin = new Thickness(0, 40, 0, 0);
        ms.Add(search, hero, rec, empty);
        main.Child = ms;
        root.Children.Add(main);
        Stagger(new UIElement[] { lib, hero, rec, player }, 260, 70);
        return Chrome(Ic.Music, "#A855F7", "#EC4899", "Música · Vídeos", "Suas playlists, sugestões e vídeos", close, root, 1180, 720);
    }

    static Border PlayerBar()
    {
        var g = new System.Windows.Controls.Grid();
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(320) });
        g.ColumnDefinitions.Add(new ColumnDefinition());
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(220) });
        var now = new StackPanel { Orientation = Orientation.Horizontal };
        var cover = new Border { Width = 54, Height = 54, CornerRadius = new CornerRadius(8), Background = new LinearGradientBrush(C("#1E3A8A"), C("#7C3AED"), 45), Child = T("U AZUL", 11, "#FFFFFF", FontWeights.Black) };
        ((TextBlock)cover.Child).HorizontalAlignment = HorizontalAlignment.Center;
        var nt = new StackPanel { Margin = new Thickness(12, 0, 12, 0), VerticalAlignment = VerticalAlignment.Center, MaxWidth = 170 };
        nt.Add(T("Charlie Brown Jr – Céu Azul", 13, "#FFFFFF", FontWeights.Bold), T("Radar Records Oficial · YouTube", 11, "#A99BD6"));
        ((TextBlock)nt.Children[0]).TextTrimming = TextTrimming.CharacterEllipsis;
        ((TextBlock)nt.Children[0]).TextWrapping = TextWrapping.NoWrap;
        now.Add(cover, nt, RoundIcon(Ic.Plus, "#C4B5FD", 30), RoundIcon(Ic.Heart, "#C4B5FD", 30));
        ((FrameworkElement)now.Children[3]).Margin = new Thickness(6, 0, 0, 0);
        var mid = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        var ctrls = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center };
        var playBtn = new Border { Width = 42, Height = 42, CornerRadius = new CornerRadius(21), Background = Brushes.White, Child = Glyph(Ic.Play, Brushes.Black, 16, 2), Margin = new Thickness(12, 0, 12, 0), Cursor = Cursors.Hand, Effect = new DropShadowEffect { Color = Colors.White, BlurRadius = 14, ShadowDepth = 0, Opacity = 0.4 } };
        ((Path)playBtn.Child).Fill = Brushes.Black;
        ctrls.Add(RoundIcon(Ic.Prev, "#E9E3FF", 34), playBtn, RoundIcon(Ic.Next, "#E9E3FF", 34));
        var prog = new DockPanel { Margin = new Thickness(0, 6, 0, 0) };
        var t0 = T("00:00", 10, "#A99BD6");
        var t1 = T("00:00", 10, "#A99BD6");
        DockPanel.SetDock(t0, Dock.Left);
        DockPanel.SetDock(t1, Dock.Right);
        var sl = Slider(0.0, "#A855F7", null);
        sl.Margin = new Thickness(10, 0, 10, 0);
        prog.Add(t0, t1, sl);
        mid.Add(ctrls, prog);
        var vol = new DockPanel { VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(20, 0, 0, 0) };
        var vi = Glyph(Ic.Speaker, B("#C4B5FD"), 14);
        DockPanel.SetDock(vi, Dock.Left);
        var vs = Slider(1.0, "#A855F7", "%");
        ((TextBlock)vs.Children.OfType<TextBlock>().First()).FontSize = 11;
        vol.Add(vi, vs);
        System.Windows.Controls.Grid.SetColumn(mid, 1);
        System.Windows.Controls.Grid.SetColumn(vol, 2);
        g.Add(now, mid, vol);
        return new Border
        {
            Child = g, Height = 88, Padding = new Thickness(14, 10, 14, 8), CornerRadius = new CornerRadius(14), Background = BA("#05030C", 0xD8),
            BorderThickness = new Thickness(0, 1, 0, 0), BorderBrush = new LinearGradientBrush(new GradientStopCollection { new(C("#22D3EE"), 0), new(C("#A855F7"), 0.5), new(A("#A855F7", 0), 1) }, 0),
        };
    }

    // ---------------- Avisos (painel da direita) ----------------

    public static Border Avisos(Action close)
    {
        var s = new StackPanel { Margin = new Thickness(18, 14, 18, 18) };
        var empty = new Border { Height = 66, CornerRadius = new CornerRadius(12), BorderBrush = BA("#A78BFA", 0x45), BorderThickness = new Thickness(1), Background = BA("#A855F7", 0x10), Margin = new Thickness(0, 14, 0, 0) };
        var dash = new Rectangle { RadiusX = 12, RadiusY = 12, Stroke = BA("#A78BFA", 0x66), StrokeDashArray = new DoubleCollection { 4, 3 }, StrokeThickness = 1 };
        var eg = new System.Windows.Controls.Grid();
        var et = T("Nenhum aviso por enquanto.", 12.5, "#C4B5FD");
        et.HorizontalAlignment = HorizontalAlignment.Center;
        eg.Add(dash, et);
        empty.BorderThickness = new Thickness(0);
        empty.Child = eg;
        s.Add(Pill("Limpar avisos", "#A855F7"), empty);
        return Chrome(Ic.Bell, "#A855F7", "#7C3AED", "Avisos", "Caixa de entrada da Kira", close, s, 410, 520);
    }

    // ---------------- Configurações (janela com 8 abas) ----------------

    public static Border Configuracoes(Action close)
    {
        var root = new DockPanel();
        var nav = new StackPanel { Width = 210, Margin = new Thickness(14, 14, 0, 14) };
        var navBorder = new Border { Child = nav, BorderBrush = BA("#A78BFA", 0x22), BorderThickness = new Thickness(0, 0, 1, 0) };
        DockPanel.SetDock(navBorder, Dock.Left);
        root.Children.Add(navBorder);
        var foot = T("As alterações são aplicadas automaticamente.", 11, "#8F86B8");
        foot.HorizontalAlignment = HorizontalAlignment.Center;
        foot.Margin = new Thickness(0, 4, 0, 10);
        DockPanel.SetDock(foot, Dock.Bottom);
        root.Children.Add(foot);
        var content = new ContentControl { Margin = new Thickness(18, 14, 18, 0) };
        root.Children.Add(content);
        var tabs = new (string Name, string Icon, Func<FrameworkElement> Build)[]
        {
            ("Áudio", Ic.Speaker, Api.Live ? AudioLive : Audio), ("Modo econômico", Ic.Leaf, Api.Live ? EconomiaLive : Economia), ("Aparência", Ic.Sun, Settings is null ? Aparencia : AparenciaLive), ("Kira", Ic.Gear, Settings is null ? KiraTab : KiraTabLive),
            ("Personalidade", Ic.Spark, Settings is null ? Personalidade : PersonalidadeLive), ("Memória", Ic.Brain, Api.Live ? MemoriaLive : Memoria), ("Barra rápida", Ic.Strip, QbCfg is null ? BarraRapida : BarraRapidaLive), ("Celular", Ic.Phone, Api.Live ? CelularLive : Celular),
            ("Tela de bloqueio", Ic.Lock, TelaBloqueio),
        };
        var buttons = new List<Border>();
        // 2026-11-26: cada aba com a sua cor (ícone num quadradinho colorido); antes tudo lilás
        var tabColors = new Dictionary<string, string> { ["Áudio"] = "#22D3EE", ["Modo econômico"] = "#34D399", ["Aparência"] = "#F472B6", ["Kira"] = "#A78BFA", ["Personalidade"] = "#FBBF24",
            ["Memória"] = "#60A5FA", ["Barra rápida"] = "#FB923C", ["Celular"] = "#2DD4BF", ["Tela de bloqueio"] = "#F87171" };
        foreach (var (name, icon, build) in tabs)
        {
            var tc = tabColors.GetValueOrDefault(name, "#C4B5FD");
            var row = new StackPanel { Orientation = Orientation.Horizontal };
            var ico = new Border { Width = 26, Height = 26, CornerRadius = new CornerRadius(8), Background = BA(tc, 0x2E), BorderBrush = BA(tc, 0x77), BorderThickness = new Thickness(1), Child = Glyph(icon, B(tc), 14) };
            ((FrameworkElement)ico.Child).HorizontalAlignment = HorizontalAlignment.Center;
            ((FrameworkElement)ico.Child).VerticalAlignment = VerticalAlignment.Center;
            var label = T(name, 12.5, "#E9E3FF", FontWeights.Bold, Orbitron);
            label.VerticalAlignment = VerticalAlignment.Center;
            row.Add(ico, label);
            ((FrameworkElement)row.Children[1]).Margin = new Thickness(10, 0, 0, 0);
            var b = new Border { Child = row, Height = 40, Padding = new Thickness(14, 0, 10, 0), Margin = new Thickness(0, 0, 10, 6), CornerRadius = new CornerRadius(12), Cursor = Cursors.Hand, BorderThickness = new Thickness(1) };
            buttons.Add(b);
            nav.Children.Add(b);
            b.MouseLeftButtonUp += (_, _) => Pick(name);
        }
        void Pick(string name)
        {
            for (var i = 0; i < tabs.Length; i++)
            {
                var on = tabs[i].Name == name;
                var tc = tabColors.GetValueOrDefault(tabs[i].Name, "#A855F7");
                buttons[i].Background = on ? new LinearGradientBrush(A(tc, 0x55), A(tc, 0x08), 0) : Brushes.Transparent;
                buttons[i].BorderBrush = on ? BA(tc, 0x99) : Brushes.Transparent;
            }
            var built = tabs.First(t => t.Name == name).Build();
            var view = built is Microsoft.Web.WebView2.Wpf.WebView2CompositionControl ? built : Scroll(built);
            content.Content = view;
            RouteIn(view);
        }
        Pick("Áudio");
        return Chrome(Ic.Gear, "#A855F7", "#7C3AED", "Configurações", null, close, root, 1100, 660);
    }

    static FrameworkElement Audio()
    {
        var saida = Card("#22D3EE", Ic.Speaker, "Saída de som", "Por onde a voz da Kira toca.", out var a);
        a.Add(Select("Saída padrão do sistema", "#22D3EE"), Pill("Testar som", "#22D3EE"), Note("Toca um aviso curto aqui, no volume da Kira."));
        var voz = Card("#A78BFA", Ic.Bars, "Volume da voz", "Só a voz da Kira; música e vídeos têm o próprio volume.", out var b);
        b.Add(Slider(1.0, "#A78BFA"), Chips("#A78BFA", 2, "Baixo", "Médio", "Alto"), Note("Fica guardado: a Kira volta neste volume quando abrir de novo."));
        var mic = Card("#34D399", Ic.Mic, "Microfone", "O que a Kira usa para ouvir você.", out var c);
        var meter = MicMeter();
        c.Add(Select("Microfone (2- Realtek High Definition)", "#34D399"), meter, Note("Fale algo: a barra mostra o volume que chega na Kira."));
        var rec = Card("#F472B6", Ic.Mic, "Reconhecimento de voz", "Só vozes cadastradas dão comandos.", out var d);
        var who = new DockPanel();
        var n = new Border { CornerRadius = new CornerRadius(10), Padding = new Thickness(8, 2, 8, 2), Background = BA("#F472B6", 0x30), Child = T("364 amostras", 10.5, "#FBCFE8", FontWeights.Bold) };
        DockPanel.SetDock(n, Dock.Right);
        who.Add(n, T(KiraUser.Name, 13, "#FFFFFF", FontWeights.Bold));
        d.Add(new Border { Child = who, Padding = new Thickness(10, 8, 10, 8), CornerRadius = new CornerRadius(10), Background = BA("#FFFFFF", 0x0A), Margin = new Thickness(0, 0, 0, 8) }, Note("Para cadastrar ou treinar de novo, diga: \"Kira, cadastra minha voz, sou o usuário\". A barra enche enquanto você fala."));
        var mus = Card("#FB7185", Ic.Music, "Música e vídeos", "O player e o que acontece quando a Kira fala.", out var e);
        e.Add(Slider(1.0, "#FB7185"), Row("Abaixar quando a Kira fala", "A música volta sozinha quando ela termina.", Toggle(true, "#FB7185")), T("Volume enquanto ela fala", 12.5, "#F3EFFF", FontWeights.SemiBold), Slider(0.15, "#FB7185"));
        var avisos = Card("#FBBF24", Ic.Bell, "Avisos sonoros", "Os bipes de lembrete e de alarme.", out var f);
        var tests = new WrapPanel();
        tests.Add(Pill("Testar lembrete", "#FBBF24"), Pill("Testar alarme", "#FBBF24"));
        f.Add(Slider(1.0, "#FBBF24"), tests, Note("O alarme de verdade toca até você dispensar (no máximo 1 minuto); o teste para em 4 s."));
        return Staggered(Columns(3, saida, voz, mic, rec, mus, avisos));
    }

    /// <summary>
    /// Barra do microfone: o degradê (verde → amarelo → vermelho) vai sendo revelado conforme o volume da sua voz,
    /// lido do microfone de verdade enquanto a aba está aberta (sobe rápido, desce devagar).
    /// </summary>
    static FrameworkElement MicMeter()
    {
        var meter = new System.Windows.Controls.Grid { Height = 8, Margin = new Thickness(0, 2, 0, 6) };
        meter.Children.Add(new Border { CornerRadius = new CornerRadius(4), Background = BA("#FFFFFF", 0x14) });
        var fill = new Border
        {
            CornerRadius = new CornerRadius(4),
            Background = new LinearGradientBrush(new GradientStopCollection { new(C("#22C55E"), 0), new(C("#A3E635"), 0.45), new(C("#FACC15"), 0.7), new(C("#F43F5E"), 1) }, 0),
            Effect = new DropShadowEffect { Color = C("#34D399"), BlurRadius = 8, ShadowDepth = 0, Opacity = 0.6 },
        };
        var clip = new RectangleGeometry(new Rect(0, 0, 0, 8), 4, 4);
        fill.Clip = clip;
        meter.Children.Add(fill);
        MicLevel? mic = null;
        double shown = 0;
        meter.Loaded += (_, _) =>
        {
            mic = new MicLevel();
            mic.Level += v => meter.Dispatcher.BeginInvoke(() =>
            {
                shown = v > shown ? v : shown * 0.85 + v * 0.15;
                clip.Rect = new Rect(0, 0, meter.ActualWidth * shown, 8);
            });
            if (!mic.Start())
                clip.Rect = new Rect(0, 0, 0, 8);
        };
        meter.Unloaded += (_, _) => { mic?.Dispose(); mic = null; };
        return meter;
    }

    static FrameworkElement Staggered(StackPanel grid)
    {
        var cards = grid.Children.OfType<System.Windows.Controls.Grid>().SelectMany(r => r.Children.Cast<UIElement>()).ToArray();
        Stagger(cards, 120, 45);
        return grid;
    }

    static StackPanel Minutes(string label, string value)
    {
        var s = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 8) };
        var f = Field(value, 32);
        f.Width = 64;
        f.Margin = new Thickness(10, 0, 8, 0);
        s.Add(T(label, 12.5, "#F3EFFF"), f, T("minutos", 11.5, "#A99BD6"));
        return s;
    }

    static FrameworkElement Economia()
    {
        var a = Card("#34D399", Ic.Leaf, "Modo econômico e Kira 24/7", "Quando a Kira descansa e como ela acorda.", out var b);
        b.Add(Minutes("Parada na nuvem: trocar para o LiveKit local após", "10"), Note("O LiveKit local não gasta minutos da conta na nuvem."), Row("Trocar sozinha", null, Toggle(true, "#34D399")),
            Label("LiveKit na próxima inicialização"), Chips("#34D399", 1, "Automático (nuvem; se falhar, o local)", "Local (deste PC)", "Nuvem (LiveKit Cloud)"),
            Minutes("Tempo para entrar em standby", "15"), Minutes("Voltar ao econômico depois de acordada, após", "5"));
        var c = Card("#22D3EE", Ic.Mic, "Só responder quando chamada", "Ela ouve tudo, mas só responde a falas com uma palavra de ativação.", out var d);
        d.Add(Row("Ativado", "Por voz: \"Kira, entra no modo economia\" / \"pode conversar normal\".", Toggle(false, "#22D3EE")), Label("Palavras de ativação"), Field("kira", 90, true), Note("Uma expressão por linha. Acordam a Kira e valem para o modo \"só quando chamada\"."));
        var e = Card("#F59E0B", Ic.Gear, "Avançado (técnico)", null, out var f);
        f.Add(Row("Ativar modo econômico", "Liga as regras de tempo acima.", Toggle(true, "#F59E0B")), Row("Standby do Gemini", "Deixa a Kira desligar o Gemini após o tempo de standby (só no LiveKit local).", Toggle(false, "#F59E0B")),
            Label("Tipo de standby"), Chips("#F59E0B", 0, "Simulação (só registra)", "Real (fecha o Gemini)"),
            Row("Permitir standby real", "Trava de segurança: sem ela o standby real nunca acontece.", Toggle(false, "#F59E0B")), Row("Acordar por texto", "Mensagem digitada com palavra de ativação acorda a Kira.", Toggle(true, "#F59E0B")));
        var g = Card("#A855F7", Ic.Power, "Ações", "Standby real fecha o Gemini até a Kira ser acordada por texto.", out var h);
        var w = new WrapPanel();
        w.Add(Pill("ENTRAR EM STANDBY AGORA", "#A855F7"), Pill("ACORDAR GEMINI AGORA", "#A855F7"), Pill("TESTAR PALAVRA (TEXTO)", "#A855F7"), Pill("SALVAR CONFIGURAÇÕES", "#A855F7", true), Pill("RESTAURAR PADRÃO", "#F43F5E"));
        h.Add(w, Note("Configurações carregadas."));
        return Staggered(Columns(2, a, c, e, g));
    }

    static Border PreviewCard(string accent, string icon, string title, string sub, string kind, int sel, params string[] opts)
    {
        var card = Card(accent, icon, title, sub, out var body);
        var (box, show) = Previews.Box(kind, sel);
        body.Add(ChipsHover(accent, sel, show, opts), box);
        return card;
    }

    static FrameworkElement Aparencia()
    {
        var ui = PreviewCard("#A855F7", Ic.Sun, "Interface", "A tela inteira: painéis, menu, relógio, botões, fundo e orbe.", "interface", 1, "Padrão", "Orbe de plasma");
        var orbe = PreviewCard("#C084FC", Ic.Target, "Orbe", "O centro da Kira.", "orbe", 0, "Plasma", "Galáxia", "Nuvem", "Anéis", "Partículas", "Colmeia", "Buraco negro", "Toro");
        var fundo = PreviewCard("#22D3EE", Ic.Globe, "Fundo", "Atrás de tudo.", "fundo", 0, "Via Láctea", "Galáxia", "Grade", "Liso");
        var mini = PreviewCard("#F472B6", Ic.Music, "Mini player", "O cartão da música no canto.", "player", 0, "Neon", "Vidro", "Mínimo");
        var menu = Card("#60A5FA", Ic.Strip, "Menu e chat", "O estilo do menu da lateral e da tela de chat.", out var e);
        var (mbox, mshow) = Previews.Box("menu", 0);
        var (cbox, cshow) = Previews.Box("chat", 0);
        e.Add(Label("Menu"), ChipsHover("#60A5FA", 0, mshow, "Trilho", "Gaveta", "Flutuante"), mbox, Label("Chat"), ChipsHover("#60A5FA", 0, cshow, "Padrão", "Bolhas", "Orbe"), cbox);
        var rel = PreviewCard("#67E8F9", Ic.Clock, "Relógio", "Também por voz: \"Kira, põe o relógio neon\".", "relogio", 1, "Padrão", "Neon", "Vidro", "Mínimo");
        var cor = Card("#A78BFA", Ic.Spark, "Cor e movimento", "Cor do orbe e da grade; animações.", out var g);
        g.Add(Swatches("#A855F7", "#22D3EE", "#EC4899", "#F59E0B"), Row("Pausar o orbe", "Congela o orbe (qualquer estilo).", Toggle(false)), Row("Orbe reage à fala", "Pulsa com a voz da Kira.", Toggle(true)),
            Row("Animação \"acordando\"", "Em volta do orbe quando ela reconecta.", Toggle(true)), Chips("#A78BFA", 0, "1 · Anel girando", "2 · Aurora", "3 · Ondas", "4 · Cometa"));
        var gal = Card("#FBBF24", Ic.Sun, "Ajustes da galáxia", "Um clique nos estilos ou ajuste fino.", out var h);
        h.Add(Chips("#FBBF24", 1, "Calma", "Padrão", "Intensa"), Trait("Velocidade", 0.4, "#FBBF24"), Trait("Brilho parado", 0.54, "#FBBF24"), Trait("Brilho na fala", 0.7, "#FBBF24"),
            Trait("Achatamento", 0.42, "#FBBF24"), Trait("Poeira", 0.72, "#FBBF24"), Pill("Restaurar padrão", "#FBBF24"));
        var anim = Card("#34D399", Ic.Spark, "Animações", "Como os painéis aparecem e somem.", out var i);
        i.Add(Row("Desativar todas as animações", "Painéis, abas e menus aparecem na hora.", Toggle(false, "#34D399")), Label("Os painéis surgem"), Chips("#34D399", 0, "Do orbe", "Subindo", "Deslizando", "Só aparecem"),
            Label("Velocidade"), Chips("#34D399", 3, "Instantâneo", "0,3 s", "0,45 s", "0,65 s", "1 s", "1,5 s", "2 s"), Label("Quadros por segundo"), Chips("#34D399", 0, "Seguro", "60", "100"),
            Note("Seguro é o que esta placa de vídeo aguenta sem fechar a Kira."), Label("Cartões do briefing saem"), Chips("#34D399", 0, "8 s após a fala", "30 s", "Quando eu fechar"), Chips("#34D399", 0, "Animações sempre", "Seguir o Windows", "Sem animações"));
        return Staggered(Columns(3, ui, orbe, fundo, mini, menu, rel, cor, gal, anim));
    }

    /// <summary>Linha compacta: nome à esquerda, controle deslizante à direita (Personalidade e galáxia).</summary>
    static System.Windows.Controls.Grid Trait(string name, double value, string color)
    {
        var g = new System.Windows.Controls.Grid { Margin = new Thickness(0, 0, 0, 2) };
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(112) });
        g.ColumnDefinitions.Add(new ColumnDefinition());
        var t = T(name, 11.5, "#E9E3FF", FontWeights.SemiBold);
        t.TextTrimming = TextTrimming.CharacterEllipsis;
        t.TextWrapping = TextWrapping.NoWrap;
        var sl = Slider(value, color);
        sl.Margin = new Thickness(0);
        foreach (var lbl in sl.Children.OfType<TextBlock>())
        {
            lbl.FontSize = 11.5;
            lbl.MinWidth = 40;
        }
        System.Windows.Controls.Grid.SetColumn(sl, 1);
        g.Children.Add(t);
        g.Children.Add(sl);
        return g;
    }

    static FrameworkElement KiraTab()
    {
        var rec = Card("#22D3EE", Ic.Target, "Recursos", "Ligue só o que você usa.", out var a);
        a.Add(Row("Agenda", "Google Agenda, só leitura.", Toggle(true, "#22D3EE")), Row("E-mail", "Gmail recente, só leitura.", Toggle(true, "#22D3EE")), Row("Saúde", "Dados que você importou.", Toggle(false, "#22D3EE")),
            Row("Música", "Player integrado (ao reabrir).", Toggle(true, "#22D3EE")), Row("Visão de tela", "Olhar a tela (ao reabrir).", Toggle(true, "#22D3EE")));
        var conn = new WrapPanel();
        conn.Add(Pill("Conectar Agenda", "#22D3EE"), Pill("Conectar Gmail", "#22D3EE"));
        a.Children.Add(conn);
        var voz = Card("#FBBF24", Ic.Bell, "Avisos por voz", "Lembretes e alarmes falados.", out var b);
        var times = new System.Windows.Controls.Grid();
        times.ColumnDefinitions.Add(new ColumnDefinition());
        times.ColumnDefinitions.Add(new ColumnDefinition());
        var t1 = new StackPanel { Margin = new Thickness(0, 0, 6, 0) };
        t1.Add(Label("Início do silêncio"), Field("22:00", 34));
        var t2 = new StackPanel { Margin = new Thickness(6, 0, 0, 0) };
        t2.Add(Label("Fim do silêncio"), Field("07:00", 34));
        System.Windows.Controls.Grid.SetColumn(t2, 1);
        times.Add(t1, t2);
        b.Add(Row("Horário de silêncio", "Os avisos esperam e falam depois.", Toggle(true, "#FBBF24")), times, Row("Falar lembretes", "Sem isso, só o sininho.", Toggle(true, "#FBBF24")), Row("Proatividade", "Oferece lembrete de compromissos.", Toggle(true, "#FBBF24")));
        var brief = Card("#34D399", Ic.Bars, "Briefing e notícias", "O que entra no \"bom dia\".", out var c);
        c.Add(Label("Quantas notícias"), Chips("#34D399", 1, "3", "4", "6"), Label("Seções do briefing"), ChipsMulti("#34D399", new[] { 0, 1, 2, 5 }, true, "Clima", "Agenda", "Notícias", "Cotações", "Hoje na história", "Lembretes"),
            Label("Temas das notícias"), ChipsMulti("#34D399", new[] { 0, 1, 2 }, true, "Geral", "Tecnologia", "Games", "Esportes", "Ciência", "Economia"));
        var likes = Card("#F472B6", Ic.Heart, "Interesses", "Sobem nas notícias (ex.: Nvidia).", out var d);
        var add = new DockPanel { Margin = new Thickness(0, 0, 0, 8) };
        var ab = Pill("Adicionar", "#F472B6", true);
        ab.Margin = new Thickness(8, 0, 0, 0);
        DockPanel.SetDock(ab, Dock.Right);
        add.Add(ab, Field("Novo interesse", 34));
        d.Add(add, ChipsMulti("#F472B6", new[] { 0, 1, 2 }, true, "Nvidia ×", "Concursos ×", "Ceará ×"));
        var dest = Card("#60A5FA", Ic.Send, "Avisos", "Para onde a Kira manda recados.", out var e);
        e.Add(Row($"WhatsApp de {KiraUser.Name}", "whatsapp://meu-numero", Pill("Testar", "#60A5FA")), Field("Nome (ex.: Celular)", 34), Field("Endereço (ex.: ntfy://meu-topico)", 34), Pill("Adicionar", "#60A5FA", true));
        ((FrameworkElement)e.Children[1]).Margin = new Thickness(0, 0, 0, 8);
        ((FrameworkElement)e.Children[2]).Margin = new Thickness(0, 0, 0, 8);
        var sis = Card("#38BDF8", Ic.Chart, "Sistema", "Como a Kira está agora.", out var f);
        foreach (var (k, v, ok) in new[] { ("Sessão", "parada", false), ("LiveKit", "local", true), ("WhatsApp", "conectado", true), ("Navegador", "pronto", true), ("Memória", "sincronizada", true) })
        {
            var r = new DockPanel { Margin = new Thickness(0, 0, 0, 6) };
            var st = new StackPanel { Orientation = Orientation.Horizontal };
            st.Add(new Ellipse { Width = 7, Height = 7, Fill = B(ok ? "#34D399" : "#F59E0B"), Margin = new Thickness(0, 0, 6, 0) }, T(v, 12, ok ? "#86EFAC" : "#FCD34D", FontWeights.SemiBold));
            DockPanel.SetDock(st, Dock.Right);
            r.Add(st, T(k, 12.5, "#E9E3FF"));
            f.Children.Add(r);
        }
        var at = Card("#A78BFA", Ic.Strip, "Atalhos", "Valem com a Kira minimizada.", out var g);
        g.Add(Row("Tela", "Liga/desliga a visão.", Pill("Definir", "#A78BFA")), Row("Microfone", "Liga ou desliga.", Pill("Definir", "#A78BFA")), Label("Modo do microfone"), Chips("#A78BFA", 0, "Apertar liga/desliga", "Segurar para falar"));
        return Staggered(Columns(3, rec, voz, brief, likes, at));
    }

    static FrameworkElement Personalidade()
    {
        var pre = Card("#F472B6", Ic.Spark, "Personalidade", "Aplicada imediatamente às respostas reais. Só muda pelos seus controles.", out var a);
        a.Children.Add(Chips("#F472B6", 0, "Padrão", "Bruta", "Carinhosa", "Sarcástica", "Profissional", "Personalizada"));
        var groups = new (string Name, string Color, string[] Traits)[]
        {
            ("Comportamento e temperamento", "#FB7185", new[] { "Grosseria", "Brutalidade", "Ignorância teatral", "Impaciência", "Teimosia", "Provocações", "Deboche" }),
            ("Humor", "#FBBF24", new[] { "Sarcasmo", "Ironia", "Humor ácido", "Palavrões", "Espontaneidade" }),
            ("Afetividade", "#F472B6", new[] { "Carinho", "Meiguice", "Sensibilidade", "Ciúmes simulados", "Elogios", "Bajulação", "Intimidade" }),
            ("Comunicação", "#22D3EE", new[] { "Formalidade", "Paciência", "Proatividade", "Intensidade das intervenções" }),
        };
        var cards = new List<UIElement> { pre };
        var rnd = new Random(7);
        foreach (var (name, color, traits) in groups)
        {
            var card = Card(color, Ic.Spark, name, null, out var body);
            foreach (var t in traits)
                body.Children.Add(Trait(t, rnd.Next(2, 9) / 10.0, color));
            cards.Add(card);
        }
        var s = new StackPanel();
        s.Children.Add(pre);
        pre.Margin = new Thickness(0, 0, 0, 14);
        s.Children.Add(Columns(2, cards.Skip(1).ToArray()));
        Stagger(cards.ToArray(), 120, 50);
        return s;
    }

    static FrameworkElement Memoria()
    {
        var prefs = Card("#A78BFA", Ic.Brain, "O que a Kira sabe de você", "Preferências salvas. Edite ou esqueça.", out var a);
        foreach (var p in new[] { "Quando pedir série na TV, usar a Netflix.", $"Chamar {KiraUser.Name} de \"chefe\".", "Mensagens do Instagram vão para o seu WhatsApp." })
        {
            var r = new DockPanel { Margin = new Thickness(0, 0, 0, 6) };
            var x = RoundIcon(Ic.Close, "#FDA4AF", 24);
            DockPanel.SetDock(x, Dock.Right);
            r.Add(x, T(p, 12, "#E9E3FF"));
            a.Children.Add(new Border { Child = r, Padding = new Thickness(10, 7, 8, 7), CornerRadius = new CornerRadius(10), Background = BA("#FFFFFF", 0x0A), Margin = new Thickness(0, 0, 0, 6) });
        }
        var teach = Card("#F472B6", Ic.Spark, "Ensinar uma preferência", null, out var b);
        b.Add(Field("Ensine algo: \"quando eu pedir série na TV, use a Netflix\"", 70, true), Pill("Guardar", "#F472B6", true));
        ((FrameworkElement)b.Children[1]).Margin = new Thickness(0, 8, 0, 0);
        var proc = Card("#22D3EE", Ic.Target, "Procedimentos aprendidos", "Estratégias que deram certo/errado.", out var c);
        c.Children.Add(Note("Ainda não há procedimentos confirmados."));
        var pad = Card("#34D399", Ic.Chart, "Padrões observados", "Resumo de acertos e falhas confirmados.", out var d);
        d.Children.Add(Note("Ainda não há padrões confirmados."));
        var exp = Card("#FBBF24", Ic.Clock, "Experiências recentes", "O que foi tentado e com qual evidência.", out var e);
        e.Children.Add(Note("Nenhuma experiência registrada ainda."));
        var ctl = Card("#A855F7", Ic.Gear, "Controle do aprendizado", null, out var f);
        var ret = new DockPanel { Margin = new Thickness(0, 4, 0, 0) };
        var sv = Pill("Salvar retenção", "#A855F7");
        sv.Margin = new Thickness(8, 0, 0, 0);
        DockPanel.SetDock(sv, Dock.Right);
        ret.Add(sv, Field("30", 34));
        f.Add(Row("Aprendizado automático", null, Toggle(true)), Row("Registrar resultados das ferramentas", null, Toggle(true)), Label("Guardar experiências por (dias)"), ret);
        return Staggered(Columns(3, prefs, teach, ctl, proc, pad, exp));
    }

    static FrameworkElement BarraRapida()
    {
        var main = Card("#A26BFF", Ic.Strip, "Barra rápida", "A faixa fina na borda da tela, com atalhos e um painel que abre pela setinha.", out var a);
        a.Add(Row("Mostrar a barra rápida", "Também pelo ícone perto do relógio.", Toggle(true, "#A26BFF")), Row("Abrir junto com a Kira", null, Toggle(true, "#A26BFF")), Row("Iniciar a Kira com o Windows", null, Toggle(true, "#A26BFF")),
            Label("Atalho de teclado para abrir o painel"), Chips("#A26BFF", 1, "Nenhum", "Ctrl+Alt+K", "Ctrl+Espaço", "Win+Alt+K", "Ctrl+Shift+Q"), Label("Aba que abre primeiro"), Chips("#A26BFF", 0, "Conversa", "Lembretes", "Casa", "Música", "WhatsApp"));
        var look = Card("#F472B6", Ic.Sun, "Aparência", "Tamanho, cor e o que aparece na faixa.", out var b);
        b.Add(Label("Tamanho"), Chips("#F472B6", 1, "Pequena", "Média", "Grande"), Label("Cor do neon"), Swatches("#A26BFF", "#4FD6FF", "#FF4FD8", "#4FFF8A", "#FFB84F", "#FF4F6D"),
            Row("Anel arco-íris nos botões ligados", "Desligado: o anel fica na cor do neon.", Toggle(true, "#F472B6")), Row("Mostrar a raposa", "É por ela que você arrasta a barra.", Toggle(true, "#F472B6")),
            Row("Raposa mostra a voz da Kira", "Verde ouvindo, laranja pensando, azul falando.", Toggle(true, "#F472B6")), Row("Número de lembretes de hoje", "Bolinha vermelha na raposa.", Toggle(true, "#F472B6")),
            Row("Relógio na faixa", null, Toggle(false, "#F472B6")), Row("Música tocando na faixa", "Nome da música ao lado da setinha.", Toggle(false, "#F472B6")));
        var btn = Card("#60A5FA", Ic.Target, "Botões e abas", "O que fica na faixa (até 6) e o que aparece no menu do painel.", out var c);
        c.Add(Label("Botões da faixa"), Note("No máximo 6 botões."), ChipsMulti("#60A5FA", new[] { 0, 1, 2, 9 }, true, "Microfone", "Compartilhar tela", "Webcam", "Tocar/pausar música", "Mudo do PC", "Animações", "Legenda", "TV da sala", "Área de trabalho", "Bloquear o PC", "Olho de Deus"),
            Label("Abas do painel"), ChipsMulti("#60A5FA", new[] { 0, 1, 2, 3, 4, 5, 6, 7, 8 }, true, "Conversa", "Lembretes", "Casa", "Música", "WhatsApp", "Instagram", "Janelas", "Olho de Deus", "Ajustes"));
        var pos = Card("#34D399", Ic.Move, "Posição", "Onde a faixa fica. Também dá para segurar a raposa e arrastar.", out var d);
        d.Add(Label("Borda da tela"), Chips("#34D399", 0, "Em cima", "Embaixo", "Esquerda", "Direita"), Label("Lugar na borda"), Chips("#34D399", 1, "Início", "Meio"), Label("Monitor"), Select("Principal", "#34D399"), Label("Tamanho padrão do painel"), Chips("#34D399", 1, "Pequeno", "Médio", "Grande"));
        var beh = Card("#FBBF24", Ic.Gear, "Comportamento", "Como a barra abre, fecha e some.", out var e);
        e.Add(Label("Esconder sozinha"), Chips("#FBBF24", 0, "Nunca", "3 s", "5 s", "10 s"), Note("Vira um fio fino na borda; passe o mouse no fio e ela volta."), Row("Abrir o painel ao passar o mouse na raposa", "Sem precisar clicar na setinha.", Toggle(false, "#FBBF24")),
            Row("Fechar o painel ao clicar fora", null, Toggle(true, "#FBBF24")), Row("Sumir em tela cheia", "Jogo, vídeo ou apresentação em tela cheia.", Toggle(true, "#FBBF24")), Row("Ficar por cima da janela da Kira", "Desligado: com a Kira na frente, a barra fica por baixo.", Toggle(true, "#FBBF24")));
        var apps = Card("#A78BFA", Ic.Square, "Sobrepor programas", "Desmarcado: quando esse programa estiver na frente, a barra fica por baixo dele.", out var f);
        foreach (var (p, on) in new[] { ("Visual Studio Code", true), ("Opera", true), ("Explorador de Arquivos", true), ("Radial Menu", false) })
            f.Children.Add(Row(p, null, Toggle(on, "#A78BFA")));
        f.Children.Add(Note("A lista mostra os programas abertos agora; os desmarcados ficam guardados."));
        return Staggered(Columns(3, main, look, btn, pos, beh, apps));
    }

    static FrameworkElement Celular()
    {
        var acc = Card("#22D3EE", Ic.Phone, "Acesso pelo celular", "A Kira inteira no celular, com senha.", out var a);
        a.Add(Row("Ligado", "Com a senha certa, a Kira abre no celular.", Toggle(true, "#22D3EE")), Row("Rede de casa", "Também pelo mesmo Wi-Fi, sem Tailscale (sem microfone).", Toggle(true, "#22D3EE")),
            Row("Link público", "Pelos dados móveis, sem o app do Tailscale (com senha).", Toggle(false, "#22D3EE")), Field("Nova senha", 34), Pill("Salvar senha", "#22D3EE", true), Pill("Sair de todos os aparelhos", "#F43F5E"));
        ((FrameworkElement)a.Children[3]).Margin = new Thickness(0, 4, 0, 8);
        var link = Card("#A855F7", Ic.Globe, "Seu link", "Abra no celular e entre com a senha.", out var b);
        var l = new Border { CornerRadius = new CornerRadius(10), Background = BA("#05030C", 0x99), Padding = new Thickness(12, 9, 12, 9), Child = T("https://meu-pc.tailnet:8443", 12.5, "#C4B5FD", FontWeights.SemiBold, new FontFamily("Consolas")), Margin = new Thickness(0, 0, 0, 8) };
        b.Add(l, Pill("Copiar link", "#A855F7"));
        var perf = Card("#F472B6", Ic.User, "Perfis", "Até 3, cada um com a sua senha. O seu vê tudo; os outros só conversam.", out var c);
        var me = new DockPanel();
        var tag = new Border { CornerRadius = new CornerRadius(10), Padding = new Thickness(8, 2, 8, 2), Background = BA("#F472B6", 0x30), Child = T("dono", 10.5, "#FBCFE8", FontWeights.Bold) };
        DockPanel.SetDock(tag, Dock.Right);
        var who = new StackPanel { Orientation = Orientation.Horizontal };
        who.Add(Avatar(KiraUser.Name[..1], "#7C3AED", 30), T("  " + KiraUser.Name, 13, "#FFFFFF", FontWeights.Bold));
        me.Add(tag, who);
        c.Add(new Border { Child = me, Padding = new Thickness(10, 8, 10, 8), CornerRadius = new CornerRadius(10), Background = BA("#FFFFFF", 0x0A), Margin = new Thickness(0, 0, 0, 8) }, Pill("Adicionar", "#F472B6"));
        return Staggered(Columns(3, acc, link, perf));
    }
}
