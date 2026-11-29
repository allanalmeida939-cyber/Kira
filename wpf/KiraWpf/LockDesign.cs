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
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>Um bloco da tela de bloqueio: ligado, e onde fica (0..1 da largura/altura da tela, canto de cima à esquerda).</summary>
public sealed class LockBlock
{
    public bool On { get; set; } = true;
    public double X { get; set; }
    public double Y { get; set; }
    public int Style { get; set; } = 0;  // 0 Próprio (desenho único de cada bloco), 1 Vidro, 2 Tecnológico, 3 Redondo, 4 Quadrado, 5 Transparente
}

/// <summary>
/// Como a tela de bloqueio fica (2026-11-22, modelo "Vitrine" escolhido pelo usuário): arte de fundo, cartão de vidro com
/// rosto, relógio, data e senha, e blocos soltos (clima, próximo lembrete, música, monitor do PC, recado) que ele arrasta
/// na prévia das Configurações. Fundo do monitor principal e dos outros monitores separados. Salvo em
/// %LOCALAPPDATA%\KiraWpf\lockscreen.json.
/// </summary>
public sealed class LockConfig
{
    public string Bg1 { get; set; } = "";
    public string Bg2 { get; set; } = "";
    public string Note { get; set; } = "Volto já, não mexe no PC!";
    public string City { get; set; } = "Fortaleza";
    public double Dim { get; set; } = 0.55;
    public Dictionary<string, LockBlock> Blocks { get; set; } = new()
    {
        ["card"] = new() { X = 0.60, Y = 0.17 },
        ["weather"] = new() { X = 0.04, Y = 0.06 },
        ["remind"] = new() { X = 0.04, Y = 0.20 },
        ["music"] = new() { X = 0.04, Y = 0.78 },
        ["note"] = new() { X = 0.30, Y = 0.82 },
        ["pc"] = new() { On = false, X = 0.04, Y = 0.34 },
        ["news"] = new() { On = false, X = 0.04, Y = 0.48 },
        ["quotes"] = new() { On = false, X = 0.30, Y = 0.06 },
        ["moon"] = new() { On = false, X = 0.30, Y = 0.20 },
        ["date"] = new() { On = false, X = 0.30, Y = 0.34 },
        ["insta"] = new() { On = false, X = 0.30, Y = 0.48 },
    };

    public static readonly (string Kind, string Label)[] Kinds =
    {
        ("weather", "Clima"), ("remind", "Próximo lembrete"), ("music", "Música tocando"), ("note", "Recado"), ("pc", "Monitor do PC"),
        ("news", "Notícia do momento"), ("quotes", "Dólar e Bitcoin"), ("moon", "Lua"), ("date", "Calendário"), ("insta", "Meu Instagram"),
    };

    public static readonly string[] StyleNames = { "Próprio", "Vidro", "Tecnológico", "Redondo", "Quadrado", "Transparente" };

    private static readonly string FilePath = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "lockscreen.json");

    public static LockConfig Load()
    {
        try
        {
            if (File.Exists(FilePath))
            {
                var c = JsonSerializer.Deserialize<LockConfig>(File.ReadAllText(FilePath)) ?? new();
                foreach (var (k, v) in new LockConfig().Blocks) c.Blocks.TryAdd(k, v);  // bloco novo de versão nova
                return c;
            }
        }
        catch (Exception)
        {
        }
        return new LockConfig();
    }

    public void Save()
    {
        try
        {
            Directory.CreateDirectory(System.IO.Path.GetDirectoryName(FilePath)!);
            File.WriteAllText(FilePath, JsonSerializer.Serialize(this, new JsonSerializerOptions { WriteIndented = true }));
        }
        catch (Exception)
        {
        }
    }
}

/// <summary>Desenha a tela de bloqueio (tela real ou prévia) a partir do LockConfig.</summary>
public static class LockDesign
{
    public static string? Asset(string name)
    {
        for (var d = new DirectoryInfo(AppContext.BaseDirectory); d is not null; d = d.Parent)
        {
            var f = System.IO.Path.Combine(d.FullName, "interface", "assets", "ui", name);
            if (File.Exists(f)) return f;
        }
        return null;
    }

    public static ImageSource? Picture(string? path, int decodeWidth)
    {
        if (string.IsNullOrWhiteSpace(path) || !File.Exists(path)) return null;
        try
        {
            var img = new BitmapImage();
            img.BeginInit();
            img.UriSource = new Uri(path);
            img.DecodePixelWidth = decodeWidth;
            img.CacheOption = BitmapCacheOption.OnLoad;
            img.EndInit();
            img.Freeze();
            return img;
        }
        catch (Exception)
        {
            return null;
        }
    }

