using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Effects;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Threading;
using Microsoft.Web.WebView2.Core;
using Path = System.Windows.Shapes.Path;
using Ic = KiraWpf.K.Ic;

namespace KiraWpf;

/// <summary>
/// Tela principal da Kira em WPF (2026-11-19/20). Só o visual: nada aqui liga a Kira, a voz ou ferramentas.
/// O orb e o céu são os mesmos da interface web (interface/wpf-orb.html usa o plasmaUi.js); as abas estão em Panels.cs.
/// </summary>
public partial class MainWindow : Window
{
    private record RailItem(string Name, string Label, string Icon, string Color, string Key);

    private static readonly RailItem[] RailList =
    {
        new("Principal", "Principal", Ic.Home, "#FFFFFF", "Ctrl+1"), new("Chat", "Chat", Ic.Chat, "#22D3EE", "Ctrl+2"),
        new("Lembretes", "Lembretes e alarmes", Ic.Bell, "#FACC15", ""), new("Instagram", "Instagram", Ic.Insta, "#FB7185", ""),
        new("Casa", "Casa inteligente", Ic.Casa, "#34D399", ""), new("Estudos", "Estudos", Ic.Edu, "#F472B6", ""),
    };

    private const double RailStep = 54;  // 44 de botão + 10 de espaço
    private const double DrawerWidth = 236;

    private string _selected = "Principal";
    private readonly List<Button> _railButtons = new();
    private readonly DispatcherTimer _clock = new() { Interval = TimeSpan.FromMilliseconds(250) };
    private readonly DispatcherTimer _skyTimer = new() { Interval = TimeSpan.FromMilliseconds(350) };
    private bool _orbReady;
    private CoreWebView2Environment? _env;
    private readonly Dictionary<string, KiraPanel> _kiraPanels = new();
    private Point? _dragStart;
    private bool _closing;
    private Point _dragOrigin;
    private FrameworkElement? _panel;
    private string? _panelName;
    private readonly List<TextBlock> _railLabels = new();
    private bool _railOpen;
    private readonly bool _kiraMode = Environment.GetCommandLineArgs().Any(a => a.Equals("--kira", StringComparison.OrdinalIgnoreCase));
    private KiraLink? _link;
    private readonly Dictionary<string, DockBtn> _dock = new();
    private string _voice = "idle";
    /// <summary>O céu atual da janela principal (as janelas satélites usam o mesmo fundo).</summary>
    public static ImageSource? SkyImage;
    private readonly DispatcherTimer _voicePulse = new() { Interval = TimeSpan.FromMilliseconds(110) };
    private readonly Random _rnd = new();

