using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Capas do bloqueio nos OUTROS monitores (2026-11-22). Os monitores são contados na hora do bloqueio (um terceiro monitor
/// ligado depois também é coberto). Cada capa é encaixada no retângulo exato do monitor pelo Windows (funciona com monitor
/// em pé e com escala diferente).
/// </summary>
public static class LockCovers
{
    [StructLayout(LayoutKind.Sequential)]
    private struct Rect { public int Left, Top, Right, Bottom; }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct MonitorInfo { public int Size; public Rect Monitor, Work; public uint Flags; }

    private delegate bool MonitorProc(IntPtr monitor, IntPtr hdc, ref Rect rect, IntPtr data);

    [DllImport("user32.dll")] private static extern bool EnumDisplayMonitors(IntPtr hdc, IntPtr clip, MonitorProc proc, IntPtr data);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern bool GetMonitorInfo(IntPtr monitor, ref MonitorInfo info);
    [DllImport("user32.dll")] private static extern bool SetWindowPos(IntPtr hwnd, IntPtr after, int x, int y, int w, int h, uint flags);

    private static readonly List<Window> Open = new();

    /// <summary>Retângulos (pixels físicos) de todos os monitores que NÃO são o principal.</summary>
    public static List<(int X, int Y, int W, int H)> OtherMonitors()
    {
        var list = new List<(int, int, int, int)>();
        EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, (IntPtr m, IntPtr _, ref Rect r, IntPtr _) =>
        {
            var info = new MonitorInfo { Size = Marshal.SizeOf<MonitorInfo>() };
            if (GetMonitorInfo(m, ref info) && (info.Flags & 1) == 0)  // 1 = MONITORINFOF_PRIMARY
                list.Add((info.Monitor.Left, info.Monitor.Top, info.Monitor.Right - info.Monitor.Left, info.Monitor.Bottom - info.Monitor.Top));
            return true;
        }, IntPtr.Zero);
        return list;
    }

    public static void Show(string? faceImage, LockConfig? cfg = null)
    {
        Hide();
        foreach (var (x, y, w, h) in OtherMonitors())
        {
            var win = new Window
            {
                Title = "Kira bloqueada", WindowStyle = WindowStyle.None, ResizeMode = ResizeMode.NoResize, ShowInTaskbar = false, Topmost = true,
                ShowActivated = false, Background = new RadialGradientBrush(C("#1A0B2E"), C("#05030A")) { RadiusX = 0.8, RadiusY = 0.8 },
                Left = 0, Top = 0, Width = 400, Height = 300,
            };
            var col = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
            if (faceImage is not null)
            {
                try
                {
                    var img = new BitmapImage();
                    img.BeginInit();
                    img.UriSource = new Uri(faceImage);
                    img.DecodePixelWidth = 260;
                    img.EndInit();
                    var face = new System.Windows.Shapes.Ellipse { Width = 150, Height = 150, Fill = new ImageBrush(img) { Stretch = Stretch.UniformToFill }, Opacity = 0.9 };
                    face.BeginAnimation(UIElement.OpacityProperty, new DoubleAnimation(0.55, 0.95, TimeSpan.FromSeconds(2)) { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever });
                    col.Children.Add(face);
                }
                catch (Exception)
                {
                }
            }
            var t = T("KIRA BLOQUEADA", 22, "#F0ABFC", FontWeights.Black, Orbitron);
            t.HorizontalAlignment = HorizontalAlignment.Center;
            t.Margin = new Thickness(0, 18, 0, 6);
            var sub = T("Desbloqueie no monitor principal", 13, "#A99BD6");
            sub.HorizontalAlignment = HorizontalAlignment.Center;
            col.Children.Add(t);
            col.Children.Add(sub);
            // 2026-11-22: fundo dos outros monitores = o escolhido nas Configurações (ou a arte K.I.R.A.)
            var bg = LockDesign.Background(cfg?.Bg2 is { Length: > 0 } b2 ? b2 : cfg?.Bg1, cfg?.Dim ?? 0.55, Math.Max(800, w));
            var panel = new Border { Child = col, Padding = new Thickness(36, 30, 36, 30), CornerRadius = new CornerRadius(28), Background = new LinearGradientBrush(K.A("#2A1650", 0x88), K.A("#0D0820", 0xB0), 120), BorderBrush = K.BA("#F0ABFC", 0x5A), BorderThickness = new Thickness(1.2), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
            bg.Children.Add(panel);
            win.Content = bg;
            win.Show();
            var hwnd = new WindowInteropHelper(win).Handle;
            SetWindowPos(hwnd, new IntPtr(-1), x, y, w, h, 0x0040 | 0x0010);  // por cima de tudo, no monitor exato
            Open.Add(win);
        }
    }

    public static void Hide()
    {
        foreach (var w in Open)
            try { w.Close(); } catch (Exception) { }
        Open.Clear();
    }
}