    /// <summary>Fundo: a arte escolhida (ou a arte K.I.R.A.), cobrindo a tela, escurecida do lado do cartão.</summary>
    public static Grid Background(string? path, double dim, int decodeWidth)
    {
        var g = new Grid { Background = new RadialGradientBrush(C("#1A0B2E"), C("#05030A")) { RadiusX = 0.8, RadiusY = 0.8 }, ClipToBounds = true };
        if (Picture(string.IsNullOrWhiteSpace(path) ? Asset("Kira_logo.png") : path, decodeWidth) is { } src)
            g.Children.Add(new Image { Source = src, Stretch = Stretch.UniformToFill, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center });
        g.Children.Add(new Rectangle
        {
            Fill = new LinearGradientBrush(new GradientStopCollection { new(A("#05030A", (byte)(dim * 60)), 0), new(A("#05030A", (byte)(dim * 120)), 0.45), new(A("#05030A", (byte)(dim * 235)), 1) }, 0),
            IsHitTestVisible = false,
        });
        return g;
    }

    /// <summary>Um bloco "widget" da tela de bloqueio: ícone num quadradinho colorido, rótulo pequeno e o valor.</summary>
    public static Border Chip(string icon, string label, string color, out TextBlock value, out TextBlock sub, double scale = 1, int style = 1)
    {
        if (style >= 2 && style <= 5) return ChipStyled(icon, label, color, out value, out sub, scale, style);
        var tile = new Border
        {
            Width = 40 * scale, Height = 40 * scale, CornerRadius = new CornerRadius(12 * scale), Margin = new Thickness(0, 0, 12 * scale, 0),
            Background = new LinearGradientBrush(A(color, 0xEE), A(color, 0x66), 45), Effect = new DropShadowEffect { Color = C(color), BlurRadius = 14 * scale, ShadowDepth = 0, Opacity = 0.6 },
            Child = new TextBlock { Text = icon, FontSize = 19 * scale, FontFamily = new FontFamily("Segoe UI Emoji"), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center },
        };
        var col = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        col.Children.Add(new TextBlock { Text = label.ToUpperInvariant(), FontFamily = Orbitron, FontSize = 9.5 * scale, FontWeight = FontWeights.SemiBold, Foreground = B(color) });
        value = new TextBlock { Text = "…", FontSize = 15 * scale, FontWeight = FontWeights.SemiBold, Foreground = Brushes.White, TextTrimming = TextTrimming.CharacterEllipsis, MaxWidth = 250 * scale };
        sub = new TextBlock { Text = "", FontSize = 11 * scale, Foreground = B("#C4B5FD"), TextTrimming = TextTrimming.CharacterEllipsis, MaxWidth = 250 * scale };
        col.Children.Add(value);
        col.Children.Add(sub);
        var row = new StackPanel { Orientation = Orientation.Horizontal };
        row.Children.Add(tile);
        row.Children.Add(col);
        return new Border
        {
            Child = row, Padding = new Thickness(12 * scale, 10 * scale, 18 * scale, 10 * scale), CornerRadius = new CornerRadius(18 * scale),
            Background = new LinearGradientBrush(A("#1E1038", 0xB8), A("#0B0718", 0xC8), 90), BorderBrush = BA(color, 0x70), BorderThickness = new Thickness(1),
            Effect = new DropShadowEffect { BlurRadius = 24 * scale, ShadowDepth = 4 * scale, Opacity = 0.5 },
        };
    }

