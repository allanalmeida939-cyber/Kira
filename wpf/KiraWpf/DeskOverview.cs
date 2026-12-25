using System.IO;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Shapes;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// 2026-12-20: widgets no estilo "Overview" (aprovados na prévia kira-wpf-previa.html): letra fina monoespaçada,
/// rótulo com linha de luz, número grande com unidade em ciano, gráfico de linha brilhando e barra ciano→roxo.
/// Processador, placa de vídeo, memória, internet, armazenamento, hoje, Kira e celular são novos; clima, notícias,
/// cotações e tocando agora ganharam este modelo (é o padrão ao adicionar e aparece como "Overview" nos modelos).
/// </summary>
public partial class MainWindow
{
    /// <summary>Tipos que só existem no modelo Overview.</summary>
    private static readonly HashSet<string> OverviewOnly = new() { "cpu", "gpu", "ram", "rede", "disco", "hoje", "kira", "celular" };
    /// <summary>Tipos antigos que ganharam o modelo Overview (5º modelo).</summary>
    private static readonly HashSet<string> OverviewToo = new() { "clima", "noticias", "cotacoes", "musica" };

    private static readonly FontFamily OvFont = new("JetBrains Mono, Cascadia Mono, Consolas");
    private readonly Dictionary<string, List<double>> _ovHist = new();

    private static int DefaultStyle(string kind) => OverviewOnly.Contains(kind) || OverviewToo.Contains(kind) ? 5 : 1;

