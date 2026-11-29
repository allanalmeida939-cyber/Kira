using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Vitrine da aba Música (2026-11-21), igual à da interface web (vitrine.js): canais e curtidas da conta Google,
/// recomendações e histórico do YouTube (quando o navegador da Kira está logado) e fileiras de sugestões da busca.
/// </summary>
public static partial class Views
{
    static Border VitrineCard(string title, string channel, string thumb, Action play)
    {
        var s = new StackPanel { Width = 168 };
        var img = new Border { Height = 94, CornerRadius = new CornerRadius(10), Background = BA("#1F1533", 0xFF) };
        if (thumb.StartsWith("http", StringComparison.Ordinal))
        {
            try
            {
                var bmp = new BitmapImage();
                bmp.BeginInit();
                bmp.UriSource = new Uri(thumb);
                bmp.DecodePixelWidth = 336;
                bmp.EndInit();
                img.Background = new ImageBrush(bmp) { Stretch = Stretch.UniformToFill };
            }
            catch (Exception)
            {
            }
        }
        var t = T(title, 12, "#FFFFFF", FontWeights.SemiBold);
        t.MaxHeight = 34;
        t.TextTrimming = TextTrimming.CharacterEllipsis;
        t.Margin = new Thickness(0, 6, 0, 0);
        var c = T(channel, 10.5, "#A99BD6");
        c.TextWrapping = TextWrapping.NoWrap;
        c.TextTrimming = TextTrimming.CharacterEllipsis;
        s.Children.Add(img);
        s.Children.Add(t);
        s.Children.Add(c);
        var card = new Border { Child = s, Margin = new Thickness(0, 0, 12, 0), Padding = new Thickness(6), CornerRadius = new CornerRadius(12), Cursor = Cursors.Hand, BorderThickness = new Thickness(1), BorderBrush = Brushes.Transparent, Background = Brushes.Transparent };
        HoverLift(card, "#A855F7");
        card.MouseLeftButtonUp += (_, _) => play();
        return card;
    }

    static FrameworkElement VitrineRow(string title, IEnumerable<UIElement> cards)
    {
        var s = new StackPanel { Margin = new Thickness(0, 14, 0, 0) };
        s.Children.Add(T(title.ToUpperInvariant(), 12.5, "#FFFFFF", FontWeights.Black));
        var line = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 8, 0, 0) };
        foreach (var c in cards) line.Children.Add(c);
        s.Children.Add(new ScrollViewer { Content = line, HorizontalScrollBarVisibility = ScrollBarVisibility.Auto, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled });
        return s;
    }

    static IEnumerable<UIElement> Cards(IEnumerable<JsonElement> items) => items.Select(x =>
    {
        var e = (JsonElement?)x;
        var id = e.At("videoId").Str();
        return (UIElement)VitrineCard(e.At("title").Str(), e.At("channel").Str(), e.At("thumbnail").Str(), () => _ = Api.Send("/api/music/play", new { video_id = id }));
    });

    /// <summary>Monta a vitrine no lugar do "Nenhuma música tocada ainda" (vai chegando por partes, como na web).</summary>
    public static async void FillVitrine(StackPanel host, string? taste)
    {
        // 2026-11-22: todas as buscas saem JUNTAS (antes eram 6 seguidas e a aba demorava muito); as fileiras entram em
        // ordem conforme ficam prontas.
        var googleTask = Api.Get("/api/google/status");
        var mineTask = Api.Get("/api/youtube/mine");
        var feedTask = Api.Get("/api/youtube/feed");
        var asks = new List<(string, string)> { ("Pra você agora · Música", "músicas em alta no Brasil hoje") };
        if (!string.IsNullOrEmpty(taste)) asks.Add(($"Mais {taste}", $"{taste} lançamentos"));
        asks.Add(("Vídeos em alta", "vídeos em alta no Brasil hoje"));
        var searchTasks = asks.Select(x => (x.Item1, Api.Get("/api/music/search?max_results=8&q=" + Uri.EscapeDataString(x.Item2)))).ToList();

        var google = await googleTask;
        if (google.At("connected").Bool())
        {
            foreach (var row in (await mineTask).At("rows").Items())
            {
                var r = (JsonElement?)row;
                if (r.At("channels") is JsonElement ch && ch.ValueKind == JsonValueKind.Array)
                    host.Children.Add(VitrineRow(r.At("title").Str("Seus canais"), ch.EnumerateArray().Select(c =>
                        (UIElement)VitrineCard(((JsonElement?)c).At("title").Str(), "canal", ((JsonElement?)c).At("thumbnail").Str(),
                            () => _ = Api.Send("/api/ui/open-external", new { url = "https://www.youtube.com/channel/" + ((JsonElement?)c).At("channelId").Str() })))));
                else
                    host.Children.Add(VitrineRow(r.At("title").Str(), Cards(r.At("items").Items())));
            }
        }
        else if (google is not null)
        {
            host.Children.Add(Pill("▶ Conectar conta Google: canais que você segue e curtidas", "#A855F7", false, () => _ = Api.Send("/api/google/connect", new { })));
        }
        var feed = await feedTask;
        foreach (var row in feed.At("rows").Items())
            host.Children.Add(VitrineRow(((JsonElement?)row).At("title").Str("YouTube"), Cards(((JsonElement?)row).At("items").Items())));
        if (feed is not null && !feed.At("logged").Bool())
        {
            var hint = T("", 11, "#A99BD6");
            var pill = Pill("▶ Entrar no YouTube: recomendações e histórico", "#EC4899", false, () =>
            {
                _ = Api.Send("/api/youtube/browser-login", new { });
                hint.Text = "Entre no YouTube no Chrome que abriu, feche ele e reabra esta aba.";
            });
            pill.Margin = new Thickness(0, 12, 0, 0);
            host.Children.Add(pill);
            host.Children.Add(hint);
        }
        foreach (var (title, task) in searchTasks)
        {
            var items = (await task).At("data", "results").Items().ToList();
            if (items.Count > 0)
                host.Children.Add(VitrineRow(title, Cards(items)));
        }
    }
}
