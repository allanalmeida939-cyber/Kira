using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Modelos de cada widget (2026-11-22, pedido do usuário): cada modelo muda o CONTEÚDO (notícias: só títulos / manchete /
/// com fotos / destaque com foto grande; clima: compacto / grande / semana / mínimo; relógio: digital / neon / ponteiros /
/// data; PC: barras / números / anéis / linha). Escolha por páginas: setinhas ◀ ▶ passam de um modelo para o outro,
/// com a prévia ao vivo. Aparece ao passar o mouse no item do "Adicionar widget" e na setinha do próprio widget.
/// </summary>
public partial class MainWindow
{
    private static string[] DeskStyleNamesFor(string kind) => kind switch
    {
        "noticias" => new[] { "Só títulos", "Manchete", "Com fotos", "Destaque" },
        "clima" => new[] { "Compacto", "Grande", "Semana", "Mínimo" },
        "relogio" => new[] { "Digital", "Neon", "Ponteiros", "Data" },
        "pc" => new[] { "Barras", "Números", "Anéis", "Linha" },
        _ => DeskStyleNames,
    };

    /// <summary>Prévia paginada: "Modelo 2 de 4 · Manchete", o widget de verdade, ◀ ▶ e o botão de usar.</summary>
    private Border DeskPager(DeskItem w, int start, string action, Action<int> pick)
    {
        // 2026-12-20: 5º modelo "Overview" (clima, notícias, cotações, música); os widgets novos só têm ele
        var names = DeskStyleNamesFor(w.Kind).Append("Overview").ToArray();
        var first = OverviewOnly.Contains(w.Kind) ? 5 : 1;
        var count = OverviewOnly.Contains(w.Kind) ? 1 : OverviewToo.Contains(w.Kind) ? 5 : 4;
        var page = Math.Clamp(start, first, first + count - 1);
        var title = new TextBlock { FontSize = 12, FontWeight = FontWeights.SemiBold, Foreground = Hex("#F0ABFC") };
        var host = new Border { Width = 262, MinHeight = 150 };
        var dots = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 8, 0, 0) };
        async void Show()
        {
            title.Text = count == 1 ? "Modelo Overview" : $"Modelo {page} de {count} · {names[page - 1]}";
            dots.Children.Clear();
            for (var i = first; i < first + count; i++) dots.Children.Add(new Ellipse { Width = 7, Height = 7, Margin = new Thickness(3, 0, 3, 0), Fill = Hex(i == page ? "#F0ABFC" : "#4B3F6B") });
            var (mini, _, body, _) = BuildDeskFrame(w, page);
            mini.Tag = null;
            mini.IsHitTestVisible = false;
            host.Child = new Viewbox { Child = mini, Stretch = Stretch.Uniform, StretchDirection = StretchDirection.DownOnly, VerticalAlignment = VerticalAlignment.Top };
            try { await FillDesk(w, body, page); } catch (Exception) { }
        }
        Border Arrow(string glyph, int step)
        {
            var b = new Border { Width = 30, Height = 30, CornerRadius = new CornerRadius(15), Cursor = Cursors.Hand, Background = BA("#A855F7", 0x30), BorderBrush = BA("#C084FC", 0x66), BorderThickness = new Thickness(1), VerticalAlignment = VerticalAlignment.Center, Child = new TextBlock { Text = glyph, Foreground = Brushes.White, FontSize = 13, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center } };
            b.MouseEnter += (_, _) => b.Background = BA("#A855F7", 0x66);
            b.MouseLeave += (_, _) => b.Background = BA("#A855F7", 0x30);
            b.MouseLeftButtonDown += (_, e) => e.Handled = true;
            b.MouseLeftButtonUp += (_, e) => { e.Handled = true; page = first + ((page - first + step + count) % count); Show(); };
            return b;
        }
        var row = new DockPanel();
        var left = Arrow("◀", -1);
        var right = Arrow("▶", 1);
        left.Margin = new Thickness(0, 0, 8, 0);
        right.Margin = new Thickness(8, 0, 0, 0);
        DockPanel.SetDock(left, System.Windows.Controls.Dock.Left);
        DockPanel.SetDock(right, System.Windows.Controls.Dock.Right);
        row.Children.Add(left);
        row.Children.Add(right);
        row.Children.Add(host);
        var use = Pill(action, "#A855F7", true, () => pick(page));
        use.HorizontalAlignment = HorizontalAlignment.Center;
        use.Margin = new Thickness(0, 10, 0, 0);
        var col = new StackPanel();
        col.Children.Add(title);
        col.Children.Add(new TextBlock { Text = "Passe com as setinhas para ver os outros modelos", FontSize = 10.5, Foreground = Hex("#8F86B8"), Margin = new Thickness(0, 2, 0, 10) });
        col.Children.Add(row);
        col.Children.Add(dots);
        col.Children.Add(use);
        Show();
        return new Border
        {
            Child = col, Padding = new Thickness(14), CornerRadius = new CornerRadius(16), Background = BA("#120A26", 0xF7), BorderBrush = BA("#C084FC", 0x59), BorderThickness = new Thickness(1),
            Effect = new DropShadowEffect { BlurRadius = 26, ShadowDepth = 6, Opacity = 0.5 }, VerticalAlignment = VerticalAlignment.Top,
        };
    }

    private static ImageSource? WebImage(string url, int width = 320)
    {
        if (url.StartsWith('/')) url = KiraLink.BaseUrl + url;  // imagem pelo proxy do próprio servidor da Kira
        if (!Uri.TryCreate(url, UriKind.Absolute, out var u) || (u.Scheme != "http" && u.Scheme != "https")) return null;
        try
        {
            var img = new BitmapImage();
            img.BeginInit();
            img.UriSource = u;
            img.DecodePixelWidth = width;
            img.CacheOption = BitmapCacheOption.OnLoad;
            img.EndInit();
            return img;
        }
        catch (Exception)
        {
            return null;
        }
    }

    /// <summary>Ponteiros: relógio analógico desenhado.</summary>
    private static FrameworkElement AnalogClock(DateTime now, double size = 120)
    {
        var g = new Canvas { Width = size, Height = size, HorizontalAlignment = HorizontalAlignment.Center };
        var c = size / 2;
        g.Children.Add(new Ellipse { Width = size, Height = size, Stroke = Hex("#C084FC"), StrokeThickness = 2, Fill = new RadialGradientBrush(A("#2A1650", 0xCC), A("#0B0716", 0xEE)) });
        for (var i = 0; i < 12; i++)
        {
            var a = i * Math.PI / 6;
            g.Children.Add(new Line { X1 = c + Math.Sin(a) * (c - 6), Y1 = c - Math.Cos(a) * (c - 6), X2 = c + Math.Sin(a) * (c - (i % 3 == 0 ? 16 : 11)), Y2 = c - Math.Cos(a) * (c - (i % 3 == 0 ? 16 : 11)), Stroke = Hex(i % 3 == 0 ? "#F0ABFC" : "#7C6BA8"), StrokeThickness = i % 3 == 0 ? 2.5 : 1.4 });
        }
        void Hand(double angle, double len, double th, string col) => g.Children.Add(new Line { X1 = c, Y1 = c, X2 = c + Math.Sin(angle) * len, Y2 = c - Math.Cos(angle) * len, Stroke = Hex(col), StrokeThickness = th, StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round });
        Hand((now.Hour % 12 + now.Minute / 60.0) * Math.PI / 6, c * 0.5, 4, "#FFFFFF");
        Hand((now.Minute + now.Second / 60.0) * Math.PI / 30, c * 0.72, 3, "#E9D5FF");
        Hand(now.Second * Math.PI / 30, c * 0.8, 1.4, "#F472B6");
        g.Children.Add(new Ellipse { Width = 8, Height = 8, Fill = Hex("#F472B6"), Margin = new Thickness(c - 4, c - 4, 0, 0) });
        return g;
    }

    /// <summary>Anel de porcentagem (PC modelo "Anéis").</summary>
    private static FrameworkElement Ring(string label, double v, string color)
    {
        const double s = 64, th = 6;
        var r = (s - th) / 2;
        var a = Math.Clamp(v / 100, 0.001, 0.999) * 2 * Math.PI;
        var end = new Point(s / 2 + r * Math.Sin(a), s / 2 - r * Math.Cos(a));
        var fig = new PathFigure { StartPoint = new Point(s / 2, th / 2), Segments = { new ArcSegment(end, new Size(r, r), 0, a > Math.PI, SweepDirection.Clockwise, true) } };
        var grid = new Grid { Width = s, Height = s, Margin = new Thickness(0, 0, 10, 0) };
        grid.Children.Add(new Ellipse { Stroke = BA("#FFFFFF", 0x1A), StrokeThickness = th });
        grid.Children.Add(new Path { Data = new PathGeometry { Figures = { fig } }, Stroke = Hex(color), StrokeThickness = th, StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round });
        var t = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
        t.Children.Add(new TextBlock { Text = $"{v:0}%", FontSize = 13, FontWeight = FontWeights.Bold, Foreground = Brushes.White, HorizontalAlignment = HorizontalAlignment.Center });
        t.Children.Add(new TextBlock { Text = label, FontSize = 9, Foreground = Hex("#A597C4"), HorizontalAlignment = HorizontalAlignment.Center });
        grid.Children.Add(t);
        return grid;
    }
}
