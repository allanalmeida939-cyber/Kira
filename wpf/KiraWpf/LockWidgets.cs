using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;

namespace KiraWpf;

/// <summary>Widgets da tela principal usados na tela de bloqueio (2026-11-22): mesmo desenho, modelos e dados.</summary>
public partial class MainWindow
{
    public static string? LockDeskKind(string lockKind) => lockKind switch
    {
        "weather" => "clima", "remind" => "lembretes", "music" => "musica", "pc" => "pc", "news" => "noticias",
        "quotes" => "cotacoes", "moon" => "lua", "date" => "relogio", "insta" => "instagram_meu", _ => null,
    };

    public static string[] StyleNamesForLock(string deskKind) => DeskStyleNamesFor(deskKind);

    /// <summary>O widget pronto (moldura + dados), atualizando sozinho enquanto está na tela; notícias passam uma a uma.</summary>
    public FrameworkElement LockWidget(string deskKind, int style, double scale)
    {
        var item = new DeskItem("lock-" + deskKind, deskKind);
        var (node, _, body, right) = BuildDeskFrame(item, style);
        node.Tag = null;
        right.Visibility = Visibility.Collapsed;
        node.LayoutTransform = new ScaleTransform(scale * 1.15, scale * 1.15);
        var every = deskKind switch { "pc" => 2, "relogio" => 1, "musica" => 4, "lembretes" => 30, _ => 300 };
        var timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(every) };
        async void Fill() { try { await FillDesk(item, body, style); } catch (Exception) { } }
        timer.Tick += (_, _) => Fill();
        // notícias do dia passando: a cada 7 s a primeira vai para o fim
        var ticker = new DispatcherTimer { Interval = TimeSpan.FromSeconds(7) };
        ticker.Tick += (_, _) =>
        {
            if (body.Children.Count < 2) return;
            var first = body.Children[0];
            body.Children.RemoveAt(0);
            body.Children.Add(first);
            first.BeginAnimation(OpacityProperty, new System.Windows.Media.Animation.DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(400)));
        };
        node.Loaded += (_, _) => { Fill(); timer.Start(); if (deskKind == "noticias") ticker.Start(); };
        node.Unloaded += (_, _) => { timer.Stop(); ticker.Stop(); };
        return node;
    }
}
