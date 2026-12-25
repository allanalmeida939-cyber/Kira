using System.Windows.Media.Imaging;
using System.IO;
using System.Net.Http;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Threading;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Widgets da tela principal (2026-11-22), os mesmos da web (deskWidgets.js): botão direito no vazio → "Adicionar
/// widget". Monitor do PC, Meu Instagram, Instagram vigiado, Casa, Próximos lembretes e Clima. Arrastáveis, lembram
/// lugar/estilo (%LOCALAPPDATA%\KiraWpf\widgets.json). O mesmo menu tem "Mostrar transcrição" quando ela está escondida.
/// </summary>
public partial class MainWindow
{
    private sealed record DeskItem(string Id, string Kind)
    {
        public double X { get; set; }
        public double Y { get; set; }
        public string City { get; set; } = "São Paulo";
        public string Contact { get; set; } = "";  // widget "Conversa do WhatsApp"
        public bool Solto { get; set; }
        public int Style { get; set; }  // 1 Vidro, 2 Neon, 3 Cor, 4 Solto (0 = antigo: usa Solto)
    }

    private static readonly (string Kind, string Title)[] DeskKinds =
    {
        // 2026-12-20: widgets no estilo Overview (DeskOverview.cs); "Monitor do PC" virou processador/placa/memória/internet/armazenamento
        ("cpu", "Processador"), ("gpu", "Placa de vídeo"), ("ram", "Memória"), ("rede", "Internet"), ("disco", "Armazenamento"),
        ("hoje", "Hoje"), ("kira", "Kira"), ("celular", "Celular"),
        ("instagram_meu", "Meu Instagram"), ("instagram", "Instagram vigiado"),
        ("casa", "Casa inteligente"), ("lembretes", "Próximos lembretes"), ("clima", "Clima"),
        ("relogio", "Relógio grande"), ("musica", "Tocando agora"), ("noticias", "Notícias"), ("cotacoes", "Cotações"),
        ("jogos", "Jogos de hoje"), ("historia", "Hoje na história"), ("lua", "Lua"),
        ("whatsapp", "WhatsApp (resumo)"), ("whatsapp_conversa", "Conversa do WhatsApp"),
    };

    static string DeskTitle(DeskItem w) => w.Kind switch
    {
        "clima" => $"Clima · {w.City}",
        "whatsapp_conversa" => w.Contact.Length > 0 ? $"WhatsApp · {w.Contact}" : "Conversa do WhatsApp",
        _ => DeskKinds.FirstOrDefault(k => k.Kind == w.Kind).Title ?? w.Kind,
    };