    /// <summary>Os outros estilos de bloco: Tecnológico (cantos de mira ciano), Redondo (círculo), Quadrado (ladrilho) e
    /// Transparente (sem caixa nem cabeçalho, só o texto com brilho).</summary>
    private static Border ChipStyled(string icon, string label, string color, out TextBlock value, out TextBlock sub, double scale, int style)
    {
        value = new TextBlock { Text = "…", FontSize = 15 * scale, FontWeight = FontWeights.SemiBold, Foreground = Brushes.White, TextTrimming = TextTrimming.CharacterEllipsis, MaxWidth = 250 * scale, TextAlignment = TextAlignment.Center };
        sub = new TextBlock { Text = "", FontSize = 11 * scale, Foreground = B("#C4B5FD"), TextTrimming = TextTrimming.CharacterEllipsis, MaxWidth = 250 * scale, TextAlignment = TextAlignment.Center };
        var emoji = new TextBlock { Text = icon, FontSize = 22 * scale, FontFamily = new FontFamily("Segoe UI Emoji"), HorizontalAlignment = HorizontalAlignment.Center };
        var head = new TextBlock { Text = label.ToUpperInvariant(), FontFamily = Orbitron, FontSize = 9.5 * scale, FontWeight = FontWeights.SemiBold, Foreground = B(color), HorizontalAlignment = HorizontalAlignment.Center };
        switch (style)
        {
            case 2:  // Tecnológico
            {
                var col = new StackPanel();
                head.HorizontalAlignment = HorizontalAlignment.Left;
                head.Foreground = B("#22D3EE");
                value.TextAlignment = TextAlignment.Left;
                sub.TextAlignment = TextAlignment.Left;
                value.FontFamily = Orbitron;
                col.Children.Add(head);
                col.Children.Add(value);
                col.Children.Add(sub);
                var grid = new Grid();
                grid.Children.Add(new Border { Child = col, Padding = new Thickness(16 * scale, 10 * scale, 18 * scale, 10 * scale), Background = A("#03131A", 0xC8) is var bg ? new SolidColorBrush(bg) : null, BorderBrush = BA("#22D3EE", 0x55), BorderThickness = new Thickness(1) });
                foreach (var (h, v) in new[] { (HorizontalAlignment.Left, VerticalAlignment.Top), (HorizontalAlignment.Right, VerticalAlignment.Top), (HorizontalAlignment.Left, VerticalAlignment.Bottom), (HorizontalAlignment.Right, VerticalAlignment.Bottom) })
                    grid.Children.Add(new Border { Width = 12 * scale, Height = 12 * scale, HorizontalAlignment = h, VerticalAlignment = v, BorderBrush = B("#22D3EE"), BorderThickness = new Thickness(h == HorizontalAlignment.Left ? 2 : 0, v == VerticalAlignment.Top ? 2 : 0, h == HorizontalAlignment.Right ? 2 : 0, v == VerticalAlignment.Bottom ? 2 : 0), Margin = new Thickness(-3) });
                return new Border { Child = grid, Effect = new DropShadowEffect { Color = C("#22D3EE"), BlurRadius = 18 * scale, ShadowDepth = 0, Opacity = 0.45 } };
            }
            case 3:  // Redondo
            {
                var col = new StackPanel { VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center, MaxWidth = 130 * scale };
                value.TextWrapping = TextWrapping.Wrap;
                value.MaxWidth = 120 * scale;
                value.FontSize = 13 * scale;
                col.Children.Add(emoji);
                col.Children.Add(value);
                col.Children.Add(sub);
                return new Border { Width = 150 * scale, Height = 150 * scale, CornerRadius = new CornerRadius(75 * scale), Child = col, Background = new RadialGradientBrush(A("#2A1650", 0xD0), A("#0B0718", 0xE0)), BorderBrush = B(color), BorderThickness = new Thickness(2), Effect = new DropShadowEffect { Color = C(color), BlurRadius = 24 * scale, ShadowDepth = 0, Opacity = 0.5 } };
            }
            case 4:  // Quadrado
            {
                var col = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
                value.TextWrapping = TextWrapping.Wrap;
                value.MaxWidth = 130 * scale;
                col.Children.Add(emoji);
                col.Children.Add(head);
                col.Children.Add(value);
                col.Children.Add(sub);
                return new Border { Width = 150 * scale, Height = 150 * scale, CornerRadius = new CornerRadius(14 * scale), Padding = new Thickness(8 * scale), Child = col, Background = new LinearGradientBrush(A(color, 0xC0), A("#1A0B2E", 0xE8), 135), BorderBrush = BA("#FFFFFF", 0x30), BorderThickness = new Thickness(1), Effect = new DropShadowEffect { BlurRadius = 22 * scale, ShadowDepth = 5 * scale, Opacity = 0.5 } };
            }
            default:  // Transparente: só o conteúdo
            {
                var row = new StackPanel { Orientation = Orientation.Horizontal };
                emoji.Margin = new Thickness(0, 0, 10 * scale, 0);
                emoji.VerticalAlignment = VerticalAlignment.Center;
                var col = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
                value.TextAlignment = TextAlignment.Left;
                sub.TextAlignment = TextAlignment.Left;
                value.FontSize = 18 * scale;
                col.Children.Add(value);
                col.Children.Add(sub);
                row.Children.Add(emoji);
                row.Children.Add(col);
                return new Border { Child = row, Background = Brushes.Transparent, Effect = new DropShadowEffect { Color = Colors.Black, BlurRadius = 12 * scale, ShadowDepth = 2 * scale, Opacity = 0.9 } };
            }
        }
    }

    public static readonly Dictionary<string, (string Icon, string Label, string Color)> Looks = new()
    {
        ["weather"] = ("☀️", "Clima", "#FBBF24"), ["remind"] = ("⏰", "Próximo lembrete", "#F472B6"), ["music"] = ("🎵", "Tocando", "#22D3EE"),
        ["note"] = ("📝", "Recado", "#A78BFA"), ["pc"] = ("💻", "Monitor do PC", "#34D399"),
        ["news"] = ("📰", "Notícia", "#C084FC"), ["quotes"] = ("💵", "Cotações", "#4ADE80"), ["moon"] = ("🌙", "Lua", "#E9D5FF"),
        ["date"] = ("📅", "Hoje", "#38BDF8"), ["insta"] = ("📸", "Instagram", "#F472B6"),
    };

