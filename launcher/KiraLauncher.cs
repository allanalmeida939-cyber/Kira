// Kira.exe (passo 12 do instalador): abre a Kira sem janela preta do CMD, no lugar do "Kira WPF.bat".
// Compilado com o csc do .NET Framework 4 que todo Windows 10/11 tem (launcher\compilar.bat).
// Kira ja aberta = so mostra a WPF; senao fecha WPF velha e roda a animacao de abertura (que sobe a Kira escondida).
using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Windows.Forms;

static class KiraLauncher
{
    [STAThread]
    static int Main(string[] args)
    {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string wpf = Path.Combine(dir, @"wpf\publish\KiraWpf.exe");
        string bat = Path.Combine(dir, "Kira.bat");
        string anim = Path.Combine(dir, @"scripts\kira_boot_anim.ps1");
        if (!File.Exists(wpf) || !File.Exists(bat) || !File.Exists(anim))
        {
            MessageBox.Show("Arquivos da Kira estao faltando. Reinstale a Kira.", "Kira", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        bool auto = Array.Exists(args, a => string.Equals(a, "--autostart", StringComparison.OrdinalIgnoreCase));
        if (Ready())
        {
            Run(wpf, "--kira", false);
            return 0;
        }
        foreach (var p in Process.GetProcessesByName("KiraWpf"))
        {
            try { p.Kill(); } catch { }
        }
        Environment.SetEnvironmentVariable("KIRA_UI", "wpf");
        Environment.SetEnvironmentVariable("KIRA_BAT_ARG", auto ? "--autostart" : "");
        // 2026-12-24: telinha de abertura nova, sem janela preta (scripts\kira_hidden.vbs roda o "Kira WPF.bat" escondido)
        string vbs = Path.Combine(dir, @"scripts\kira_hidden.vbs");
        string wpfBat = Path.Combine(dir, "Kira WPF.bat");
        if (File.Exists(vbs) && File.Exists(wpfBat))
        {
            Run("wscript.exe", "//nologo \"" + vbs + "\" \"" + wpfBat + "\"" + (auto ? " --autostart" : ""), false);
            return 0;
        }
        Run("powershell.exe", "-NoProfile -ExecutionPolicy Bypass -File \"" + anim + "\" -Bat \"" + bat + "\" -WpfExe \"" + wpf + "\"", false);
        return 0;
    }

    static bool Ready()
    {
        try
        {
            var req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:3000/api/boot/state");
            req.Timeout = 3000;
            using (var resp = req.GetResponse())
            using (var r = new StreamReader(resp.GetResponseStream()))
            {
                string body = r.ReadToEnd().Replace(" ", "");
                return body.Contains("\"ready\":true");
            }
        }
        catch { return false; }
    }

    static void Run(string exe, string arguments, bool hidden)
    {
        var psi = new ProcessStartInfo(exe, arguments)
        {
            UseShellExecute = false,
            WorkingDirectory = AppDomain.CurrentDomain.BaseDirectory,
            CreateNoWindow = hidden,
        };
        Process.Start(psi);
    }
}
