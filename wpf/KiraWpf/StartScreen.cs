using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Effects;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Threading;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Tela de iniciar sessão (2026-11-21), no desenho da tela da web: rosto da Kira com anéis girando, "KIRA",
/// os sistemas sendo verificados e o botão INICIAR SESSÃO. Some sozinha quando a sessão conecta — inclusive quando
/// a Kira ligou junto com o Windows (--autostart), em que a sessão começa sem clique.
/// </summary>
public partial class MainWindow
{
    private Grid? _start;
    private TextBlock? _startStatus, _startClock, _startDate;
    private Border? _startButton, _startProgress;
    private bool _startShown;

    /// <summary>O botão surge: cresce com um leve quique, aparece e toca o som de surgimento.</summary>
    private void RevealStartButton()
    {
        if (_startButton is null) return;
        _startShown = true;
        _startButton.IsHitTestVisible = true;
        var ease = new BackEase { Amplitude = 0.5, EasingMode = EasingMode.EaseOut };
        var sc = (ScaleTransform)_startButton.RenderTransform;
        sc.BeginAnimation(ScaleTransform.ScaleXProperty, new DoubleAnimation(0.6, 1, TimeSpan.FromMilliseconds(650)) { EasingFunction = ease });
        sc.BeginAnimation(ScaleTransform.ScaleYProperty, new DoubleAnimation(0.6, 1, TimeSpan.FromMilliseconds(650)) { EasingFunction = ease });
        _startButton.BeginAnimation(UIElement.OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(450)));
        try
        {
            var wav = System.IO.Path.Combine(AppContext.BaseDirectory, "surgir.wav");
            if (System.IO.File.Exists(wav)) new System.Media.SoundPlayer(wav).Play();
        }
        catch (Exception)
        {
        }
    }
    private readonly Dictionary<string, TextBlock> _startSys = new();
    private readonly DispatcherTimer _startTimer = new() { Interval = TimeSpan.FromSeconds(1.5) };
    private bool _startBusy;

    private void ShowStartScreen()
    {
        var fresh = _start is null;
        if (fresh)
            BuildStartScreen();
        // 2026-11-22: recém-montada ela já nasce visível; antes isso fazia sair aqui sem ligar a atualização (ficava
        // em "verificando" e o relógio em 00:00:00 até alguém mexer)
        if (!fresh && _start!.Visibility == Visibility.Visible && _startTimer.IsEnabled)
            return;
        if (!fresh) StartLoops(true);
        _start.Visibility = Visibility.Visible;
        _energia = ""; UpdateEnergia();  // 2026-12-23: orbe congelado atrás da tela de início
        _start.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(350)));
        SetStartBusy(false);
        if (_startButton is not null)  // volta escondido: surge de novo (com som) quando der para iniciar
        {
            _startShown = false;
            _startButton.IsHitTestVisible = false;
            _startButton.BeginAnimation(UIElement.OpacityProperty, null);
            _startButton.Opacity = 0;
        }
        _startTimer.Start();
        _ = RefreshStart();
    }

    // 2026-12-20 desempenho: animações "para sempre" da tela de início continuavam marcando tempo com ela escondida
    // (a WPF redesenhava a janela inteira a cada quadro, ~10% de CPU). Agora param ao esconder e voltam ao mostrar.
    private static readonly List<(System.Windows.Media.Animation.IAnimatable Alvo, DependencyProperty Prop, AnimationTimeline Anim)> _startLoops = new();
    private static void Loop(System.Windows.Media.Animation.IAnimatable alvo, DependencyProperty prop, AnimationTimeline anim)
    {
        Timeline.SetDesiredFrameRate(anim, 15);  // 2026-12-22: 15/s nos enfeites (brilhos com sombra custavam a placa)
        _startLoops.Add((alvo, prop, anim));
        alvo.BeginAnimation(prop, anim);
    }
    private static void StartLoops(bool on)
    {
        foreach (var (alvo, prop, anim) in _startLoops) alvo.BeginAnimation(prop, on ? anim : null);
    }

    private void HideStartScreen()
    {
        if (_start is null || _start.Visibility != Visibility.Visible)
            return;
        _startTimer.Stop();
        var fade = new DoubleAnimation(0, TimeSpan.FromMilliseconds(450));
        fade.Completed += (_, _) => { if (_link?.State.Connected == true) { _start.Visibility = Visibility.Collapsed; StartLoops(false); _energia = ""; UpdateEnergia(); } };
        _start.BeginAnimation(OpacityProperty, fade);
    }

    private void SetStartBusy(bool busy)
    {
        _startBusy = busy;
        if (_startButton is null || _startProgress is null)
            return;
        _startButton.Visibility = busy ? Visibility.Collapsed : Visibility.Visible;
        _startProgress.Visibility = busy ? Visibility.Visible : Visibility.Collapsed;
    }

    private static Ellipse Ring(double size, string color, double thick, DoubleCollection? dash, double seconds, bool reverse = false)
    {
        var rot = new RotateTransform();
        var e = new Ellipse
        {
            Width = size, Height = size, Stroke = Hex(color), StrokeThickness = thick, StrokeDashArray = dash,
            StrokeDashCap = PenLineCap.Round, RenderTransformOrigin = new Point(0.5, 0.5), RenderTransform = rot, IsHitTestVisible = false,
        };
        Loop(rot, RotateTransform.AngleProperty, new DoubleAnimation(reverse ? 360 : 0, reverse ? 0 : 360, TimeSpan.FromSeconds(seconds)) { RepeatBehavior = RepeatBehavior.Forever });
        return e;
    }

    private void BuildStartScreen()
    {
        _start = new Grid { Background = new RadialGradientBrush(A("#1A0B2E", 0xE6), A("#05030C", 0xF5)) { RadiusX = 0.8, RadiusY = 0.8 } };
        Panel.SetZIndex(_start, 500);

        // HUD nas bordas, como a web
        StackPanel Hud(HorizontalAlignment h, VerticalAlignment v, params UIElement[] items)
        {
            var s = new StackPanel { HorizontalAlignment = h, VerticalAlignment = v, Margin = new Thickness(36, 28, 36, 28) };
            foreach (var i in items) s.Children.Add(i);
            return s;
        }
        _startClock = T("00:00:00", 20, "#F0ABFC", FontWeights.Black, Orbitron);
        _startDate = T("", 10, "#A5F3FC", FontWeights.Bold, Orbitron);
        _startClock.HorizontalAlignment = _startDate.HorizontalAlignment = HorizontalAlignment.Right;
        _start.Children.Add(Hud(HorizontalAlignment.Left, VerticalAlignment.Top, T("KIRA // NÚCLEO V8", 10, "#C4B5FD", FontWeights.Bold, Orbitron), T("interface WPF", 9.5, "#8F86B8")));
        _start.Children.Add(Hud(HorizontalAlignment.Right, VerticalAlignment.Top, _startClock, _startDate));
        _start.Children.Add(Hud(HorizontalAlignment.Left, VerticalAlignment.Bottom, T("VOZ KORE · GEMINI LIVE", 9.5, "#8F86B8", FontWeights.Bold, Orbitron)));

        var card = new Border
        {
            Width = 430, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center,
            CornerRadius = new CornerRadius(28), Padding = new Thickness(36, 30, 36, 32), BorderThickness = new Thickness(1.2),
            BorderBrush = new LinearGradientBrush(A("#F0ABFC", 0xAA), A("#22D3EE", 0x88), 45),
            Background = new LinearGradientBrush(A("#1E1038", 0xD9), A("#0B0718", 0xE6), 90),
        };
        // 2026-12-23: o brilho grande fica num fundo PARADO atrás do cartão (com os anéis girando dentro do cartão, o
        // brilho era refeito a cada quadro: ~29% da GPU só na tela de início). Mesma aparência.
        var cardGlow = new Border
        {
            HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, IsHitTestVisible = false,
            CornerRadius = new CornerRadius(28), Background = new SolidColorBrush(A("#1E1038", 0xD9)),
            Effect = new DropShadowEffect { Color = C("#A855F7"), BlurRadius = 60, ShadowDepth = 0, Opacity = 0.45 },
            CacheMode = new BitmapCache(),
        };
        card.SizeChanged += (_, e) => { cardGlow.Width = e.NewSize.Width; cardGlow.Height = e.NewSize.Height; };
        _start.Children.Add(cardGlow);
        var col = new StackPanel();
        card.Child = col;

        // rosto com anéis
        var face = new Grid { Width = 172, Height = 172, HorizontalAlignment = HorizontalAlignment.Center };
        face.Children.Add(Ring(166, "#40C4A0FF", 1, new DoubleCollection { 1, 4 }, 40, true));
        face.Children.Add(new Ellipse { Width = 146, Height = 146, IsHitTestVisible = false, Stroke = new LinearGradientBrush(C("#F0ABFC"), C("#A855F7"), 0), StrokeThickness = 2.4, StrokeDashArray = new DoubleCollection { 22, 60 }, StrokeDashCap = PenLineCap.Round, RenderTransformOrigin = new Point(0.5, 0.5) }.Also(e =>
        {
            var r = new RotateTransform();
            e.RenderTransform = r;
            Loop(r, RotateTransform.AngleProperty, new DoubleAnimation(0, 360, TimeSpan.FromSeconds(6)) { RepeatBehavior = RepeatBehavior.Forever });
        }));
        face.Children.Add(Ring(126, "#B35EEAD4", 1.5, new DoubleCollection { 10, 6, 2, 6 }, 12, true));
        var folder = FindInterfaceFolder();
        if (folder is not null)
        {
            try
            {
                var img = new BitmapImage();
                img.BeginInit();
                img.UriSource = new Uri(System.IO.Path.Combine(folder, "assets", "ui", "Kira_rosto.png"));
                img.DecodePixelWidth = 240;
                img.CacheOption = BitmapCacheOption.OnLoad;
                img.EndInit();
                face.Children.Add(new Ellipse { Width = 104, Height = 104, Fill = new ImageBrush(img) { Stretch = Stretch.UniformToFill }, Effect = new DropShadowEffect { Color = C("#F472B6"), BlurRadius = 30, ShadowDepth = 0, Opacity = 0.7 } });
            }
            catch (Exception)
            {
            }
        }
        var breathe = new ScaleTransform(1, 1);
        face.RenderTransformOrigin = new Point(0.5, 0.5);
        face.RenderTransform = breathe;
        var pulse = new DoubleAnimation(1, 1.04, TimeSpan.FromSeconds(1.8)) { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever, EasingFunction = new SineEase() };
        Loop(breathe, ScaleTransform.ScaleXProperty, pulse);
        Loop(breathe, ScaleTransform.ScaleYProperty, pulse);
        col.Children.Add(face);

        var label = T("SISTEMA DE ASSISTÊNCIA INTELIGENTE", 9.5, "#C4B5FD", FontWeights.Bold, Orbitron);
        label.HorizontalAlignment = HorizontalAlignment.Center;
        label.Margin = new Thickness(0, 14, 0, 2);
        col.Children.Add(label);
        var title = T("KIRA", 52, "#FFFFFF", FontWeights.Black, Orbitron);
        title.HorizontalAlignment = HorizontalAlignment.Center;
        title.Foreground = new LinearGradientBrush(C("#F0ABFC"), C("#A855F7"), 0);
        title.Effect = new DropShadowEffect { Color = C("#E879F9"), BlurRadius = 26, ShadowDepth = 0, Opacity = 0.8 };
        title.CacheMode = new BitmapCache();  // 2026-12-23: brilho do título guardado (não refaz a cada quadro)
        col.Children.Add(title);

        // sistemas
        var sys = new Border { Margin = new Thickness(0, 16, 0, 0), Padding = new Thickness(14, 8, 14, 8), CornerRadius = new CornerRadius(14), Background = BA("#FFFFFF", 0x0A), BorderBrush = BA("#A78BFA", 0x33), BorderThickness = new Thickness(1) };
        var sysCol = new StackPanel();
        foreach (var (k, name) in new[] { ("livekit", "Voz · LiveKit"), ("brain", "Cérebro · Gemini"), ("whatsapp", "WhatsApp") })
        {
            var row = new DockPanel { Margin = new Thickness(0, 3, 0, 3) };
            var st = T("verificando", 11.5, "#FACC15", FontWeights.SemiBold);
            DockPanel.SetDock(st, System.Windows.Controls.Dock.Right);
            row.Children.Add(st);
            row.Children.Add(T(name, 12, "#DDD6FE"));
            sysCol.Children.Add(row);
            _startSys[k] = st;
        }
        sys.Child = sysCol;
        col.Children.Add(sys);

        _startStatus = T("Verificando…", 11.5, "#A99BD6");
        _startStatus.HorizontalAlignment = HorizontalAlignment.Center;
        _startStatus.TextAlignment = TextAlignment.Center;
        _startStatus.TextWrapping = TextWrapping.Wrap;
        _startStatus.Margin = new Thickness(0, 14, 0, 14);
        col.Children.Add(_startStatus);

        // botão
        var btnText = T("INICIAR SESSÃO", 14, "#FFFFFF", FontWeights.Black, Orbitron);
        btnText.HorizontalAlignment = HorizontalAlignment.Center;
        btnText.VerticalAlignment = VerticalAlignment.Center;
        _startButton = new Border
        {
            Height = 54, CornerRadius = new CornerRadius(27), Cursor = Cursors.Hand, Child = btnText,
            Background = new LinearGradientBrush(C("#EC4899"), C("#8B5CF6"), 0),
            Effect = new DropShadowEffect { Color = C("#EC4899"), BlurRadius = 28, ShadowDepth = 0, Opacity = 0.6 },
        };
        // 2026-11-22: o botão só aparece quando dá para iniciar, com animação de surgimento e som
        _startButton.Opacity = 0;
        _startButton.IsHitTestVisible = false;
        _startButton.RenderTransformOrigin = new Point(0.5, 0.5);
        _startButton.RenderTransform = new ScaleTransform(0.6, 0.6);
        var glow = (DropShadowEffect)_startButton.Effect;
        Loop(glow, DropShadowEffect.OpacityProperty, new DoubleAnimation(0.35, 0.85, TimeSpan.FromSeconds(1.4)) { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever });
                _startButton.MouseLeftButtonUp += async (_, _) =>
        {
            if (_link is null || _startBusy || !_startShown)
                return;
            SetStartBusy(true);
            _startStatus!.Text = "Conectando a sessão…";
            await _link.Session(true);
        };
        col.Children.Add(_startButton);

        // barra de progresso (enquanto conecta)
        var fill = new Border { Width = 120, HorizontalAlignment = HorizontalAlignment.Left, CornerRadius = new CornerRadius(3), Background = new LinearGradientBrush(C("#F0ABFC"), C("#22D3EE"), 0), RenderTransform = new TranslateTransform() };
        Loop(((TranslateTransform)fill.RenderTransform), TranslateTransform.XProperty, new DoubleAnimation(-120, 360, TimeSpan.FromSeconds(1.3)) { RepeatBehavior = RepeatBehavior.Forever });
        _startProgress = new Border { Height = 6, CornerRadius = new CornerRadius(3), Background = BA("#FFFFFF", 0x14), ClipToBounds = true, Child = fill, Margin = new Thickness(0, 24, 0, 24), Visibility = Visibility.Collapsed };
        col.Children.Add(_startProgress);

        _start.Children.Add(card);
        _startTimer.Tick += async (_, _) => await RefreshStart();
        Root.Children.Add(_start);
    }

    private async Task RefreshStart()
    {
        var now = DateTime.Now;
        if (_startClock is not null)
        {
            _startClock.Text = now.ToString("HH:mm:ss");
            _startDate!.Text = now.ToString("dd/MM/yyyy · dddd").ToUpperInvariant();
        }
        var boot = await Api.Get("/api/boot/state");
        if (boot is null)
        {
            _startStatus!.Text = "Esperando o servidor da Kira…";
            return;
        }
        void Sys(string k, bool ok, string okText, string waitText)
        {
            _startSys[k].Text = ok ? okText : waitText;
            _startSys[k].Foreground = Hex(ok ? "#34D399" : "#FACC15");
        }
        Sys("livekit", boot.At("livekit_ready").Bool(), "pronta", "verificando");
        Sys("brain", boot.At("agent_ok").Bool() || boot.At("agent_connected").Bool() || boot.At("gemini_ready").Bool(), "pronto", "acordando");
        var wa = await Api.Get("/api/whatsapp/status");
        Sys("whatsapp", wa.At("data", "logged_in").Bool(), "conectado", wa is null ? "verificando" : "desconectado");
        var can = boot.At("can_start_session").Bool();
        if (!_startBusy)
        {
            _startStatus!.Text = can ? "Tudo pronto. Toque para começar." : (boot.At("livekit_message").Str() is { Length: > 0 } m ? m : "Preparando…");
            _startButton!.IsEnabled = can;
            if (can && !_startShown) RevealStartButton();
        }
    }
}
