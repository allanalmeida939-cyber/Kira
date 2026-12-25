using System.Text.Json;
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
/// "Kira programando" na WPF (2026-11-22), como o coderPanel.js da web, mais caprichado: cartão no canto de baixo,
/// anel girando enquanto trabalha, o passo atual em destaque (entra com animação), os passos anteriores descendo, a
/// dúvida dela quando para para perguntar, "vai ficar assim", o relatório no fim e o tempo. Lê /api/coder/current.
/// </summary>
public partial class MainWindow
{
    private Border? _coder;
    private TextBlock? _cTitle, _cSub, _cAi, _cCur, _cTime;
    private StackPanel? _cHist, _cExtra;
    private Ellipse? _cRing;
    private Border? _cBtn, _cOpen;
    private Border? _cBar;
    private TextBlock? _cUse;
    private readonly DispatcherTimer _coderTimer = new() { Interval = TimeSpan.FromSeconds(1) };
    private string _cJob = "", _cState = "", _cDismissed = "", _cRepKey = "", _cExtraKey = "";
    private int _cLines;
    private double _cStart, _cEnd;
    private readonly List<string> _cHistory = new();
    private bool _cBusy;

    private static readonly (string Tipo, string Titulo, string Cor)[] CoderReport =
    {
        ("fiz", "O que fiz", "#4FFF8A"), ("problema", "Problemas que tinha", "#FFB84F"), ("caminho", "No caminho", "#FF8A9C"),
        ("testei", "Como testei", "#4FD6FF"), ("conferir", "Para você conferir", "#D8C4FF"),
    };

    private bool CoderRunning => _cState is "rodando" or "na fila" or "esperando" or "pausado";

    private bool _cSpin;
    private void SpinCoderRing(bool on)
    {
        if (_cRing is null || on == _cSpin) return;
        _cSpin = on;
        ((RotateTransform)_cRing.RenderTransform).BeginAnimation(RotateTransform.AngleProperty, on ? new DoubleAnimation(0, 360, TimeSpan.FromSeconds(1)) { RepeatBehavior = RepeatBehavior.Forever } : null);
    }