    /// <summary>Cartão de vidro (modelo Vitrine): rosto + KIRA, relógio, data e a caixa de senha (a de verdade ou uma imagem dela).</summary>
    public static Border Card(TextBlock clock, TextBlock date, FrameworkElement passRow, FrameworkElement? extra, double scale = 1)
    {
        var col = new StackPanel();
        var head = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 14 * scale) };
        if (Picture(Asset("Kira_rosto.png"), 160) is { } face)
            head.Children.Add(new Ellipse { Width = 52 * scale, Height = 52 * scale, Fill = new ImageBrush(face) { Stretch = Stretch.UniformToFill }, Stroke = B("#F0ABFC"), StrokeThickness = 2 * scale, Margin = new Thickness(0, 0, 12 * scale, 0) });
        var names = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        names.Children.Add(new TextBlock { Text = "KIRA", FontFamily = Orbitron, FontSize = 17 * scale, FontWeight = FontWeights.Bold, Foreground = Brushes.White });
        names.Children.Add(new TextBlock { Text = $"protegendo o PC de {KiraUser.Name}", FontSize = 11.5 * scale, Foreground = B("#A597C4") });
        head.Children.Add(names);
        col.Children.Add(head);
        clock.FontFamily = Orbitron;
        clock.FontSize = 74 * scale;
        clock.FontWeight = FontWeights.Black;
        clock.Foreground = Brushes.White;
        clock.Effect = new DropShadowEffect { Color = C("#E879F9"), BlurRadius = 26 * scale, ShadowDepth = 0, Opacity = 0.65 };
        date.FontSize = 14 * scale;
        date.Foreground = B("#C4B5FD");
        date.Margin = new Thickness(2 * scale, 0, 0, 18 * scale);
        col.Children.Add(clock);
        col.Children.Add(date);
        col.Children.Add(passRow);
        if (extra is not null) col.Children.Add(extra);
        return new Border
        {
            Width = 390 * scale, Child = col, Padding = new Thickness(28 * scale, 24 * scale, 28 * scale, 22 * scale), CornerRadius = new CornerRadius(28 * scale),
            Background = new LinearGradientBrush(A("#2A1650", 0x88), A("#0D0820", 0xB0), 120), BorderBrush = BA("#F0ABFC", 0x5A), BorderThickness = new Thickness(1.2),
            Effect = new DropShadowEffect { Color = C("#A855F7"), BlurRadius = 60 * scale, ShadowDepth = 0, Opacity = 0.45 },
        };
    }

    /// <summary>Linha de senha falsa, só para a prévia.</summary>
    public static Border FakePass(double scale)
    {
        var row = new DockPanel();
        var go = new Border { Width = 40 * scale, Height = 40 * scale, CornerRadius = new CornerRadius(20 * scale), Background = new LinearGradientBrush(C("#EC4899"), C("#8B5CF6"), 0), Child = new TextBlock { Text = "→", Foreground = Brushes.White, FontSize = 17 * scale, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center } };
        DockPanel.SetDock(go, Dock.Right);
        row.Children.Add(go);
        row.Children.Add(new TextBlock { Text = "Senha", Foreground = B("#A597C4"), FontSize = 13 * scale, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(16 * scale, 0, 0, 0) });
        return new Border { CornerRadius = new CornerRadius(24 * scale), Padding = new Thickness(2 * scale), BorderThickness = new Thickness(1), BorderBrush = BA("#C084FC", 0x88), Background = BA("#FFFFFF", 0x10), Child = row };
    }

    /// <summary>Preenche os blocos com os dados de verdade (clima, lembrete, música, PC, recado).</summary>
    /// <summary>Imagens dos blocos com foto (notícia): preenchidas pelo Fill.</summary>
    public static readonly Dictionary<TextBlock, Border> Pictures = new();

    /// <summary>
    /// 2026-11-22 (pedido do usuário): cada bloco com um desenho PRÓPRIO, diferente dos outros (não só a caixa): clima com a temperatura
    /// gigante e o ícone do tempo, notícia com a foto e a manchete por cima, recado em papel de anotação, calendário em
    /// folhinha, lua grande, monitor do PC em barras de painel, música como player, cotações em placa de bolsa, lembrete
    /// em cartão de agenda e Instagram em números grandes.
    /// </summary>
    public static Border Rich(string kind, string color, out TextBlock value, out TextBlock sub, double k)
    {
        value = new TextBlock { Text = "…", Foreground = Brushes.White, FontWeight = FontWeights.SemiBold, TextWrapping = TextWrapping.Wrap };
        sub = new TextBlock { Text = "", Foreground = B("#C4B5FD"), TextWrapping = TextWrapping.Wrap };
        var shadow = new DropShadowEffect { BlurRadius = 24 * k, ShadowDepth = 5 * k, Opacity = 0.5 };
        switch (kind)
        {
            case "weather":
            {
                value.FontSize = 54 * k; value.FontWeight = FontWeights.Light; value.FontFamily = Orbitron;
                sub.FontSize = 14 * k;
                var col = new StackPanel();
                col.Children.Add(new TextBlock { Text = "☀️", FontSize = 40 * k, FontFamily = new FontFamily("Segoe UI Emoji") });
                col.Children.Add(value);
                col.Children.Add(sub);
                return new Border { Child = col, Width = 230 * k, Padding = new Thickness(20 * k), CornerRadius = new CornerRadius(26 * k), Background = new LinearGradientBrush(A("#F59E0B", 0xB0), A("#7C2D12", 0xC8), 135), Effect = shadow };
            }
            case "news":
            {
                value.FontSize = 15 * k; value.MaxHeight = 64 * k;
                sub.FontSize = 11 * k; sub.Foreground = B("#E9D5FF");
                var pic = new Border { Height = 150 * k, CornerRadius = new CornerRadius(18 * k, 18 * k, 0, 0), Background = BA("#C084FC", 0x40) };
                Pictures[value] = pic;
                var cap = new StackPanel { Margin = new Thickness(14 * k, 10 * k, 14 * k, 12 * k) };
                cap.Children.Add(new TextBlock { Text = "AGORA", FontFamily = Orbitron, FontSize = 9 * k, Foreground = B("#F472B6"), FontWeight = FontWeights.Bold });
                cap.Children.Add(value);
                cap.Children.Add(sub);
                var col = new StackPanel();
                col.Children.Add(pic);
                col.Children.Add(cap);
                return new Border { Child = col, Width = 300 * k, CornerRadius = new CornerRadius(18 * k), Background = A("#0B0718", 0xE8) is var bg ? new SolidColorBrush(bg) : null, BorderBrush = BA("#C084FC", 0x55), BorderThickness = new Thickness(1), Effect = shadow };
            }
            case "note":
            {
                value.FontSize = 17 * k; value.Foreground = B("#3B2A06"); value.FontFamily = new FontFamily("Segoe Print, Comic Sans MS, Segoe UI");
                sub.Visibility = Visibility.Collapsed;
                var col = new StackPanel();
                col.Children.Add(new TextBlock { Text = "📌 Recado", FontSize = 11 * k, Foreground = B("#7C5A0B"), FontWeight = FontWeights.Bold, Margin = new Thickness(0, 0, 0, 6 * k), FontFamily = new FontFamily("Segoe UI Emoji, Segoe UI") });
                col.Children.Add(value);
                return new Border { Child = col, Width = 220 * k, Padding = new Thickness(16 * k), Background = new LinearGradientBrush(C("#FEF08A"), C("#FDE047"), 90), RenderTransform = new RotateTransform(-3), Effect = shadow };
            }
            case "date":
            {
                var top = new Border { Height = 34 * k, Background = B("#EF4444"), CornerRadius = new CornerRadius(14 * k, 14 * k, 0, 0), Child = new TextBlock { Text = DateTime.Now.ToString("MMMM").ToUpperInvariant(), Foreground = Brushes.White, FontFamily = Orbitron, FontSize = 12 * k, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center } };
                value.FontSize = 13 * k; value.Foreground = B("#334155"); value.TextAlignment = TextAlignment.Center;
                sub.FontSize = 10 * k; sub.Foreground = B("#64748B"); sub.TextAlignment = TextAlignment.Center;
                var col = new StackPanel();
                col.Children.Add(top);
                col.Children.Add(new TextBlock { Text = DateTime.Now.Day.ToString(), FontSize = 64 * k, FontWeight = FontWeights.Bold, Foreground = B("#0F172A"), HorizontalAlignment = HorizontalAlignment.Center });
                col.Children.Add(value);
                col.Children.Add(sub);
                return new Border { Child = new Border { Child = col, Padding = new Thickness(0, 0, 0, 10 * k) }, Width = 170 * k, CornerRadius = new CornerRadius(14 * k), Background = Brushes.White, Effect = shadow };
            }
            case "moon":
            {
                value.FontSize = 14 * k; value.TextAlignment = TextAlignment.Center;
                sub.FontSize = 11 * k; sub.TextAlignment = TextAlignment.Center;
                var col = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center };
                col.Children.Add(new Ellipse { Width = 96 * k, Height = 96 * k, Fill = new RadialGradientBrush(C("#F8FAFC"), C("#94A3B8")) { GradientOrigin = new Point(0.35, 0.3) }, Effect = new DropShadowEffect { Color = Colors.White, BlurRadius = 40 * k, ShadowDepth = 0, Opacity = 0.7 }, Margin = new Thickness(0, 0, 0, 10 * k) });
                col.Children.Add(value);
                col.Children.Add(sub);
                return new Border { Child = col, Width = 170 * k, Background = Brushes.Transparent };
            }
            case "pc":
            {
                value.FontSize = 16 * k; value.FontFamily = Orbitron; value.Foreground = B("#34D399");
                sub.FontSize = 11 * k; sub.Foreground = B("#6EE7B7");
                var col = new StackPanel();
                col.Children.Add(new TextBlock { Text = "SISTEMA", FontFamily = Orbitron, FontSize = 9 * k, Foreground = B("#34D399"), Margin = new Thickness(0, 0, 0, 6 * k) });
                col.Children.Add(value);
                col.Children.Add(sub);
                var scan = new Border { Height = 2 * k, Margin = new Thickness(0, 8 * k, 0, 0), Background = new LinearGradientBrush(A("#34D399", 0), C("#34D399"), 0) };
                col.Children.Add(scan);
                return new Border { Child = col, Width = 250 * k, Padding = new Thickness(16 * k, 12 * k, 16 * k, 12 * k), Background = A("#021B12", 0xDD) is var bgp ? new SolidColorBrush(bgp) : null, BorderBrush = B("#34D399"), BorderThickness = new Thickness(0, 0, 0, 2 * k), Effect = new DropShadowEffect { Color = C("#34D399"), BlurRadius = 20 * k, ShadowDepth = 0, Opacity = 0.4 } };
            }
            case "music":
            {
                value.FontSize = 15 * k; value.MaxHeight = 42 * k;
                sub.FontSize = 11 * k;
                var disc = new Ellipse { Width = 64 * k, Height = 64 * k, Fill = new RadialGradientBrush(C("#22D3EE"), C("#0E1A2B")), Stroke = BA("#FFFFFF", 0x40), StrokeThickness = 2, Margin = new Thickness(0, 0, 14 * k, 0), RenderTransformOrigin = new Point(0.5, 0.5), RenderTransform = new RotateTransform() };
                ((RotateTransform)disc.RenderTransform).BeginAnimation(RotateTransform.AngleProperty, new System.Windows.Media.Animation.DoubleAnimation(0, 360, TimeSpan.FromSeconds(6)) { RepeatBehavior = System.Windows.Media.Animation.RepeatBehavior.Forever });
                var col = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Width = 190 * k };
                col.Children.Add(value);
                col.Children.Add(sub);
                var row = new StackPanel { Orientation = Orientation.Horizontal };
                row.Children.Add(disc);
                row.Children.Add(col);
                return new Border { Child = row, Padding = new Thickness(14 * k), CornerRadius = new CornerRadius(40 * k), Background = new LinearGradientBrush(A("#0E7490", 0xC8), A("#0B0718", 0xE0), 0), Effect = shadow };
            }
            case "quotes":
            {
                value.FontSize = 15 * k; value.FontFamily = Orbitron; value.Foreground = B("#4ADE80");
                sub.FontSize = 13 * k; sub.FontFamily = Orbitron; sub.Foreground = B("#FBBF24");
                var col = new StackPanel();
                col.Children.Add(new TextBlock { Text = "▲ MERCADO", FontSize = 9 * k, Foreground = B("#4ADE80"), FontFamily = Orbitron, Margin = new Thickness(0, 0, 0, 6 * k) });
                col.Children.Add(value);
                col.Children.Add(sub);
                return new Border { Child = col, Width = 250 * k, Padding = new Thickness(16 * k, 12 * k, 16 * k, 12 * k), Background = B("#000000"), BorderBrush = BA("#4ADE80", 0x88), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(4 * k) };
            }
            case "remind":
            {
                value.FontSize = 16 * k;
                sub.FontSize = 12 * k; sub.Foreground = B("#F9A8D4");
                var col = new StackPanel();
                col.Children.Add(new TextBlock { Text = "⏰  PRÓXIMO", FontSize = 10 * k, Foreground = B("#F472B6"), FontWeight = FontWeights.Bold, FontFamily = new FontFamily("Segoe UI Emoji, Segoe UI"), Margin = new Thickness(0, 0, 0, 6 * k) });
                col.Children.Add(value);
                col.Children.Add(sub);
                return new Border { Child = col, Width = 240 * k, Padding = new Thickness(16 * k, 12 * k, 16 * k, 14 * k), CornerRadius = new CornerRadius(6 * k), Background = A("#1F0A1A", 0xE0) is var bgr ? new SolidColorBrush(bgr) : null, BorderBrush = B("#F472B6"), BorderThickness = new Thickness(6 * k, 0, 0, 0), Effect = shadow };
            }
            default:  // insta
            {
                value.FontSize = 30 * k; value.FontWeight = FontWeights.Bold;
                sub.FontSize = 12 * k; sub.Foreground = Brushes.White;
                var col = new StackPanel();
                col.Children.Add(new TextBlock { Text = "📸 Instagram", FontSize = 12 * k, Foreground = Brushes.White, FontFamily = new FontFamily("Segoe UI Emoji, Segoe UI"), Margin = new Thickness(0, 0, 0, 4 * k) });
                col.Children.Add(value);
                col.Children.Add(sub);
                return new Border { Child = col, Width = 240 * k, Padding = new Thickness(18 * k), CornerRadius = new CornerRadius(22 * k), Background = new LinearGradientBrush(new GradientStopCollection { new(C("#F58529"), 0), new(C("#DD2A7B"), 0.5), new(C("#8134AF"), 1) }, 45), Effect = shadow };
            }
        }
    }

    public static async Task Fill(LockConfig cfg, Dictionary<string, (TextBlock Value, TextBlock Sub)> blocks)
    {
        static string W(int code) => code switch { 0 => "céu limpo", 1 or 2 => "poucas nuvens", 3 => "nublado", 45 or 48 => "neblina", >= 51 and <= 57 => "garoa", >= 61 and <= 67 => "chuva", >= 80 and <= 82 => "pancadas", >= 95 => "trovoada", _ => "" };
        if (blocks.TryGetValue("weather", out var w))
        {
            var j = await Api.Get("/api/ui/widgets/weather?city=" + Uri.EscapeDataString(cfg.City));
            var c = j.At("current");
            if (c is not null && c.Value.ValueKind == JsonValueKind.Object) { w.Value.Text = $"{c.At("temperature_2m").Num():0}° {cfg.City}"; w.Sub.Text = W((int)c.At("weather_code").Num()); }
            else { w.Value.Text = cfg.City; w.Sub.Text = "sem dados agora"; }
        }
        if (blocks.TryGetValue("remind", out var r))
        {
            var j = await Api.Get("/api/reminders");
            var next = j.At("items").Items().Where(x => ((JsonElement?)x).At("status").Str() == "scheduled").OrderBy(x => ((JsonElement?)x).At("due_at").Str()).FirstOrDefault();
            if (next.ValueKind == JsonValueKind.Object)
            {
                var x = (JsonElement?)next;
                r.Value.Text = x.At("text").Str();
                r.Sub.Text = DateTime.TryParse(x.At("due_at").Str(), out var d) ? d.ToString("dddd, HH:mm") : "";
            }
            else { r.Value.Text = "Nada agendado"; r.Sub.Text = ""; }
        }
        if (blocks.TryGetValue("music", out var m))
        {
            var j = await Api.Get("/api/music/state?active=true");
            var data = j.At("data");
            var tr = data.At("track") ?? data.At("currentTrack") ?? data.At("current");
            var name = tr.At("title").Str(data.At("title").Str());
            var playing = data.At("isPlaying").Bool() && name.Length > 0;
            m.Value.Text = playing ? name : "Nada tocando";
            m.Sub.Text = playing ? tr.At("artist").Str(tr.At("channel").Str()) : "";
        }
        if (blocks.TryGetValue("pc", out var p))
        {
            var j = await Api.Get("/api/ui/system-stats");
            p.Value.Text = j is null ? "—" : $"CPU {j.At("cpu_percent").Num():0}% · RAM {j.At("ram_percent").Num():0}%";
            p.Sub.Text = j is null ? "" : $"disco {j.At("disk", "percent").Num():0}%";
        }
        if (blocks.TryGetValue("note", out var n)) { n.Value.Text = cfg.Note; n.Sub.Text = ""; }
        if (blocks.TryGetValue("news", out var nw))
        {
            var j = await Api.Get("/api/ui/widgets/news");
            var first = j.At("items").Items().FirstOrDefault();
            nw.Value.Text = first.ValueKind == JsonValueKind.Object ? ((JsonElement?)first).At("title").Str() : "Sem notícias agora";
            if (Pictures.TryGetValue(nw.Value, out var pic) && first.ValueKind == JsonValueKind.Object)
            {
                var url = ((JsonElement?)first).At("image").Str();
                if (url.StartsWith('/')) url = KiraLink.BaseUrl + url;
                if (Uri.TryCreate(url, UriKind.Absolute, out var u))
                    try { pic.Background = new ImageBrush(new BitmapImage(u)) { Stretch = Stretch.UniformToFill }; } catch (Exception) { }
            }
            nw.Sub.Text = first.ValueKind == JsonValueKind.Object ? ((JsonElement?)first).At("source").Str() : "";
        }
        if (blocks.TryGetValue("quotes", out var q))
        {
            var j = await Api.Get("/api/ui/widgets/quotes");
            string Bid(string pair) { var it = j.At("items").Items().FirstOrDefault(x => ((JsonElement?)x).At("pair").Str() == pair); return it.ValueKind == JsonValueKind.Object ? ((JsonElement?)it).At("bid").Str() : "—"; }
            q.Value.Text = $"US$ 1 = R$ {Bid("USD-BRL")}";
            q.Sub.Text = $"Bitcoin R$ {Bid("BTC-BRL")}";
        }
        if (blocks.TryGetValue("moon", out var mo))
        {
            const double syn = 29.530588853;
            var days = ((DateTime.UtcNow - DateTime.UnixEpoch).TotalDays + 2440587.5 - 2451550.1) % syn;
            string[] names = { "Lua nova", "Lua crescente", "Quarto crescente", "Crescente gibosa", "Lua cheia", "Minguante gibosa", "Quarto minguante", "Lua minguante" };
            mo.Value.Text = names[(int)Math.Round(days / syn * 8) % 8];
            mo.Sub.Text = $"{Math.Round((1 - Math.Cos(2 * Math.PI * days / syn)) / 2 * 100):0}% iluminada";
        }
        if (blocks.TryGetValue("date", out var dt)) { dt.Value.Text = DateTime.Now.ToString("dddd, d 'de' MMMM"); dt.Sub.Text = DateTime.Now.ToString("yyyy · 'semana' ") + System.Globalization.ISOWeek.GetWeekOfYear(DateTime.Now); }
        if (blocks.TryGetValue("insta", out var ig))
        {
            var j = await Api.Get("/api/instagram/meu");
            ig.Value.Text = j.At("ok").Bool() ? $"{j.At("totais", "followers").Str("—")} seguidores" : "Instagram indisponível";
            ig.Sub.Text = j.At("ok").Bool() ? $"+{j.At("novos").Items().Count()} novos · −{j.At("perdidos").Items().Count()} saíram" : "";
        }
    }

    /// <summary>
    /// Monta a tela inteira (tamanho real W×H). card = o cartão já montado; os blocos ligados vão para onde estão no
    /// config. onMoved != null = modo prévia: os blocos e o cartão podem ser arrastados (e devolvem a nova posição).
    /// </summary>
    public static Grid Compose(LockConfig cfg, double w, double h, Border card, double scale, Dictionary<string, (TextBlock Value, TextBlock Sub)> refs, Action<string, double, double>? onMoved = null)
    {
        var root = Background(cfg.Bg1, cfg.Dim, (int)Math.Max(800, w));
        var canvas = new Canvas();
        root.Children.Add(canvas);
        void Place(string kind, FrameworkElement el)
        {
            var b = cfg.Blocks[kind];
            Canvas.SetLeft(el, b.X * w);
            Canvas.SetTop(el, b.Y * h);
            canvas.Children.Add(el);
            if (onMoved is null) return;
            el.Cursor = Cursors.SizeAll;
            Point? start = null;
            double ox = 0, oy = 0;
            el.MouseLeftButtonDown += (_, e) => { start = e.GetPosition(canvas); ox = Canvas.GetLeft(el); oy = Canvas.GetTop(el); el.CaptureMouse(); e.Handled = true; };
            el.MouseMove += (_, e) =>
            {
                if (start is not Point s) return;
                var pt = e.GetPosition(canvas);
                Canvas.SetLeft(el, Math.Clamp(ox + pt.X - s.X, 0, Math.Max(0, w - el.ActualWidth)));
                Canvas.SetTop(el, Math.Clamp(oy + pt.Y - s.Y, 0, Math.Max(0, h - el.ActualHeight)));
            };
            el.MouseLeftButtonUp += (_, _) =>
            {
                if (start is null) return;
                start = null;
                el.ReleaseMouseCapture();
                onMoved(kind, Canvas.GetLeft(el) / w, Canvas.GetTop(el) / h);
            };
        }
        Place("card", card);
        foreach (var (kind, _) in LockConfig.Kinds)
        {
            if (!cfg.Blocks.TryGetValue(kind, out var b) || !b.On) continue;
            var (icon, label, color) = Looks[kind];
            // 2026-11-22 (pedido do usuário): os blocos são os MESMOS widgets da tela principal (mesmos modelos); só o recado é próprio
            if (kind != "note" && Application.Current.MainWindow is MainWindow mw && MainWindow.LockDeskKind(kind) is { } dk)
            {
                var widget = mw.LockWidget(dk, Math.Clamp(b.Style, 1, 4), scale);
                widget.Tag = kind;
                Place(kind, widget);
                continue;
            }
            var chip = b.Style == 0 ? Rich(kind, color, out var value, out var sub, scale) : Chip(icon, label, color, out value, out sub, scale, b.Style);
            chip.Tag = kind;
            refs[kind] = (value, sub);
            Place(kind, chip);
        }
        return root;
    }
}
