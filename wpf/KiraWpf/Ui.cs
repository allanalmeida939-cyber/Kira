using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Effects;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using Path = System.Windows.Shapes.Path;

namespace KiraWpf;

/// <summary>
/// Peças da interface WPF da Kira (2026-11-20): vidro translúcido, cartões, chaves, chips, controle deslizante,
/// botões e as animações da interface web (painel saindo do orb, cartões subindo em cascata, volta para o orb).
/// </summary>
public static class K
{
    public static readonly FontFamily Orbitron = new(new Uri("pack://application:,,,/"), "./Assets/Fonts/#Orbitron");
    public static readonly FontFamily Body = new("Segoe UI");

    public static Color C(string hex) => (Color)ColorConverter.ConvertFromString(hex);
    public static SolidColorBrush B(string hex) { var b = new SolidColorBrush(C(hex)); b.Freeze(); return b; }
    public static Color A(string hex, byte alpha) { var c = C(hex); c.A = alpha; return c; }
    public static SolidColorBrush BA(string hex, byte alpha) { var b = new SolidColorBrush(A(hex, alpha)); b.Freeze(); return b; }

    public static readonly SolidColorBrush Text = B("#ECE8FF");
    public static readonly SolidColorBrush Muted = B("#A99BD6");
    public static readonly SolidColorBrush Faint = B("#7F78A0");
    public static readonly SolidColorBrush Line = BA("#A78BFA", 0x33);

    // ---------- ícones (traço arredondado) ----------
    private static readonly Dictionary<Window, (WindowStyle Style, WindowState State, ResizeMode Resize)> FullSaved = new();

    /// <summary>F11: tela cheia (sem borda, cobrindo a barra de tarefas) e volta.</summary>
    public static void ToggleFullScreen(Window w)
    {
        if (FullSaved.Remove(w, out var old))
        {
            w.WindowStyle = old.Style; w.ResizeMode = old.Resize; w.WindowState = WindowState.Normal; w.WindowState = old.State;
            return;
        }
        FullSaved[w] = (w.WindowStyle, w.WindowState, w.ResizeMode);
        w.WindowState = WindowState.Normal;
        w.WindowStyle = WindowStyle.None;
        w.ResizeMode = ResizeMode.NoResize;
        w.WindowState = WindowState.Maximized;
    }