    private void StartCoderPanel()
    {
        var head = new DockPanel { Margin = new Thickness(0, 0, 0, 10) };
        _cRing = new Ellipse { Width = 20, Height = 20, StrokeThickness = 2.4, Stroke = new LinearGradientBrush(C("#4FFF8A"), A("#4FFF8A", 0x10), 0), RenderTransformOrigin = new Point(0.5, 0.5), RenderTransform = new RotateTransform(), VerticalAlignment = VerticalAlignment.Top };
        // 2026-12-20 desempenho: o anel só gira com trabalho rodando (girava escondido desde a abertura)
        DockPanel.SetDock(_cRing, System.Windows.Controls.Dock.Right);
        head.Children.Add(_cRing);
        // como na web: a raposa da Kira no lugar da estrela
        var fox = new Border { Width = 34, Height = 34, CornerRadius = new CornerRadius(10), Margin = new Thickness(0, 0, 10, 0), VerticalAlignment = VerticalAlignment.Top, Background = BA("#A26BFF", 0x22), Effect = new DropShadowEffect { Color = C("#A26BFF"), BlurRadius = 12, ShadowDepth = 0, Opacity = 0.8 } };
        if (LockDesign.Picture(LockDesign.Asset("kira_fox_bar.png"), 96) is { } foxImg) fox.Child = new Image { Source = foxImg, Margin = new Thickness(3) };
        head.Children.Add(fox);
        var titles = new StackPanel();
        _cTitle = new TextBlock { FontSize = 13, FontWeight = FontWeights.SemiBold, Foreground = Hex("#ECE8FF"), TextTrimming = TextTrimming.CharacterEllipsis };
        _cSub = new TextBlock { FontSize = 11, Foreground = Hex("#8F88AD") };
        _cAi = new TextBlock { FontSize = 10.5, Foreground = Hex("#D8C4FF"), Margin = new Thickness(0, 3, 0, 0) };
        titles.Children.Add(_cTitle);
        titles.Children.Add(_cSub);
        titles.Children.Add(_cAi);
        head.Children.Add(titles);
        _cExtra = new StackPanel();
        _cSteps = new StackPanel { Margin = new Thickness(0, 0, 0, 8), Visibility = Visibility.Collapsed };
        _cCur = new TextBlock { FontSize = 12.5, Foreground = Hex("#ECE8FF"), TextWrapping = TextWrapping.Wrap, LineHeight = 18 };
        var cur = new Border { Child = _cCur, Padding = new Thickness(11, 9, 11, 9), CornerRadius = new CornerRadius(10), Background = BA("#FFFFFF", 0x0D), BorderBrush = BA("#A26BFF", 0x44), BorderThickness = new Thickness(1), Margin = new Thickness(0, 0, 0, 8) };
        _cHist = new StackPanel { Margin = new Thickness(2, 0, 0, 8) };
        _cTime = new TextBlock { FontSize = 11, Foreground = Hex("#8F88AD"), VerticalAlignment = VerticalAlignment.Center, Text = "0:00" };
        _cBtn = Pill("Parar", "#A26BFF", false, async () =>
        {
            if (CoderRunning) await Api.Send("/api/wpf/coder/cancel", new { });
            else { _cDismissed = _cJob; HideCoder(); await Api.Send("/api/wpf/coder/close", new { }); }
        });
        // 2026-12-24: "Abrir" mostra o projeto pronto; ao lado do tempo, quanto da cota de código já foi
        _cOpen = Pill("Abrir", "#4FFF8A", true, async () => await Api.Send("/api/wpf/coder/abrir", new { }));
        _cOpen.Margin = new Thickness(0, 0, 8, 0);
        _cOpen.Visibility = Visibility.Collapsed;
        _cUse = new TextBlock { FontSize = 10, Foreground = Hex("#6F6890"), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(8, 0, 6, 0), TextTrimming = TextTrimming.CharacterEllipsis };
        var foot = new DockPanel { Margin = new Thickness(0, 4, 0, 0) };
        DockPanel.SetDock(_cBtn, System.Windows.Controls.Dock.Right);
        DockPanel.SetDock(_cOpen, System.Windows.Controls.Dock.Right);
        foot.Children.Add(_cBtn);
        foot.Children.Add(_cOpen);
        DockPanel.SetDock(_cTime, System.Windows.Controls.Dock.Left);
        foot.Children.Add(_cTime);
        foot.Children.Add(_cUse);
        var col = new StackPanel();
        col.Children.Add(head);
        col.Children.Add(_cSteps);
        col.Children.Add(_cExtra);
        col.Children.Add(cur);
        col.Children.Add(_cHist);
        col.Children.Add(new Border { Height = 1, Background = BA("#FFFFFF", 0x14), Margin = new Thickness(-14, 0, -14, 6) });
        col.Children.Add(foot);
        _coder = new Border
        {
            Width = 360, Child = col, Padding = new Thickness(14, 12, 14, 10), CornerRadius = new CornerRadius(16),
            Background = new LinearGradientBrush(A("#2A1A4D", 0xF0), A("#0B0814", 0xF2), 120), BorderBrush = BA("#A26BFF", 0x88), BorderThickness = new Thickness(1.2),
            Effect = new DropShadowEffect { Color = C("#A26BFF"), BlurRadius = 30, ShadowDepth = 0, Opacity = 0.4 },
            HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Bottom, Margin = new Thickness(0, 0, 80, 26),
            Visibility = Visibility.Collapsed, RenderTransform = new TranslateTransform(0, 30), Cursor = Cursors.Arrow,
        };
        Panel.SetZIndex(_coder, 750);
        Root.Children.Add(_coder);
        _coderTimer.Tick += async (_, _) => await PollCoder();
        _coderTimer.Start();
    }

    private void HideCoder()
    {
        _coderTimer.Interval = TimeSpan.FromSeconds(5); // 2026-12-23: parado = consulta a cada 5 s (era 1 s sempre)
        SpinCoderRing(false);
        if (_coder is null || _coder.Visibility != Visibility.Visible) return;
        var away = new DoubleAnimation(0, TimeSpan.FromMilliseconds(250));
        away.Completed += (_, _) => _coder.Visibility = Visibility.Collapsed;
        _coder.BeginAnimation(OpacityProperty, away);
    }