    // ---------- moldura ----------
    private (Border Node, DockPanel Head, StackPanel Body, StackPanel HeadRight) BuildOverviewFrame(DeskItem w)
    {
        var body = new StackPanel();
        body.Children.Add(OvSmall("carregando…"));
        var head = new DockPanel { Margin = new Thickness(0, 0, 0, 4), Background = Brushes.Transparent, Cursor = System.Windows.Input.Cursors.SizeAll };
        var right = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
        DockPanel.SetDock(right, System.Windows.Controls.Dock.Right);
        head.Children.Add(right);
        var label = new TextBlock { Text = OvTitle(w), FontFamily = OvFont, FontSize = 9, Foreground = Hex("#C9B8FF"), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 8, 0) };
        DockPanel.SetDock(label, System.Windows.Controls.Dock.Left);
        head.Children.Add(label);
        head.Children.Add(new Border
        {
            Height = 1, VerticalAlignment = VerticalAlignment.Center,
            Background = new LinearGradientBrush(new GradientStopCollection { new(A("#FFFFFF", 0xB0), 0), new(A("#BEA0FF", 0x0C), 1) }, 0),
        });
        var col = new StackPanel();
        col.Children.Add(head);
        col.Children.Add(body);
        var node = new Border
        {
            Width = 250, Tag = "desk", Child = col, Padding = new Thickness(16, 13, 16, 14), CornerRadius = new CornerRadius(14),
            Background = new LinearGradientBrush(A("#1E0E3C", 0x9A), A("#0A0618", 0xB8), 90),
            BorderBrush = BA("#B48CFF", 0x48), BorderThickness = new Thickness(1),
            Effect = new DropShadowEffect { BlurRadius = 22, ShadowDepth = 4, Opacity = 0.35 },
        };
        return (node, head, body, right);
    }

    private static string OvTitle(DeskItem w) => w.Kind switch
    {
        "cpu" => "PROCESSADOR", "gpu" => "PLACA DE VÍDEO", "ram" => "MEMÓRIA", "rede" => "INTERNET", "disco" => "ARMAZENAMENTO",
        "clima" => "CLIMA · 5 DIAS", "noticias" => "NOTÍCIAS", "cotacoes" => "COTAÇÕES", "musica" => "TOCANDO AGORA",
        "hoje" => "HOJE", "kira" => "KIRA", "celular" => "CELULAR", _ => w.Kind.ToUpperInvariant(),
    };

    // ---------- peças ----------
    private static TextBlock OvSmall(string text) => new() { Text = text.ToUpperInvariant(), FontFamily = OvFont, FontSize = 9.5, Foreground = Hex("#C9B8FF"), Margin = new Thickness(0, 4, 0, 0), TextWrapping = TextWrapping.Wrap };

    private static TextBlock OvBig(string value, string unit = "")
    {
        var t = new TextBlock { FontFamily = OvFont, FontSize = 26, FontWeight = FontWeights.Light, Foreground = Hex("#F1EDFF"), Margin = new Thickness(0, 6, 0, 0) };
        t.Inlines.Add(new Run(value));
        if (unit.Length > 0) t.Inlines.Add(new Run("  " + unit.ToUpperInvariant()) { FontSize = 12.5, FontWeight = FontWeights.Normal, Foreground = Hex("#67E8F9") });
        return t;
    }

    /// <summary>Linhas com rótulo em ciano: ("BRASIL", "texto").</summary>
    private static TextBlock OvLines(IEnumerable<(string Tag, string Text)> lines)
    {
        var t = new TextBlock { FontFamily = OvFont, FontSize = 10.5, Foreground = Hex("#E2D9FF"), TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 6, 0, 0), LineHeight = 15.5 };
        var first = true;
        foreach (var (tag, text) in lines)
        {
            if (!first) t.Inlines.Add(new LineBreak());
            first = false;
            if (tag.Length > 0) t.Inlines.Add(new Run(tag.ToUpperInvariant() + " ") { Foreground = Hex("#67E8F9") });
            t.Inlines.Add(new Run(text));
        }
        return t;
    }

    private static FrameworkElement OvBar(double pct)
    {
        var g = new Grid { Height = 6, Margin = new Thickness(0, 9, 0, 0) };
        g.Children.Add(new Border { CornerRadius = new CornerRadius(3), Background = BA("#FFFFFF", 0x14) });
        var fill = new Border { CornerRadius = new CornerRadius(3), HorizontalAlignment = HorizontalAlignment.Left, Background = new LinearGradientBrush(C("#22D3EE"), C("#A855F7"), 0) };
        g.Children.Add(fill);
        g.SizeChanged += (_, _) => fill.Width = g.ActualWidth * Math.Clamp(pct / 100, 0, 1);
        return g;
    }

    private FrameworkElement OvSpark(string key, double value, double max, string color)
    {
        if (!_ovHist.TryGetValue(key, out var h)) _ovHist[key] = h = new List<double>();
        h.Add(Math.Clamp(value / Math.Max(1e-6, max), 0, 1));
        while (h.Count > 40) h.RemoveAt(0);
        const double W = 218, H = 36;
        var pts = new PointCollection();
        for (var i = 0; i < h.Count; i++) pts.Add(new Point(W * (40 - h.Count + i) / 39.0, H - 3 - h[i] * (H - 7)));
        var line = new Polyline { Points = pts, Stroke = Hex(color), StrokeThickness = 1.3, StrokeLineJoin = PenLineJoin.Round, Effect = new DropShadowEffect { Color = C(color), BlurRadius = 7, ShadowDepth = 0, Opacity = 0.9 } };
        var cv = new Canvas { Width = W, Height = H, Margin = new Thickness(0, 6, 0, 0), ClipToBounds = false };
        cv.Children.Add(line);
        return cv;
    }

    // ---------- dados do próprio PC (o que a API não manda) ----------
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Auto)]
    private sealed class MemStatus { public uint dwLength = (uint)Marshal.SizeOf(typeof(MemStatus)); public uint dwMemoryLoad; public ulong ullTotalPhys, ullAvailPhys, ullTotalPageFile, ullAvailPageFile, ullTotalVirtual, ullAvailVirtual, ullAvailExtendedVirtual; }
    [DllImport("kernel32.dll", CharSet = CharSet.Auto, SetLastError = true)] private static extern bool GlobalMemoryStatusEx([In, Out] MemStatus buffer);

    private static string? _cpuName, _gpuName;
    private static double _cpuMhz;
    private static void ReadHardwareNames()
    {
        if (_cpuName is not null) return;
        try
        {
            using var k = Microsoft.Win32.Registry.LocalMachine.OpenSubKey(@"HARDWARE\DESCRIPTION\System\CentralProcessor\0");
            _cpuName = (k?.GetValue("ProcessorNameString") as string ?? "Processador").Trim();
            _cpuMhz = Convert.ToDouble(k?.GetValue("~MHz") ?? 0);
        }
        catch (Exception) { _cpuName = "Processador"; }
        try
        {
            using var cls = Microsoft.Win32.Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}");
            foreach (var sub in cls?.GetSubKeyNames() ?? Array.Empty<string>())
            {
                if (!sub.All(char.IsDigit)) continue;
                using var d = cls!.OpenSubKey(sub);
                if (d?.GetValue("DriverDesc") is string name && !name.Contains("Basic", StringComparison.OrdinalIgnoreCase)) { _gpuName = name; break; }
            }
        }
        catch (Exception) { }
        _gpuName ??= "Placa de vídeo";
    }

    private static string ShortCpu(string n)
    {
        n = n.Replace("(R)", "").Replace("(TM)", "").Replace("CPU", "").Replace("  ", " ");
        var at = n.IndexOf('@');
        return (at > 0 ? n[..at] : n).Trim();
    }

    private static string Mbps(double bps) => (bps * 8 / 1_000_000) switch { < 0.1 => "0", < 10 => (bps * 8 / 1_000_000).ToString("0.0"), var v => v.ToString("0") };

    // ---------- conteúdo ----------
    private async Task FillOverview(DeskItem w, StackPanel body)
    {
        var items = new List<UIElement>();
        switch (w.Kind)
        {
            case "cpu":
            {
                ReadHardwareNames();
                var p = await Api.Get("/api/ui/system-stats");
                if (p is null) { items.Add(OvSmall("Kira fora do ar.")); break; }
                var cpu = p.At("cpu_percent").Num();
                items.Add(OvBig($"{cpu:0}%", _cpuMhz > 0 ? $"{_cpuMhz / 1000:0.0} GHz" : ""));
                items.Add(OvSpark(w.Id, cpu, 100, "#67E8F9"));
                items.Add(OvSmall($"{ShortCpu(_cpuName!)} · {Environment.ProcessorCount} núcleos"));
                break;
            }
            case "gpu":
            {
                ReadHardwareNames();
                var p = await Api.Get("/api/ui/system-stats");
                if (p is null) { items.Add(OvSmall("Kira fora do ar.")); break; }
                var g = p.At("gpu", "percent");
                if (g is JsonElement ge && ge.ValueKind == JsonValueKind.Number)
                {
                    items.Add(OvBig($"{ge.GetDouble():0}%", "em uso"));
                    items.Add(OvSpark(w.Id, ge.GetDouble(), 100, "#C084FC"));
                }
                else
                {
                    items.Add(OvBig("—", "sem leitura"));
                    items.Add(OvSmall("o uso só aparece em placas NVIDIA (nvidia-smi)"));
                }
                items.Add(OvSmall(_gpuName!));
                break;
            }
            case "ram":
            {
                var m = new MemStatus();
                if (!GlobalMemoryStatusEx(m)) { items.Add(OvSmall("Memória indisponível.")); break; }
                double total = m.ullTotalPhys / 1073741824.0, used = (m.ullTotalPhys - m.ullAvailPhys) / 1073741824.0;
                items.Add(OvBig($"{used:0.0}", $"/ {total:0} GB"));
                items.Add(OvBar(used / total * 100));
                items.Add(OvSmall($"{m.dwMemoryLoad}% em uso · {total - used:0.0} GB livres"));
                break;
            }
            case "rede":
            {
                var p = await Api.Get("/api/ui/system-stats");
                if (p is null) { items.Add(OvSmall("Kira fora do ar.")); break; }
                double down = p.At("net", "down_bps").Num(), up = p.At("net", "up_bps").Num();
                items.Add(OvBig(Mbps(down), "Mbps ↓"));
                items.Add(OvSpark(w.Id, down * 8 / 1_000_000, 50, "#34D399"));
                items.Add(OvSmall($"↑ {Mbps(up)} Mbps · uso da rede agora"));
                break;
            }
            case "disco":
            {
                try
                {
                    var d = new DriveInfo(System.IO.Path.GetPathRoot(Environment.SystemDirectory) ?? "C:\\");
                    double total = d.TotalSize / 1073741824.0, free = d.AvailableFreeSpace / 1073741824.0;
                    items.Add(OvBig($"{total - free:0}", $"/ {total:0} GB"));
                    items.Add(OvBar((total - free) / total * 100));
                    items.Add(OvSmall($"{d.Name.TrimEnd('\\')} · {free:0} GB livres"));
                }
                catch (Exception) { items.Add(OvSmall("Disco indisponível.")); }
                break;
            }
            case "clima":
            {
                var j = await Api.Get("/api/ui/widgets/weather?city=" + Uri.EscapeDataString(w.City));
                var c = j.At("current");
                if (c is null) { items.Add(OvSmall("Clima indisponível agora.")); break; }
                items.Add(OvBig($"{c.At("temperature_2m").Num():0}°C", $"{c.At("relative_humidity_2m").Num():0}% umid."));
                var d = j.At("daily");
                var times = d.At("time").Items().ToList();
                var max = d.At("temperature_2m_max").Items().ToList();
                var min = d.At("temperature_2m_min").Items().ToList();
                var line = new List<(string, string)>();
                for (var i = 0; i < Math.Min(5, times.Count); i++)
                {
                    var day = DateTime.TryParse(times[i].GetString(), out var dd) ? dd.ToString("ddd").TrimEnd('.') : "";
                    line.Add((day, $"{min[i].GetDouble():0}°/{max[i].GetDouble():0}°"));
                }
                var t = OvLines(Array.Empty<(string, string)>());
                for (var i = 0; i < line.Count; i++)
                {
                    if (i > 0) t.Inlines.Add(new Run(" · "));
                    t.Inlines.Add(new Run(line[i].Item1.ToUpperInvariant() + " ") { Foreground = Hex("#67E8F9") });
                    t.Inlines.Add(new Run(line[i].Item2));
                }
                items.Add(t);
                var desc = WeatherText.GetValueOrDefault((int)c.At("weather_code").Num(), "");
                items.Add(OvSmall($"{j.At("city").Str(w.City)} · {desc}"));
                break;
            }
            case "noticias":
            {
                var j = await Api.Get("/api/ui/widgets/news");
                var list = j.At("items").Items().Take(3).Select(x => ((JsonElement?)x).At("source").Str("") is var s ? (s.Length > 14 ? s[..14] : s, ((JsonElement?)x).At("title").Str()) : ("", "")).ToList();
                if (list.Count == 0) { items.Add(OvSmall("Notícias indisponíveis agora.")); break; }
                items.Add(OvLines(list));
                items.Add(OvSmall("atualiza a cada 10 min"));
                break;
            }
            case "cotacoes":
            {
                var j = await Api.Get("/api/ui/widgets/quotes");
                var q = j.At("items").Items().Select(x => (JsonElement?)x).ToDictionary(x => x.At("pair").Str(), x => x);
                double Bid(string pair) { if (!q.TryGetValue(pair, out var x) && !q.TryGetValue(pair.Split('-')[0], out x)) return 0; var e = x.At("bid"); if (e is JsonElement el && el.ValueKind == JsonValueKind.Number) return el.GetDouble(); return double.TryParse(e.Str(), System.Globalization.NumberStyles.Any, System.Globalization.CultureInfo.InvariantCulture, out var v) ? v : 0; }
                if (q.Count == 0) { items.Add(OvSmall("Cotações indisponíveis agora.")); break; }
                items.Add(OvBig($"R$ {Bid("USD-BRL"):N2}", "dólar"));
                items.Add(OvLines(new[] { ("euro", $"R$ {Bid("EUR-BRL"):N2}"), ("bitcoin", $"R$ {Bid("BTC-BRL"):N0}") }));
                items.Add(OvSmall("ao vivo"));
                break;
            }
            case "musica":
            {
                var tr = KiraPlayer.Current;
                if (tr is null) { items.Add(OvBig("—")); items.Add(OvSmall("Nada tocando · peça uma música à Kira")); break; }
                var title = tr.Title.Length > 26 ? tr.Title[..26] + "…" : tr.Title;
                items.Add(new TextBlock { Text = title, FontFamily = OvFont, FontSize = 18, FontWeight = FontWeights.Light, Foreground = Hex("#F1EDFF"), Margin = new Thickness(0, 6, 0, 0), TextWrapping = TextWrapping.Wrap });
                if (KiraPlayer.Length > 0) items.Add(OvBar(KiraPlayer.Position / KiraPlayer.Length * 100));
                static string T(double s) => TimeSpan.FromSeconds(Math.Max(0, s)).ToString(s >= 3600 ? @"h\:mm\:ss" : @"m\:ss");
                items.Add(OvSmall($"{tr.Channel}{(KiraPlayer.Length > 0 ? $" · {T(KiraPlayer.Position)} / {T(KiraPlayer.Length)}" : "")}{(KiraPlayer.Playing ? "" : " · pausado")}"));
                break;
            }
            case "hoje":
            {
                var j = await Api.Get("/api/reminders");
                var today = DateTime.Today;
                var list = j.At("items").Items().Select(x => (JsonElement?)x)
                    .Where(x => x.At("status").Str() == "scheduled" && DateTime.TryParse(x.At("due_at").Str(), out var dt) && dt.ToLocalTime().Date == today)
                    .OrderBy(x => x.At("due_at").Str()).ToList();
                if (list.Count == 0) { items.Add(OvLines(new[] { ("", "Nada agendado para hoje.") })); items.Add(OvSmall("peça à Kira para lembrar de algo")); break; }
                items.Add(OvLines(list.Take(4).Select(x => (DateTime.Parse(x.At("due_at").Str()).ToLocalTime().ToString("HH:mm"), x.At("text").Str()))));
                items.Add(OvSmall($"{list.Count} compromisso{(list.Count == 1 ? "" : "s")}"));
                break;
            }
            case "kira":
            {
                var wa = (await Api.Get("/api/whatsapp/overview")).At("data");
                var rem = await Api.Get("/api/reminders");
                var today = DateTime.Today;
                var n = rem.At("items").Items().Count(x => ((JsonElement?)x).At("status").Str() == "scheduled" && DateTime.TryParse(((JsonElement?)x).At("due_at").Str(), out var dt) && dt.ToLocalTime().Date == today);
                var sessao = _link?.State.Connected == true ? (_voice switch { "speaking" => "falando", "listening" => "ouvindo", "thinking" => "pensando", _ => "conectada" }) : "parada";
                items.Add(OvLines(new[]
                {
                    ("sessão", sessao),
                    ("whatsapp", wa.At("connected").Bool() ? $"{wa.At("today", "received").Str("0")} recebidas hoje" : "desconectado"),
                    ("lembretes", $"{n} para hoje"),
                }));
                items.Add(OvSmall("estado geral"));
                break;
            }
            case "celular":
            {
                var s = await Api.Get("/api/phone/state");
                if (s is null) { items.Add(OvSmall("Kira fora do ar.")); break; }
                var ativo = s.At("device").Str("pc") == "celular";
                items.Add(OvBig(ativo ? "em uso" : "livre", ativo ? "a Kira está nele" : ""));
                var notif = await Api.Send("/api/phone/notifications/list", new { quantas = 1 });
                items.Add(OvLines(new[]
                {
                    ("voz", s.At("phone_voice").Bool() ? "microfone do celular ligado" : "desligada"),
                    ("avisos", $"{notif.At("total_guardadas").Str("0")} notificações guardadas"),
                }));
                items.Add(OvSmall("app da Kira no celular"));
                break;
            }
        }
        body.Children.Clear();
        foreach (var i in items) body.Children.Add(i);
    }
}