    public static class Ic
    {
        public const string Home = "M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z";
        public const string Chat = "M21 11.5a8.4 8.4 0 0 1-12.2 7.6L3 21l1.9-5.6A8.4 8.4 0 1 1 21 11.5zM8 11.5h.01M12 11.5h.01M16 11.5h.01";
        public const string Bubble = "M4 5h16v11H9l-5 4z";
        public const string Bell = "M18 8a6 6 0 1 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0";
        public const string Insta = "M7 2.5h10A4.5 4.5 0 0 1 21.5 7v10a4.5 4.5 0 0 1-4.5 4.5H7A4.5 4.5 0 0 1 2.5 17V7A4.5 4.5 0 0 1 7 2.5zM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM17.5 6.5h.01";
        public const string Casa = "M3 10.5L12 3l9 7.5M5 9v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9M8.5 13.5a5 5 0 0 1 7 0M10.2 15.6a2.5 2.5 0 0 1 3.6 0M12 18h.01";
        public const string Edu = "M22 9.5L12 4.5 2 9.5l10 5 10-5zM6 11.5V16c3.3 2.3 8.7 2.3 12 0v-4.5M22 9.5V15";
        public const string Plus = "M12 5v14M5 12h14";
        public const string Close = "M6 6l12 12M18 6L6 18";
        public const string Mic = "M12 2.5a3.2 3.2 0 0 0-3.2 3.2v6.1a3.2 3.2 0 0 0 6.4 0V5.7A3.2 3.2 0 0 0 12 2.5zM18.5 10.5v1.3a6.5 6.5 0 0 1-13 0v-1.3M12 18.3v3.2";
        public const string Screen = "M5 3.5h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2zM8.5 20.5h7M12 16.5v4M9.3 9.8L12 7.1l2.7 2.7M12 7.3v6";
        public const string Cam = "M14.5 4h-5L7.5 6.5H4.5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h15a2 2 0 0 0 2-2v-9a2 2 0 0 0-2-2h-3zM12 9.6a3.4 3.4 0 1 0 0 6.8 3.4 3.4 0 0 0 0-6.8z";
        public const string PhoneOff = "M10.7 13.3a13 13 0 0 0 3 2.2l1.4-1.4a1.6 1.6 0 0 1 1.7-.4 9.6 9.6 0 0 0 2.6.6 1.6 1.6 0 0 1 1.4 1.6v2.6a1.7 1.7 0 0 1-1.9 1.7 17 17 0 0 1-7.4-2.6M5.3 13.1a17 17 0 0 1-2.6-7.5A1.7 1.7 0 0 1 4.4 3.7H7a1.6 1.6 0 0 1 1.6 1.4 9.6 9.6 0 0 0 .6 2.6 1.6 1.6 0 0 1-.4 1.7L7.5 10.7M21 3L3 21";
        public const string Pin = "M12 17v4.5M8.6 3.5h6.8M9.5 3.5v5.2l-2.6 3.4a1 1 0 0 0 .8 1.6h8.6a1 1 0 0 0 .8-1.6l-2.6-3.4V3.5";
        public const string Gear = "M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z";
        public const string Send = "M22 2L11 13M22 2l-7 20-4-9-9-4z";
        public const string Wa = "M3 21l1.6-4.8A9 9 0 1 1 8 19.5zM9 9c0 3 3 6 6 6l1.5-1.5-2-1-1 1c-1 0-2.5-1.5-2.5-2.5l1-1-1-2z";
        public const string Globe = "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18";
        public const string Music = "M9 18V5l12-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0zM21 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0z";
        public const string User = "M12 12a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9zM4 21a8 8 0 0 1 16 0";
        public const string Chart = "M4 20V10M10 20V4M16 20v-7M22 20H2";
        public const string Target = "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 12h.01";
        public const string Spark = "M12 3l1.9 5.6L19.5 10.5l-5.6 1.9L12 18l-1.9-5.6L4.5 10.5l5.6-1.9z";
        public const string Speaker = "M11 5L6 9H2v6h4l5 4zM15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14";
        public const string Bars = "M6 20V10M12 20V4M18 20v-6";
        public const string Leaf = "M5 21c1-8 6-13 15-16-1 9-5 15-13 16M5 21c2-4 5-7 9-9";
        public const string Sun = "M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.3-1.4M17.7 6.3l1.4-1.4";
        public const string Brain = "M9.5 3a3 3 0 0 0-3 3 3 3 0 0 0-2.5 4.5A3 3 0 0 0 5 16a3 3 0 0 0 4.5 4V3zM14.5 3a3 3 0 0 1 3 3 3 3 0 0 1 2.5 4.5A3 3 0 0 1 19 16a3 3 0 0 1-4.5 4V3z";
        public const string Strip = "M3 5h18v4H3zM7 14h10M9 18h6";
        public const string Phone = "M7 2.5h10a1.5 1.5 0 0 1 1.5 1.5v16a1.5 1.5 0 0 1-1.5 1.5H7A1.5 1.5 0 0 1 5.5 20V4A1.5 1.5 0 0 1 7 2.5zM11 18h2";
        public const string Wifi = "M2 8.8a15 15 0 0 1 20 0M5 12.6a10.5 10.5 0 0 1 14 0M8.5 16.3a5 5 0 0 1 7 0M12 20h.01";
        public const string Tv = "M3 5h18a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM8 21h8";
        public const string Power = "M12 2v10M18.4 6.6a9 9 0 1 1-12.8 0";
        public const string Back = "M15 18l-6-6 6-6";
        public const string Fwd = "M9 18l6-6-6-6";
        public const string Reload = "M21 12a9 9 0 1 1-2.6-6.4M21 3v6h-6";
        public const string Prev = "M19 20L9 12l10-8zM5 19V5";
        public const string Next = "M5 4l10 8-10 8zM19 5v14";
        public const string Play = "M7 4l13 8-13 8z";
        public const string Heart = "M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21.2l8.8-8.8a5.5 5.5 0 0 0 0-7.8z";
        public const string Clock = "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2";
        public const string Dots = "M12 6h.01M12 12h.01M12 18h.01";
        public const string Minus = "M5 12h14";
        public const string Square = "M5 5h14v14H5z";
        public const string Lock = "M7 11V8a5 5 0 0 1 10 0v3M5 11h14v10H5z";
        // duas janelas sobrepostas, com barra de título (painel Janelas)
        public const string Windows = "M3 8h13v11H3zM3 11h13M8 4h13v11h-3M8 7h13";
        public const string Move = "M12 3v18M3 12h18M12 3l-3 3M12 3l3 3M12 21l-3-3M12 21l3-3M3 12l3-3M3 12l3 3M21 12l-3-3M21 12l-3 3";
        public const string Refresh = "M3 12a9 9 0 0 1 15.5-6.3L21 8M21 3v5h-5M21 12a9 9 0 0 1-15.5 6.3L3 16M3 21v-5h5";
        public const string Search = "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3";
    }

