using System.IO;
using System.Windows;

namespace KiraWpf;

public partial class App : Application
{
    /// <summary>Um erro numa tela nunca derruba a interface: vai para um log e a Kira segue aberta.</summary>
    private static System.Threading.Mutex? _single;

    protected override void OnStartup(StartupEventArgs e)
    {
        // 2026-12-18: gera as prévias da tela do Direct (PNG) e sai, sem abrir a Kira nem disputar a instância única
        if (e.Args.Length >= 2 && e.Args[0] == "--render-direct-previews")
        {
            ShutdownMode = ShutdownMode.OnExplicitShutdown;
            base.OnStartup(e);
            try { Views.RenderDirectPreviews(e.Args[1]); } catch (Exception ex) { Log(ex); }
            Environment.Exit(0);  // sai antes de abrir a janela principal (StartupUri)
            return;
        }
        // 2026-11-22: uma WPF só. Abrir de novo (bandeja "Abrir", .bat, atalho) acorda a que já existe e mostra a janela
        // escondida pelo X. A reabertura do RenderGuard espera a antiga sair.
        var previa = Environment.GetCommandLineArgs().Any(a => a.StartsWith("--previa-"));  // prévia abre ao lado da Kira aberta
        _single = new System.Threading.Mutex(false, previa ? "KiraWpf.Previa." + Environment.ProcessId : "KiraWpf.Main.Single");
        var relaunch = Environment.GetEnvironmentVariable("KIRA_WPF_RELAUNCH") == "1";
        bool mine;
        try { mine = _single.WaitOne(relaunch ? 8000 : 0); } catch (System.Threading.AbandonedMutexException) { mine = true; }
        var wake = new System.Threading.EventWaitHandle(false, System.Threading.EventResetMode.AutoReset, "KiraWpf.Main.Show");
        if (!mine)
        {
            wake.Set();
            Environment.Exit(0);
        }
        new System.Threading.Thread(() =>
        {
            while (wake.WaitOne())
                Dispatcher.BeginInvoke(() =>
                {
                    if (MainWindow is not Window w) return;
                    w.Show();
                    if (w.WindowState == WindowState.Minimized) w.WindowState = WindowState.Maximized;
                    w.Activate();
                });
        }) { IsBackground = true, Name = "kira-wpf-wake" }.Start();
        // 2026-11-21: sem placa de vídeo, cada quadro de animação é desenhado pelo processador.
        // 30 quadros por segundo (em vez de 60) continuam suaves e custam metade.
        System.Windows.Media.Animation.Timeline.DesiredFrameRateProperty.OverrideMetadata(
            typeof(System.Windows.Media.Animation.Timeline), new FrameworkPropertyMetadata { DefaultValue = 30 });
        // 2026-11-22: KIRA_WPF_SOFTWARE=1 = desenha só pelo processador (placa de vídeo com problema deixava a janela branca)
        if (Environment.GetEnvironmentVariable("KIRA_WPF_SOFTWARE") == "1")
            System.Windows.Media.RenderOptions.ProcessRenderMode = System.Windows.Interop.RenderMode.SoftwareOnly;
        base.OnStartup(e);
        DispatcherUnhandledException += (_, ex) =>
        {
            Log(ex.Exception);
            ex.Handled = true;
        };
        AppDomain.CurrentDomain.UnhandledException += (_, ex) =>
        {
            Log(ex.ExceptionObject as Exception);
            // 2026-11-22: memória do PC esgotada derrubou o desenho do Windows (DWM) e a WPF morreu com
            // UCEERR_RENDERTHREADFAILURE (0x88980406). Em vez de sumir, ela se reabre desenhando pelo processador.
            if (ex.ExceptionObject is System.Runtime.InteropServices.COMException { HResult: unchecked((int)0x88980406) })
                RenderGuard.Relaunch();
        };
        TaskScheduler.UnobservedTaskException += (_, ex) => { Log(ex.Exception); ex.SetObserved(); };
    }

    private static void Log(Exception? ex)
    {
        try
        {
            var dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf");
            Directory.CreateDirectory(dir);
            File.AppendAllText(Path.Combine(dir, "erros.log"), $"{DateTime.Now:yyyy-MM-dd HH:mm:ss} {ex}{Environment.NewLine}{Environment.NewLine}");
        }
        catch (Exception)
        {
        }
    }
}