    private static readonly string DeskFile = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "widgets.json");
    private List<DeskItem> _desk = new();
    private readonly Dictionary<string, (Border Node, DispatcherTimer Timer)> _deskLive = new();
    private Popup? _homeMenu;

    private static readonly Dictionary<int, string> WeatherText = new()
    {
        [0] = "Céu limpo", [1] = "Poucas nuvens", [2] = "Parcialmente nublado", [3] = "Nublado", [45] = "Neblina", [48] = "Neblina", [51] = "Garoa", [53] = "Garoa",
        [55] = "Garoa", [61] = "Chuva fraca", [63] = "Chuva", [65] = "Chuva forte", [80] = "Pancadas", [81] = "Pancadas", [82] = "Temporal", [95] = "Trovoada", [96] = "Trovoada", [99] = "Trovoada",
    };

    private void StartDesk()
    {
        FloatPanels.Init(Root);
        try
        {
            if (File.Exists(DeskFile))
                _desk = JsonSerializer.Deserialize<List<DeskItem>>(File.ReadAllText(DeskFile)) ?? new();
        }
        catch (Exception)
        {
            _desk = new();
        }
        foreach (var w in _desk) MountDesk(w);
        Views.WaReload = () => Dispatcher.Invoke(() => OpenSideCard("WhatsApp"));
        // 2026-11-26: "Fixar conversa na tela" (aba WhatsApp) cria o widget da conversa no meio da tela
        Views.WaPinHook = contact => Dispatcher.Invoke(() =>
        {
            var at = new Point(FreeLayer.ActualWidth * 0.5, FreeLayer.ActualHeight * 0.45);
            AddDesk("whatsapp_conversa", at, 1, contact);
        });
        if (HomeLayer.Background is null) HomeLayer.Background = Brushes.Transparent;  // o "vazio" também recebe o clique
        HomeLayer.MouseRightButtonUp += HomeRightClick;
    }

    private void SaveDesk()
    {
        try
        {
            Directory.CreateDirectory(System.IO.Path.GetDirectoryName(DeskFile)!);
            File.WriteAllText(DeskFile, JsonSerializer.Serialize(_desk));
        }
        catch (Exception)
        {
        }
    }

    private void HomeRightClick(object sender, MouseButtonEventArgs e)
    {
        if (e.Handled) return;
        // só no "vazio" (céu/orb), não em cima de transcrição, dock, cartões ou widgets
        for (var d = e.OriginalSource as DependencyObject; d is not null; d = VisualTreeHelper.GetParent(d))
            if (d == Transcript || d == Dock || d == SideCards || (d is FrameworkElement fe && fe.Tag as string == "desk"))
                return;
        var at = Mouse.GetPosition(FreeLayer);
        var items = new List<(string? Label, Action? Run)>();
        if (Transcript.Visibility != Visibility.Visible) items.Add(("Mostrar transcrição", ShowTranscriptBack));
        // Olho de Deus NÃO fica aqui: ele só abre pedindo à Kira
        var sub = DeskKinds.Select(k => { var kind = k.Kind; return ((string?)("+ " + k.Title), (Action?)(() => AddDesk(kind, at, DefaultStyle(kind)))); }).ToList();
        // passar o mouse num widget da lista mostra a prévia dele ao lado, com os modelos em páginas (◀ ▶)
        FrameworkElement? Preview(int i)
        {
            var (kind, _) = DeskKinds[i];
            var demo = new DeskItem("previa", kind);
            return DeskPager(demo, DefaultStyle(kind), "Adicionar este", st => { _homeMenu!.IsOpen = false; AddDesk(kind, at, st); });
        }
        ShowMenu(items, null, ("Adicionar widget", sub), Preview);
        e.Handled = true;
    }

    [System.Runtime.InteropServices.StructLayout(System.Runtime.InteropServices.LayoutKind.Sequential)] private struct CurPt { public int X, Y; }
    [System.Runtime.InteropServices.DllImport("user32.dll")] private static extern bool GetCursorPos(out CurPt p);

    private void ShowMenu(List<(string? Label, Action? Run)> items, string? title = null, (string Label, List<(string?, Action?)> Items)? submenu = null, Func<int, FrameworkElement?>? previewFor = null)
    {
        _homeMenu ??= new Popup { StaysOpen = false, AllowsTransparency = true, PopupAnimation = PopupAnimation.Fade };
        // 2026-11-22: abre exatamente onde foi o clique (MousePoint às vezes usava uma posição velha do mouse)
        _homeMenu.IsOpen = false;
        // 2026-11-22: posição relativa à própria janela (Absolute/MousePoint caíam no meio da tela)
        var mp = Mouse.GetPosition(Root);
        try { System.IO.File.AppendAllText(System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "menu.log"), $"{DateTime.Now:T} mp={mp} root={Root.ActualWidth}x{Root.ActualHeight}" + Environment.NewLine); } catch (Exception) { }
        _homeMenu.PlacementTarget = Root;
        _homeMenu.Placement = PlacementMode.Relative;
        _homeMenu.HorizontalOffset = mp.X;
        _homeMenu.VerticalOffset = mp.Y;
        var list = new StackPanel();
        Border? subBox = null;
        FrameworkElement? extraBox = null;
        foreach (var (label, run) in items)
        {
            if (label is null)
            {
                if (title is not null) list.Children.Add(new TextBlock { Text = title.ToUpperInvariant(), FontSize = 10, Foreground = Hex("#A597C4"), Margin = new Thickness(10, 6, 10, 4) });
                continue;
            }
            var b = new Border { Padding = new Thickness(10, 7, 10, 7), CornerRadius = new CornerRadius(8), Cursor = Cursors.Hand, Background = Brushes.Transparent, Child = new TextBlock { Text = label, FontSize = 13, Foreground = Hex("#EFE7FF") } };
            b.MouseEnter += (_, _) => b.Background = BA("#A855F7", 0x30);
            b.MouseLeave += (_, _) => b.Background = Brushes.Transparent;
            b.MouseLeftButtonUp += (_, _) => { _homeMenu.IsOpen = false; run?.Invoke(); };
            b.MouseEnter += (_, _) => { if (subBox is not null) subBox.Visibility = Visibility.Hidden; };
            list.Children.Add(b);
        }
        Border Box(UIElement child) => new()
        {
            MinWidth = 210, Padding = new Thickness(6), CornerRadius = new CornerRadius(12), Background = BA("#120A26", 0xFA), BorderBrush = BA("#C084FC", 0x59), BorderThickness = new Thickness(1),
            Effect = new DropShadowEffect { BlurRadius = 24, ShadowDepth = 6, Opacity = 0.5 }, Child = child, VerticalAlignment = VerticalAlignment.Top,
        };
        var row = new StackPanel { Orientation = Orientation.Horizontal };
        if (submenu is { } sm)
        {
            // "Adicionar widget  >": passar o mouse abre a lista ao lado (na mesma janelinha, então o clique não se perde)
            var subList = new StackPanel();
            var pagerBox = new ContentControl { Margin = new Thickness(6, 0, 0, 0), VerticalAlignment = VerticalAlignment.Top, Visibility = Visibility.Hidden, Width = 340 };
            extraBox = pagerBox;
            var index = -1;
            foreach (var (label, run) in sm.Items)
            {
                var myIndex = ++index;
                var sb = new Border { Padding = new Thickness(10, 7, 10, 7), CornerRadius = new CornerRadius(8), Cursor = Cursors.Hand, Background = Brushes.Transparent, Child = new TextBlock { Text = label, FontSize = 13, Foreground = Hex("#EFE7FF") } };
                sb.MouseEnter += (_, _) =>
                {
                    sb.Background = BA("#A855F7", 0x30);
                    if (previewFor?.Invoke(myIndex) is { } pv) { pagerBox.Content = pv; pagerBox.Visibility = Visibility.Visible; }
                };
                sb.MouseLeave += (_, _) => sb.Background = Brushes.Transparent;
                sb.MouseLeftButtonUp += (_, _) => { _homeMenu.IsOpen = false; run?.Invoke(); };
                subList.Children.Add(sb);
            }
            // 2026-12-20: com os widgets novos a lista ficou alta: rola por dentro (o menu não pula mais para baixo)
            var box2 = Box(new ScrollViewer { Content = subList, MaxHeight = Math.Min(430, Math.Max(200, Root.ActualHeight - 120)), VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
            box2.Margin = new Thickness(4, 0, 0, 0);
            box2.Visibility = Visibility.Hidden;  // Hidden (não Collapsed): o tamanho já conta na hora de abrir e o menu não pula de lugar
            subBox = box2;
            var head = new DockPanel();
            var arrow = new TextBlock { Text = "›", FontSize = 15, Foreground = Hex("#C084FC"), Margin = new Thickness(18, -2, 0, 0) };
            DockPanel.SetDock(arrow, System.Windows.Controls.Dock.Right);
            head.Children.Add(arrow);
            head.Children.Add(new TextBlock { Text = sm.Label, FontSize = 13, Foreground = Hex("#EFE7FF") });
            var opener = new Border { Padding = new Thickness(10, 7, 10, 7), CornerRadius = new CornerRadius(8), Background = Brushes.Transparent, Child = head };
            opener.MouseEnter += (_, _) => { opener.Background = BA("#A855F7", 0x30); box2.Visibility = Visibility.Visible; };
            opener.MouseLeave += (_, _) => opener.Background = Brushes.Transparent;
            list.Children.Add(opener);
        }
        row.Children.Add(Box(list));
        if (subBox is not null) row.Children.Add(subBox);
        if (extraBox is not null && previewFor is not null) row.Children.Add(extraBox);
        // perto da borda direita/de baixo: o menu abre virado para dentro, mas o item principal fica no ponto do clique
        row.Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
        var size = row.DesiredSize;
        var W = Root.ActualWidth;
        var H = Root.ActualHeight;
        if (mp.X + size.Width > W && row.Children.Count > 1)
        {
            var kids = row.Children.Cast<UIElement>().ToList();
            row.Children.Clear();
            for (var i = kids.Count - 1; i >= 0; i--) row.Children.Add(kids[i]);
            var first = (FrameworkElement)kids[0];
            first.Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
            _homeMenu.HorizontalOffset = Math.Max(0, mp.X - size.Width);
        }
        if (mp.Y + size.Height > H)
        {
            // perto de baixo: tudo alinhado por baixo e o menu cresce para cima a partir do clique
            foreach (FrameworkElement k in row.Children) k.VerticalAlignment = VerticalAlignment.Bottom;
            var mainH = ((FrameworkElement)row.Children.Cast<UIElement>().First(c => c.Visibility == Visibility.Visible)).DesiredSize.Height;
            _homeMenu.VerticalOffset = Math.Max(0, mp.Y + mainH - size.Height);
        }
        else _homeMenu.VerticalOffset = mp.Y;
        _homeMenu.Child = row;
        _homeMenu.IsOpen = true;
    }

    private void AddDesk(string kind, Point at, int style = 1, string contact = "")
    {
        var w = new DeskItem(kind + "-" + Guid.NewGuid().ToString("N")[..6], kind)
        {
            Style = style,
            Contact = contact,
            X = at.X / Math.Max(1, FreeLayer.ActualWidth) * 100,
            Y = at.Y / Math.Max(1, FreeLayer.ActualHeight) * 100,
        };
        _desk.Add(w);
        SaveDesk();
        MountDesk(w);
        // 2026-11-22: nasce centrado no ponto do clique (só encosta para dentro se não couber na tela)
        Dispatcher.BeginInvoke(() =>
        {
            if (!_deskLive.TryGetValue(w.Id, out var live)) return;
            var node = live.Node;
            node.UpdateLayout();
            var W = Math.Max(1, FreeLayer.ActualWidth);
            var H = Math.Max(1, FreeLayer.ActualHeight);
            var left = Math.Clamp(at.X - node.ActualWidth / 2, 0, Math.Max(0, W - node.ActualWidth));
            var top = Math.Clamp(at.Y - 18, 0, Math.Max(0, H - node.ActualHeight));
            Canvas.SetLeft(node, left);
            Canvas.SetTop(node, top);
            w.X = left / W * 100;
            w.Y = top / H * 100;
            SaveDesk();
        }, System.Windows.Threading.DispatcherPriority.Loaded);
    }

    private void RemoveDesk(string id)
    {
        if (_deskLive.Remove(id, out var live))
        {
            live.Timer.Stop();
            FreeLayer.Children.Remove(live.Node);
        }
        _desk.RemoveAll(x => x.Id == id);
        SaveDesk();
    }

    // ---------------- 2026-11-22: 4 modelos para cada widget ----------------
    // 1 Vidro (barra de cor e ícone), 2 Neon (contorno brilhante na cor do widget), 3 Cor (cartão colorido),
    // 4 Solto (sem caixa, só o conteúdo com brilho). Notícias, relógio e clima também mudam o conteúdo em cada modelo.
    private static readonly Dictionary<string, (string Icon, string Color)> DeskLook = new()
    {
        ["pc"] = ("💻", "#34D399"), ["instagram_meu"] = ("📸", "#F472B6"), ["instagram"] = ("👁", "#E879F9"), ["casa"] = ("🏠", "#22D3EE"),
        ["lembretes"] = ("⏰", "#F472B6"), ["clima"] = ("☀️", "#FBBF24"), ["relogio"] = ("🕒", "#C084FC"), ["musica"] = ("🎵", "#22D3EE"),
        ["noticias"] = ("📰", "#A78BFA"), ["cotacoes"] = ("💹", "#4ADE80"), ["jogos"] = ("⚽", "#38BDF8"), ["historia"] = ("📜", "#FBBF24"), ["lua"] = ("🌙", "#C4B5FD"),
    };

    private static readonly string[] DeskStyleNames = { "Vidro", "Neon", "Cor", "Solto" };

    /// <summary>Monta a moldura do widget no modelo pedido. Devolve o cartão, o cabeçalho (arrastar) e o corpo.</summary>
    private (Border Node, DockPanel Head, StackPanel Body, StackPanel HeadRight) BuildDeskFrame(DeskItem w, int style)
    {
        if (style == 5 || OverviewOnly.Contains(w.Kind)) return BuildOverviewFrame(w);
        var (icon, color) = DeskLook.GetValueOrDefault(w.Kind, ("✦", "#C084FC"));
        var title = DeskTitle(w);
        var body = new StackPanel();
        body.Children.Add(Small("Carregando…"));
        var head = new DockPanel { Margin = new Thickness(0, 0, 0, 8), Background = Brushes.Transparent, Cursor = Cursors.SizeAll };
        var right = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
        DockPanel.SetDock(right, System.Windows.Controls.Dock.Right);
        head.Children.Add(right);
        if (style != 4)
        {
            var tile = new Border
            {
                Width = 22, Height = 22, CornerRadius = new CornerRadius(7), Margin = new Thickness(0, 0, 8, 0),
                Background = style == 3 ? BA("#FFFFFF", 0x30) : new LinearGradientBrush(K.A(color, 0xEE), K.A(color, 0x55), 45),
                Child = new TextBlock { Text = icon, FontSize = 11.5, FontFamily = new FontFamily("Segoe UI Emoji"), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center },
            };
            head.Children.Add(tile);
        }
        head.Children.Add(new TextBlock { Text = title.ToUpperInvariant(), FontFamily = K.Orbitron, FontSize = 9.5, FontWeight = FontWeights.SemiBold, Foreground = Hex(style == 3 ? "#FFFFFF" : style == 2 ? color : "#C9BEEA"), VerticalAlignment = VerticalAlignment.Center });
        var col = new StackPanel();
        col.Children.Add(head);
        col.Children.Add(body);
        var node = new Border { Width = 250, Tag = "desk", Child = col, Padding = new Thickness(13, 11, 13, 13), CornerRadius = new CornerRadius(16) };
        switch (style)
        {
            case 2:  // Neon
                node.Background = BA("#06040E", 0xEE);
                node.BorderBrush = Hex(color);
                node.BorderThickness = new Thickness(1.4);
                node.Effect = new DropShadowEffect { Color = K.C(color), BlurRadius = 22, ShadowDepth = 0, Opacity = 0.7 };
                break;
            case 3:  // Cor
                node.Background = new LinearGradientBrush(K.A(color, 0xD8), K.A("#2A1650", 0xF0), 135);
                node.BorderBrush = BA("#FFFFFF", 0x30);
                node.BorderThickness = new Thickness(1);
                node.Effect = new DropShadowEffect { BlurRadius = 24, ShadowDepth = 6, Opacity = 0.45 };
                break;
            case 4:  // Solto
                node.Background = Brushes.Transparent;
                node.BorderThickness = new Thickness(0);
                node.Effect = new DropShadowEffect { Color = K.C(color), BlurRadius = 14, ShadowDepth = 0, Opacity = 0.55 };
                break;
            default:  // Vidro
                node.Background = new LinearGradientBrush(K.A("#1B1035", 0xE8), K.A("#0A0716", 0xF0), 90);
                node.BorderBrush = BA("#C084FC", 0x40);
                node.BorderThickness = new Thickness(1);
                node.Effect = new DropShadowEffect { BlurRadius = 22, ShadowDepth = 6, Opacity = 0.4 };
                var bar = new Border { Height = 2.5, CornerRadius = new CornerRadius(2), Margin = new Thickness(-1, -10, -1, 8), Background = new LinearGradientBrush(new GradientStopCollection { new(K.A(color, 0), 0), new(K.C(color), 0.5), new(K.A(color, 0), 1) }, 0) };
                col.Children.Insert(0, bar);
                break;
        }
        return (node, head, body, right);
    }

    private void MountDesk(DeskItem w)
    {
        var style = OverviewOnly.Contains(w.Kind) ? 5 : Math.Clamp(w.Style == 0 ? (w.Solto ? 4 : 1) : w.Style, 1, OverviewToo.Contains(w.Kind) ? 5 : 4);
        var (node, head, body, right) = BuildDeskFrame(w, style);
        var title = DeskTitle(w);
        // ao passar o mouse: setinha dos modelos (abre a prévia dos 4 ao lado) e o X
        var models = new TextBlock { Text = "▾", FontSize = 14, Padding = new Thickness(6, 0, 4, 2), Background = Brushes.Transparent, Foreground = Hex("#C9BEEA"), Cursor = Cursors.Hand, Opacity = 0, ToolTip = "Outros modelos" };
        var x = new TextBlock { Text = "✕", FontSize = 13, Padding = new Thickness(6, 0, 0, 4), Background = Brushes.Transparent, Foreground = Hex("#C9BEEA"), Cursor = Cursors.Hand, Opacity = 0, ToolTip = "Remover" };
        right.Children.Add(models);
        right.Children.Add(x);
        node.MouseEnter += (_, _) => { x.Opacity = 1; models.Opacity = 1; };
        node.MouseLeave += (_, _) => { x.Opacity = 0; models.Opacity = 0; };
        x.MouseLeftButtonDown += (_, e) => { e.Handled = true; RemoveDesk(w.Id); };
        // abre no SOLTAR do clique (abrir no apertar fazia o próprio clique fechar a janelinha na hora)
        models.MouseLeftButtonDown += (_, e) => e.Handled = true;
        models.MouseLeftButtonUp += (_, e) => { e.Handled = true; ShowDeskModels(w, node); };
        node.MouseRightButtonUp += (_, e) =>
        {
            e.Handled = true;
            var items = new List<(string? Label, Action? Run)> { (null, null), ("Outros modelos…", () => ShowDeskModels(w, node)) };
            if (w.Kind == "clima")
                items.Add(("Trocar cidade", () => AskCity(w)));
            items.Add(("Remover", () => RemoveDesk(w.Id)));
            ShowMenu(items, title);
        };
        Loaded += (_, _) => PlaceDesk(node, w);
        FreeLayer.Children.Add(node);
        PlaceDesk(node, w);
        DeskDrag(node, head, w);

        var timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(w.Kind switch { "pc" or "cpu" or "gpu" or "ram" or "rede" => 2, "kira" => 10, "celular" => 15, "hoje" => 30, "disco" => 60, "relogio" => 1, "musica" => 5, "cotacoes" => 60, "jogos" => 60, "noticias" => 600, "lembretes" => 30, "casa" => 60, "instagram" => 60, "instagram_meu" => 120, _ => 900 }) };
        var normal = timer.Interval;
        async void Tick()
        {
            try { await FillDesk(w, body, style); } catch (Exception) { body.Children.Clear(); body.Children.Add(Small("Kira fora do ar.")); }
            // falhou (Kira ainda abrindo, internet): tenta de novo em 30 s em vez de esperar o intervalo inteiro
            var failed = body.Children.OfType<TextBlock>().Any(t => t.Text.Contains("indispon") || t.Text.Contains("fora do ar"));
            timer.Interval = failed ? TimeSpan.FromSeconds(30) : normal;
        }
        timer.Tick += (_, _) => Tick();
        timer.Start();
        Tick();
        _deskLive[w.Id] = (node, timer);
    }

    /// <summary>Setinha do widget: a prévia paginada (◀ ▶) ao lado dele; "Usar este" troca o modelo.</summary>
    private void ShowDeskModels(DeskItem w, Border node)
    {
        var current = OverviewOnly.Contains(w.Kind) ? 5 : Math.Clamp(w.Style == 0 ? (w.Solto ? 4 : 1) : w.Style, 1, OverviewToo.Contains(w.Kind) ? 5 : 4);
        var pop = new Popup { PlacementTarget = node, Placement = PlacementMode.Right, HorizontalOffset = 10, StaysOpen = false, AllowsTransparency = true, PopupAnimation = PopupAnimation.Fade };
        pop.Child = DeskPager(w, current, "Usar este modelo", st => { pop.IsOpen = false; w.Style = st; w.Solto = false; SaveDesk(); RemountDesk(w); });
        pop.IsOpen = true;
    }

    private void RemountDesk(DeskItem w)
    {
        if (_deskLive.Remove(w.Id, out var live)) { live.Timer.Stop(); FreeLayer.Children.Remove(live.Node); }
        MountDesk(w);
    }

    private void PlaceDesk(Border node, DeskItem w)
    {
        Canvas.SetLeft(node, FreeLayer.ActualWidth * w.X / 100);
        Canvas.SetTop(node, FreeLayer.ActualHeight * w.Y / 100);
    }

    private void DeskDrag(Border node, FrameworkElement head, DeskItem w)
    {
        Point? start = null;
        double ox = 0, oy = 0;
        head.MouseLeftButtonDown += (_, e) => { if (e.Handled || e.OriginalSource is TextBlock { Text: "✕" }) return; start = e.GetPosition(FreeLayer); ox = Canvas.GetLeft(node); oy = Canvas.GetTop(node); head.CaptureMouse(); e.Handled = true; };
        head.MouseMove += (_, e) =>
        {
            if (start is not Point s) return;
            var p = e.GetPosition(FreeLayer);
            Canvas.SetLeft(node, Math.Clamp(ox + p.X - s.X, 0, FreeLayer.ActualWidth - 60));
            Canvas.SetTop(node, Math.Clamp(oy + p.Y - s.Y, 0, FreeLayer.ActualHeight - 40));
        };
        head.MouseLeftButtonUp += (_, _) =>
        {
            if (start is null) return;
            start = null;
            head.ReleaseMouseCapture();
            w.X = Canvas.GetLeft(node) / Math.Max(1, FreeLayer.ActualWidth) * 100;
            w.Y = Canvas.GetTop(node) / Math.Max(1, FreeLayer.ActualHeight) * 100;
            SaveDesk();
        };
    }

    private void AskCity(DeskItem w)
    {
        var box = new TextBox { Text = w.City, Width = 180, Style = (Style)FindResource("FieldBox"), Height = 34 };
        var ok = new Button { Content = "OK", Style = (Style)FindResource("RowButton"), Height = 34, Padding = new Thickness(12, 0, 12, 0), Margin = new Thickness(6, 0, 0, 0) };
        var row = new StackPanel { Orientation = Orientation.Horizontal, Children = { box, ok } };
        var pop = new Popup { Placement = PlacementMode.MousePoint, StaysOpen = false, AllowsTransparency = true, Child = new Border { Padding = new Thickness(10), CornerRadius = new CornerRadius(12), Background = BA("#120A26", 0xFA), BorderBrush = BA("#C084FC", 0x59), BorderThickness = new Thickness(1), Child = row } };
        void Done() { pop.IsOpen = false; if (box.Text.Trim().Length > 0) { w.City = box.Text.Trim(); SaveDesk(); RemountDesk(w); } }
        ok.Click += (_, _) => Done();
        box.KeyDown += (_, e) => { if (e.Key == Key.Enter) Done(); };
        pop.IsOpen = true;
        box.Focus();
    }

    private static TextBlock Small(string text, string color = "#A597C4", double size = 11) => new() { Text = text, FontSize = size, Foreground = Hex(color), TextWrapping = TextWrapping.Wrap };

    private static FrameworkElement Bar(string label, double v)
    {
        var color = v >= 85 ? "#F87171" : v >= 70 ? "#FBBF24" : "#72DDF7";
        var g = new Grid { Margin = new Thickness(0, 3, 0, 3) };
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(44) });
        g.ColumnDefinitions.Add(new ColumnDefinition());
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(42) });
        var track = new Grid { Height = 5, VerticalAlignment = VerticalAlignment.Center };
        track.Children.Add(new Border { CornerRadius = new CornerRadius(3), Background = BA("#FFFFFF", 0x1A) });
        var fill = new Border { CornerRadius = new CornerRadius(3), Background = Hex(color), HorizontalAlignment = HorizontalAlignment.Left };
        track.Children.Add(fill);
        track.SizeChanged += (_, _) => fill.Width = track.ActualWidth * Math.Clamp(v / 100, 0, 1);
        var l = Small(label);
        var n = new TextBlock { Text = $"{v:0}%", FontWeight = FontWeights.SemiBold, Foreground = Hex("#EFE7FF"), TextAlignment = TextAlignment.Right, FontSize = 12 };
        Grid.SetColumn(track, 1);
        Grid.SetColumn(n, 2);
        g.Children.Add(l);
        g.Children.Add(track);
        g.Children.Add(n);
        return g;
    }

    private static FrameworkElement Big(params (string Value, string Label, string Color)[] items)
    {
        var w = new WrapPanel { Margin = new Thickness(0, 0, 0, 6) };
        foreach (var (v, l, c) in items)
        {
            var s = new StackPanel { Margin = new Thickness(0, 0, 14, 4) };
            s.Children.Add(new TextBlock { Text = v, FontSize = 20, FontWeight = FontWeights.SemiBold, Foreground = Hex(c) });
            s.Children.Add(Small(l.ToUpperInvariant(), "#A597C4", 9.5));
            w.Children.Add(s);
        }
        return w;
    }

    private static FrameworkElement ListLine(string text, string? sub = null, string color = "#4ADE80")
    {
        var s = new StackPanel();
        s.Children.Add(new TextBlock { Text = text, FontSize = 12, Foreground = Hex("#EFE7FF"), TextWrapping = TextWrapping.Wrap });
        if (sub is not null) s.Children.Add(Small(sub, "#A597C4", 10));
        return new Border { BorderBrush = Hex(color), BorderThickness = new Thickness(2, 0, 0, 0), Padding = new Thickness(7, 0, 0, 0), Margin = new Thickness(0, 0, 0, 5), Child = s };
    }

    private static Border Chip(string text, Action click)
    {
        var b = new Border { Padding = new Thickness(10, 3, 10, 3), CornerRadius = new CornerRadius(999), Background = BA("#72DDF7", 0x1F), BorderBrush = BA("#72DDF7", 0x59), BorderThickness = new Thickness(1), Cursor = Cursors.Hand, Margin = new Thickness(0, 0, 5, 0), Child = new TextBlock { Text = text, FontSize = 12, Foreground = Hex("#EFE7FF") } };
        b.MouseEnter += (_, _) => b.Background = BA("#72DDF7", 0x40);
        b.MouseLeave += (_, _) => b.Background = BA("#72DDF7", 0x1F);
        b.MouseLeftButtonUp += (_, e) => { e.Handled = true; click(); };
        return b;
    }

    private static string Ago(double t)
    {
        if (t <= 0) return "—";
        var m = (DateTimeOffset.UtcNow.ToUnixTimeSeconds() - t) / 60;
        return m < 1 ? "agora" : m < 60 ? $"há {m:0} min" : $"há {m / 60:0} h";
    }

    private async Task FillDesk(DeskItem w, StackPanel body, int style = 1)
    {
        if (style == 5 || OverviewOnly.Contains(w.Kind)) { await FillOverview(w, body); return; }
        var items = new List<UIElement>();
        switch (w.Kind)
        {
            case "pc":
            {
                var p = await Api.Get("/api/ui/system-stats");
                if (p is null) { items.Add(Small("Kira fora do ar.")); break; }
                double cpu = p.At("cpu_percent").Num(), ram = p.At("ram_percent").Num(), disk = p.At("disk", "percent").Num();
                if (style == 2) { items.Add(Big(($"{cpu:0}%", "CPU", "#34D399"), ($"{ram:0}%", "RAM", "#38BDF8"), ($"{disk:0}%", "disco", disk >= 85 ? "#F87171" : "#FBBF24"))); break; }
                if (style == 3) { var rings = new WrapPanel(); rings.Children.Add(Ring("CPU", cpu, "#34D399")); rings.Children.Add(Ring("RAM", ram, "#38BDF8")); rings.Children.Add(Ring("disco", disk, disk >= 85 ? "#F87171" : "#FBBF24")); items.Add(rings); break; }
                if (style == 4) { items.Add(new TextBlock { Text = $"CPU {cpu:0}%  ·  RAM {ram:0}%  ·  disco {disk:0}%", FontSize = 13, FontWeight = FontWeights.SemiBold, Foreground = Hex("#EFE7FF") }); break; }
                items.Add(Bar("CPU", p.At("cpu_percent").Num()));
                items.Add(Bar("RAM", p.At("ram_percent").Num()));
                if (p.At("disk", "percent") is JsonElement dk && dk.ValueKind == JsonValueKind.Number) items.Add(Bar("Disco", p.At("disk", "percent").Num()));
                if (p.At("gpu", "percent") is JsonElement gp && gp.ValueKind == JsonValueKind.Number) items.Add(Bar("GPU", p.At("gpu", "percent").Num()));
                break;
            }
            case "instagram":
            {
                var j = await Api.Get("/api/instagram/painel");
                var p = j.At("perfis").Items().Select(x => (JsonElement?)x).FirstOrDefault();
                if (p is null) { items.Add(Small("Nenhum perfil sendo vigiado.")); break; }
                items.Add(Big((p.At("totais", "followers").Str("—"), "seguidores", "#EFE7FF"), (p.At("totais", "following").Str("—"), "seguindo", "#EFE7FF")));
                var evs = p.At("eventos").Items().Take(3).ToList();
                foreach (var e in evs) items.Add(ListLine(((JsonElement?)e).At("txt").Str().Replace("@" + p.At("perfil").Str(), "o perfil").TrimEnd('.'), Ago(((JsonElement?)e).At("t").Num())));
                if (evs.Count == 0) items.Add(Small("Nenhuma novidade ainda."));
                items.Add(Small("olhou " + Ago(p.At("checked").Num())));
                break;
            }
            case "instagram_meu":
            {
                var m = await Api.Get("/api/instagram/meu");
                if (!m.At("ok").Bool()) { items.Add(Small(m.At("erro").Str("Indisponível agora."))); break; }
                var novos = m.At("novos").Items().ToList();
                var perdidos = m.At("perdidos").Items().ToList();
                items.Add(Big((m.At("totais", "followers").Str("—"), "seguidores", "#EFE7FF"), (m.At("totais", "following").Str("—"), "seguindo", "#EFE7FF"), ("+" + novos.Count, "ganhou", "#4ADE80"), ("−" + perdidos.Count, "perdeu", "#F87171")));
                foreach (var u in novos.Take(2)) items.Add(ListLine("@" + u.GetString() + " começou a te seguir"));
                foreach (var u in perdidos.Take(2)) items.Add(ListLine("@" + u.GetString() + " deixou de te seguir", null, "#F87171"));
                items.Add(Small($"{m.At("nao_seguem").Items().Count()} não seguem de volta"));
                break;
            }
            case "casa":
            {
                var j = await Api.Get("/api/casa/dispositivos");
                var mine = j.At("meus").Items().Where(d => ((JsonElement?)d).At("control").Str().Length > 0).Take(3).ToList();
                if (mine.Count == 0) { items.Add(Small("Nenhum aparelho controlável ainda. Adicione na aba Casa.")); break; }
                var msg = Small("");
                foreach (var dv in mine)
                {
                    var d = (JsonElement?)dv;
                    var ip = d.At("ip").Str();
                    var row = new StackPanel { Margin = new Thickness(0, 0, 0, 8) };
                    row.Children.Add(new TextBlock { Text = d.At("label").Str(d.At("nome").Str(ip)), FontWeight = FontWeights.SemiBold, Foreground = Hex("#EFE7FF"), Margin = new Thickness(0, 0, 0, 5) });
                    var btns = new WrapPanel();
                    async void Cmd(string a) { var r = await Api.Send("/api/casa/comando", new { ip, acao = a }); msg.Text = r.At("ok").Bool() ? "Feito." : r.At("message").Str("Não respondeu."); }
                    if (d.At("control").Str() == "lgtv") { btns.Children.Add(Chip("−", () => Cmd("diminuir"))); btns.Children.Add(Chip("+", () => Cmd("aumentar"))); }
                    btns.Children.Add(Chip("❚❚", () => Cmd("pausar")));
                    btns.Children.Add(Chip("▶", () => Cmd("tocar")));
                    if (d.At("control").Str() == "lgtv") btns.Children.Add(Chip("⏻", () => Cmd("energia")));
                    row.Children.Add(btns);
                    items.Add(row);
                }
                items.Add(msg);
                break;
            }
            case "lembretes":
            {
                var j = await Api.Get("/api/reminders");
                var next = j.At("items").Items().Where(r => ((JsonElement?)r).At("status").Str() == "scheduled").OrderBy(r => ((JsonElement?)r).At("due_at").Str()).Take(3).ToList();
                foreach (var r in next)
                {
                    var x = (JsonElement?)r;
                    var when = DateTime.TryParse(x.At("due_at").Str(), out var dt) ? dt.ToString("ddd HH:mm") : "";
                    items.Add(ListLine(x.At("text").Str(), when));
                }
                if (next.Count == 0) items.Add(Small("Nada agendado."));
                items.Add(new WrapPanel { Margin = new Thickness(0, 6, 0, 0), Children = { Chip("+ Novo", () => Navigate("Lembretes")) } });
                break;
            }
            case "clima":
            {
                var j = await Api.Get("/api/ui/widgets/weather?city=" + Uri.EscapeDataString(w.City));
                var c = j.At("current");
                if (c is null) { items.Add(Small("Clima indisponível agora.")); break; }
                var temp = c.At("temperature_2m").Num();
                var desc = WeatherText.GetValueOrDefault((int)c.At("weather_code").Num(), "");
                if (style == 4) { items.Add(new TextBlock { Text = $"{temp:0}°  {desc}", FontSize = 22, FontWeight = FontWeights.SemiBold, Foreground = Hex("#FFFFFF") }); break; }
                if (style == 2)
                {
                    items.Add(new TextBlock { Text = $"{temp:0}°", FontSize = 56, FontWeight = FontWeights.Bold, Foreground = Hex("#FBBF24"), Effect = new DropShadowEffect { Color = C("#FBBF24"), BlurRadius = 18, ShadowDepth = 0, Opacity = 0.6 } });
                    items.Add(new TextBlock { Text = desc, FontSize = 15, FontWeight = FontWeights.SemiBold, Foreground = Hex("#FFFFFF") });
                    items.Add(Small($"sensação {c.At("apparent_temperature").Num():0}° · umidade {c.At("relative_humidity_2m").Num():0}%", "#C4B5FD", 11));
                    break;
                }
                if (style == 3)
                {
                    var dw = j.At("daily");
                    var tt = dw.At("time").Items().ToList();
                    var mx = dw.At("temperature_2m_max").Items().ToList();
                    var mn = dw.At("temperature_2m_min").Items().ToList();
                    for (var i = 0; i < Math.Min(6, tt.Count); i++)
                    {
                        var row = new DockPanel { Margin = new Thickness(0, 2, 0, 2) };
                        var dayName = i == 0 ? "hoje" : DateTime.TryParse(tt[i].GetString(), out var dd2) ? dd2.ToString("dddd").Split('-')[0] : "";
                        var tv = new TextBlock { Text = $"{mx[i].GetDouble():0}° / {mn[i].GetDouble():0}°", Foreground = Hex("#EFE7FF"), FontWeight = FontWeights.SemiBold, FontSize = 12 };
                        DockPanel.SetDock(tv, System.Windows.Controls.Dock.Right);
                        row.Children.Add(tv);
                        row.Children.Add(Small(dayName, "#C4B5FD", 12));
                        items.Add(row);
                    }
                    break;
                }
                var top = new StackPanel { Orientation = Orientation.Horizontal };
                top.Children.Add(new TextBlock { Text = $"{c.At("temperature_2m").Num():0}°", FontSize = 30, FontWeight = FontWeights.SemiBold, Foreground = Hex("#EFE7FF"), Margin = new Thickness(0, 0, 10, 0) });
                var info = new StackPanel { VerticalAlignment = VerticalAlignment.Center, MaxWidth = 150 };
                info.Children.Add(new TextBlock { Text = WeatherText.GetValueOrDefault((int)c.At("weather_code").Num(), ""), FontWeight = FontWeights.SemiBold, Foreground = Hex("#EFE7FF") });
                info.Children.Add(Small($"{j.At("city").Str(w.City)} · sensação {c.At("apparent_temperature").Num():0}° · umidade {c.At("relative_humidity_2m").Num():0}%", "#A597C4", 10));
                top.Children.Add(info);
                items.Add(top);
                var d = j.At("daily");
                var times = d.At("time").Items().ToList();
                var max = d.At("temperature_2m_max").Items().ToList();
                var min = d.At("temperature_2m_min").Items().ToList();
                var days = new UniformGrid { Columns = 3, Margin = new Thickness(0, 8, 0, 0) };
                for (var i = 1; i < Math.Min(4, times.Count); i++)
                {
                    var s = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center };
                    var day = DateTime.TryParse(times[i].GetString(), out var dd) ? dd.ToString("ddd").TrimEnd('.') : "";
                    s.Children.Add(Small(day, "#A597C4", 10));
                    s.Children.Add(new TextBlock { Text = $"{max[i].GetDouble():0}° ", FontWeight = FontWeights.SemiBold, Foreground = Hex("#EFE7FF"), HorizontalAlignment = HorizontalAlignment.Center, Inlines = { new System.Windows.Documents.Run($"{min[i].GetDouble():0}°") { Foreground = Hex("#A597C4"), FontSize = 10 } } });
                    days.Children.Add(s);
                }
                items.Add(days);
                break;
            }
            case "relogio":
            {
                var now = DateTime.Now;
                if (style == 3) { items.Add(AnalogClock(now)); items.Add(new TextBlock { Text = now.ToString("dddd, d 'de' MMMM"), Foreground = Hex("#C4B5FD"), FontSize = 11.5, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 6, 0, 0) }); break; }
                if (style == 4)
                {
                    items.Add(new TextBlock { Text = now.ToString("dddd").ToUpperInvariant(), FontFamily = K.Orbitron, FontSize = 13, Foreground = Hex("#F472B6") });
                    items.Add(new TextBlock { Text = now.ToString("dd"), FontFamily = K.Orbitron, FontSize = 54, FontWeight = FontWeights.Bold, Foreground = Hex("#FFFFFF") });
                    items.Add(Small(now.ToString("MMMM 'de' yyyy · HH:mm"), "#C4B5FD", 12));
                    break;
                }
                var clock = new TextBlock { Text = now.ToString("HH:mm"), FontFamily = K.Orbitron, FontSize = style == 4 ? 52 : style == 2 ? 44 : 40, FontWeight = FontWeights.Bold, Foreground = Hex("#F0ABFC"), Effect = new DropShadowEffect { Color = C("#E879F9"), BlurRadius = 18, ShadowDepth = 0, Opacity = 0.7 } };
                clock.Inlines.Add(new System.Windows.Documents.Run(now.ToString(":ss")) { FontSize = 18, Foreground = Hex("#A597C4") });
                items.Add(clock);
                items.Add(Small(now.ToString("dddd, d 'de' MMMM"), "#C4B5FD", 12));
                break;
            }
            case "musica":
            {
                // 2026-11-26: o player é o da WPF (KiraPlayer)
                var tr = KiraPlayer.Current;
                var playing = KiraPlayer.Playing && tr is not null;
                items.Add(new TextBlock { Text = tr is not null ? "♫  " + tr.Title : "Nada tocando", FontSize = 13.5, FontWeight = FontWeights.SemiBold, Foreground = Hex(tr is not null ? "#EFE7FF" : "#A597C4"), TextWrapping = TextWrapping.Wrap });
                items.Add(Small(tr is not null ? tr.Channel : "Peça uma música à Kira"));
                var ctl = new WrapPanel { Margin = new Thickness(0, 8, 0, 0) };
                ctl.Children.Add(Chip("⏮", KiraPlayer.Previous));
                ctl.Children.Add(Chip(playing ? "❚❚" : "▶", KiraPlayer.Toggle));
                ctl.Children.Add(Chip("⏭", KiraPlayer.Next));
                items.Add(ctl);
                break;
            }
            case "whatsapp":
            {
                var ov = (await Api.Get("/api/whatsapp/overview")).At("data");
                if (!ov.At("enabled").Bool(true) || !ov.At("connected").Bool())
                {
                    items.Add(Small("WhatsApp desconectado", "#F87171", 12));
                    break;
                }
                items.Add(Big((ov.At("today", "received").Str("0"), "recebidas", "#86EFAC"), (ov.At("today", "sent").Str("0"), "enviadas", "#EFE7FF"), (ov.At("today", "chats").Str("0"), "conversas", "#67E8F9")));
                var modo = ov.At("mode").Str("assistant") switch { "secretary" => "Secretária", "silent" => "Silenciosa", _ => "Assistente" };
                items.Add(Small($"Modo: {modo} · {ov.At("secretary", "replied_today").Str("0")} respostas da Secretária hoje", "#A597C4", 10.5));
                foreach (var c in ov.At("recent").Items().Take(style == 3 ? 6 : 4))
                {
                    var e = (JsonElement?)c;
                    var who = e.At("contact").Str("?");
                    var last = e.At("mensagens").Items().LastOrDefault();
                    var text = ((JsonElement?)last).At("texto").Str("");
                    var n = e.At("received_today").Str("0");
                    var line = ListLine($"{who}{(n != "0" ? $"  ({n})" : "")}", text.Length > 46 ? text[..46] + "…" : text, "#22C55E");
                    if (line is Border lb) { lb.Cursor = Cursors.Hand; lb.MouseLeftButtonUp += (_, ev) => { ev.Handled = true; Views.ShowWaChat(who, "#22C55E"); }; }
                    items.Add(line);
                }
                break;
            }
            case "whatsapp_conversa":
            {
                var ov = (await Api.Get("/api/whatsapp/overview" + (w.Contact.Length > 0 ? "?contact=" + Uri.EscapeDataString(w.Contact) : ""))).At("data");
                if (w.Contact.Length == 0)
                {
                    // sem conversa escolhida: escolhe aqui
                    items.Add(Small("Escolha a conversa:", "#A597C4", 11));
                    var pick = new WrapPanel();
                    foreach (var c in ov.At("recent").Items().Take(10))
                    {
                        var who = ((JsonElement?)c).At("contact").Str();
                        var chip = Chip(who, () => { w.Contact = who; SaveDesk(); _ = FillDesk(w, body, style); });
                        chip.Margin = new Thickness(0, 0, 5, 5);
                        pick.Children.Add(chip);
                    }
                    items.Add(pick);
                    break;
                }
                var entry = ov.At("recent").Items().Select(e => (JsonElement?)e).FirstOrDefault(e => e.At("contact").Str() == w.Contact);
                var msgs = entry.At("mensagens").Items().ToList();
                if (msgs.Count == 0) items.Add(Small("Sem mensagens nos últimos 7 dias.", "#A597C4", 11));
                foreach (var m in msgs.Skip(Math.Max(0, msgs.Count - (style == 3 ? 8 : 6))))
                {
                    var mx = (JsonElement?)m;
                    var me = mx.At("eu").Bool();
                    var bubble = new StackPanel();
                    var midia = mx.At("midia");
                    if (midia.At("tipo").Str() == "foto")
                    {
                        try
                        {
                            var bmp = new BitmapImage();
                            bmp.BeginInit();
                            bmp.UriSource = new Uri(KiraLink.BaseUrl + midia.At("url").Str());
                            bmp.DecodePixelWidth = 260;
                            bmp.CacheOption = BitmapCacheOption.OnLoad;
                            bmp.EndInit();
                            bubble.Children.Add(new Image { Source = bmp, MaxWidth = 150, MaxHeight = 130, Stretch = Stretch.Uniform, HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(0, 0, 0, 3) });
                        }
                        catch (Exception) { }
                    }
                    bubble.Children.Add(new TextBlock { Text = mx.At("texto").Str(), FontSize = 12, Foreground = Hex("#FFFFFF"), TextWrapping = TextWrapping.Wrap, MaxWidth = 220 });
                    bubble.Children.Add(Small($"{mx.At("dia").Str()} {mx.At("hora").Str()}", "#A7F3D0", 9));
                    items.Add(new Border { Child = bubble, Padding = new Thickness(8, 4, 8, 4), Margin = new Thickness(me ? 26 : 0, 0, me ? 0 : 26, 4), CornerRadius = new CornerRadius(10), Background = me ? BA("#22C55E", 0x40) : BA("#FFFFFF", 0x14), HorizontalAlignment = me ? HorizontalAlignment.Right : HorizontalAlignment.Left });
                }
                var acts = new WrapPanel { Margin = new Thickness(0, 6, 0, 0) };
                acts.Children.Add(Chip("Abrir conversa", () => Views.ShowWaChat(w.Contact, "#22C55E")));
                acts.Children.Add(Chip("Trocar", () => { w.Contact = ""; SaveDesk(); _ = FillDesk(w, body, style); }));
                items.Add(acts);
                break;
            }
            case "noticias":
            {
                var j = await Api.Get("/api/ui/widgets/news");
                var list = j.At("items").Items().Take(style == 3 ? 5 : 4).ToList();
                for (var i = 0; i < list.Count; i++)
                {
                    var x = (JsonElement?)list[i];
                    var t = x.At("title").Str();
                    var src = x.At("source").Str();
                    switch (style)
                    {
                        case 2:  // manchete: a primeira grande, as outras pequenas
                            if (i == 0) { items.Add(new TextBlock { Text = t, FontSize = 15, FontWeight = FontWeights.Bold, Foreground = Hex("#FFFFFF"), TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 2) }); items.Add(Small(src, "#A78BFA", 10)); items.Add(new Border { Height = 1, Background = BA("#FFFFFF", 0x18), Margin = new Thickness(0, 8, 0, 8) }); }
                            else if (i < 3) items.Add(ListLine(t, null, "#A78BFA"));
                            break;
                        case 3 when x.At("image").Str().Length > 0:  // com fotos: miniatura + título
                        {
                            var card = new DockPanel { Margin = new Thickness(0, 0, 0, 7) };
                            var pic = new Border { Width = 64, Height = 44, CornerRadius = new CornerRadius(7), Margin = new Thickness(0, 0, 8, 0), ClipToBounds = true, Background = BA("#FFFFFF", 0x10) };
                            if (WebImage(x.At("image").Str(), 160) is { } im) pic.Background = new ImageBrush(im) { Stretch = Stretch.UniformToFill };
                            DockPanel.SetDock(pic, System.Windows.Controls.Dock.Left);
                            card.Children.Add(pic);
                            card.Children.Add(new TextBlock { Text = t, FontSize = 11.5, Foreground = Hex("#FFFFFF"), TextWrapping = TextWrapping.Wrap, MaxHeight = 46 });
                            items.Add(card);
                            break;
                        }
                        case 4 when i == 0:  // destaque: a primeira com a foto grande e o título por cima
                        {
                            var hero = new Grid { Height = 150, ClipToBounds = true };
                            var bgImg = new Border { CornerRadius = new CornerRadius(10), Background = BA("#A78BFA", 0x30) };
                            if (WebImage(x.At("image").Str(), 480) is { } im2) bgImg.Background = new ImageBrush(im2) { Stretch = Stretch.UniformToFill };
                            hero.Children.Add(bgImg);
                            hero.Children.Add(new Border { CornerRadius = new CornerRadius(10), Background = new LinearGradientBrush(A("#000000", 0x00), A("#000000", 0xDD), 90) });
                            var cap = new StackPanel { VerticalAlignment = VerticalAlignment.Bottom, Margin = new Thickness(10) };
                            cap.Children.Add(new TextBlock { Text = t, FontSize = 13.5, FontWeight = FontWeights.Bold, Foreground = Brushes.White, TextWrapping = TextWrapping.Wrap });
                            cap.Children.Add(Small(src, "#E9D5FF", 10));
                            hero.Children.Add(cap);
                            items.Add(hero);
                            break;
                        }
                        case 4:
                            if (i < 3) items.Add(ListLine(t, null, "#A78BFA").Also(l => l.Margin = new Thickness(0, i == 1 ? 8 : 0, 0, 4)));
                            break;
                        case 3:  // sem foto: numerado
                            var row = new DockPanel { Margin = new Thickness(0, 2, 0, 4) };
                            var num = new TextBlock { Text = (i + 1).ToString(), FontFamily = K.Orbitron, FontSize = 16, FontWeight = FontWeights.Bold, Foreground = Hex("#FFFFFF"), Width = 22, VerticalAlignment = VerticalAlignment.Top };
                            row.Children.Add(num);
                            row.Children.Add(new TextBlock { Text = t, FontSize = 12, Foreground = Hex("#FFFFFF"), TextWrapping = TextWrapping.Wrap });
                            items.Add(row);
                            break;
                        default:
                            items.Add(ListLine(t, src, "#C084FC"));
                            break;
                    }
                }
                if (list.Count == 0) items.Add(Small("Notícias indisponíveis agora."));
                break;
            }
            case "cotacoes":
            {
                var j = await Api.Get("/api/ui/widgets/quotes");
                var names = new Dictionary<string, string> { ["USD-BRL"] = "Dólar", ["EUR-BRL"] = "Euro", ["BTC-BRL"] = "Bitcoin" };
                var list = j.At("items").Items().ToList();
                foreach (var q in list)
                {
                    var x = (JsonElement?)q;
                    double Num2(string key)
                    {
                        var e = x.At(key);
                        if (e is JsonElement el && el.ValueKind == JsonValueKind.Number) return el.GetDouble();
                        return double.TryParse(e.Str(), System.Globalization.NumberStyles.Any, System.Globalization.CultureInfo.InvariantCulture, out var v0) ? v0 : 0;
                    }
                    var bid = Num2("bid");
                    var pct = Num2("pct");
                    var g = new DockPanel { Margin = new Thickness(0, 3, 0, 3) };
                    var v = new TextBlock { Text = $"R$ {bid:N2}  {(pct < 0 ? "▼" : "▲")} {Math.Abs(pct):0.00}%", Foreground = Hex(pct < 0 ? "#F87171" : "#4ADE80"), FontWeight = FontWeights.SemiBold, FontSize = 12 };
                    DockPanel.SetDock(v, System.Windows.Controls.Dock.Right);
                    g.Children.Add(v);
                    g.Children.Add(new TextBlock { Text = names.GetValueOrDefault(x.At("pair").Str(), x.At("pair").Str()), Foreground = Hex("#EFE7FF"), FontSize = 12 });
                    items.Add(g);
                }
                if (list.Count == 0) items.Add(Small("Cotações indisponíveis agora."));
                break;
            }
            case "jogos":
            {
                var j = await Api.Get("/api/ui/widgets/scores");
                var list = j.At("items").Items().Take(5).ToList();
                foreach (var m in list) { var x = (JsonElement?)m; items.Add(ListLine($"{x.At("home").Str()}  {x.At("homeScore").Str("-")} : {x.At("awayScore").Str("-")}  {x.At("away").Str()}", null, "#22D3EE")); }
                if (list.Count == 0) items.Add(Small(j is null ? "Placar indisponível agora." : "Sem jogos hoje."));
                break;
            }
            case "historia":
            {
                var j = await Api.Get("/api/ui/widgets/history");
                var list = j.At("items").Items().Take(3).ToList();
                foreach (var h in list) { var x = (JsonElement?)h; items.Add(ListLine(x.At("text").Str(), x.At("year").Str(), "#FBBF24")); }
                if (list.Count == 0) items.Add(Small("Histórico indisponível agora."));
                break;
            }
            case "lua":
            {
                const double synodic = 29.530588853;
                var days = ((DateTime.UtcNow - DateTime.UnixEpoch).TotalDays + 2440587.5 - 2451550.1) % synodic;
                if (days < 0) days += synodic;
                string[] names = { "Lua nova", "Lua crescente", "Quarto crescente", "Crescente gibosa", "Lua cheia", "Minguante gibosa", "Quarto minguante", "Lua minguante" };
                string[] icons = { "🌑", "🌒", "🌓", "🌔", "🌕", "🌖", "🌗", "🌘" };
                var idx = (int)Math.Round(days / synodic * 8) % 8;
                var ill = Math.Round((1 - Math.Cos(2 * Math.PI * days / synodic)) / 2 * 100);
                var top = new StackPanel { Orientation = Orientation.Horizontal };
                top.Children.Add(new TextBlock { Text = icons[idx], FontSize = 34, FontFamily = new FontFamily("Segoe UI Emoji"), Margin = new Thickness(0, 0, 10, 0) });
                var info = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
                info.Children.Add(new TextBlock { Text = names[idx], FontWeight = FontWeights.SemiBold, Foreground = Hex("#EFE7FF"), FontSize = 14 });
                info.Children.Add(Small($"{ill:0}% iluminada"));
                top.Children.Add(info);
                items.Add(top);
                break;
            }
        }
        body.Children.Clear();
        foreach (var i in items) body.Children.Add(i);
    }

    private void ShowTranscriptBack()
    {
        Transcript.Visibility = Visibility.Visible;
        Transcript.BeginAnimation(OpacityProperty, new System.Windows.Media.Animation.DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(220)));
        TranscriptScale.BeginAnimation(ScaleTransform.ScaleXProperty, null);
        TranscriptScale.BeginAnimation(ScaleTransform.ScaleYProperty, null);
    }

    // ---------------- a Kira esconde/mostra a transcrição (mesmo estado que a web lê) ----------------
    private readonly DispatcherTimer _visTimer = new() { Interval = TimeSpan.FromSeconds(1.5) };
    private long _visVersion = -1;

    private void StartVisibilitySync()
    {
        _visTimer.Tick += async (_, _) =>
        {
            var r = await Api.Get("/api/ui/panel-visibility/state");
            if (r is null) return;
            var ver = (long)r.At("version").Num();
            if (ver == _visVersion) return;
            var first = _visVersion < 0;
            _visVersion = ver;
            if (first && ver == 0) return;
            var show = r.At("panels", "transcription").Bool(true);
            if (show && Transcript.Visibility != Visibility.Visible) ShowTranscriptBack();
            else if (!show && Transcript.Visibility == Visibility.Visible) HideTranscript_Click(this, new RoutedEventArgs());
        };
        _visTimer.Start();
    }
}
