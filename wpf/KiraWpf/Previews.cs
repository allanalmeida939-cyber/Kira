using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Effects;
using System.Windows.Shapes;
using static KiraWpf.K;
using Path = System.Windows.Shapes.Path;

namespace KiraWpf;

/// <summary>
/// Miniaturas das opções da aba Aparência (2026-11-20): passar o mouse numa opção mostra no quadradinho como ela fica.
/// Cada desenho é uma cena de 220×96 (encaixada no tamanho do cartão).
/// </summary>
public static class Previews
{
    const double W = 220, H = 96;

    /// <summary>Quadradinho da prévia + a função que troca o desenho (chamada ao passar o mouse nas opções).</summary>
    public static (Border Box, Action<int> Show) Box(string kind, int initial)
    {
        var host = new ContentControl();
        var box = new Border
        {
            Height = 96, CornerRadius = new CornerRadius(12), Margin = new Thickness(0, 6, 0, 0), ClipToBounds = true,
            BorderBrush = BA("#A78BFA", 0x30), BorderThickness = new Thickness(1), Background = BA("#04020A", 0xE0),
            Child = new Viewbox { Stretch = Stretch.UniformToFill, Child = host },
        };
        void Show(int i)
        {
            var scene = Make(kind, i);
            host.Content = scene;
            scene.BeginAnimation(UIElement.OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(220)));
        }
        Show(initial);
        return (box, Show);
    }

    static Canvas Scene(string bg1 = "#0B0618", string bg2 = "#04020A")
    {
        var c = new Canvas { Width = W, Height = H, ClipToBounds = true, Background = new LinearGradientBrush(C(bg1), C(bg2), 90) };
        return c;
    }

    static T At<T>(Canvas c, T el, double x, double y) where T : UIElement
    {
        Canvas.SetLeft(el, x);
        Canvas.SetTop(el, y);
        c.Children.Add(el);
        return el;
    }

    static void Stars(Canvas c, int n, int seed = 3, double band = 0)
    {
        var r = new Random(seed);
        for (var i = 0; i < n; i++)
        {
            var x = r.NextDouble() * W;
            var y = band > 0 ? H / 2 + (r.NextDouble() - 0.5) * band - (x - W / 2) * 0.25 : r.NextDouble() * H;
            var s = r.NextDouble() < 0.9 ? 1 : 1.8;
            At(c, new Ellipse { Width = s, Height = s, Fill = BA("#FFFFFF", (byte)r.Next(90, 255)) }, x, y);
        }
    }

    static Ellipse Glow(string color, double size, byte alpha = 0x88) => new()
    {
        Width = size, Height = size, Fill = new RadialGradientBrush(A(color, alpha), A(color, 0)),
    };

    static void Spin(UIElement el, double seconds, double cx, double cy, bool reverse = false)
    {
        var rot = new RotateTransform(0, cx, cy);
        el.RenderTransform = rot;
        var anim = new DoubleAnimation(reverse ? 360 : 0, reverse ? 0 : 360, TimeSpan.FromSeconds(seconds)) { RepeatBehavior = RepeatBehavior.Forever };
        rot.BeginAnimation(RotateTransform.AngleProperty, anim);
        // 2026-12-20 desempenho: fora da tela (painel fechado) a miniatura para de girar; volta quando reaparece
        if (el is FrameworkElement fe)
        {
            fe.Unloaded += (_, _) => rot.BeginAnimation(RotateTransform.AngleProperty, null);
            fe.Loaded += (_, _) => rot.BeginAnimation(RotateTransform.AngleProperty, anim);
        }
    }

    /// <summary>Orb pequeno no estilo pedido (usado no Orbe e na Interface).</summary>
    static void Orb(Canvas c, int style, double cx, double cy, double r)
    {
        At(c, Glow("#A855F7", r * 3.4, 0x55), cx - r * 1.7, cy - r * 1.7);
        switch (style)
        {
            case 0: // plasma
                At(c, new Ellipse { Width = r * 2, Height = r * 2, Fill = new RadialGradientBrush(C("#6D28D9"), C("#1E0B3D")), Stroke = B("#E9D5FF"), StrokeThickness = 1.2 }, cx - r, cy - r);
                var veins = new Path { Stroke = B("#F5F3FF"), StrokeThickness = 0.8, Data = Geometry.Parse(FormattableString.Invariant($"M{cx - r * .7},{cy} q{r * .3},{-r * .4} {r * .6},{-r * .1} t{r * .5},{r * .3} M{cx - r * .2},{cy - r * .7} q{r * .2},{r * .5} {-r * .1},{r * 1.1} M{cx + r * .3},{cy - r * .5} q{-r * .3},{r * .4} {r * .2},{r * .9}")), Effect = new DropShadowEffect { Color = C("#C084FC"), BlurRadius = 6, ShadowDepth = 0 } };
                c.Children.Add(veins);
                Spin(veins, 9, cx, cy);
                break;
            case 1: // galáxia
                for (var i = 0; i < 3; i++)
                {
                    var arm = new Ellipse { Width = r * 2.4 - i * r * .5, Height = r * 0.9 - i * r * .15, Stroke = BA(i == 0 ? "#C084FC" : "#F0ABFC", 0xAA), StrokeThickness = 1.2 };
                    At(c, arm, cx - arm.Width / 2, cy - arm.Height / 2);
                    Spin(arm, 6 + i * 3, arm.Width / 2, arm.Height / 2, i % 2 == 1);
                }
                At(c, Glow("#FFFFFF", r * .7, 0xFF), cx - r * .35, cy - r * .35);
                break;
            case 2: // nuvem
                foreach (var (dx, dy, s, col) in new[] { (-.4, -.1, 1.3, "#A855F7"), (.3, .1, 1.1, "#22D3EE"), (0.0, .3, 1.0, "#F472B6") })
                    At(c, Glow(col, r * s * 2, 0xAA), cx + dx * r - r * s, cy + dy * r - r * s);
                break;
            case 3: // anéis
                for (var i = 0; i < 4; i++)
                {
                    var ring = new Ellipse { Width = r * (0.8 + i * .45), Height = r * (0.8 + i * .45), Stroke = B(i % 2 == 0 ? "#C084FC" : "#67E8F9"), StrokeThickness = 1.4, StrokeDashArray = new DoubleCollection { 6, 3 } };
                    At(c, ring, cx - ring.Width / 2, cy - ring.Height / 2);
                    Spin(ring, 4 + i * 2, ring.Width / 2, ring.Height / 2, i % 2 == 0);
                }
                break;
            case 4: // partículas
                var g = new Canvas { Width = r * 2.4, Height = r * 2.4 };
                var rr = new Random(9);
                for (var i = 0; i < 70; i++)
                {
                    var a = rr.NextDouble() * Math.PI * 2;
                    var d = Math.Sqrt(rr.NextDouble()) * r * 1.1;
                    At(g, new Ellipse { Width = 1.8, Height = 1.8, Fill = B(i % 3 == 0 ? "#67E8F9" : "#E9D5FF") }, r * 1.2 + Math.Cos(a) * d, r * 1.2 + Math.Sin(a) * d);
                }
                At(c, g, cx - r * 1.2, cy - r * 1.2);
                Spin(g, 14, r * 1.2, r * 1.2);
                break;
            case 5: // colmeia
                for (var i = 0; i < 7; i++)
                {
                    var (hx, hy) = i == 0 ? (0.0, 0.0) : (Math.Cos(i * Math.PI / 3) * r * .85, Math.Sin(i * Math.PI / 3) * r * .85);
                    var hex = new Path { Data = Geometry.Parse("M10,0 L20,5.8 L20,17.3 L10,23 L0,17.3 L0,5.8Z"), Width = r * .8, Height = r * .9, Stretch = Stretch.Fill, Stroke = B("#FBBF24"), StrokeThickness = 1, Fill = BA("#F59E0B", (byte)(i == 0 ? 0x99 : 0x33)) };
                    At(c, hex, cx + hx - r * .4, cy + hy - r * .45);
                }
                break;
            case 6: // buraco negro
                var disk = new Ellipse { Width = r * 3, Height = r * .9, Stroke = new LinearGradientBrush(C("#FB923C"), C("#FDE68A"), 0), StrokeThickness = 3 };
                At(c, disk, cx - r * 1.5, cy - r * .45);
                At(c, new Ellipse { Width = r * 1.4, Height = r * 1.4, Fill = Brushes.Black, Stroke = B("#FDBA74"), StrokeThickness = 1.5, Effect = new DropShadowEffect { Color = C("#FB923C"), BlurRadius = 12, ShadowDepth = 0 } }, cx - r * .7, cy - r * .7);
                break;
            default: // toro
                for (var i = 0; i < 6; i++)
                {
                    var t = new Ellipse { Width = r * 2.4, Height = r * .8, Stroke = BA(i % 2 == 0 ? "#22D3EE" : "#A855F7", 0xAA), StrokeThickness = 1.2, RenderTransform = new RotateTransform(i * 30, r * 1.2, r * .4) };
                    At(c, t, cx - r * 1.2, cy - r * .4);
                }
                break;
        }
    }

    public static FrameworkElement Make(string kind, int i)
    {
        var c = Scene();
        switch (kind)
        {
            case "interface":
                Stars(c, 60, 5, i == 1 ? 50 : 0);
                At(c, new Border { Width = 14, Height = H, Background = BA("#0A0714", 0xCC) }, 0, 0);
                for (var k = 0; k < 5; k++)
                    At(c, new Ellipse { Width = 5, Height = 5, Fill = B(k == 0 ? "#EC4899" : "#A78BFA") }, 4.5, 14 + k * 12);
                At(c, new Border { Width = 46, Height = 50, CornerRadius = new CornerRadius(5), Background = BA("#2E1E52", 0xAA), BorderBrush = BA("#A78BFA", 0x66), BorderThickness = new Thickness(0.6) }, 22, 14);
                At(c, new Border { Width = 50, Height = 11, CornerRadius = new CornerRadius(3), BorderBrush = B(i == 1 ? "#FF4FD8" : "#A855F7"), BorderThickness = new Thickness(0.8) }, 85, 6);
                Orb(c, i == 1 ? 0 : 1, 110, 50, 18);
                At(c, new Border { Width = 60, Height = 12, CornerRadius = new CornerRadius(6), BorderBrush = BA("#67E8F9", 0x88), BorderThickness = new Thickness(0.7), Background = BA("#101826", 0xAA) }, 80, 78);
                break;
            case "orbe":
                Stars(c, 40, 7);
                Orb(c, i, W / 2, H / 2, 26);
                break;
            case "fundo":
                if (i == 0) { Stars(c, 160, 11, 40); At(c, Glow("#A855F7", 160, 0x30), 30, -30); }
                else if (i == 1) { Stars(c, 90, 13); At(c, Glow("#7C3AED", 140, 0x77), 40, -22); At(c, Glow("#22D3EE", 90, 0x55), 110, 20); }
                else if (i == 2)
                {
                    for (var k = 0; k < 12; k++)
                        At(c, new Line { X1 = W / 2, Y1 = 30, X2 = k * 22 - 10, Y2 = H, Stroke = BA("#A855F7", 0x77), StrokeThickness = 0.7 }, 0, 0);
                    for (var k = 0; k < 6; k++)
                        At(c, new Line { X1 = 0, Y1 = 34 + k * k * 2.2, X2 = W, Y2 = 34 + k * k * 2.2, Stroke = BA("#A855F7", 0x55), StrokeThickness = 0.7 }, 0, 0);
                }
                else c.Background = new LinearGradientBrush(C("#1E1033"), C("#08050F"), 90);
                break;
            case "player":
                Stars(c, 30, 17);
                var card = new Border { Width = 150, Height = 46, CornerRadius = new CornerRadius(10), Padding = new Thickness(8) };
                var row = new StackPanel { Orientation = Orientation.Horizontal };
                row.Children.Add(new Border { Width = 30, Height = 30, CornerRadius = new CornerRadius(6), Background = new LinearGradientBrush(C("#EC4899"), C("#7C3AED"), 45) });
                var tx = new StackPanel { Margin = new Thickness(8, 0, 0, 0) };
                tx.Children.Add(new TextBlock { Text = "Céu Azul", Foreground = Brushes.White, FontSize = 9, FontWeight = FontWeights.Bold });
                tx.Children.Add(new TextBlock { Text = "Charlie Brown Jr", Foreground = B("#C4B5FD"), FontSize = 7 });
                row.Children.Add(tx);
                card.Child = row;
                if (i == 0) { card.BorderBrush = B("#FF4FD8"); card.BorderThickness = new Thickness(1.2); card.Background = BA("#1A0626", 0xCC); card.Effect = new DropShadowEffect { Color = C("#FF4FD8"), BlurRadius = 14, ShadowDepth = 0 }; }
                else if (i == 1) { card.BorderBrush = BA("#FFFFFF", 0x66); card.BorderThickness = new Thickness(0.8); card.Background = new LinearGradientBrush(A("#FFFFFF", 0x33), A("#FFFFFF", 0x0D), 45); }
                else { card.Background = Brushes.Transparent; ((Border)row.Children[0]).Visibility = Visibility.Collapsed; }
                At(c, card, 35, 25);
                break;
            case "menu":
                Stars(c, 30, 19);
                if (i == 0)
                {
                    At(c, new Border { Width = 18, Height = H, Background = BA("#0A0714", 0xCC) }, 0, 0);
                    for (var k = 0; k < 6; k++)
                        At(c, new Border { Width = 9, Height = 9, CornerRadius = new CornerRadius(3), Background = B(k == 1 ? "#EC4899" : "#4C3D7A") }, 4.5, 10 + k * 14);
                }
                else if (i == 1)
                {
                    At(c, new Border { Width = 74, Height = H, Background = BA("#120A24", 0xDD) }, 0, 0);
                    for (var k = 0; k < 6; k++)
                    {
                        At(c, new Border { Width = 7, Height = 7, CornerRadius = new CornerRadius(2), Background = B("#A78BFA") }, 8, 10 + k * 14);
                        At(c, new Border { Width = 40, Height = 4, CornerRadius = new CornerRadius(2), Background = BA("#E9E3FF", (byte)(k == 1 ? 0xFF : 0x66)) }, 20, 11.5 + k * 14);
                    }
                }
                else
                {
                    At(c, new Border { Width = 120, Height = 18, CornerRadius = new CornerRadius(9), Background = BA("#120A24", 0xDD), BorderBrush = BA("#A78BFA", 0x88), BorderThickness = new Thickness(0.8), Effect = new DropShadowEffect { Color = C("#A855F7"), BlurRadius = 12, ShadowDepth = 0 } }, 50, 70);
                    for (var k = 0; k < 6; k++)
                        At(c, new Ellipse { Width = 7, Height = 7, Fill = B(k == 2 ? "#EC4899" : "#A78BFA") }, 62 + k * 17, 75.5);
                }
                break;
            case "chat":
                Stars(c, 20, 23);
                if (i == 2)
                {
                    Orb(c, 0, W / 2, 40, 18);
                    At(c, new TextBlock { Text = "Boa noite, chefe!", Foreground = B("#E9D5FF"), FontSize = 9 }, 72, 72);
                }
                else
                {
                    var round = i == 1;
                    At(c, new Border { Width = 96, Height = 20, CornerRadius = new CornerRadius(round ? 10 : 5), Background = round ? new LinearGradientBrush(C("#7C3AED"), C("#C026D3"), 0) : BA("#1A1330", 0xEE), BorderBrush = BA("#A78BFA", 0x55), BorderThickness = new Thickness(round ? 0 : 0.7) }, 14, 14);
                    At(c, new Border { Width = 80, Height = 20, CornerRadius = new CornerRadius(round ? 10 : 5), Background = round ? new LinearGradientBrush(C("#0EA5E9"), C("#22D3EE"), 0) : new LinearGradientBrush(C("#7B4DFF"), C("#A26BFF"), 0) }, 124, 42);
                    At(c, new Border { Width = 120, Height = 20, CornerRadius = new CornerRadius(round ? 10 : 5), Background = round ? new LinearGradientBrush(C("#7C3AED"), C("#C026D3"), 0) : BA("#1A1330", 0xEE), BorderBrush = BA("#A78BFA", 0x55), BorderThickness = new Thickness(round ? 0 : 0.7) }, 14, 68);
                }
                break;
            case "relogio":
                Stars(c, 40, 29);
                var t = new TextBlock { Text = DateTime.Now.ToString("HH:mm:ss"), FontFamily = Orbitron, FontSize = 20, FontWeight = FontWeights.Black, Foreground = Brushes.White };
                var clock = new Border { Padding = new Thickness(10, 4, 10, 4), CornerRadius = new CornerRadius(9), Child = t };
                if (i == 0) { t.Foreground = B("#E879F9"); t.Effect = new DropShadowEffect { Color = C("#A855F7"), BlurRadius = 10, ShadowDepth = 0 }; }
                else if (i == 1) { clock.BorderBrush = B("#FF4FD8"); clock.BorderThickness = new Thickness(1.4); clock.Background = BA("#1A0626", 0x88); clock.Effect = new DropShadowEffect { Color = C("#FF4FD8"), BlurRadius = 14, ShadowDepth = 0 }; t.Foreground = B("#E0F7FF"); }
                else if (i == 2) { clock.BorderBrush = BA("#FFFFFF", 0x66); clock.BorderThickness = new Thickness(0.8); clock.Background = new LinearGradientBrush(A("#FFFFFF", 0x33), A("#FFFFFF", 0x0A), 45); t.FontFamily = Body; t.FontWeight = FontWeights.SemiBold; }
                else { t.FontFamily = Body; t.FontWeight = FontWeights.Light; t.FontSize = 24; }
                At(c, clock, 50, 28);
                break;
        }
        return c;
    }
}
