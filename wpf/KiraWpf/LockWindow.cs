using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Effects;
using System.Windows.Shapes;
using System.Windows.Threading;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Bloqueio da Kira na WPF (2026-11-21), igual ao da web (kiraLock.js): tela cheia por cima de tudo no monitor
/// principal, relógio, anéis, campo de senha (conferida no servidor) e "segure Espaço para falar". Voz nunca destrava.
/// O servidor acha esta janela pelo título e prende teclado/mouse nela (kira_lock_guard); os outros monitores
/// continuam cobertos pelas capas do servidor. Sem resposta da WPF, a trava se solta sozinha em 90 s (sinal de vida).
/// </summary>
public sealed class LockWindow : Window
{
    public const string WindowTitle = "Kira bloqueio WPF";
    private readonly DispatcherTimer _poll = new() { Interval = TimeSpan.FromSeconds(1.5) };
    private readonly TextBlock _clock, _date, _msg, _mic;
    private readonly PasswordBox _pass;
    private readonly Border _go, _face;
    private LockConfig _cfg = LockConfig.Load();
    private int _fillTick;
    private readonly Dictionary<string, (TextBlock Value, TextBlock Sub)> _blocks = new();

    /// <summary>Monta a tela (de novo a cada bloqueio: o usuário pode ter mudado o desenho nas Configurações).</summary>
    private void BuildContent()
    {
        _cfg = LockConfig.Load();
        foreach (var el in new FrameworkElement[] { _clock, _date, _pass, _go, _face, _msg, _mic })
            if (el.Parent is Panel p) p.Children.Remove(el);
            else if (el.Parent is Border b) b.Child = null;
            else if (el.Parent is Decorator d) d.Child = null;
        var w = SystemParameters.PrimaryScreenWidth;
        var h = SystemParameters.PrimaryScreenHeight;
        var scale = Math.Clamp(h / 900.0, 0.75, 1.4);
        var row = new DockPanel();
        DockPanel.SetDock(_go, System.Windows.Controls.Dock.Right);
        row.Children.Add(_go);
        DockPanel.SetDock(_face, System.Windows.Controls.Dock.Right);  // 2026-11-24: rosto (UniFace) ao lado da senha
        row.Children.Add(_face);
        row.Children.Add(_pass);
        var passBox = new Border { CornerRadius = new CornerRadius(24), Padding = new Thickness(2), BorderThickness = new Thickness(1), BorderBrush = BA("#C084FC", 0x88), Background = BA("#FFFFFF", 0x10), Child = row };
        var extra = new StackPanel { Children = { _msg, _mic } };
        var card = LockDesign.Card(_clock, _date, passBox, extra, scale);
        _blocks.Clear();
        Content = LockDesign.Compose(_cfg, w, h, card, scale, _blocks);
    }
    private bool _locked, _holding, _busy;
    private readonly Func<bool, Task>? _setMic;

    public LockWindow(Func<bool, Task>? setMic)
    {
        _setMic = setMic;
        Title = WindowTitle;
        WindowStyle = WindowStyle.None;
        ResizeMode = ResizeMode.NoResize;
        ShowInTaskbar = false;
        Topmost = true;
        Left = 0;
        Top = 0;
        Width = SystemParameters.PrimaryScreenWidth;
        Height = SystemParameters.PrimaryScreenHeight;
        Background = new RadialGradientBrush(C("#1A0B2E"), C("#05030A")) { RadiusX = 0.75, RadiusY = 0.75 };
        ShowActivated = true;

        // 2026-11-22: visual "Vitrine" (escolhido pelo usuário), montado por LockDesign com o que ele definiu nas
        // Configurações > Tela de bloqueio (fundo, blocos e onde cada um fica)
        _clock = T("00:00", 64, "#FFFFFF", FontWeights.Black, Orbitron);
        _date = T("", 15, "#C4B5FD");
        _pass = new PasswordBox
        {
            Height = 44, FontSize = 16, Foreground = Brushes.White, CaretBrush = Brushes.White, Background = Brushes.Transparent, BorderThickness = new Thickness(0),
            VerticalContentAlignment = VerticalAlignment.Center, Padding = new Thickness(16, 0, 8, 0),
        };
        _go = new Border { Width = 44, Height = 44, CornerRadius = new CornerRadius(22), Cursor = Cursors.Hand, Background = new LinearGradientBrush(C("#EC4899"), C("#8B5CF6"), 0), Child = Center(T("→", 20, "#FFFFFF", FontWeights.Bold)) };
        _go.MouseLeftButtonUp += async (_, _) => await TryUnlock();
        _face = new Border { Width = 44, Height = 44, Margin = new Thickness(0, 0, 6, 0), CornerRadius = new CornerRadius(22), Cursor = Cursors.Hand, ToolTip = "Entrar com o rosto", Background = BA("#FFFFFF", 0x18), Visibility = Visibility.Collapsed, Child = Center(T("🙂", 20, "#FFFFFF")) };
        _face.MouseLeftButtonUp += async (_, _) => await TryFace();
        _msg = T("", 13, "#FDA4AF");
        _msg.Margin = new Thickness(4, 10, 0, 0);
        _mic = T("Segure Espaço para falar com a Kira · a voz não destrava", 11.5, "#A99BD6");
        _mic.Margin = new Thickness(4, 8, 0, 0);
        _mic.TextWrapping = TextWrapping.Wrap;
        BuildContent();

        _pass.KeyDown += async (_, e) => { if (e.Key == Key.Enter) await TryUnlock(); };
        PreviewKeyDown += (_, e) =>
        {
            if (e.Key == Key.Space && !_pass.IsKeyboardFocusWithin) { e.Handled = true; if (!e.IsRepeat) Hold(true); }
            else if (e.Key == Key.System && e.SystemKey == Key.F4) e.Handled = true;  // Alt+F4 não fecha
        };
        PreviewKeyUp += (_, e) => { if (e.Key == Key.Space && !_pass.IsKeyboardFocusWithin) { e.Handled = true; Hold(false); } };
        Closing += (_, e) => { if (_locked) e.Cancel = true; };
        _poll.Tick += async (_, _) => await Poll();
    }

