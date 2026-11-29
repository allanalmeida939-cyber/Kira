using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;

namespace KiraWpf;

/// <summary>
/// 2026-11-22: com a placa de vídeo num estado ruim, a janela da WPF abria toda BRANCA (nada era desenhado) e ficava
/// assim. Aqui, 4 s depois de abrir, a janela confere alguns pontos da própria tela: se tudo estiver branco, ela se
/// reabre desenhando só pelo processador (KIRA_WPF_SOFTWARE=1), sem precisar de ninguém.
/// </summary>
public static class RenderGuard
{
    [DllImport("user32.dll")] private static extern IntPtr GetDC(IntPtr hwnd);
    [DllImport("user32.dll")] private static extern int ReleaseDC(IntPtr hwnd, IntPtr dc);
    [DllImport("gdi32.dll")] private static extern uint GetPixel(IntPtr dc, int x, int y);

    public static void Watch(Window win)
    {
        if (Environment.GetEnvironmentVariable("KIRA_WPF_SOFTWARE") == "1")
            return;
        // 2026-11-22: não só na abertura. Com a memória do PC esgotada o Windows reinicia o desenho da tela (DWM) e a
        // janela ficava branca no meio do uso: agora a conferência roda a cada 15 s enquanto a janela está à mostra.
        win.ContentRendered += async (_, _) =>
        {
            await Task.Delay(4000);
            var strikes = 0;
            while (true)
            {
                if (win.IsVisible && win.WindowState != WindowState.Minimized && LooksWhite(win))
                {
                    if (++strikes >= 2) { Relaunch(); return; }  // duas conferências seguidas: não é um flash
                }
                else
                {
                    strikes = 0;
                }
                await Task.Delay(strikes > 0 ? 2500 : 15000);
            }
        };
    }

    private static bool LooksWhite(Window win)
    {
        try
        {
            var hwnd = new WindowInteropHelper(win).Handle;
            var dc = GetDC(hwnd);
            var white = 0;
            var w = (int)Math.Max(200, win.ActualWidth);
            var h = (int)Math.Max(200, win.ActualHeight);
            var spots = new[] { (30, 300), (w / 2, h / 3), (w / 3, h - 120), (w - 60, h / 2), (w / 2, 60) };
            foreach (var (x, y) in spots)
            {
                var c = GetPixel(dc, x, y);
                if (c == 0xFFFFFFFF) continue;  // fora da área: não conta
                var r = c & 0xFF; var g = (c >> 8) & 0xFF; var b = (c >> 16) & 0xFF;
                if (r > 240 && g > 240 && b > 240) white++;
            }
            ReleaseDC(hwnd, dc);
            return white == spots.Length;
        }
        catch (Exception)
        {
            return false;
        }
    }

    /// <summary>Reabre a WPF desenhando só pelo processador (a sessão da Kira continua no servidor, nada se perde).</summary>
    public static void Relaunch()
    {
        try
        {
            var psi = new ProcessStartInfo(Environment.ProcessPath!, string.Join(" ", Environment.GetCommandLineArgs().Skip(1))) { UseShellExecute = false };
            psi.Environment["KIRA_WPF_SOFTWARE"] = "1";
            psi.Environment["KIRA_WPF_RELAUNCH"] = "1";
            Process.Start(psi);
        }
        catch (Exception)
        {
        }
        Environment.Exit(0);
    }
}