    public static Path Glyph(string data, Brush stroke, double size = 18, double thick = 1.8) => new()
    {
        Data = Geometry.Parse(data), Stroke = stroke, StrokeThickness = thick, Width = size, Height = size, Stretch = Stretch.Uniform,
        StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round, StrokeLineJoin = PenLineJoin.Round,
        VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center, SnapsToDevicePixels = false,
    };

    public static TextBlock T(string text, double size = 13, string color = "#ECE8FF", FontWeight? weight = null, FontFamily? font = null, double opacity = 1)
    {
        var t = new TextBlock
        {
            Text = text, FontSize = size, Foreground = B(color), FontWeight = weight ?? FontWeights.Normal, FontFamily = font ?? Body,
            TextWrapping = TextWrapping.Wrap, VerticalAlignment = VerticalAlignment.Center, Opacity = opacity,
        };
        TextOptions.SetTextFormattingMode(t, TextFormattingMode.Ideal);
        return t;
    }

    public static TextBlock Title(string text, double size = 13, string color = "#ECE8FF")
    {
        var t = T(text.ToUpperInvariant(), size, color, FontWeights.Bold, Orbitron);
        t.TextWrapping = TextWrapping.NoWrap;
        t.TextTrimming = TextTrimming.CharacterEllipsis;
        return t;
    }

    public static Border Glass(double radius = 18, byte alpha = 0xB0, string border = "#A78BFA", byte borderAlpha = 0x40) => new()
    {
        CornerRadius = new CornerRadius(radius), BorderThickness = new Thickness(1), BorderBrush = BA(border, borderAlpha),
        Background = new LinearGradientBrush(A("#1A1233", alpha), A("#0B0818", (byte)Math.Min(255, alpha + 0x10)), 90),
    };

    /// <summary>Cartão de configuração/painel: linha de luz em cima, ícone, título em Orbitron, subtítulo e corpo.</summary>
    public static Border Card(string accent, string icon, string title, string? subtitle, out StackPanel body, double minHeight = 0)
    {
        var card = Glass(16, 0x8C, accent, 0x30);
        card.MinHeight = minHeight;
        card.Padding = new Thickness(16, 14, 16, 16);
        var root = new Grid();
        var glowLine = new Border
        {
            Height = 2, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(12, -15, 12, 0), CornerRadius = new CornerRadius(1),
            Background = new LinearGradientBrush(new GradientStopCollection { new(A(accent, 0), 0), new(C(accent), 0.5), new(A(accent, 0), 1) }, 0),
        };
        root.Children.Add(glowLine);
        var stack = new StackPanel();
        var head = new DockPanel { Margin = new Thickness(0, 0, 0, 12) };
        var badge = new Border
        {
            Width = 30, Height = 30, CornerRadius = new CornerRadius(9), Background = BA(accent, 0x26), BorderBrush = BA(accent, 0x55),
            BorderThickness = new Thickness(1), Child = Glyph(icon, B(accent), 15), Margin = new Thickness(0, 0, 10, 0), VerticalAlignment = VerticalAlignment.Top,
        };
        head.Children.Add(badge);
        var titles = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        titles.Children.Add(Title(title, 12.5, accent));
        if (!string.IsNullOrEmpty(subtitle))
            titles.Children.Add(T(subtitle, 11, "#9A8FC4"));
        head.Children.Add(titles);
        stack.Children.Add(head);
        body = new StackPanel();
        stack.Children.Add(body);
        root.Children.Add(stack);
        card.Child = root;
        return card;
    }

    // ---------- controles ----------