    private static string? FacePath()
    {
        for (var d = new System.IO.DirectoryInfo(AppContext.BaseDirectory); d is not null; d = d.Parent)
        {
            var f = System.IO.Path.Combine(d.FullName, "interface", "assets", "ui", "Kira_rosto.png");
            if (System.IO.File.Exists(f)) return f;
        }
        return null;
    }

    private static TextBlock Center(TextBlock t) { t.HorizontalAlignment = HorizontalAlignment.Center; t.TextAlignment = TextAlignment.Center; return t; }

    /// <summary>Cria a janela escondida (o servidor precisa achá-la) e começa a vigiar o estado do bloqueio.</summary>
    public void Arm()
    {
        Opacity = 0;
        Show();
        Hide();
        Opacity = 1;
        _poll.Start();
        _ = Poll();
    }

    private async Task Poll()
    {
        if (_busy) return;
        _busy = true;
        try
        {
            var st = await Api.Get("/api/lock/state");  // também é o sinal de vida da trava
            if (st is null) return;
            var locked = st.At("locked").Bool();
            _face.Visibility = st.At("has_face").Bool() ? Visibility.Visible : Visibility.Collapsed;
            if (locked && !_locked) Engage();
            else if (!locked && _locked) Release();
            var now = DateTime.Now;
            // 2026-11-22: com o PC bloqueado os blocos (monitor do PC, música, lembrete...) seguem ao vivo, a cada ~3 s
            if (_locked && ++_fillTick % 2 == 0) _ = LockDesign.Fill(_cfg, _blocks);
            _clock.Text = now.ToString("HH:mm");
            _date.Text = now.ToString("dddd, d 'de' MMMM");
        }
        finally
        {
            _busy = false;
        }
    }

    private void Engage()
    {
        _locked = true;
        BuildContent();
        _ = LockDesign.Fill(_cfg, _blocks);
        _msg.Text = "";
        Left = 0;
        Top = 0;
        Width = SystemParameters.PrimaryScreenWidth;
        Height = SystemParameters.PrimaryScreenHeight;
        Show();
        Topmost = true;
        Activate();
        BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(500)));
        _pass.Focus();
        LockCovers.Show(FacePath(), _cfg);  // 2026-11-22: os outros monitores, contados agora (um 3º monitor também)
    }

    private void Release()
    {
        _locked = false;
        LockCovers.Hide();
        Hold(false);
        var fade = new DoubleAnimation(0, TimeSpan.FromMilliseconds(700));
        fade.Completed += (_, _) => { if (!_locked) { Hide(); BeginAnimation(OpacityProperty, null); Opacity = 1; } };
        BeginAnimation(OpacityProperty, fade);
    }

    private async Task TryFace()
    {
        _msg.Foreground = B("#C4B5FD");
        _msg.Text = "Olhe para a câmera…";
        var r = await Api.Send("/api/lock/face_unlock", new { });
        if (r.At("ok").Bool()) { Release(); return; }
        _msg.Foreground = B("#FDA4AF");
        _msg.Text = r.At("error").Str("Rosto não reconhecido. Use a senha.");
        _pass.Focus();
    }

    private async Task TryUnlock()
    {
        var pw = _pass.Password;
        _pass.Clear();
        if (pw.Length == 0) return;
        _msg.Foreground = B("#C4B5FD");
        _msg.Text = "Conferindo…";
        var r = await Api.Send("/api/lock/unlock", new { password = pw });
        if (r.At("ok").Bool())
        {
            Release();
            return;
        }
        _msg.Foreground = B("#FDA4AF");
        _msg.Text = r.At("error").Str("Senha errada.");
        var shake = new TranslateTransform();
        ((FrameworkElement)Content).RenderTransform = shake;
        shake.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimationUsingKeyFrames
        {
            Duration = TimeSpan.FromMilliseconds(400),
            KeyFrames = { new LinearDoubleKeyFrame(-14, KeyTime.FromPercent(0.15)), new LinearDoubleKeyFrame(12, KeyTime.FromPercent(0.4)), new LinearDoubleKeyFrame(-8, KeyTime.FromPercent(0.65)), new LinearDoubleKeyFrame(0, KeyTime.FromPercent(1)) },
        });
    }

    private void Hold(bool on)
    {
        if (_holding == on) return;
        _holding = on;
        _mic.Text = on ? "Ouvindo… solte para desligar" : "Segure Espaço para ativar o mic";
        _mic.Foreground = B(on ? "#34D399" : "#A99BD6");
        if (_locked || !on) _ = _setMic?.Invoke(on);
    }
}