    private void ShowCoder()
    {
        _coderTimer.Interval = TimeSpan.FromSeconds(1);
        if (_coder is null || _coder.Visibility == Visibility.Visible) return;
        _coder.Visibility = Visibility.Visible;
        _coder.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(300)));
        ((TranslateTransform)_coder.RenderTransform).BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(30, 0, TimeSpan.FromMilliseconds(420)) { EasingFunction = new BackEase { Amplitude = 0.4, EasingMode = EasingMode.EaseOut } });
    }

    private async Task PollCoder()
    {
        if (_cBusy || _coder is null) return;
        _cBusy = true;
        try
        {
            var r = await Api.Get($"/api/coder/current?since={(_cJob.Length > 0 ? _cLines : 0)}");
            var j = r.At("job");
            if (j is null || j.Value.ValueKind != JsonValueKind.Object) { HideCoder(); return; }
            var id = j.At("id").Str();
            if (id != _cJob)
            {
                _cJob = id; _cLines = 0; _cHistory.Clear(); _cHist!.Children.Clear(); _cRepKey = ""; _cExtraKey = "";
                if (j.At("total").Num() > 0) { _cBusy = false; await PollCoder(); return; }
            }
            var lines = j.At("linhas").Items().ToList();
            _cLines += lines.Count;
            foreach (var l in lines)
            {
                var x = (JsonElement?)l;
                var txt = x.At("txt").Str();
                if (txt.Length == 0) continue;
                if (_cCur!.Text.Length > 0 && x.At("tipo").Str() != "passo") PushHistory(_cCur.Text);
                if (x.At("tipo").Str() == "passo") PushHistory(txt);
                else SetCurrent(txt);
            }
            _cState = j.At("estado").Str();
            _cStart = j.At("inicio").Num();
            _cEnd = j.At("fim").Num();
            var rep = j.At("relatorio").Items().ToList();
            var now = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
            var recent = CoderRunning || (_cEnd > 0 && now - _cEnd < (rep.Count > 0 ? 6 * 3600 : 40));
            if (!recent || _cDismissed == id) { HideCoder(); return; }
            ShowCoder();
            var what = j.At("minha_ideia") is { ValueKind: JsonValueKind.True } ? "Ideia minha" : j.At("tipo").Str() switch { "projeto" => j.At("estado").Str() == "pronto" ? "Pronto" : "Fazendo", "apk" => "APK novo", "kira" => "Mexendo em mim", "entender" => "Olhando", "editar" => j.At("estado").Str() == "pronto" ? "Mexi em" : "Mexendo em", _ => "Fazendo" };
            _cTitle!.Text = $"{what}: {j.At("titulo").Str()}";
            _cSub!.Text = _cState switch { "rodando" => "trabalhando…", "esperando" => "esperando sua resposta", "na fila" => "na fila", "pausado" => $"continuo sozinha às {DateTimeOffset.FromUnixTimeSeconds((long)j.At("volta").Num()).ToLocalTime():HH:mm}", "pronto" => "pronto!", "cancelado" => "parado", _ => "não terminou" };
            var ai = string.Join(" · ", new[] { j.At("modelo").Str(), j.At("nivel").Str() is { Length: > 0 } n ? "nível " + n : "" }.Where(s => s.Length > 0));
            _cAi!.Text = ai;
            _cAi.Visibility = ai.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
            var ringColor = _cState switch { "pronto" => "#4FFF8A", "esperando" or "pausado" => "#FFB84F", "erro" or "cancelado" => "#FF4F6D", _ => "#4FFF8A" };
            _cRing!.Stroke = CoderRunning && _cState is not ("esperando" or "pausado") ? new LinearGradientBrush(C(ringColor), A(ringColor, 0x10), 0) : Hex(ringColor);
            SpinCoderRing(CoderRunning && _cState is not ("esperando" or "pausado"));
            ((TextBlock)((Border)_cBtn!).Child).Text = CoderRunning ? "Parar" : "Fechar relatório";
            var secs = (int)Math.Max(0, (_cEnd > 0 ? _cEnd : now) - _cStart);
            _cTime!.Text = $"{secs / 60}:{secs % 60:00}";
            _cUse!.Text = j.At("uso").Str() is { Length: > 0 } u ? "cota: " + u : "";
            _cOpen!.Visibility = j.At("abrir") is { ValueKind: JsonValueKind.True } ? Visibility.Visible : Visibility.Collapsed;
            DrawSteps(j);
            DrawCoderExtra(_cState == "esperando" ? j.At("pergunta").Str() : "", j.At("previa").Str(), rep, _cEnd > 0 ? Math.Max(1, (int)Math.Round((_cEnd - _cStart) / 60)) : 0);
        }
        finally
        {
            _cBusy = false;
        }
    }

    private StackPanel? _cSteps;
    private string _cStepsKey = "";

    /// <summary>A lista do que ela vai fazer, com o que já foi feito, a barra e a foto do resultado (2026-12-24).</summary>
    private void DrawSteps(JsonElement? j)
    {
        var steps = j.At("etapas").Items().Select(e => ((JsonElement?)e).At("txt").Str()).ToList();
        var done = j.At("etapas").Items().Select(e => ((JsonElement?)e).At("feita") is { ValueKind: JsonValueKind.True }).ToList();
        var files = j.At("arquivos").Items().Select(e => ((JsonElement?)e).At("nome").Str()).ToList();
        var foto = j.At("foto").Str();
        var key = string.Join("|", steps) + string.Join("", done) + string.Join(",", files) + foto + CoderRunning;
        if (key == _cStepsKey) return;
        _cStepsKey = key;
        _cSteps!.Children.Clear();
        _cSteps.Visibility = steps.Count + files.Count > 0 || foto.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
        if (foto.Length > 0)
        {
            try
            {
                var bmp = new System.Windows.Media.Imaging.BitmapImage();
                bmp.BeginInit();
                bmp.UriSource = new Uri("http://127.0.0.1:3000" + foto);
                bmp.DecodePixelWidth = 340;
                bmp.CacheOption = System.Windows.Media.Imaging.BitmapCacheOption.OnLoad;
                bmp.EndInit();
                _cSteps.Children.Add(new Border { Height = 150, CornerRadius = new CornerRadius(10), Margin = new Thickness(0, 0, 0, 8), BorderBrush = BA("#A26BFF", 0x55), BorderThickness = new Thickness(1), Background = new ImageBrush(bmp) { Stretch = Stretch.UniformToFill, AlignmentY = AlignmentY.Top } });
            }
            catch (UriFormatException) { }
        }
        if (steps.Count > 0 && CoderRunning)
        {
            var part = done.Count(x => x) / (double)steps.Count;
            var track = new Grid { Height = 4, Margin = new Thickness(0, 0, 0, 7) };
            track.Children.Add(new Border { CornerRadius = new CornerRadius(2), Background = BA("#FFFFFF", 0x14) });
            _cBar = new Border { CornerRadius = new CornerRadius(2), Background = Hex("#4FFF8A"), HorizontalAlignment = HorizontalAlignment.Stretch, RenderTransformOrigin = new Point(0, 0.5), RenderTransform = new ScaleTransform(Math.Max(0.02, part), 1) };
            track.Children.Add(_cBar);
            _cSteps.Children.Add(track);
            var next = done.IndexOf(false);
            for (var i = 0; i < steps.Count; i++)
            {
                var now = i == next;
                var row = new DockPanel { Margin = new Thickness(0, 1.5, 0, 1.5) };
                row.Children.Add(new TextBlock { Text = done[i] ? "\uE73E" : now ? "\uE768" : "\uE91F", FontFamily = new FontFamily("Segoe MDL2 Assets"), FontSize = done[i] ? 10.5 : 9, Width = 18, VerticalAlignment = VerticalAlignment.Center, Foreground = Hex(done[i] ? "#4FFF8A" : now ? "#D8C4FF" : "#5B4D86") });
                row.Children.Add(new TextBlock { Text = steps[i], FontSize = 11.5, TextTrimming = TextTrimming.CharacterEllipsis, FontWeight = now ? FontWeights.SemiBold : FontWeights.Normal, Foreground = Hex(done[i] ? "#8F88AD" : now ? "#ECE8FF" : "#A99BE0") });
                _cSteps.Children.Add(row);
            }
        }
        if (files.Count > 0 && CoderRunning)
            _cSteps.Children.Add(new TextBlock { Text = $"{files.Count} {(files.Count == 1 ? "arquivo" : "arquivos")}: {string.Join(", ", files.TakeLast(4).Reverse())}{(files.Count > 4 ? "…" : "")}", FontSize = 10.5, Foreground = Hex("#6F6890"), Margin = new Thickness(0, 5, 0, 0), TextTrimming = TextTrimming.CharacterEllipsis });
    }

    private void SetCurrent(string text)
    {
        _cCur!.Text = text;
        var t = new TranslateTransform(0, 8);
        _cCur.RenderTransform = t;
        t.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(8, 0, TimeSpan.FromMilliseconds(320)) { EasingFunction = new CubicEase { EasingMode = EasingMode.EaseOut } });
        _cCur.BeginAnimation(OpacityProperty, new DoubleAnimation(0.2, 1, TimeSpan.FromMilliseconds(320)));
    }

    private void PushHistory(string text)
    {
        if (_cHistory.Count > 0 && _cHistory[^1] == text) return;
        // "Lendo a", "Lendo b (e mais 1)": a linha se atualiza em vez de encher a lista
        if (text.Contains("(e mais ") && _cHistory.Count > 0 && _cHistory[^1].Split(' ')[0] == text.Split(' ')[0] && _cHist!.Children.Count > 0)
        {
            _cHistory[^1] = text;
            ((TextBlock)((StackPanel)_cHist.Children[0]).Children[1]).Text = text;
            return;
        }
        _cHistory.Add(text);
        var dot = new Ellipse { Width = 5, Height = 5, Fill = Hex("#5B4D86"), Margin = new Thickness(0, 0, 8, 0), VerticalAlignment = VerticalAlignment.Center };
        var row = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 1, 0, 1) };
        row.Children.Add(dot);
        row.Children.Add(new TextBlock { Text = text, FontSize = 11, Foreground = Hex("#8F88AD"), TextTrimming = TextTrimming.CharacterEllipsis, MaxWidth = 300 });
        _cHist!.Children.Insert(0, row);
        row.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(300)));
        while (_cHist.Children.Count > 5) _cHist.Children.RemoveAt(_cHist.Children.Count - 1);
    }

    private void DrawCoderExtra(string question, string preview, List<JsonElement> rep, int mins)
    {
        var key = question + "|" + preview + "|" + string.Join(";", rep.Select(r => r.GetRawText())) + "|" + mins;
        if (key == _cExtraKey) return;
        _cExtraKey = key;
        _cExtra!.Children.Clear();
        _cHist!.Visibility = rep.Count > 0 ? Visibility.Collapsed : Visibility.Visible;
        _coder!.Width = rep.Count > 0 ? 400 : 360;
        Border Box(string label, string text, string color)
        {
            var s = new StackPanel();
            s.Children.Add(new TextBlock { Text = label.ToUpperInvariant(), FontSize = 10, FontWeight = FontWeights.SemiBold, Foreground = Hex(color), Margin = new Thickness(0, 0, 0, 3) });
            s.Children.Add(new TextBlock { Text = text, FontSize = 12, Foreground = Hex("#ECE8FF"), TextWrapping = TextWrapping.Wrap });
            return new Border { Child = s, Padding = new Thickness(10, 8, 10, 8), CornerRadius = new CornerRadius(10), Background = BA(color, 0x17), BorderBrush = BA(color, 0x88), BorderThickness = new Thickness(1), Margin = new Thickness(0, 0, 0, 8) };
        }
        if (question.Length > 0) _cExtra.Children.Add(Box("Ela quer saber", question, "#FFB84F"));
        if (preview.Length > 0) _cExtra.Children.Add(Box("Vai ficar assim", preview, "#A26BFF"));
        if (rep.Count == 0) return;
        var list = new StackPanel();
        if (mins > 0) list.Children.Add(new TextBlock { Text = $"Demorou {mins} {(mins == 1 ? "minuto" : "minutos")}", FontSize = 12, FontWeight = FontWeights.SemiBold, Foreground = Hex("#4FFF8A"), Margin = new Thickness(0, 0, 0, 4) });
        foreach (var (tipo, titulo, cor) in CoderReport)
        {
            var items = rep.Where(r => ((JsonElement?)r).At("tipo").Str() == tipo).ToList();
            if (items.Count == 0) continue;
            list.Children.Add(new TextBlock { Text = titulo.ToUpperInvariant(), FontSize = 10, Foreground = Hex("#A99BE0"), Margin = new Thickness(0, 6, 0, 2) });
            foreach (var it in items)
            {
                var row = new DockPanel { Margin = new Thickness(0, 1, 0, 1) };
                var d = new Ellipse { Width = 5, Height = 5, Fill = Hex(cor), Margin = new Thickness(0, 6, 7, 0), VerticalAlignment = VerticalAlignment.Top };
                row.Children.Add(d);
                row.Children.Add(new TextBlock { Text = ((JsonElement?)it).At("txt").Str(), FontSize = 11.5, Foreground = Hex("#ECE8FF"), TextWrapping = TextWrapping.Wrap });
                list.Children.Add(row);
            }
        }
        _cExtra.Children.Add(new ScrollViewer { Content = list, MaxHeight = 300, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Margin = new Thickness(0, 0, 0, 8) });
    }
}