    /// <summary>Chave liga/desliga com a bolinha deslizando (mola).</summary>
    public static Border Toggle(bool on, string accent = "#A855F7", Action<bool>? changed = null)
    {
        var knob = new Ellipse { Width = 16, Height = 16, Fill = Brushes.White, HorizontalAlignment = HorizontalAlignment.Left, Margin = new Thickness(3, 0, 0, 0) };
        var shift = new TranslateTransform(on ? 16 : 0, 0);
        knob.RenderTransform = shift;
        knob.Effect = new DropShadowEffect { BlurRadius = 6, ShadowDepth = 1, Opacity = 0.4 };
        var track = new Border { Width = 38, Height = 22, CornerRadius = new CornerRadius(11), Cursor = Cursors.Hand, Child = knob, VerticalAlignment = VerticalAlignment.Center };
        void Paint(bool v) => track.Background = v ? new LinearGradientBrush(C(accent), A(accent, 0xB0), 0) : BA("#FFFFFF", 0x1A);
        Paint(on);
        track.MouseLeftButtonUp += (_, _) =>
        {
            on = !on;
            Paint(on);
            shift.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(on ? 16 : 0, TimeSpan.FromMilliseconds(320)) { EasingFunction = new BackEase { Amplitude = 0.6, EasingMode = EasingMode.EaseOut } });
            changed?.Invoke(on);
        };
        return track;
    }

    /// <summary>Linha com título, explicação e um controle à direita.</summary>
    public static Border Row(string title, string? sub, UIElement right, bool boxed = true)
    {
        var dock = new DockPanel();
        DockPanel.SetDock(right, Dock.Right);
        dock.Children.Add(right);
        var texts = new StackPanel { Margin = new Thickness(0, 0, 12, 0) };
        texts.Children.Add(T(title, 12.5, "#F3EFFF", FontWeights.SemiBold));
        if (!string.IsNullOrEmpty(sub))
            texts.Children.Add(T(sub, 11, "#8F86B8"));
        dock.Children.Add(texts);
        return new Border
        {
            Child = dock, Padding = boxed ? new Thickness(12, 9, 12, 9) : new Thickness(0, 4, 0, 4), Margin = new Thickness(0, 0, 0, 8),
            CornerRadius = new CornerRadius(12), Background = boxed ? BA("#FFFFFF", 0x08) : Brushes.Transparent,
        };
    }

    /// <summary>Botões em pílula onde só um fica marcado (ou vários, com multi).</summary>
    public static WrapPanel Chips(string accent, int selected, params string[] options) => ChipsMulti(accent, new[] { selected }, false, options);

    public static WrapPanel ChipsMulti(string accent, int[] selected, bool multi, params string[] options)
    {
        var wrap = new WrapPanel();
        var chips = new List<Border>();
        var on = new HashSet<int>(selected);
        for (var i = 0; i < options.Length; i++)
        {
            var index = i;
            var chip = new Border
            {
                Padding = new Thickness(12, 6, 12, 6), Margin = new Thickness(0, 0, 6, 6), CornerRadius = new CornerRadius(14), Cursor = Cursors.Hand,
                BorderThickness = new Thickness(1), Child = T(options[i], 11.5, "#E9E3FF", FontWeights.SemiBold),
            };
            chips.Add(chip);
            wrap.Children.Add(chip);
            chip.MouseLeftButtonUp += (_, _) =>
            {
                if (multi) { if (!on.Remove(index)) on.Add(index); }
                else { on.Clear(); on.Add(index); }
                Paint();
                chip.RenderTransform = new ScaleTransform(1, 1, chip.ActualWidth / 2, chip.ActualHeight / 2);
                var pop = new DoubleAnimation(0.9, 1, TimeSpan.FromMilliseconds(320)) { EasingFunction = new BackEase { Amplitude = 0.8, EasingMode = EasingMode.EaseOut } };
                chip.RenderTransform.BeginAnimation(ScaleTransform.ScaleXProperty, pop);
                chip.RenderTransform.BeginAnimation(ScaleTransform.ScaleYProperty, pop);
            };
        }
        void Paint()
        {
            for (var i = 0; i < chips.Count; i++)
            {
                var active = on.Contains(i);
                chips[i].Background = active ? new LinearGradientBrush(A(accent, 0xE0), A(accent, 0x90), 0) : BA("#FFFFFF", 0x0D);
                chips[i].BorderBrush = active ? BA(accent, 0xFF) : BA("#A78BFA", 0x30);
            }
        }
        Paint();
        return wrap;
    }

    /// <summary>Chips com prévia: passar o mouse numa opção chama hover(i); sair volta para a escolhida.</summary>
    public static WrapPanel ChipsHover(string accent, int selected, Action<int> hover, params string[] options)
    {
        var wrap = ChipsMulti(accent, new[] { selected }, false, options);
        for (var i = 0; i < wrap.Children.Count; i++)
        {
            var index = i;
            var chip = (UIElement)wrap.Children[i];
            chip.MouseEnter += (_, _) => hover(index);
            chip.MouseLeftButtonUp += (_, _) => selected = index;
        }
        wrap.MouseLeave += (_, _) => hover(selected);
        return wrap;
    }

    /// <summary>Controle deslizante com trilho em degradê e bolinha que brilha (arrastável de verdade).</summary>
    public static Grid Slider(double value, string accent, string? suffix = "%", Action<double>? changed = null, double width = double.NaN)
    {
        var grid = new Grid { Height = 26, Width = width, Margin = new Thickness(0, 4, 0, 6) };
        grid.ColumnDefinitions.Add(new ColumnDefinition());
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        var track = new Grid { VerticalAlignment = VerticalAlignment.Center, Height = 18, Cursor = Cursors.Hand, Background = Brushes.Transparent };
        var bg = new Border { Height = 6, CornerRadius = new CornerRadius(3), Background = BA("#FFFFFF", 0x18), VerticalAlignment = VerticalAlignment.Center };
        var fill = new Border { Height = 6, CornerRadius = new CornerRadius(3), HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center, Background = new LinearGradientBrush(A(accent, 0x90), C(accent), 0) };
        var knob = new Ellipse { Width = 16, Height = 16, Fill = Brushes.White, Stroke = B(accent), StrokeThickness = 3, HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center };
        knob.Effect = new DropShadowEffect { Color = C(accent), BlurRadius = 10, ShadowDepth = 0, Opacity = 0.9 };
        track.Children.Add(bg);
        track.Children.Add(fill);
        track.Children.Add(knob);
        grid.Children.Add(track);
        TextBlock? label = null;
        if (suffix is not null)
        {
            label = T("", 15, accent, FontWeights.Bold, Orbitron);
            label.Margin = new Thickness(12, 0, 0, 0);
            label.MinWidth = 52;
            label.TextAlignment = TextAlignment.Right;
            Grid.SetColumn(label, 1);
            grid.Children.Add(label);
        }
        void Set(double v)
        {
            value = Math.Clamp(v, 0, 1);
            var w = Math.Max(0, track.ActualWidth - 16);
            fill.Width = value * w + 8;
            knob.Margin = new Thickness(value * w, 0, 0, 0);
            if (label is not null)
                label.Text = $"{Math.Round(value * 100)}{suffix}";
        }
        track.SizeChanged += (_, _) => Set(value);
        var dragging = false;
        // 2026-11-29: o painel arrastável (miniplayer) pegava o clique também e roubava o mouse: o "soltou" nunca chegava e o
        // volume ficava seguindo o cursor. Agora o clique para aqui, perder o mouse encerra o arraste e só arrasta com o botão apertado.
        track.MouseLeftButtonDown += (_, e) => { e.Handled = true; dragging = true; track.CaptureMouse(); Set((e.GetPosition(track).X - 8) / Math.Max(1, track.ActualWidth - 16)); changed?.Invoke(value); };
        track.MouseMove += (_, e) =>
        {
            if (!dragging) return;
            if (e.LeftButton != MouseButtonState.Pressed) { dragging = false; track.ReleaseMouseCapture(); return; }
            Set((e.GetPosition(track).X - 8) / Math.Max(1, track.ActualWidth - 16)); changed?.Invoke(value);
        };
        track.MouseLeftButtonUp += (_, e) => { e.Handled = true; dragging = false; track.ReleaseMouseCapture(); };
        track.LostMouseCapture += (_, _) => dragging = false;
        return grid;
    }

    public static Border Pill(string text, string accent = "#A855F7", bool primary = false, Action? click = null, double size = 12)
    {
        var pill = new Border
        {
            Padding = new Thickness(14, 7, 14, 7), CornerRadius = new CornerRadius(16), Cursor = Cursors.Hand, BorderThickness = new Thickness(1),
            BorderBrush = primary ? BA(accent, 0xFF) : BA(accent, 0x66), Margin = new Thickness(0, 0, 6, 6), HorizontalAlignment = HorizontalAlignment.Left,
            Background = primary ? new LinearGradientBrush(C(accent), A(accent, 0xB0), 0) : (Brush)BA(accent, 0x22),
            Child = T(text, size, primary ? "#FFFFFF" : "#F3EFFF", FontWeights.SemiBold),
        };
        HoverLift(pill, accent);
        if (click is not null)
            pill.MouseLeftButtonUp += (_, _) => click();
        return pill;
    }

    /// <summary>Botão redondo de ícone (fechar, minimizar...).</summary>
    public static Border RoundIcon(string icon, string color = "#C4B5FD", double size = 32, string? tint = null, Action? click = null)
    {
        var b = new Border
        {
            Width = size, Height = size, CornerRadius = new CornerRadius(size / 2), Cursor = Cursors.Hand, BorderThickness = new Thickness(1),
            BorderBrush = BA(tint ?? color, 0x55), Background = BA(tint ?? "#FFFFFF", tint is null ? (byte)0x0D : (byte)0x26),
            Child = Glyph(icon, B(color), size * 0.42, 2),
        };
        HoverLift(b, tint ?? color);
        if (click is not null)
            b.MouseLeftButtonUp += (_, _) => click();
        return b;
    }

    public static Border Field(string placeholder, double height = 38, bool multiline = false)
    {
        var box = new TextBox
        {
            Background = Brushes.Transparent, BorderThickness = new Thickness(0), Foreground = Brushes.White, CaretBrush = B("#C4B5FD"),
            FontSize = 13, VerticalContentAlignment = multiline ? VerticalAlignment.Top : VerticalAlignment.Center, AcceptsReturn = multiline,
            TextWrapping = multiline ? TextWrapping.Wrap : TextWrapping.NoWrap,
        };
        var hint = T(placeholder, 13, "#6F6896");
        hint.IsHitTestVisible = false;
        hint.VerticalAlignment = multiline ? VerticalAlignment.Top : VerticalAlignment.Center;
        hint.Margin = new Thickness(2, multiline ? 1 : 0, 0, 0);
        box.TextChanged += (_, _) => hint.Visibility = box.Text.Length == 0 ? Visibility.Visible : Visibility.Collapsed;
        var grid = new Grid();
        grid.Children.Add(hint);
        grid.Children.Add(box);
        var border = new Border
        {
            Height = height, CornerRadius = new CornerRadius(12), BorderThickness = new Thickness(1), BorderBrush = BA("#A78BFA", 0x40),
            Background = BA("#05030C", 0x80), Padding = new Thickness(12, multiline ? 10 : 0, 12, multiline ? 10 : 0), Child = grid,
        };
        box.GotFocus += (_, _) => border.BorderBrush = BA("#C084FC", 0xCC);
        box.LostFocus += (_, _) => border.BorderBrush = BA("#A78BFA", 0x40);
        return border;
    }

    /// <summary>Caixa de escolha (aparência de select).</summary>
    public static Border Select(string text, string accent = "#A78BFA")
    {
        var dock = new DockPanel();
        var chev = Glyph("M6 9l6 6 6-6", B("#C4B5FD"), 12, 2.2);
        DockPanel.SetDock(chev, Dock.Right);
        dock.Children.Add(chev);
        dock.Children.Add(T(text, 12.5, "#F3EFFF", FontWeights.SemiBold));
        var b = new Border
        {
            Height = 36, CornerRadius = new CornerRadius(10), BorderThickness = new Thickness(0, 0, 0, 1), BorderBrush = BA(accent, 0x66),
            Background = BA("#FFFFFF", 0x0D), Padding = new Thickness(12, 0, 12, 0), Child = dock, Cursor = Cursors.Hand, Margin = new Thickness(0, 0, 0, 8),
        };
        HoverLift(b, accent);
        return b;
    }

    public static Border Stat(string value, string label, string color, string? sub = null)
    {
        var s = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center };
        var v = T(value, 24, color, FontWeights.Black, Orbitron);
        v.HorizontalAlignment = HorizontalAlignment.Center;
        s.Children.Add(v);
        var l = T(label, 11, "#A99BD6");
        l.HorizontalAlignment = HorizontalAlignment.Center;
        s.Children.Add(l);
        if (sub is not null)
            s.Children.Add(T(sub, 10.5, "#8F86B8"));
        return new Border { CornerRadius = new CornerRadius(12), Background = BA("#FFFFFF", 0x0D), Padding = new Thickness(10, 12, 10, 12), Margin = new Thickness(0, 0, 8, 8), Child = s };
    }

    public static UniformGrid Cols(int columns, params UIElement[] children)
    {
        var g = new UniformGrid { Columns = columns };
        foreach (var c in children)
            g.Children.Add(c);
        return g;
    }

    public static Border Avatar(string letter, string color, double size = 34) => new()
    {
        Width = size, Height = size, CornerRadius = new CornerRadius(size / 2), Background = new LinearGradientBrush(C(color), A(color, 0x99), 45),
        Child = new TextBlock { Text = letter, Foreground = Brushes.White, FontWeight = FontWeights.Bold, FontSize = size * 0.42, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center },
    };

    public static Image Img(string file, double w, double h = double.NaN)
    {
        var img = new Image { Source = new BitmapImage(new Uri("pack://application:,,,/Assets/" + file)), Width = w, Height = h };
        RenderOptions.SetBitmapScalingMode(img, BitmapScalingMode.HighQuality);
        return img;
    }

    /// <summary>Sobe 1 px e acende o contorno ao passar o mouse.</summary>
    public static void HoverLift(Border el, string accent)
    {
        var shift = new TranslateTransform();
        el.RenderTransform = shift;
        var normal = el.BorderBrush;
        el.MouseEnter += (_, _) =>
        {
            shift.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(-1.5, TimeSpan.FromMilliseconds(160)));
            el.BorderBrush = BA(accent, 0xDD);
        };
        el.MouseLeave += (_, _) =>
        {
            shift.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(0, TimeSpan.FromMilliseconds(220)));
            el.BorderBrush = normal;
        };
    }

    public static ScrollViewer Scroll(UIElement content) => new()
    {
        Margin = new Thickness(0, 0, 8, 10),  // a barra fica dentro da borda arredondada do painel
        Content = content, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled,
        PanningMode = PanningMode.VerticalOnly,
    };

    // ---------- animações (as mesmas da interface web) ----------

    static readonly IEasingFunction OutCubic = new CubicEase { EasingMode = EasingMode.EaseOut };

    /// <summary>
    /// "kiraPanelEnterFromOrb": o painel sai de dentro do orb (escala 0,12 → 1, desfocado → nítido) e uma linha de luz
    /// passa por ele de cima para baixo ("kiraPanelScanline").
    /// </summary>
    public static void EnterFromOrb(FrameworkElement panel, Vector fromOrb, int ms = 600)
    {
        var scale = new ScaleTransform(0.12, 0.12);
        var move = new TranslateTransform(fromOrb.X, fromOrb.Y);
        panel.RenderTransformOrigin = new Point(0.5, 0.5);
        panel.RenderTransform = new TransformGroup { Children = { scale, move } };
        var span = TimeSpan.FromMilliseconds(ms);
        var ease = new QuinticEase { EasingMode = EasingMode.EaseOut };
        scale.BeginAnimation(ScaleTransform.ScaleXProperty, new DoubleAnimation(0.12, 1, span) { EasingFunction = ease });
        scale.BeginAnimation(ScaleTransform.ScaleYProperty, new DoubleAnimation(0.12, 1, span) { EasingFunction = ease });
        move.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(fromOrb.X, 0, span) { EasingFunction = ease });
        move.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(fromOrb.Y, 0, span) { EasingFunction = ease });
        var fade = new DoubleAnimationUsingKeyFrames { Duration = span };
        fade.KeyFrames.Add(new LinearDoubleKeyFrame(0, KeyTime.FromPercent(0)));
        fade.KeyFrames.Add(new LinearDoubleKeyFrame(1, KeyTime.FromPercent(0.6)));
        panel.BeginAnimation(UIElement.OpacityProperty, fade);
        var blur = new BlurEffect { Radius = 8, RenderingBias = RenderingBias.Performance };
        panel.Effect = blur;
        var unblur = new DoubleAnimation(8, 0, span) { EasingFunction = OutCubic };
        unblur.Completed += (_, _) => { if (panel.Effect == blur) panel.Effect = null; }; // parado, sem efeito (não pesa)
        blur.BeginAnimation(BlurEffect.RadiusProperty, unblur);
        Scanline(panel, 720);
    }

    /// <summary>"kiraPanelExitToOrb": encolhe e volta para o orb.</summary>
    public static void ExitToOrb(FrameworkElement panel, Vector toOrb, Action done, int ms = 320)
    {
        var scale = new ScaleTransform(1, 1);
        var move = new TranslateTransform();
        panel.RenderTransformOrigin = new Point(0.5, 0.5);
        panel.RenderTransform = new TransformGroup { Children = { scale, move } };
        var span = TimeSpan.FromMilliseconds(ms);
        var ease = new CubicEase { EasingMode = EasingMode.EaseIn };
        scale.BeginAnimation(ScaleTransform.ScaleXProperty, new DoubleAnimation(1, 0.12, span) { EasingFunction = ease });
        scale.BeginAnimation(ScaleTransform.ScaleYProperty, new DoubleAnimation(1, 0.12, span) { EasingFunction = ease });
        move.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(0, toOrb.X, span) { EasingFunction = ease });
        move.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(0, toOrb.Y, span) { EasingFunction = ease });
        var fade = new DoubleAnimation(1, 0, span);
        fade.Completed += (_, _) => done();
        panel.BeginAnimation(UIElement.OpacityProperty, fade);
    }

    /// <summary>Linha de luz que atravessa o painel de cima para baixo.</summary>
    public static void Scanline(FrameworkElement panel, int ms)
    {
        if (panel is not Border border || border.Child is not UIElement child)
            return;
        var host = new Grid { IsHitTestVisible = false, ClipToBounds = true };
        var line = new Border
        {
            Height = 90, VerticalAlignment = VerticalAlignment.Top, IsHitTestVisible = false,
            Background = new LinearGradientBrush(new GradientStopCollection { new(A("#C084FC", 0), 0), new(A("#E9D5FF", 0x55), 0.5), new(A("#C084FC", 0), 1) }, 90),
        };
        var move = new TranslateTransform(0, -90);
        line.RenderTransform = move;
        host.Children.Add(line);
        border.Child = null;
        var wrap = new Grid();
        wrap.Children.Add(child);
        wrap.Children.Add(host);
        border.Child = wrap;
        var anim = new DoubleAnimation(-90, Math.Max(400, panel.Height is double h && !double.IsNaN(h) ? h : 700), TimeSpan.FromMilliseconds(ms)) { EasingFunction = OutCubic };
        anim.Completed += (_, _) => wrap.Children.Remove(host);
        move.BeginAnimation(TranslateTransform.YProperty, anim);
    }

    /// <summary>"kiraCardEnter": os cartões sobem 18 px e aparecem, um depois do outro.</summary>
    public static void Stagger(IEnumerable<UIElement> items, int startMs = 180, int stepMs = 55)
    {
        var i = 0;
        foreach (var item in items)
        {
            if (item is not FrameworkElement el)
                continue;
            var shift = new TranslateTransform(0, 18);
            el.RenderTransform = shift;
            el.Opacity = 0;
            var begin = TimeSpan.FromMilliseconds(startMs + i * stepMs);
            el.BeginAnimation(UIElement.OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(380)) { BeginTime = begin });
            shift.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(18, 0, TimeSpan.FromMilliseconds(520)) { BeginTime = begin, EasingFunction = new BackEase { Amplitude = 0.35, EasingMode = EasingMode.EaseOut } });
            i++;
        }
    }

    /// <summary>Tela inteira entrando: sobe um pouco e aparece ("routeView").</summary>
    public static void RouteIn(FrameworkElement view)
    {
        var shift = new TranslateTransform(0, 24);
        view.RenderTransform = shift;
        view.BeginAnimation(UIElement.OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(320)));
        shift.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(24, 0, TimeSpan.FromMilliseconds(520)) { EasingFunction = new QuinticEase { EasingMode = EasingMode.EaseOut } });
    }
}