    public MainWindow()
    {
        InitializeComponent();
        // 2026-11-29: tamanho da interface (Ajustes > Aparência > Tamanho; Ctrl + roda do mouse; Ctrl + 0 volta ao normal)
        UiScale.Apply(Root);
        PreviewMouseWheel += (_, e) =>
        {
            if ((System.Windows.Input.Keyboard.Modifiers & System.Windows.Input.ModifierKeys.Control) == 0) return;
            e.Handled = true;
            UiScale.Set(UiScale.Percent + (e.Delta > 0 ? 5 : -5));
        };
        PreviewKeyDown += (_, e) =>
        {
            if ((System.Windows.Input.Keyboard.Modifiers & System.Windows.Input.ModifierKeys.Control) == 0) return;
            if (e.Key is System.Windows.Input.Key.D0 or System.Windows.Input.Key.NumPad0) { UiScale.Set(100); e.Handled = true; }
            else if (e.Key is System.Windows.Input.Key.OemPlus or System.Windows.Input.Key.Add) { UiScale.Set(UiScale.Percent + 10); e.Handled = true; }
            else if (e.Key is System.Windows.Input.Key.OemMinus or System.Windows.Input.Key.Subtract) { UiScale.Set(UiScale.Percent - 10); e.Handled = true; }
        };
        RenderGuard.Watch(this);  // abriu em branco (placa de vídeo com problema) = se reabre pelo processador
        // 2026-11-21: telinha da webcam/tela arrasta pelo cabeçalho; ela e a transcrição mudam de tamanho pelo canto
        Views.Draggable(PreviewBox, PreviewHead, "preview");
        Views.Resizable(PreviewBox, 220, 150, "preview");
        Views.Resizable(Transcript, 240, 220, "transcript");
        if (PanelLayout.Get("transcript") is { } tb && !double.IsNaN(tb.X))  // 2026-11-24: volta onde o usuário deixou
        {
            Canvas.SetLeft(Transcript, tb.X);
            Canvas.SetTop(Transcript, tb.Y);
        }
        BuildRail();
        BuildDock();
        BuildSideCards();
        FillTranscript();
        _clock.Tick += (_, _) => TickClock();
        _clock.Start();
        TickClock();
        _skyTimer.Tick += async (_, _) => { _skyTimer.Stop(); await PaintSkyAsync(); };
        SizeChanged += (_, _) => { _skyTimer.Stop(); _skyTimer.Start(); };
        // 2026-11-22: a janela nascia branca por um instante (antes do primeiro desenho do céu/orb): só aparece desenhada
        Root.Opacity = 0;
        ContentRendered += async (_, _) => { await Task.Delay(350); Root.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(300))); };
        Loaded += async (_, _) => { PlayEntrance(); await StartOrbAsync(); if (_kiraMode) StartKira(); SetOrbFpsDivider(2); CacheGlowEffects();
            if (Environment.GetCommandLineArgs().Contains("--previa-boasvindas")) Onboarding.ShowPreview(Root);
            if (Environment.GetCommandLineArgs().Contains("--previa-conexoes")) Views.ShowConnectPreview(Root); };
        Closing += (_, e) =>
        {
            if (_link is null || _closing)
                return;
            // 2026-11-22: o X NÃO fecha a Kira: esconde a janela e ela continua na bandeja (perto do relógio).
            // "Abrir" na bandeja traz a janela de volta; "Sair" na bandeja encerra tudo (e fecha esta janela).
            e.Cancel = true;
            Hide();
            _ = Api.Send("/api/wpf/visible", new { visible = false });
        };
        IsVisibleChanged += (_, _) => { if (IsVisible) _ = Api.Send("/api/wpf/visible", new { visible = true }); };
        PreviewKeyDown += (_, e) =>
        {
            if (e.Key == Key.F11) { K.ToggleFullScreen(this); e.Handled = true; return; }
            if (e.Key == Key.Escape)
            {
                if (_railOpen) SetDrawer(false);
                else if (_panel is not null) ClosePanel();
                else if (FullLayer.Visibility == Visibility.Visible) Select("Principal");
            }
            else if (e.Key == Key.D1 && Keyboard.Modifiers == ModifierKeys.Control) Select("Principal");
            else if (e.Key == Key.D2 && Keyboard.Modifiers == ModifierKeys.Control) Select("Chat");
        };
    }

    // ---------------- orb e céu (WebView2) ----------------

    private static string? FindInterfaceFolder()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null)
        {
            var candidate = System.IO.Path.Combine(dir.FullName, "interface");
            if (File.Exists(System.IO.Path.Combine(candidate, "wpf-orb.html")))
                return candidate;
            dir = dir.Parent;
        }
        return null;
    }

    private async Task StartOrbAsync()
    {
        var folder = FindInterfaceFolder();
        if (folder is null)
        {
            ShowOrbError("Não achei a pasta interface da Kira (com wpf-orb.html).");
            return;
        }
        try
        {
            var data = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "WebView2");
            // KIRA_WPF_DEBUG=1: abre a inspeção dos painéis na porta 9333 (só para testes)
            // 2026-11-26: o player de música (KiraPlayer) toca sem precisar de clique dentro da página
            var args = "--autoplay-policy=no-user-gesture-required" + (Environment.GetEnvironmentVariable("KIRA_WPF_DEBUG") == "1" ? " --remote-debugging-port=9333" : "");
            var opts = new CoreWebView2EnvironmentOptions(args);
            var env = await CoreWebView2Environment.CreateAsync(null, data, opts);
            _env = env;
            Views.WebEnv = env;
            KiraPlayer.Init(env);
            Orb.DefaultBackgroundColor = System.Drawing.Color.Transparent;
            await Orb.EnsureCoreWebView2Async(env);
            var core = Orb.CoreWebView2;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.AreDevToolsEnabled = true;
            core.SetVirtualHostNameToFolderMapping("kira.local", folder, CoreWebView2HostResourceAccessKind.Allow);
            core.WebMessageReceived += async (_, e) =>
            {
                var orbMsg = e.TryGetWebMessageAsString();
                // 2026-12-22: transformação orbe <-> humanoide a 60 quadros/s (só durante ela; o resto segue a 30)
                if (orbMsg.StartsWith("fpsreal:")) { OrbLog("orb " + orbMsg); return; } // 2026-12-24: FPS medido na cena, a cada 30 s
                if (orbMsg is "fps:alto" or "fps:normal") { _fpsAlto = orbMsg == "fps:alto"; _energia = ""; UpdateEnergia(); return; }
                if (orbMsg == "pronto")
                {
                    _orbReady = true;
                    // 2026-11-26: a cor escolhida em Aparência vale aqui também (orbe e céu)
                    try
                    {
                        var cur = await Api.Get("/api/wpf/appearance");
                        var acc = LoadCustomAccent() is { Length: 7 } custom ? custom : cur.At("prefs", "accent").Str("roxo");
                        await Orb.CoreWebView2.ExecuteScriptAsync($"window.kiraSetAccent && kiraSetAccent({JsonSerializer.Serialize(acc)})");
                        // 2026-11-29: estilo do orbe e fundo escolhidos em Aparência (antes era sempre plasma + galáxia)
                        if (cur.At("prefs") is JsonElement prefs && prefs.ValueKind == JsonValueKind.Object)
                            await Orb.CoreWebView2.ExecuteScriptAsync($"window.kiraSetLook && kiraSetLook({JsonSerializer.Serialize(new { orb = ((JsonElement?)prefs).At("orb").Str("nuvem"), bg = ((JsonElement?)prefs).At("bg").Str("galaxy"), ui = ((JsonElement?)prefs).At("ui").Str("padrao") })})");
                    }
                    catch (Exception) { }
                    PushOrbState();
                    if (_link?.State.Connected == true) _ = Orb.CoreWebView2.ExecuteScriptAsync("window.kiraSessao && kiraSessao(true)");
                    if (_form == "humanoide") _ = Orb.CoreWebView2.ExecuteScriptAsync("window.kiraForma && kiraForma('humanoide')");
                    _energia = ""; UpdateEnergia();
                    await PaintSkyAsync();
                }
            };
            Liga3D(core);
            core.Navigate("https://kira.local/cena/kira-cena.html");  // 2026-12-20: cena nova (orbe + humanoide)
        }
        catch (Exception ex)
        {
            ShowOrbError("O orb não abriu: " + ex.Message);
        }
    }

    /// <summary>2026-12-24: a cena avisa quando há objeto 3D na tela; aí o mouse nas partes vazias da janela mexe nele.</summary>
    private void Liga3D(Microsoft.Web.WebView2.Core.CoreWebView2 core)
    {
        Point ultimo = default;
        var soma = new Vector();
        var enviando = false;
        async void Manda(string tipo, double dx, double dy)
        {
            try { await core.ExecuteScriptAsync(FormattableString.Invariant($"window.kira3dMouse && kira3dMouse('{tipo}',{dx:0.#},{dy:0.#})")); }
            catch { /* cena recarregando */ }
        }
        core.WebMessageReceived += (_, e) =>
        {
            string msg;
            try { msg = e.TryGetWebMessageAsString(); } catch { return; }
            if (msg == "tresd:1") Mexe3D.Visibility = Visibility.Visible;
            else if (msg == "tresd:0") { Mexe3D.ReleaseMouseCapture(); Mexe3D.Visibility = Visibility.Collapsed; }
        };
        Mexe3D.MouseLeftButtonDown += (_, e) => { ultimo = e.GetPosition(this); soma = default; Mexe3D.CaptureMouse(); e.Handled = true; };
        Mexe3D.MouseLeftButtonUp += (_, _) => Mexe3D.ReleaseMouseCapture();
        Mexe3D.MouseMove += async (_, e) =>
        {
            if (!Mexe3D.IsMouseCaptured) return;
            var p = e.GetPosition(this);
            soma += p - ultimo;
            ultimo = p;
            if (enviando) return;  // junta os movimentos: no máximo ~30 por segundo
            enviando = true;
            await Task.Delay(30);
            Manda("gira", soma.X, soma.Y);
            soma = default;
            enviando = false;
        };
        Mexe3D.MouseWheel += (_, e) => { Manda("roda", 0, -e.Delta); e.Handled = true; };
    }

    private string _form = "orb";

    /// <summary>2026-12-22: troca a forma da cena (orb/humanoide). Só com sessão ligada; sem sessão fica orbe.</summary>
    private void SetForm(string forma)
    {
        _form = forma == "humanoide" ? "humanoide" : "orb";
        if (_orbReady && Orb.CoreWebView2 is not null)
            _ = Orb.CoreWebView2.ExecuteScriptAsync($"window.kiraForma && kiraForma('{_form}')");
    }

    /// <summary>2026-11-29: escolha feita em Aparência vale na hora no orbe e no fundo desta janela.</summary>
    public async Task ApplyLookAsync(string patchJson, bool repaintSky)
    {
        if (!_orbReady || Orb.CoreWebView2 is null) return;
        try
        {
            await Orb.CoreWebView2.ExecuteScriptAsync($"window.kiraSetLook && kiraSetLook({patchJson})");
            if (repaintSky) await PaintSkyAsync();
        }
        catch (Exception) { }
    }
    private void ShowOrbError(string text)
    {
        OrbError.Text = text;
        OrbError.Visibility = Visibility.Visible;
    }

    /// <summary>Pede à página do orb o céu do tamanho da janela (pintado uma vez) e usa como fundo.</summary>
    /// <summary>O mesmo céu da janela principal, desenhado no tamanho pedido (janelas satélites: nítido em qualquer tamanho).</summary>
    public async Task<ImageSource?> SkyFor(int w, int h)
    {
        if (!_orbReady || Orb.CoreWebView2 is null || w < 10 || h < 10) return SkyImage;
        try
        {
            var json = await Orb.CoreWebView2.ExecuteScriptAsync($"kiraSky({w},{h})");
            var url = JsonSerializer.Deserialize<string>(json);
            if (string.IsNullOrEmpty(url) || !url.Contains(',')) return SkyImage;
            var img = new BitmapImage();
            img.BeginInit();
            img.CacheOption = BitmapCacheOption.OnLoad;
            img.StreamSource = new MemoryStream(Convert.FromBase64String(url[(url.IndexOf(',') + 1)..]));
            img.EndInit();
            img.Freeze();
            return img;
        }
        catch (Exception)
        {
            return SkyImage;
        }
    }

    /// <summary>Cor do orbe e da grade escolhida na aba Aparência: muda o orbe na hora e pinta o céu de novo.</summary>
    static string AccentFile => System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "accent.txt");
    public static void SaveCustomAccent(string hex) { try { Directory.CreateDirectory(System.IO.Path.GetDirectoryName(AccentFile)!); File.WriteAllText(AccentFile, hex); } catch (Exception) { } }
    static string LoadCustomAccent() { try { return File.ReadAllText(AccentFile).Trim(); } catch (Exception) { return ""; } }

    public async Task ApplyAccent(string name)
    {
        if (!_orbReady || Orb.CoreWebView2 is null) return;
        await Orb.CoreWebView2.ExecuteScriptAsync($"window.kiraSetAccent && kiraSetAccent({JsonSerializer.Serialize(name)})");
        await PaintSkyAsync();
    }

    private async Task PaintSkyAsync()
    {
        if (!_orbReady || Orb.CoreWebView2 is null || ActualWidth < 10)
            return;
        try
        {
            var w = (int)Root.ActualWidth;
            var h = (int)Root.ActualHeight;
            var json = await Orb.CoreWebView2.ExecuteScriptAsync($"kiraSky({w},{h})");
            var url = JsonSerializer.Deserialize<string>(json);
            if (string.IsNullOrEmpty(url) || !url.Contains(','))
                return;
            var bytes = Convert.FromBase64String(url[(url.IndexOf(',') + 1)..]);
            var img = new BitmapImage();
            img.BeginInit();
            img.CacheOption = BitmapCacheOption.OnLoad;
            img.StreamSource = new MemoryStream(bytes);
            img.EndInit();
            img.Freeze();
            var first = Sky.Source is null;
            Sky.Source = img;
            SkyImage = img;  // as janelas satélites usam o mesmo céu
            if (first)
                Sky.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(700)));
        }
        catch (Exception ex)
        {
            ShowOrbError("O céu não carregou: " + ex.Message);
        }
    }

    // ---------------- trilho e gaveta ----------------

    private static Path Glyph(string data, Brush stroke, double size = 21) => K.Glyph(data, stroke, size);

    private static SolidColorBrush Hex(string hex) => K.B(hex);

    private void BuildRail()
    {
        foreach (var item in RailList)
            RailItems.Children.Add(RailRow(item.Name, item.Label, item.Icon, item.Color, item.Key));
        BuildRailWindows();  // "+ Nova janela" com a lista de janelas (RailWindows.cs)
        PaintRail();
    }

    /// <summary>Uma linha do trilho: o ícone fica sempre no mesmo lugar; o nome e o atalho aparecem quando ele cresce.</summary>
    private Border RailRow(string name, string label, string icon, string color, string key)
    {
        var grid = new Grid { Height = 44 };
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(64) });
        grid.ColumnDefinitions.Add(new ColumnDefinition());
        var glyph = Glyph(icon, Hex(color), 19);
        grid.Children.Add(glyph);
        var dock = new DockPanel { Margin = new Thickness(0, 0, 22, 0) };
        var k = new TextBlock { Text = key, FontSize = 10, Foreground = new SolidColorBrush(Color.FromArgb(150, 255, 255, 255)), VerticalAlignment = VerticalAlignment.Center };
        DockPanel.SetDock(k, System.Windows.Controls.Dock.Right);
        var t = new TextBlock { Text = label, FontSize = 13.5, FontWeight = FontWeights.SemiBold, Foreground = Hex("#E9E3FF"), VerticalAlignment = VerticalAlignment.Center };
        dock.Children.Add(k);
        dock.Children.Add(t);
        dock.Opacity = 0;
        Grid.SetColumn(dock, 1);
        grid.Children.Add(dock);
        _railLabels.Add(t);
        var row = new Border { Child = grid, Background = Brushes.Transparent, Cursor = Cursors.Hand, Margin = new Thickness(0, 0, 0, 10), ToolTip = label, Tag = (name, glyph, color, dock) };
        row.MouseEnter += (_, _) => { if (name != _selected) glyph.Stroke = Brushes.White; };
        row.MouseLeave += (_, _) => PaintRail();
        row.MouseLeftButtonUp += (_, _) =>
        {
            // 2026-11-22: "Janelas" (com janelas criadas) abre a gaveta e mostra a lista, em vez de fechar o menu
            if (name == "Nova janela" && _hasWindows)
            {
                if (!_railOpen) SetDrawer(true);
                if (!_winExpanded) ToggleWindowList(); else RailWindowsDrawer(true);
                return;
            }
            if (_railOpen)
                SetDrawer(false);
            Select(name);
        };
        return row;
    }

    private void Select(string name)
    {
        if (name == "Nova janela")
        {
            RailWindowsClick();  // com janelas: abre a lista; sem nenhuma: cria
            return;
        }
        // 2026-11-22: clicar de novo numa aba de tela inteira (Estudos, Instagram, Chat) volta para a principal, em vez de
        // reabrir a mesma aba com a animação
        if (name == _selected && name is "Estudos" or "Instagram" or "Chat" && FullLayer.Visibility == Visibility.Visible)
            name = "Principal";
        if (name != _selected)
        {
            var oldRail = RailIndex(_selected);
            _selected = name;
            LiquidMove(RailBlob, oldRail * RailStep, RailIndex(name) * RailStep, 44);
            PaintRail();
        }
        Navigate(name);
    }

    private static int RailIndex(string name) => Math.Max(0, Array.FindIndex(RailList, r => r.Name == name));

    private void PaintRail()
    {
        foreach (var row in RailItems.Children.OfType<Border>())
        {
            var (name, glyph, color, dock) = ((string, Path, string, DockPanel))row.Tag;
            glyph.Stroke = name == _selected ? Brushes.White : Hex(color);
            foreach (var t in dock.Children.OfType<TextBlock>())
                t.Foreground = name == _selected ? Brushes.White : (t == dock.Children[0] ? new SolidColorBrush(Color.FromArgb(150, 255, 255, 255)) : Hex("#E9E3FF"));
        }
    }

    /// <summary>
    /// Destaque "líquido": a borda da frente da gota corre até o item novo e a de trás vem depois, alcança e quica um
    /// pouquinho. No meio do caminho a gota fica mais fina, como um pingo que escorre.
    /// </summary>
    private static void LiquidMove(FrameworkElement blob, double from, double to, double size)
    {
        if (Math.Abs(to - from) < 0.5)
            return;
        if (blob.Tag is not LiquidDrop drop)
        {
            drop = new LiquidDrop(blob, size);
            blob.Tag = drop;
        }
        var down = to > from;
        var lead = down ? LiquidDrop.BottomProperty : LiquidDrop.TopProperty;
        var trail = down ? LiquidDrop.TopProperty : LiquidDrop.BottomProperty;
        var leadTo = down ? to + size : to;
        var trailTo = down ? to : to + size;
        var leadMs = 260 + Math.Min(200, Math.Abs(to - from) * 0.9);
        drop.BeginAnimation(LiquidDrop.TopProperty, null);
        drop.BeginAnimation(LiquidDrop.BottomProperty, null);
        drop.Top = from;
        drop.Bottom = from + size;
        drop.BeginAnimation(lead, new DoubleAnimation(leadTo, TimeSpan.FromMilliseconds(leadMs)) { EasingFunction = new QuinticEase { EasingMode = EasingMode.EaseOut } });
        drop.BeginAnimation(trail, new DoubleAnimation(trailTo, TimeSpan.FromMilliseconds(leadMs + 170))
        {
            BeginTime = TimeSpan.FromMilliseconds(90),
            EasingFunction = new ElasticEase { Oscillations = 1, Springiness = 6, EasingMode = EasingMode.EaseOut },
        });
        var thin = new DoubleAnimationUsingKeyFrames { Duration = TimeSpan.FromMilliseconds(leadMs + 260) };
        thin.KeyFrames.Add(new EasingDoubleKeyFrame(1, KeyTime.FromPercent(0)));
        thin.KeyFrames.Add(new EasingDoubleKeyFrame(0.82, KeyTime.FromPercent(0.35), new SineEase()));
        thin.KeyFrames.Add(new EasingDoubleKeyFrame(1.04, KeyTime.FromPercent(0.75), new SineEase()));
        thin.KeyFrames.Add(new EasingDoubleKeyFrame(1, KeyTime.FromPercent(1), new SineEase()));
        drop.Squeeze.BeginAnimation(ScaleTransform.ScaleXProperty, thin);
    }

    /// <summary>As duas bordas da gota (em cima e embaixo), animadas cada uma no seu tempo.</summary>
    private sealed class LiquidDrop : Animatable
    {
        public static readonly DependencyProperty TopProperty = DependencyProperty.Register(nameof(Top), typeof(double), typeof(LiquidDrop), new PropertyMetadata(0.0, Changed));
        public static readonly DependencyProperty BottomProperty = DependencyProperty.Register(nameof(Bottom), typeof(double), typeof(LiquidDrop), new PropertyMetadata(0.0, Changed));
        private readonly FrameworkElement? _el;
        private readonly double _min;
        public ScaleTransform Squeeze { get; } = new(1, 1);

        public LiquidDrop() { }

        public LiquidDrop(FrameworkElement el, double size)
        {
            _min = size * 0.6;
            Squeeze = new ScaleTransform(1, 1, el.Width / 2, 0);
            el.RenderTransform = Squeeze;
            var top = Canvas.GetTop(el);
            Top = double.IsNaN(top) ? 0 : top;
            Bottom = Top + size;
            _el = el;
        }

        public double Top { get => (double)GetValue(TopProperty); set => SetValue(TopProperty, value); }
        public double Bottom { get => (double)GetValue(BottomProperty); set => SetValue(BottomProperty, value); }

        private static void Changed(DependencyObject d, DependencyPropertyChangedEventArgs e)
        {
            var drop = (LiquidDrop)d;
            if (drop._el is null)
                return;
            var top = Math.Min(drop.Top, drop.Bottom - drop._min);
            Canvas.SetTop(drop._el, top);
            drop._el.Height = Math.Max(drop._min, drop.Bottom - top);
        }

        protected override Freezable CreateInstanceCore() => new LiquidDrop();
    }

    // hambúrguer: as três linhas se mexem quando o mouse passa (a do meio cresce, as outras deslizam)
    private void Hamburger_Enter(object sender, MouseEventArgs e) => HamLines(14, 22, 16, 6, true);

    private void Hamburger_Leave(object sender, MouseEventArgs e) => HamLines(22, 14, 22, 0, false);

    private void HamLines(double top, double mid, double bot, double shift, bool wiggle)
    {
        var spring = new ElasticEase { Oscillations = 1, Springiness = 5, EasingMode = EasingMode.EaseOut };
        var span = TimeSpan.FromMilliseconds(520);
        HamTop.BeginAnimation(WidthProperty, new DoubleAnimation(top, span) { EasingFunction = spring });
        HamMid.BeginAnimation(WidthProperty, new DoubleAnimation(mid, span) { EasingFunction = spring, BeginTime = TimeSpan.FromMilliseconds(40) });
        HamBot.BeginAnimation(WidthProperty, new DoubleAnimation(bot, span) { EasingFunction = spring, BeginTime = TimeSpan.FromMilliseconds(80) });
        var move = HamBot.RenderTransform as TranslateTransform ?? new TranslateTransform();
        HamBot.RenderTransform = move;
        move.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(shift, span) { EasingFunction = spring, BeginTime = TimeSpan.FromMilliseconds(80) });
        var glow = wiggle ? Hex("#F0ABFC") : Hex("#E9E3FF");
        HamTop.Fill = HamMid.Fill = HamBot.Fill = glow;
    }

    private void Hamburger_Click(object sender, RoutedEventArgs e) => SetDrawer(!_railOpen);

    private void Backdrop_Click(object sender, MouseButtonEventArgs e) => SetDrawer(false);

    /// <summary>
    /// O hambúrguer faz o próprio trilho crescer: mesma posição, mesmos ícones no mesmo lugar; a largura abre com uma
    /// molinha, os nomes aparecem em cascata e a gota do item escolhido se estica junto até o fim da linha.
    /// </summary>
    private void SetDrawer(bool open)
    {
        _railOpen = open;
        RailWindowsDrawer(open);
        RailCatcher.Visibility = open ? Visibility.Visible : Visibility.Collapsed;
        var spring = new BackEase { Amplitude = 0.28, EasingMode = EasingMode.EaseOut };
        var span = TimeSpan.FromMilliseconds(open ? 520 : 300);
        IEasingFunction ease = open ? spring : new CubicEase { EasingMode = EasingMode.EaseInOut };
        Rail.BeginAnimation(WidthProperty, new DoubleAnimation(open ? DrawerWidth : 64, span) { EasingFunction = ease });
        RailBlob.BeginAnimation(WidthProperty, new DoubleAnimation(open ? DrawerWidth - 20 : 44, span) { EasingFunction = ease });
        var bg = open ? K.C("#D90C0818") : K.C("#A60A0714");
        RailBg1.BeginAnimation(GradientStop.ColorProperty, new ColorAnimation(bg, span));
        RailBg2.BeginAnimation(GradientStop.ColorProperty, new ColorAnimation(open ? K.C("#C7140A2A") : K.C("#A60A0714"), span));
        var i = 0;
        foreach (var row in RailItems.Children.OfType<Border>())
        {
            var dock = (((string, Path, string, DockPanel))row.Tag).Item4;
            var shift = dock.RenderTransform as TranslateTransform ?? new TranslateTransform();
            dock.RenderTransform = shift;
            var begin = TimeSpan.FromMilliseconds(open ? 90 + i * 30 : 0);
            dock.BeginAnimation(OpacityProperty, new DoubleAnimation(open ? 1 : 0, TimeSpan.FromMilliseconds(open ? 260 : 120)) { BeginTime = begin });
            shift.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(open ? -12 : 0, open ? 0 : -8, TimeSpan.FromMilliseconds(open ? 380 : 120)) { BeginTime = begin, EasingFunction = new CubicEase { EasingMode = EasingMode.EaseOut } });
            i++;
        }
        HamLines(open ? 12 : 22, open ? 22 : 14, open ? 12 : 22, 0, open);
    }

    // ---------------- navegação entre as abas ----------------

    private async void Navigate(string name)
    {
        switch (name)
        {
            case "Principal":
                ClosePanel(keepSelection: true);
                ShowHome();
                break;
            case "Chat":
                ShowFull(Views.Chat());
                break;
            case "Instagram":
                ShowFull(Api.Live ? await Views.InstagramLive() : Views.Instagram());
                break;
            case "Estudos":
                ShowFull(Api.Live ? await Views.EstudosLive() : Views.Estudos());
                break;
            case "Lembretes":
                ShowHome();
                OpenPanel("Lembretes", Views.Lembretes(() => ClosePanel()), modal: false, HorizontalAlignment.Left, new Thickness(30, 0, 0, 0));
                break;
            case "Janelas":
                ShowHome();
                OpenPanel("Janelas", Api.Live ? await Views.JanelasLive(() => ClosePanel()) : Views.Lembretes(() => ClosePanel()), modal: false, HorizontalAlignment.Right, new Thickness(0, 0, 90, 0));
                break;
            case "Casa":
                ShowHome();
                OpenPanel("Casa", Api.Live ? await Views.CasaLive(() => ClosePanel()) : Views.Casa(() => ClosePanel()), modal: false, HorizontalAlignment.Center, new Thickness(0, 0, 0, 40));
                break;
        }
    }

    private void ShowFull(FrameworkElement view)
    {
        ClosePanel(keepSelection: true);
        FullLayer.Content = view;
        FullLayer.Visibility = Visibility.Visible;
        K.RouteIn(view);
        if (HomeLayer.Visibility == Visibility.Visible)
        {
            var fade = new DoubleAnimation(1, 0, TimeSpan.FromMilliseconds(220));
            fade.Completed += (_, _) => { if (FullLayer.Visibility == Visibility.Visible) HomeLayer.Visibility = Visibility.Collapsed; };
            HomeLayer.BeginAnimation(OpacityProperty, fade);
        }
    }

    private void ShowHome()
    {
        if (FullLayer.Visibility == Visibility.Visible)
        {
            FullLayer.Visibility = Visibility.Collapsed;
            FullLayer.Content = null;
        }
        if (HomeLayer.Visibility != Visibility.Visible || HomeLayer.Opacity < 1)
        {
            HomeLayer.Visibility = Visibility.Visible;
            HomeLayer.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(320)));
        }
    }

    /// <summary>Centro do orb, de onde os painéis saem e para onde voltam.</summary>
    private Point OrbCenter() => new(Root.ActualWidth / 2, Root.ActualHeight / 2 - 35);

    private Vector FromOrb(FrameworkElement panel, HorizontalAlignment align, Thickness margin)
    {
        var hostLeft = 64.0;
        var hostW = Root.ActualWidth - hostLeft;
        var w = panel.Width;
        var h = panel.Height;
        var x = align switch
        {
            HorizontalAlignment.Left => hostLeft + margin.Left + w / 2,
            HorizontalAlignment.Right => Root.ActualWidth - margin.Right - w / 2,
            _ => hostLeft + hostW / 2 + (margin.Left - margin.Right) / 2,
        };
        var y = Root.ActualHeight / 2 + (margin.Top - margin.Bottom) / 2;
        var orb = OrbCenter();
        return new Vector(orb.X - x, orb.Y - y);
    }

    private void OpenPanel(string name, FrameworkElement panel, bool modal, HorizontalAlignment align, Thickness margin)
    {
        if (_panelName == name)
        {
            ClosePanel();  // 2026-11-22: clicar de novo no mesmo botão (Lembretes, sininho...) fecha o painel
            return;
        }
        if (_minis.FirstOrDefault(m => m.Name == name) is { } old) DropMini(old);
        MakeRoom();
        ShowPanelElement(name, panel, modal, align, margin);
    }

    /// <summary>O painel grande atual não fecha: encolhe para o canto (os de tela inteira, modais, fecham).</summary>
    private void MakeRoom()
    {
        if (_panel is null) return;
        if (_panelModal) RemovePanelNow();
        else ShrinkCurrentToCorner();
    }

    private void ShowPanelElement(string name, FrameworkElement panel, bool modal, HorizontalAlignment align, Thickness margin)
    {
        if (_panel is not null) MakeRoom();
        _panelName = name;
        _panel = panel;
        _panelModal = modal;
        var shrink = name == "Configurações" ? 0.86 : 0.92;
        if (!modal) (align, margin) = SmartPlace(panel, shrink, align, margin);
        panel.LayoutTransform = new ScaleTransform(shrink, shrink);
        panel.HorizontalAlignment = align;
        panel.VerticalAlignment = VerticalAlignment.Center;
        panel.Margin = margin;
        PanelHost.Children.Add(panel);
        PanelLayer.Visibility = Visibility.Visible;
        PanelBackdrop.IsHitTestVisible = modal;
        PanelBackdrop.BeginAnimation(OpacityProperty, new DoubleAnimation(0, modal ? 1 : 0, TimeSpan.FromMilliseconds(300)));
        if (align == HorizontalAlignment.Right)
            SlideIn(panel);
        else
            K.EnterFromOrb(panel, FromOrb(panel, align, margin));
    }

    private static void SlideIn(FrameworkElement panel)
    {
        var shift = new TranslateTransform(60, 0);
        panel.RenderTransform = shift;
        panel.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(260)));
        shift.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(60, 0, TimeSpan.FromMilliseconds(480)) { EasingFunction = new BackEase { Amplitude = 0.35, EasingMode = EasingMode.EaseOut } });
    }

    private void ClosePanel(bool keepSelection = false)
    {
        if (_panel is not FrameworkElement panel)
            return;
        var name = _panelName;
        _panel = null;
        _panelName = null;
        PanelBackdrop.BeginAnimation(OpacityProperty, new DoubleAnimation(0, TimeSpan.FromMilliseconds(260)));
        void Done()
        {
            PanelHost.Children.Remove(panel);
            if (_panel is null && _minis.Count == 0)
                PanelLayer.Visibility = Visibility.Collapsed;
        }
        if (panel.HorizontalAlignment == HorizontalAlignment.Right)
        {
            var fade = new DoubleAnimation(0, TimeSpan.FromMilliseconds(200));
            fade.Completed += (_, _) => Done();
            panel.BeginAnimation(OpacityProperty, fade);
        }
        else
        {
            K.ExitToOrb(panel, FromOrb(panel, panel.HorizontalAlignment, panel.Margin), Done);
        }
        // Lembretes e Casa são painéis da tela principal: ao fechar, o destaque volta para "Principal"
        if (!keepSelection && (name == "Lembretes" || name == "Casa") && _selected == name)
        {
            var old = RailIndex(_selected);
            _selected = "Principal";
            LiquidMove(RailBlob, old * RailStep, 0, 44);
            PaintRail();
        }
    }

    // 2026-11-24: abrir outro painel não fecha o atual: ele encolhe para o canto de baixo à esquerda; clique = volta
    private sealed record Mini(string Name, FrameworkElement Panel, HorizontalAlignment Align, Thickness Margin, MouseButtonEventHandler Click);
    private readonly List<Mini> _minis = new();
    private bool _panelModal;

    private (HorizontalAlignment, Thickness) SmartPlace(FrameworkElement panel, double shrink, HorizontalAlignment align, Thickness margin) => (align, margin);

    private void ShrinkCurrentToCorner()
    {
        if (_panel is not FrameworkElement panel || _panelName is not string name) return;
        if (_minis.FirstOrDefault(m => m.Name == name) is { } dup) DropMini(dup);
        var align = panel.HorizontalAlignment;
        var margin = panel.Margin;
        _panel = null;
        _panelName = null;
        Mini? me = null;
        MouseButtonEventHandler click = (_, e) =>
        {
            e.Handled = true;
            if (me is null) return;
            DropMini(me);
            MakeRoom();
            ShowPanelElement(me.Name, me.Panel, false, me.Align, me.Margin);
        };
        me = new Mini(name, panel, align, margin, click);
        panel.BeginAnimation(OpacityProperty, null);
        panel.RenderTransform = Transform.Identity;
        panel.LayoutTransform = new ScaleTransform(0.32, 0.32);
        panel.HorizontalAlignment = HorizontalAlignment.Left;
        panel.VerticalAlignment = VerticalAlignment.Bottom;
        panel.Margin = new Thickness(90 + _minis.Count * 150, 0, 0, 24);
        panel.Cursor = Cursors.Hand;
        panel.ToolTip = $"{name} (clique para abrir)";
        panel.PreviewMouseLeftButtonDown += click;
        _minis.Add(me);
    }

    private void DropMini(Mini m)
    {
        m.Panel.PreviewMouseLeftButtonDown -= m.Click;
        m.Panel.Cursor = null;
        m.Panel.ToolTip = null;
        PanelHost.Children.Remove(m.Panel);
        _minis.Remove(m);
        for (var i = 0; i < _minis.Count; i++) _minis[i].Panel.Margin = new Thickness(90 + i * 150, 0, 0, 24);
        if (_panel is null && _minis.Count == 0) PanelLayer.Visibility = Visibility.Collapsed;
    }

    private void RemovePanelNow()
    {
        if (_panel is not null)
            PanelHost.Children.Remove(_panel);
        _panel = null;
        _panelName = null;
    }

    private void PanelBackdrop_Click(object sender, MouseButtonEventArgs e) => ClosePanel();

    private async void Bell_Click(object sender, RoutedEventArgs e) =>
        OpenPanel("Avisos", Api.Live ? await Views.AvisosLive(() => ClosePanel()) : Views.Avisos(() => ClosePanel()), modal: false, HorizontalAlignment.Right, new Thickness(0, 0, 110, 0));

    private async void Gear_Click(object sender, RoutedEventArgs e)
    {
        if (Api.Live)
        {
            Views.Settings = (await Api.Get("/api/ui/settings")).At("settings");
            Views.QbCfg = await Api.Get("/api/quickbar/config");
        }
        GearSpin.BeginAnimation(RotateTransform.AngleProperty, new DoubleAnimation(0, 180, TimeSpan.FromMilliseconds(600)) { EasingFunction = new BackEase { Amplitude = 0.4, EasingMode = EasingMode.EaseOut } });
        OpenPanel("Configurações", Views.Configuracoes(() => ClosePanel()), modal: true, HorizontalAlignment.Center, new Thickness(0));
    }

    /// <summary>Abre a aba Internet (login do Instagram é feito lá).</summary>
    public void OpenInternet() => OpenSideCard("Navegador");

    private async void OpenSideCard(string tip)
    {
        switch (tip)
        {
            case "WhatsApp":
                OpenPanel(tip, Api.Live ? await Views.WhatsAppLive(() => ClosePanel()) : Views.WhatsApp(() => ClosePanel()), modal: true, HorizontalAlignment.Center, new Thickness(0));
                break;
            case "Navegador":
                OpenPanel(tip, Api.Live ? Views.InternetLive(() => ClosePanel()) : Views.Internet(() => ClosePanel()), modal: true, HorizontalAlignment.Center, new Thickness(0));
                break;
            case "Música":
                OpenPanel(tip, Api.Live ? await Views.MusicaNova(() => ClosePanel()) : Views.Musica(() => ClosePanel()), modal: true, HorizontalAlignment.Center, new Thickness(0));
                break;
        }
    }

    // ---------------- barra de baixo e cartões ----------------

    /// <summary>Botões da barra de baixo: vidro escuro com reflexo em cima, anel fino e ícone arredondado.</summary>
    private void BuildDock()
    {
        (string Key, string Tip, string Icon, string Color, string Ring)[] buttons =
        {
            ("mic", "Microfone", Ic.Mic, "#E0F2FE", "#67E8F9"), ("screen_share", "Compartilhar tela", Ic.Screen, "#E0F2FE", "#67E8F9"),
            ("webcam", "Câmera", Ic.Cam, "#E0F2FE", "#67E8F9"), ("call", "Iniciar / encerrar a sessão", Ic.PhoneOff, "#FDA4AF", "#FB7185"),
        };
        foreach (var (key, tip, icon, color, ring) in buttons)
        {
            var b = new DockBtn(tip, icon, color, ring, slash: key != "call");
            var k = key;
            b.Root.MouseLeftButtonUp += async (_, _) => await DockClick(k);
            _dock[key] = b;
            DockRow.Children.Add(b.Root);
        }
        DockRow.Children.Add(new Rectangle { Width = 1, Height = 38, Margin = new Thickness(12, 0, 12, 0), Fill = new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(0, 1), GradientStops = { new GradientStop(K.A("#67E8F9", 0), 0), new GradientStop(K.A("#67E8F9", 0x88), 0.5), new GradientStop(K.A("#67E8F9", 0), 1) } } });
        var pin = new Grid { Width = 60, Height = 60, Cursor = Cursors.Hand, ToolTip = "Fixar" };
        pin.Children.Add(new Ellipse { Fill = new RadialGradientBrush(K.C("#A5F3FC"), K.C("#22D3EE")) { GradientOrigin = new Point(0.4, 0.3) }, Effect = new DropShadowEffect { Color = K.C("#67E8F9"), BlurRadius = 22, ShadowDepth = 0, Opacity = 0.7 } });
        pin.Children.Add(new Ellipse { Margin = new Thickness(6, 3, 6, 30), Fill = new LinearGradientBrush(K.A("#FFFFFF", 0x70), K.A("#FFFFFF", 0), 90), IsHitTestVisible = false });
        pin.Children.Add(Glyph(Ic.Pin, Hex("#0B1220"), 21));
        Press(pin);
        DockRow.Children.Add(pin);
    }

    /// <summary>Botão redondo da barra de baixo, com estado ligado (anel aceso) e desligado.</summary>
    private sealed class DockBtn
    {
        public Grid Root { get; }
        private readonly Ellipse _face;
        private readonly DropShadowEffect _glow;
        private readonly Path _glyph;
        private readonly string _ring;
        private readonly Path? _slash;  // 2026-11-29: traço de "desligado" (some quando liga)
        public bool On { get; private set; }

        public DockBtn(string tip, string icon, string color, string ring, bool slash = false)
        {
            _ring = ring;
            Root = new Grid { Width = 56, Height = 56, Margin = new Thickness(4, 0, 4, 0), Cursor = Cursors.Hand, ToolTip = tip };
            _face = new Ellipse
            {
                Fill = new RadialGradientBrush(K.C("#22344A"), K.C("#0A111C")) { GradientOrigin = new Point(0.5, 0.25), Center = new Point(0.5, 0.35), RadiusX = 0.75, RadiusY = 0.75 },
                Stroke = new LinearGradientBrush(K.A(ring, 0x99), K.A(ring, 0x22), 90), StrokeThickness = 1.2,
            };
            _glow = new DropShadowEffect { Color = K.C(ring), BlurRadius = 16, ShadowDepth = 0, Opacity = 0 };
            _face.Effect = _glow;
            Root.Children.Add(_face);
            Root.Children.Add(new Ellipse { Margin = new Thickness(7, 3, 7, 28), Fill = new LinearGradientBrush(K.A("#FFFFFF", 0x2E), K.A("#FFFFFF", 0), 90), IsHitTestVisible = false });
            _glyph = K.Glyph(icon, K.B(color), 21, 1.7);
            Root.Children.Add(_glyph);
            if (slash)
            {
                // traço na diagonal por cima do ícone, com contorno escuro para destacar (como o "mudo" dos apps de chamada)
                var geo = Geometry.Parse("M 39,17 L 17,39");
                Root.Children.Add(_slash = new Path { Data = geo, Stroke = K.B("#0A111C"), StrokeThickness = 5.2, StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round, IsHitTestVisible = false });
                var line = new Path { Data = geo, Stroke = K.B(color), StrokeThickness = 2, StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round, IsHitTestVisible = false };
                var both = new Grid { IsHitTestVisible = false };
                Root.Children.Remove(_slash);
                both.Children.Add(_slash);
                both.Children.Add(line);
                _slashHost = both;
                Root.Children.Add(both);
            }
            Root.MouseEnter += (_, _) => { if (!On) _glow.BeginAnimation(DropShadowEffect.OpacityProperty, new DoubleAnimation(0.55, TimeSpan.FromMilliseconds(180))); };
            Root.MouseLeave += (_, _) => { if (!On) _glow.BeginAnimation(DropShadowEffect.OpacityProperty, new DoubleAnimation(0, TimeSpan.FromMilliseconds(260))); };
            Press(Root);
        }

        public void SetOn(bool on, string? icon = null, string? color = null, string? ring = null)
        {
            On = on;
            var r = ring ?? _ring;
            if (icon is not null) _glyph.Data = Geometry.Parse(icon);
            if (color is not null) _glyph.Stroke = K.B(color);
            _glow.Color = K.C(r);
            _face.Stroke = on ? new LinearGradientBrush(K.C(r), K.A(r, 0x88), 90) : new LinearGradientBrush(K.A(r, 0x99), K.A(r, 0x22), 90);
            _face.StrokeThickness = on ? 2 : 1.2;
            _face.Fill = on
                ? new RadialGradientBrush(K.A(r, 0x55), K.C("#0A111C")) { GradientOrigin = new Point(0.5, 0.25), Center = new Point(0.5, 0.35), RadiusX = 0.8, RadiusY = 0.8 }
                : new RadialGradientBrush(K.C("#22344A"), K.C("#0A111C")) { GradientOrigin = new Point(0.5, 0.25), Center = new Point(0.5, 0.35), RadiusX = 0.75, RadiusY = 0.75 };
            _glow.BeginAnimation(DropShadowEffect.OpacityProperty, new DoubleAnimation(on ? 0.85 : 0, TimeSpan.FromMilliseconds(220)));
            _slashHost?.BeginAnimation(UIElement.OpacityProperty, new DoubleAnimation(on ? 0 : 1, TimeSpan.FromMilliseconds(200)));
        }
        private Grid? _slashHost;
    }

    /// <summary>Afunda ao apertar e volta com uma molinha.</summary>
    private static void Press(FrameworkElement el)
    {
        var scale = new ScaleTransform(1, 1);
        el.RenderTransformOrigin = new Point(0.5, 0.5);
        el.RenderTransform = scale;
        el.MouseLeftButtonDown += (_, _) =>
        {
            scale.BeginAnimation(ScaleTransform.ScaleXProperty, new DoubleAnimation(0.9, TimeSpan.FromMilliseconds(90)));
            scale.BeginAnimation(ScaleTransform.ScaleYProperty, new DoubleAnimation(0.9, TimeSpan.FromMilliseconds(90)));
        };
        void Up()
        {
            var back = new DoubleAnimation(1, TimeSpan.FromMilliseconds(420)) { EasingFunction = new ElasticEase { Oscillations = 1, Springiness = 4, EasingMode = EasingMode.EaseOut } };
            scale.BeginAnimation(ScaleTransform.ScaleXProperty, back);
            scale.BeginAnimation(ScaleTransform.ScaleYProperty, back);
        }
        el.MouseLeftButtonUp += (_, _) => Up();
        el.MouseLeave += (_, _) => Up();
    }

    /// <summary>Cartões da lateral: só o símbolo aparece; com o mouse em cima, o cartão desliza para fora inteiro.</summary>
    private void BuildSideCards()
    {
        (string Tip, string File, string Glow)[] cards = { ("WhatsApp", "card_whatsapp.png", "#A855F7"), ("Navegador", "card_navegador.png", "#6366F1"), ("Música", "card_musica.png", "#EC4899") };
        const double height = 62, peek = 66;
        foreach (var (tip, file, glow) in cards)
        {
            var img = new BitmapImage(new Uri("pack://application:,,,/Assets/" + file));
            var width = height * img.PixelWidth / img.PixelHeight;
            var shift = new TranslateTransform(width - peek, 0);
            var color = (Color)ColorConverter.ConvertFromString(glow);
            var glowFx = new DropShadowEffect { Color = color, BlurRadius = 14, ShadowDepth = 0, Opacity = 0.45 };
            var card = new Image
            {
                Source = img, Width = width, Height = height, Margin = new Thickness(0, 0, 0, 40), Cursor = Cursors.Hand, ToolTip = tip,
                RenderTransform = shift, Effect = glowFx, HorizontalAlignment = HorizontalAlignment.Right,
            };
            RenderOptions.SetBitmapScalingMode(card, BitmapScalingMode.HighQuality);
            var spring = new BackEase { Amplitude = 0.45, EasingMode = EasingMode.EaseOut };
            card.MouseEnter += (_, _) =>
            {
                shift.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(-14, TimeSpan.FromMilliseconds(420)) { EasingFunction = spring });
                glowFx.BeginAnimation(DropShadowEffect.OpacityProperty, new DoubleAnimation(0.9, TimeSpan.FromMilliseconds(250)));
            };
            card.MouseLeave += (_, _) =>
            {
                shift.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(width - peek, TimeSpan.FromMilliseconds(380)) { EasingFunction = new CubicEase { EasingMode = EasingMode.EaseInOut } });
                glowFx.BeginAnimation(DropShadowEffect.OpacityProperty, new DoubleAnimation(0.45, TimeSpan.FromMilliseconds(300)));
            };
            card.MouseLeftButtonUp += (_, _) => OpenSideCard(tip);
            SideCards.Children.Add(card);
        }
    }

    // ---------------- Kira de verdade (Kira WPF.bat) ----------------

    private const string PhoneOn = "M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z";

    private void StartKira()
    {
        TranscriptLines.Children.Clear();
        SessionPill.Visibility = Visibility.Visible;
        _link = new KiraLink();
        Api.Live = true;
        _link.BootChanged += t => Dispatcher.BeginInvoke(() => PaintSession(t));
        _link.StateChanged += st => Dispatcher.BeginInvoke(() => PaintState(st));
        _link.VoiceChanged += v => Dispatcher.BeginInvoke(() => SetVoice(v));
        _link.FormChanged += f => Dispatcher.BeginInvoke(() => SetForm(f));
        // 2026-12-24: ela olhando a sala sozinha: o botão da câmera acende junto com a luz da webcam (nada de câmera escondida)
        _link.LookingChanged += on => Dispatcher.BeginInvoke(() =>
        {
            _looking = on;
            if (_dock.ContainsKey("webcam")) _dock["webcam"].SetOn(on || (_link?.State.Camera ?? false));
        });
        _link.Transcript += (role, text, voice) => Dispatcher.BeginInvoke(() => AddLine(role, text, voice));
        Views.SendText = text => _ = _link.SendText(text);
        _link.PanelAction += a => Dispatcher.BeginInvoke(() => OnPanelAction(a));
        // 2026-11-21: janelas satélites desenhadas pela WPF; e o servidor sabe se a WPF está à mostra ou minimizada
        new Satellites().Start();
        StartDesk();
        _ = Onboarding.CheckAndShow(Root);  // instalador (passo 7): primeira abertura
        StartVisibilitySync();
        StartGodsEye();
        StartReminderToasts();
        StartUpdateBanner();
        StartFileDrop();  // 2026-11-29: soltar arquivo na janela = a Kira aprende
        StartCoderPanel();
        // (painel por cima da tela removido a pedido do usuário, 2026-11-22)  // "Kira programando" (CoderPanel.cs)
        new LockWindow(on => _link.SetResource("mic", on)).Arm();
        void ReportVisible() => _ = Api.Send("/api/wpf/visible", new { visible = IsVisible && WindowState != WindowState.Minimized });
        StateChanged += (_, _) => { ReportVisible(); UpdateEnergia(); };
        IsVisibleChanged += (_, _) => { ReportVisible(); UpdateEnergia(); };
        Activated += (_, _) => UpdateEnergia();
        Deactivated += (_, _) => UpdateEnergia();
        ReportVisible();
        PaintState(_link.State);
        _link.Start();
    }

    private void PaintSession(string boot)
    {
        if (_link is null)
            return;
        var st = _link.State;
        var (text, dot) = st.Connected ? ("sessão ativa", "#34D399") : boot == "pronta" ? ("Kira pronta · toque no telefone para iniciar", "#67E8F9") : ($"{boot}…", "#F59E0B");
        SessionText.Text = text;
        SessionDot.Fill = Hex(dot);
        // 2026-11-21: com a sessão ativa não mostra nada embaixo do relógio
        SessionPill.Visibility = st.Connected ? Visibility.Collapsed : Visibility.Visible;
    }

    // 2026-11-22: telinha fluida — a página escondida envia ~12 quadros/s (/api/wpf/preview/stream); aqui só pega o último.
    private readonly DispatcherTimer _preview = new() { Interval = TimeSpan.FromMilliseconds(70) };
    private static readonly System.Net.Http.HttpClient PreviewHttp = new() { BaseAddress = new Uri(KiraLink.BaseUrl), Timeout = TimeSpan.FromSeconds(3) };
    private bool _previewBusy;
    private string? _previewSrc;
    private bool _looking;
    private long _previewSeq;
    private DateTime _previewArm = DateTime.MinValue;
    private double _previewAspect;
    private bool _previewUserSized;

    /// <summary>Telinha no canto mostrando o que a Kira está vendo (webcam ou tela), enquanto estiver ligada.</summary>
    private void UpdatePreview(KiraLink.UiState st)
    {
        var src = st.Camera ? "camera" : st.Screen ? "screen" : null;
        if (src is null)
        {
            _preview.Stop();
            if (_previewSrc is not null)
                _ = Api.Send("/api/wpf/preview/stream", new { src = _previewSrc, on = false });
            _previewSrc = null;
            if (PreviewBox.Visibility == Visibility.Visible)
            {
                var fade = new DoubleAnimation(0, TimeSpan.FromMilliseconds(220));
                fade.Completed += (_, _) => { if (!_preview.IsEnabled) PreviewBox.Visibility = Visibility.Collapsed; };
                PreviewBox.BeginAnimation(OpacityProperty, fade);
            }
            return;
        }
        PreviewTitle.Text = src == "camera" ? "WEBCAM · A KIRA ESTÁ VENDO" : "TELA · A KIRA ESTÁ VENDO";
        if (src != _previewSrc)
        {
            if (_previewSrc is not null)
                _ = Api.Send("/api/wpf/preview/stream", new { src = _previewSrc, on = false });
            _previewSrc = src;
            _previewSeq = 0;
            _previewAspect = 0;
            _previewArm = DateTime.MinValue;
            PreviewImage.Source = null;
            PreviewWait.Visibility = Visibility.Visible;
        }
        PreviewBox.Tag = src;
        if (PreviewBox.Visibility != Visibility.Visible)
        {
            PreviewBox.Visibility = Visibility.Visible;
            PreviewBox.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(300)));
        }
        if (!_preview.IsEnabled)
        {
            _preview.Tick -= PreviewTick;
            _preview.Tick += PreviewTick;
            _preview.Start();
        }
    }

    private async void PreviewTick(object? sender, EventArgs e)
    {
        if (_previewBusy || _previewSrc is not string src)
            return;
        _previewBusy = true;
        try
        {
            // liga (ou religa) o envio de quadros na página escondida; confere a cada 3 s se continua ligado
            if ((DateTime.Now - _previewArm).TotalSeconds > 3)
            {
                _previewArm = DateTime.Now;
                _ = Api.Send("/api/wpf/preview/stream", new { src, on = true });
            }
            using var resp = await PreviewHttp.GetAsync($"/api/wpf/preview/frame?src={src}&after={_previewSeq}");
            if (resp.StatusCode != System.Net.HttpStatusCode.OK)
                return;
            if (resp.Headers.TryGetValues("X-Seq", out var seqs) && long.TryParse(seqs.FirstOrDefault(), out var seq))
                _previewSeq = seq;
            var bytes = await resp.Content.ReadAsByteArrayAsync();
            var bmp = new BitmapImage();
            bmp.BeginInit();
            bmp.StreamSource = new MemoryStream(bytes);
            bmp.CacheOption = BitmapCacheOption.OnLoad;
            bmp.EndInit();
            bmp.Freeze();
            PreviewImage.Source = bmp;
            PreviewWait.Visibility = Visibility.Collapsed;
            FitPreview(bmp.PixelWidth, bmp.PixelHeight);
        }
        catch (Exception)
        {
        }
        finally
        {
            _previewBusy = false;
        }
    }

    /// <summary>A telinha toma o formato da imagem (monitor em pé = telinha em pé, sem faixas pretas).</summary>
    private void FitPreview(int w, int h)
    {
        if (w <= 0 || h <= 0 || _previewUserSized)
            return;
        var aspect = (double)w / h;
        if (Math.Abs(aspect - _previewAspect) < 0.01)
            return;
        _previewAspect = aspect;
        // área parecida nos dois formatos: deitado 300 de largura; em pé 340 de altura
        double imgW, imgH;
        if (aspect >= 1) { imgW = 284; imgH = imgW / aspect; }
        else { imgH = 340; imgW = imgH * aspect; }
        PreviewImage.Stretch = System.Windows.Media.Stretch.Uniform;
        PreviewBox.Width = imgW + 16 + 2;
        PreviewBox.Height = imgH + 16 + 2 + 26;
    }

    private void PaintState(KiraLink.UiState st)
    {
        UpdatePreview(st);
        if (_link is not null)
        {
            if (st.Connected) HideStartScreen(); else ShowStartScreen();
        }
        if (!_dock.ContainsKey("mic"))
            return;
        _dock["mic"].SetOn(st.Mic);
        _dock["screen_share"].SetOn(st.Screen);
        _dock["webcam"].SetOn(st.Camera || _looking);
        // 2026-12-22: a sessão começa como orbe; quem decide virar humanoide é a Kira (ferramenta mudar_forma) ou o
        // o usuário pedindo. Sessão encerrada = volta a ser orbe (e o servidor também volta para orb).
        if (_orbReady && Orb.CoreWebView2 is not null) _ = Orb.CoreWebView2.ExecuteScriptAsync($"window.kiraSessao && kiraSessao({(st.Connected ? "true" : "false")})");
        UpdateEnergia();
        if (!st.Connected && _form != "orb") { _form = "orb"; _ = Api.Send("/api/kira/forma", new { forma = "orb", motivo = "sessao encerrada" }); }
        if (st.Connected)
            _dock["call"].SetOn(true, Ic.PhoneOff, "#FDA4AF", "#FB7185");
        else
            _dock["call"].SetOn(false, PhoneOn, "#86EFAC", "#34D399");
        PaintSession(_link?.Ready == true ? "pronta" : "ligando");
    }

    private async Task DockClick(string key)
    {
        if (_link is null)
            return;  // modo só visual
        var st = _link.State;
        if (key == "call")
        {
            SessionText.Text = st.Connected ? "encerrando…" : "conectando…";
            await _link.Session(!st.Connected);
            return;
        }
        if (!st.Connected)
        {
            SessionText.Text = "inicie a sessão primeiro (telefone verde)";
            return;
        }
        var on = key switch { "mic" => st.Mic, "webcam" => st.Camera, _ => st.Screen };
        _dock[key].SetOn(!on);  // resposta na hora; o estado real chega em seguida
        if (!await _link.SetResource(key, !on))
            _dock[key].SetOn(on);
    }

    /// <summary>O orb segue o estado da Kira: ouvindo, pensando, falando (com o brilho pulsando como a voz).</summary>
    private void SetVoice(string v)
    {
        if (v == _voice)
            return;
        _voice = v;
        PushOrbState();
        KiraPlayer.KiraSpeaking(v == "speaking");  // 2026-11-29: abaixa a música enquanto ela fala
    }

    private void PushOrbState()
    {
        if (Orb.CoreWebView2 is null)
            return;
        _ = Orb.CoreWebView2.ExecuteScriptAsync($"window.kiraSetState && kiraSetState('{_voice}')");
    }

    private void AddLine(string role, string text, bool voice = false)
    {
        // quem, por onde (só na sua: voz ou texto) e a hora
        var head = new DockPanel { Margin = new Thickness(0, 0, 0, 2) };
        var when = new TextBlock { Text = DateTime.Now.ToString("HH:mm:ss"), Foreground = Hex("#8F86B8"), FontSize = 10, VerticalAlignment = VerticalAlignment.Center };
        DockPanel.SetDock(when, System.Windows.Controls.Dock.Right);
        head.Children.Add(when);
        var who = new StackPanel { Orientation = Orientation.Horizontal };
        who.Children.Add(new TextBlock { Text = role == "user" ? "VOCÊ" : "KIRA", Foreground = Hex(role == "user" ? "#67E8F9" : "#C084FC"), FontWeight = FontWeights.Bold, FontSize = 11 });
        if (role == "user")
        {
            var tag = new Border { CornerRadius = new CornerRadius(6), Padding = new Thickness(6, 0, 6, 1), Margin = new Thickness(6, 0, 0, 0), Background = K.BA(voice ? "#34D399" : "#60A5FA", 0x30) };
            tag.Child = new TextBlock { Text = voice ? "🎙 voz" : "⌨ texto", FontSize = 9.5, Foreground = Hex(voice ? "#86EFAC" : "#93C5FD") };
            who.Children.Add(tag);
        }
        head.Children.Add(who);
        TranscriptLines.Children.Add(head);
        // 2026-12-23: com emoji, usa o Emoji.Wpf (colorido); o TextBlock comum desenhava emoji em preto e branco
        var temEmoji = text.Any(ch => char.IsSurrogate(ch) || (ch >= '\u2600' && ch <= '\u27BF'));
        TextBlock line = temEmoji
            ? new Emoji.Wpf.TextBlock { Text = text, FontWeight = FontWeights.SemiBold, FontSize = 12.5, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 10) }
            : new TextBlock { Text = text, FontWeight = FontWeights.SemiBold, FontSize = 12.5, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 10) };
        TranscriptLines.Children.Add(line);
        K.Stagger(new UIElement[] { line }, 0);
        while (TranscriptLines.Children.Count > 120)
            TranscriptLines.Children.RemoveAt(0);
        TranscriptScroll.ScrollToEnd();
        Views.AddChat?.Invoke(role, text);
    }

    // ---------------- painéis que a Kira cria ----------------

    /// <summary>Um painel da Kira: moldura de vidro da WPF + o conteúdo desenhado pelo código web (wpf-panel.html).</summary>
    private sealed class KiraPanel
    {
        public Border Frame = null!;
        public Microsoft.Web.WebView2.Wpf.WebView2CompositionControl View = null!;
        public bool Ready;
        public string Kind = "";
        public string PropsJson = "{}";
        /// <summary>Atualizações que chegaram antes de a página ficar pronta (aplicadas na ordem, depois do open).</summary>
        public readonly List<string> Pending = new();
        /// <summary>Todas as atualizações recebidas (para reabrir o painel igual em outro lugar, ex.: por cima da tela).</summary>
        public readonly List<string> Updates = new();
        public Brush? SavedBg, SavedBorder;
        public System.Windows.Media.Effects.Effect? SavedEffect;
        public Panel Host = null!;  // onde está: dentro da janela da Kira ou por cima da tela (OverlayWindows.cs)
        public bool InOverlay;
    }

    private static readonly Dictionary<string, (double W, double H)> PanelSizes = new()
    {
        ["video"] = (760, 470), ["viewer"] = (760, 470), ["gallery"] = (700, 480), ["presentation"] = (920, 580), ["article"] = (620, 520),
        ["scoreboard"] = (520, 300), ["election"] = (640, 480), ["info"] = (480, 380), ["quadro"] = (640, 480), ["smart_home"] = (640, 460), ["jogo"] = (680, 700),
    };

    private static string Js(string value) => System.Text.Json.JsonSerializer.Serialize(value);

    private void OnPanelAction(System.Text.Json.JsonElement a)
    {
        // 2026-11-21: fala da Kira chega aos painéis (briefing e histórias revelam cada parte quando ela fala)
        if (a.TryGetProperty("type", out var st) && st.GetString() == "spoken")
        {
            var detail = System.Text.Json.JsonSerializer.Serialize(new
            {
                id = a.TryGetProperty("id", out var si) ? si.GetString() : "",
                text = a.TryGetProperty("text", out var tx) ? tx.GetString() : "",
                final = a.TryGetProperty("final", out var fi) && fi.ValueKind == System.Text.Json.JsonValueKind.True,
            });
            foreach (var p in _kiraPanels.Values)
                if (p.Ready) _ = p.View.CoreWebView2?.ExecuteScriptAsync($"window.dispatchEvent(new CustomEvent('kira:spoken',{{detail:{detail}}}))");
            return;
        }
        var type = a.GetProperty("type").GetString();
        if (type is "present" or "present_patch")
        {
            var pid = a.TryGetProperty("presentationId", out var pi) ? pi.GetString() ?? "apresentacao" : "apresentacao";
            var wrapped = "{\"presentation\":" + a.GetRawText() + "}";
            if (_kiraPanels.TryGetValue(pid, out var pres))
            {
                if (type == "present_patch") { pres.Updates.Add(wrapped); if (pres.Updates.Count > 40) pres.Updates.RemoveAt(0); }
                if (pres.Ready) _ = pres.View.CoreWebView2?.ExecuteScriptAsync($"kiraPanel.update({wrapped})");
                else if (type == "present") { pres.PropsJson = wrapped; pres.Pending.Clear(); }
                else pres.Pending.Add(wrapped);
                if (type == "present") Feature(pid);
            }
            else if (type == "present")
            {
                var ptitle = a.TryGetProperty("title", out var pt) ? pt.GetString() ?? "Kira" : "Kira";
                OpenKiraPanel(pid, "presentation", ptitle, wrapped);
            }
            return;
        }
        var id = a.TryGetProperty("id", out var i) ? i.GetString() ?? "" : "";
        if (type == "feature")
        {
            if (_kiraPanels.ContainsKey(id)) Feature(id);
            return;
        }
        if (type == "open_panel")
        {
            var kind = a.TryGetProperty("kind", out var k) ? k.GetString() ?? "info" : "info";
            if (string.IsNullOrEmpty(id)) id = kind;
            var title = a.TryGetProperty("title", out var t) ? t.GetString() ?? "" : "";
            var props = a.TryGetProperty("props", out var p) ? p.GetRawText() : "{}";
            if (_kiraPanels.TryGetValue(id, out var open))
            {
                // o mesmo painel chegando pelos dois caminhos (canal da Kira e espelho da página): não reabre do zero
                if (!open.Ready) { open.PropsJson = props; open.Pending.Clear(); }
                else if (kind != "presentation") { open.PropsJson = props; open.Updates.Clear(); _ = open.View.CoreWebView2?.ExecuteScriptAsync($"kiraPanel.open({Js(id)},{Js(kind)},{props})"); }
                return;
            }
            OpenKiraPanel(id, kind, string.IsNullOrWhiteSpace(title) ? KindTitle(kind) : title, props);
        }
        else if (type == "update_panel" && _kiraPanels.TryGetValue(id, out var panel))
        {
            var props = a.TryGetProperty("props", out var p) ? p.GetRawText() : "{}";
            panel.Updates.Add(props);
            if (panel.Updates.Count > 40) panel.Updates.RemoveAt(0);
            if (panel.Ready) _ = panel.View.CoreWebView2?.ExecuteScriptAsync($"kiraPanel.update({props})");
            else panel.Pending.Add(props);
        }
        else if (type == "close_panel")
        {
            CloseKiraPanel(id);
        }
    }

    /// <summary>
    /// 2026-11-22: briefing/apresentação em palco = sem moldura de vidro (igual à web): cada seção é um cartão solto;
    /// fica só o X. O painel ocupa a área livre da tela para os cartões se arrumarem.
    /// </summary>
    private void SetBare(KiraPanel entry, bool on)
    {
        var frame = entry.Frame;
        var dock = frame.Child as DockPanel ?? (frame.Child as Grid)?.Children.OfType<DockPanel>().FirstOrDefault();
        if (dock is null || dock.Children.Count < 2)
            return;
        if (dock.Children[0] is DockPanel head)
            foreach (UIElement c in head.Children)
                if (c is not StackPanel) c.Visibility = on ? Visibility.Collapsed : Visibility.Visible;
                else if (head.Children.IndexOf(c) > 0) c.Visibility = on ? Visibility.Collapsed : Visibility.Visible;
        dock.Children[1].Visibility = on ? Visibility.Collapsed : Visibility.Visible;
        if (on)
        {
            entry.SavedBg ??= frame.Background;
            entry.SavedBorder ??= frame.BorderBrush;
            entry.SavedEffect ??= frame.Effect;
            frame.Background = Brushes.Transparent;
            frame.BorderBrush = Brushes.Transparent;
            frame.Effect = null;
            frame.Width = Math.Max(600, KiraPanelLayer.ActualWidth - 140);
            frame.Height = Math.Max(400, KiraPanelLayer.ActualHeight - 170);
            FitBareStage(frame);
        }
        else if (entry.SavedBg is not null)
        {
            frame.Background = entry.SavedBg;
            frame.BorderBrush = entry.SavedBorder;
            frame.Effect = entry.SavedEffect;
        }
    }

    /// <summary>Palco do briefing (sem moldura) ao lado da transcrição, nunca por cima dela.</summary>
    private void FitBareStage(Border frame)
    {
        // 2026-11-22: o palco começa depois da transcrição (o cartão que encolhe "para o canto" caía em cima dela)
        if (Transcript.Visibility == Visibility.Visible && Transcript.ActualWidth > 0)
        {
            try
            {
                var tr = Transcript.TransformToVisual(KiraPanelLayer).TransformBounds(new Rect(0, 0, Transcript.ActualWidth, Transcript.ActualHeight));
                var free = KiraPanelLayer.ActualWidth - tr.Right - 120;  // 120 = cartões da direita
                if (free >= 520)
                {
                    frame.Width = free;
                    frame.HorizontalAlignment = HorizontalAlignment.Left;
                    frame.Margin = new Thickness(tr.Right + 16, frame.Margin.Top, 0, frame.Margin.Bottom);
                }
            }
            catch (InvalidOperationException)
            {
            }
        }
    }

    private static string KindTitle(string kind) => kind switch
    {
        "gallery" => "Galeria", "video" => "Vídeo", "viewer" => "Visualizador", "article" => "Artigo", "scoreboard" => "Placar", "election" => "Eleição",
        "info" => "Informação", "download" => "Download", "creation" => "Criação", "quadro" => "Quadro", "tutor" => "Tutor", "smart_home" => "Casa", "jogo" => "Jogo com a Kira",
        "search-log" => "Pesquisa", "logs" => "Registro", "presentation" => "Apresentação", "reminders" => "Lembretes", _ => "Painel da Kira",
    };

    private async void OpenKiraPanel(string id, string kind, string title, string props)
    {
        if (_env is null || MainHidden())
            return;  // 2026-11-22: Kira minimizada/na bandeja não abre painel
        var (w, h) = PanelSizes.GetValueOrDefault(kind, (560, 420));
        // 2026-11-22: componentes reaproveitados (descartar um WebView2CompositionControl derrubava a WPF inteira depois,
        // no coletor de lixo: ObjectDisposedException em GraphicsItemD3DImage.Finalize)
        var reused = _viewPool.Count > 0;
        var view = reused ? _viewPool.Pop() : new Microsoft.Web.WebView2.Wpf.WebView2CompositionControl();
        view.Margin = new Thickness(10, 6, 10, 12);
        var entry = new KiraPanel { View = view, Kind = kind, PropsJson = props };
        var frame = Views.Chrome(Ic.Spark, "#A855F7", "#22D3EE", title, null, () => CloseKiraPanel(id), view, w, h);
        entry.Frame = frame;
        _kiraPanels[id] = entry;
        frame.HorizontalAlignment = HorizontalAlignment.Center;
        frame.VerticalAlignment = VerticalAlignment.Center;
        frame.Margin = new Thickness(0);
        entry.Host = PanelHostFor(kind, entry);
        entry.Host.Children.Add(frame);
        Feature(id);  // o novo fica no centro; os que já estavam encolhem e vão para o canto
        // 2026-11-22: briefing em palco já nasce sem moldura (antes aparecia o painel antigo, com título e data grandes,
        // e só depois virava os cartões soltos)
        if (kind == "presentation" && System.Text.RegularExpressions.Regex.IsMatch(props, @"""mode""\s*:\s*""stage""")) { UpdateLayout(); SetBare(entry, true); }
        K.EnterFromOrb(frame, FromOrb(frame, HorizontalAlignment.Center, frame.Margin));
        try
        {
            view.DefaultBackgroundColor = System.Drawing.Color.Transparent;
            if (view.CoreWebView2 is null) await view.EnsureCoreWebView2Async(_env);
            view.CoreWebView2!.Settings.AreDefaultContextMenusEnabled = false;
            if (_viewHandlers.Remove(view, out var oldHandler)) view.CoreWebView2.WebMessageReceived -= oldHandler;
            EventHandler<Microsoft.Web.WebView2.Core.CoreWebView2WebMessageReceivedEventArgs> handler = (_, e) =>
            {
                var msg = e.TryGetWebMessageAsString() ?? "";
                if (msg.Contains("pronto"))
                {
                    entry.Ready = true;
                    _ = view.CoreWebView2.ExecuteScriptAsync($"kiraPanel.open({Js(id)},{Js(entry.Kind)},{entry.PropsJson})");
                    foreach (var up in entry.Pending)
                        _ = view.CoreWebView2.ExecuteScriptAsync($"kiraPanel.update({up})");
                    entry.Pending.Clear();
                }
                else if (msg.Contains("\"aspect\""))
                {
                    // 2026-11-22: imagem em pé num painel deitado deixava faixas vazias: o painel segue o formato da foto
                    try
                    {
                        using var j = System.Text.Json.JsonDocument.Parse(msg);
                        var r = j.RootElement.GetProperty("r").GetDouble();
                        var nh = j.RootElement.GetProperty("h").GetDouble();
                        if (r <= 0) return;
                        const double chromeW = 24, chromeH = 92;  // margens do vidro e cabeçalho
                        var maxH = Math.Max(300, KiraPanelLayer.ActualHeight - 120);
                        var maxW = Math.Max(400, KiraPanelLayer.ActualWidth - 260);
                        var ih = Math.Min(maxH - chromeH, Math.Max(320, nh));  // melhor resolução: até o tamanho real da foto
                        var iw = ih * r;
                        if (iw > maxW - chromeW) { iw = maxW - chromeW; ih = iw / r; }
                        var ease = new CubicEase { EasingMode = EasingMode.EaseInOut };
                        frame.BeginAnimation(WidthProperty, new DoubleAnimation(Math.Max(360, iw + chromeW), TimeSpan.FromMilliseconds(380)) { EasingFunction = ease, FillBehavior = FillBehavior.Stop });
                        frame.BeginAnimation(HeightProperty, new DoubleAnimation(Math.Max(260, ih + chromeH), TimeSpan.FromMilliseconds(380)) { EasingFunction = ease, FillBehavior = FillBehavior.Stop });
                        frame.Width = Math.Max(360, iw + chromeW);
                        frame.Height = Math.Max(260, ih + chromeH);
                    }
                    catch (Exception)
                    {
                    }
                }
                else if (msg.Contains("\"bare\""))
                {
                    SetBare(entry, msg.Contains("true"));
                }
                else if (msg.Contains("close"))
                {
                    CloseKiraPanel(id);
                }
            };
            _viewHandlers[view] = handler;
            view.CoreWebView2.WebMessageReceived += handler;
            view.CoreWebView2.Navigate(KiraLink.BaseUrl + "/wpf-panel");
        }
        catch (Exception)
        {
        }
    }

    /// <summary>
    /// Destaque: o painel novo fica grande no centro; os outros encolhem (60%) e empilham no canto direito, um abaixo do
    /// outro — como no briefing da interface web (clima vai para o canto quando começam as notícias).
    /// </summary>
    private void Feature(string id)
    {
        var y = 70.0;
        foreach (var (pid, p) in _kiraPanels)
        {
            var frame = p.Frame;
            var main = pid == id;
            var scale = frame.LayoutTransform as ScaleTransform ?? new ScaleTransform(1, 1);
            frame.LayoutTransform = scale;
            var to = main ? 1.0 : 0.42;
            var ease = new CubicEase { EasingMode = EasingMode.EaseInOut };
            scale.BeginAnimation(ScaleTransform.ScaleXProperty, new DoubleAnimation(to, TimeSpan.FromMilliseconds(520)) { EasingFunction = ease });
            scale.BeginAnimation(ScaleTransform.ScaleYProperty, new DoubleAnimation(to, TimeSpan.FromMilliseconds(520)) { EasingFunction = ease });
            if (main)
            {
                frame.HorizontalAlignment = HorizontalAlignment.Center;
                frame.VerticalAlignment = VerticalAlignment.Center;
                frame.Margin = new Thickness(0);
                if (ReferenceEquals(frame.Background, Brushes.Transparent)) FitBareStage(frame);
                Panel.SetZIndex(frame, 10);
            }
            else
            {
                frame.HorizontalAlignment = HorizontalAlignment.Right;
                frame.VerticalAlignment = VerticalAlignment.Top;
                frame.Margin = new Thickness(0, y, 96, 0);
                y += frame.Height * 0.42 + 12;
                Panel.SetZIndex(frame, 1);
            }
        }
    }

    private readonly Stack<Microsoft.Web.WebView2.Wpf.WebView2CompositionControl> _viewPool = new();
    private readonly Dictionary<Microsoft.Web.WebView2.Wpf.WebView2CompositionControl, EventHandler<Microsoft.Web.WebView2.Core.CoreWebView2WebMessageReceivedEventArgs>> _viewHandlers = new();
    private readonly List<Microsoft.Web.WebView2.Wpf.WebView2CompositionControl> _viewsKept = new();

    /// <summary>Tira o componente do painel fechado e guarda para o próximo (nunca descarta: ver OpenKiraPanel).</summary>
    private void RecycleView(Microsoft.Web.WebView2.Wpf.WebView2CompositionControl view)
    {
        switch (LogicalTreeHelper.GetParent(view) ?? VisualTreeHelper.GetParent(view))
        {
            case Panel p: p.Children.Remove(view); break;
            case Decorator d: d.Child = null; break;
            case ContentControl c: c.Content = null; break;
        }
        try { view.CoreWebView2?.Navigate("about:blank"); } catch (Exception) { }
        if (_viewHandlers.Remove(view, out var h) && view.CoreWebView2 is not null) view.CoreWebView2.WebMessageReceived -= h;
        if (_viewPool.Count < 4) _viewPool.Push(view);
        else _viewsKept.Add(view);  // guardado vivo (sem coletor de lixo nele)
    }

    private void CloseKiraPanel(string id, bool instant = false)
    {
        if (!_kiraPanels.Remove(id, out var panel))
            return;
        void Gone()
        {
            panel.Host.Children.Remove(panel.Frame);
            RecycleView(panel.View);
            if (panel.InOverlay) OverlayPanelClosed();
        }
        if (instant || panel.InOverlay) { Gone(); return; }
        K.ExitToOrb(panel.Frame, FromOrb(panel.Frame, HorizontalAlignment.Center, panel.Frame.Margin), Gone);
    }

    private void TranscriptInput_KeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Enter)
            SendTranscript_Click(sender, e);
    }

    private void SendTranscript_Click(object sender, RoutedEventArgs e)
    {
        var text = TranscriptInput.Text.Trim();
        if (text.Length == 0)
            return;
        TranscriptInput.Text = "";
        if (_link is null)
            AddLine("user", text, false);  // só visual: mostra aqui
        else
            _ = _link.SendText(text);  // a transcrição volta pelo canal da Kira
    }

    // ---------------- transcrição ----------------

    private void FillTranscript()
    {
        TranscriptLines.Children.Clear();
        foreach (var line in new[] { "Painel de transcrição pronto para acompanhar a conversa.", "Boa noite, chefe! Online com tudo." })
        {
            TranscriptLines.Children.Add(new TextBlock { Text = "KIRA:", Foreground = Hex("#C084FC"), FontWeight = FontWeights.Bold, FontSize = 11, Margin = new Thickness(0, 0, 0, 2) });
            TranscriptLines.Children.Add(new TextBlock { Text = line, FontWeight = FontWeights.SemiBold, FontSize = 12.5, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 12) });
        }
        TranscriptLines.Children.Add(new TextBlock { Text = DateTime.Now.ToString("HH:mm:ss"), Foreground = Hex("#A99BD6"), FontSize = 10, HorizontalAlignment = HorizontalAlignment.Right });
    }

    private void Header_Down(object sender, MouseButtonEventArgs e)
    {
        _dragStart = e.GetPosition(FreeLayer);
        _dragOrigin = new Point(Canvas.GetLeft(Transcript), Canvas.GetTop(Transcript));
        TranscriptHeader.CaptureMouse();
    }

    private void Header_Move(object sender, MouseEventArgs e)
    {
        if (_dragStart is not Point start)
            return;
        var p = e.GetPosition(FreeLayer);
        var x = Math.Clamp(_dragOrigin.X + p.X - start.X, 64, Math.Max(64, FreeLayer.ActualWidth - Transcript.Width));
        var y = Math.Clamp(_dragOrigin.Y + p.Y - start.Y, 0, Math.Max(0, FreeLayer.ActualHeight - Transcript.Height));
        Canvas.SetLeft(Transcript, x);
        Canvas.SetTop(Transcript, y);
    }

    private void Header_Up(object sender, MouseButtonEventArgs e)
    {
        if (_dragStart is not null) PanelLayout.Pos("transcript", Canvas.GetLeft(Transcript), Canvas.GetTop(Transcript));
        _dragStart = null;
        TranscriptHeader.ReleaseMouseCapture();
    }

    private void Transcript_RightClick(object sender, MouseButtonEventArgs e)
    {
        TranscriptMenu.IsOpen = true;
        e.Handled = true;
    }

    private void HideTranscript_Click(object sender, RoutedEventArgs e)
    {
        TranscriptMenu.IsOpen = false;
        var shrink = new DoubleAnimation(1, 0.85, TimeSpan.FromMilliseconds(180));
        var fade = new DoubleAnimation(1, 0, TimeSpan.FromMilliseconds(180));
        fade.Completed += (_, _) =>
        {
            Transcript.Visibility = Visibility.Collapsed;  // 2026-11-22: some de vez; volta pelo botão direito na tela ou pela Kira
        };
        TranscriptScale.BeginAnimation(ScaleTransform.ScaleXProperty, shrink);
        TranscriptScale.BeginAnimation(ScaleTransform.ScaleYProperty, shrink);
        Transcript.BeginAnimation(OpacityProperty, fade);
    }

    private void ShowTranscript_Click(object sender, RoutedEventArgs e)
    {
        ShowTranscript.Visibility = Visibility.Collapsed;
        Transcript.Visibility = Visibility.Visible;
        PopIn(Transcript, TranscriptScale);
    }

    private void ClearTranscript_Click(object sender, RoutedEventArgs e)
    {
        TranscriptMenu.IsOpen = false;
        TranscriptLines.Children.Clear();
    }

    private void SnapTranscript_Click(object sender, RoutedEventArgs e)
    {
        TranscriptMenu.IsOpen = false;
        var ease = new BackEase { Amplitude = 0.4, EasingMode = EasingMode.EaseOut };
        Transcript.BeginAnimation(Canvas.LeftProperty, new DoubleAnimation(80, TimeSpan.FromMilliseconds(420)) { EasingFunction = ease, FillBehavior = FillBehavior.Stop });
        Transcript.BeginAnimation(Canvas.TopProperty, new DoubleAnimation(60, TimeSpan.FromMilliseconds(420)) { EasingFunction = ease, FillBehavior = FillBehavior.Stop });
        Canvas.SetLeft(Transcript, 80);
        Canvas.SetTop(Transcript, 60);
        PanelLayout.Pos("transcript", 80, 60);
    }

    private static void PopIn(UIElement el, ScaleTransform scale)
    {
        var ease = new BackEase { Amplitude = 0.45, EasingMode = EasingMode.EaseOut };
        scale.BeginAnimation(ScaleTransform.ScaleXProperty, new DoubleAnimation(0.9, 1, TimeSpan.FromMilliseconds(420)) { EasingFunction = ease });
        scale.BeginAnimation(ScaleTransform.ScaleYProperty, new DoubleAnimation(0.9, 1, TimeSpan.FromMilliseconds(420)) { EasingFunction = ease });
        el.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(260)));
    }

    // ---------------- relógio e entrada ----------------

    private static readonly string[] Weekdays = { "DOMINGO", "SEGUNDA-FEIRA", "TERÇA-FEIRA", "QUARTA-FEIRA", "QUINTA-FEIRA", "SEXTA-FEIRA", "SÁBADO" };

    private void TickClock()
    {
        var now = DateTime.Now;
        ClockTime.Text = now.ToString("HH:mm:ss");
        ClockDate.Text = now.ToString("dd/MM/yy");
        ClockDay.Text = Weekdays[(int)now.DayOfWeek];
        // 2026-11-21: acorda só na virada do segundo (antes eram 4 vezes por segundo)
        _clock.Interval = TimeSpan.FromMilliseconds(1005 - now.Millisecond);
    }

    /// <summary>2026-12-20 desempenho: o WebView2 de composição captura a cena a cada atualização do monitor (60/s) e a
    /// WPF redesenhava a janela inteira a cada captura. A cena só desenha 20 quadros/s: processar 1 de cada N capturas
    /// (ajuste interno FpsDivider do próprio WebView2) corta esse trabalho sem perder quadro nenhum.</summary>
    /// <summary>2026-12-22: a placa de vídeo (GTX 550 Ti) + fonte desligavam o PC com a cena desenhando o tempo todo.
    /// Minimizada = cena parada; tela de início ou outro programa na frente = 10 quadros/s; sessão em foco = normal.</summary>
    private string _energia = "";
    private bool _fpsAlto;
    private void UpdateEnergia()
    {
        if (!_orbReady || Orb.CoreWebView2 is null) { OrbLog($"energia ignorada pronto={_orbReady}"); return; }
        var modo = !IsVisible || WindowState == WindowState.Minimized ? "parada"
                 : _link?.State.Connected != true || !IsActive ? "baixa" : "normal";
        // tela de início por cima: o orbe atrás fica congelado (quase não aparece; a placa descansa)
        var cenaParada = modo == "parada" || (_start?.Visibility == Visibility.Visible && !_fpsAlto);
        var chave = modo + (_fpsAlto ? "+" : "") + (cenaParada ? "!" : "");
        if (chave == _energia) return;
        OrbLog($"energia modo={chave}");
        _energia = chave;
        SetOrbFpsDivider(modo == "normal" ? 1 : modo == "baixa" && !cenaParada ? 3 : 6); // 2026-12-24: outro app na frente = 20/s (era 10)
        // // 2026-12-23: normal = 60/s (cena agora desenha 50-60; divider 2 perdia quadros e travava em 30)
        // 2026-12-23: minimizada/na bandeja = o controle do orbe some (a WPF para de copiar a imagem da GPU: ~12% a menos)
        Orb.Visibility = modo == "parada" ? Visibility.Hidden : Visibility.Visible;
        SetOrbBrowserVisible(modo != "parada");
        _ = Orb.CoreWebView2.ExecuteScriptAsync($"window.kiraEnergia && kiraEnergia('{(cenaParada ? "parada" : modo)}')");
    }

    /// <summary>2026-12-23: avisa o Chromium que a página está invisível (para quadros e GPU de verdade).</summary>
    private void SetOrbBrowserVisible(bool visible)
    {
        try
        {
            var bf = System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic;
            var baseObj = typeof(Microsoft.Web.WebView2.Wpf.WebView2CompositionControl).GetField("m_webview2Base", bf)?.GetValue(Orb);
            if (baseObj?.GetType().GetField("<CoreWebView2Controller>k__BackingField", bf)?.GetValue(baseObj) is Microsoft.Web.WebView2.Core.CoreWebView2Controller c)
            {
                if (c.IsVisible != visible) { c.IsVisible = visible; OrbLog($"orb navegador visivel={visible}"); }
                return;
            }
            OrbLog("orb navegador: controller não achado");
        }
        catch (Exception ex) { OrbLog("orb navegador visivel falhou: " + ex.Message); }
    }

    private void SetOrbFpsDivider(int divider)
    {
        try
        {
            var fld = typeof(Microsoft.Web.WebView2.Wpf.WebView2CompositionControl).GetField("_d3dImage", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic);
            var img = fld?.GetValue(Orb);
            var prop = img?.GetType().GetProperty("FpsDivider", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Public);
            prop?.SetValue(img, divider);
            OrbLog($"orb fps divider={divider} ok={prop is not null}");
        }
        catch (Exception ex) { OrbLog("orb fps divider falhou: " + ex.Message); }
    }

    private static void OrbLog(string t) { try { System.IO.File.AppendAllText(System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "erros.log"), $"{DateTime.Now:yyyy-MM-dd HH:mm:ss} {t}{Environment.NewLine}"); } catch (Exception) { } }

    /// <summary>2026-12-20 desempenho: os brilhos borrados (DropShadowEffect) eram refeitos a cada quadro da cena em
    /// toda a janela; guardados como imagem na placa de vídeo (BitmapCache) só se refazem quando o elemento muda.</summary>
    private void CacheGlowEffects()
    {
        void Walk(DependencyObject d)
        {
            if (d is UIElement u && u.Effect is not null && u.CacheMode is null) u.CacheMode = new BitmapCache();
            for (int i = 0; i < VisualTreeHelper.GetChildrenCount(d); i++) Walk(VisualTreeHelper.GetChild(d, i));
        }
        try { Walk(this); } catch (Exception) { }
    }

    /// <summary>Entrada: as partes chegam uma depois da outra, com uma molinha no fim.</summary>
    private void PlayEntrance()
    {
        Rise(Rail, -40, 0, 0);
        Rise(Clock, 0, -30, 120);
        Rise(Transcript, -30, 0, 200);
        Rise(Dock, 0, 40, 260);
        Rise(SideCards, 40, 0, 320);
        // o relógio "respira" como o neon da interface web
        var breathe = new DoubleAnimation(16, 30, TimeSpan.FromSeconds(1.5)) { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever, EasingFunction = new SineEase() };
        // 2026-11-21: o brilho borrado é caro sem placa de vídeo; 8 quadros por segundo bastam para "respirar"
        Timeline.SetDesiredFrameRate(breathe, 8);
        ClockGlow.BeginAnimation(DropShadowEffect.BlurRadiusProperty, breathe);
    }

    private static void Rise(FrameworkElement el, double dx, double dy, int delayMs)
    {
        var shift = new TranslateTransform(dx, dy);
        var original = el.RenderTransform;
        el.RenderTransform = original is null || original == Transform.Identity ? shift : new TransformGroup { Children = { original, shift } };
        var begin = TimeSpan.FromMilliseconds(delayMs);
        var ease = new BackEase { Amplitude = 0.4, EasingMode = EasingMode.EaseOut };
        el.Opacity = 0;
        el.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(380)) { BeginTime = begin });
        shift.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(dx, 0, TimeSpan.FromMilliseconds(620)) { BeginTime = begin, EasingFunction = ease });
        shift.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(dy, 0, TimeSpan.FromMilliseconds(620)) { BeginTime = begin, EasingFunction = ease });
    }
}
