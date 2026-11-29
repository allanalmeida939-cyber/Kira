using System.IO;
using System.Net.Http;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Media.Imaging;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Aba Internet de verdade (2026-11-22). Antes era só desenho: nada navegava. Agora é o navegador da Kira (o mesmo que
/// ela usa por voz): imagem ao vivo (/api/browser/live, MJPEG), endereço/pesquisa, atalhos, voltar/avançar/recarregar,
/// e o usuário clica, rola e digita direto na imagem (/api/browser/input).
/// </summary>
public static partial class Views
{
    public static Border InternetLive(Action close)
    {
        var cts = new CancellationTokenSource();
        var s = new DockPanel { Margin = new Thickness(16, 10, 16, 16) };
        var nav = new DockPanel { Margin = new Thickness(0, 0, 0, 12) };
        var btns = new StackPanel { Orientation = Orientation.Horizontal };
        var address = new TextBox
        {
            Height = 34, FontSize = 13, Padding = new Thickness(12, 6, 12, 6), Foreground = Brushes.White, CaretBrush = Brushes.White,
            Background = BA("#FFFFFF", 0x10), BorderBrush = BA("#22D3EE", 0x55), VerticalContentAlignment = VerticalAlignment.Center,
        };
        var status = T("", 11, "#8F86B8");
        async void Go(string target)
        {
            target = target.Trim();
            if (target.Length == 0) return;
            status.Text = "Abrindo…";
            var r = await Api.Send("/api/browser/navigate", new { url = target });
            status.Text = r.At("success").Bool() ? "" : r.At("error").Str("Não abriu.");
        }
        address.KeyDown += (_, e) => { if (e.Key == Key.Enter) Go(address.Text); };
        foreach (var (ic, act) in new[] { (Ic.Back, "back"), (Ic.Fwd, "forward"), (Ic.Reload, "reload") })
        {
            var a = act;
            var b = RoundIcon(ic, "#E9E3FF", 32, null, () => _ = Api.Send("/api/browser/control", new { action = a }));
            b.CornerRadius = new CornerRadius(10);
            b.Margin = new Thickness(0, 0, 6, 0);
            btns.Children.Add(b);
        }
        DockPanel.SetDock(btns, Dock.Left);
        nav.Children.Add(btns);
        nav.Children.Add(address);
        DockPanel.SetDock(nav, Dock.Top);
        DockPanel.SetDock(status, Dock.Bottom);

        // tela ao vivo
        var live = new Image { Stretch = Stretch.Uniform, Focusable = true, Cursor = Cursors.Hand, Visibility = Visibility.Hidden };
        var page = new Border { CornerRadius = new CornerRadius(14), Background = BA("#05030C", 0xB0), BorderBrush = BA("#22D3EE", 0x30), BorderThickness = new Thickness(1), ClipToBounds = true, Focusable = true };
        var start = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, MaxWidth = 720 };
        var h = Title("Para onde vamos?", 22, "#FFFFFF");
        h.HorizontalAlignment = HorizontalAlignment.Center;
        var d = T("Toque num atalho, digite acima ou peça por voz. A página aparece aqui e você pode clicar, rolar e digitar nela.", 12.5, "#A99BD6");
        d.TextAlignment = TextAlignment.Center;
        d.Margin = new Thickness(0, 8, 0, 22);
        var tiles = new System.Windows.Controls.Primitives.UniformGrid { Columns = 4 };
        foreach (var (n, c, url) in new[] { ("Google", "#3B82F6", "https://www.google.com"), ("YouTube", "#EF4444", "https://www.youtube.com"), ("Gmail", "#F59E0B", "https://mail.google.com"), ("G1", "#DC2626", "https://g1.globo.com"), ("Instagram", "#E1306C", "https://www.instagram.com"), ("WhatsApp", "#22C55E", "https://web.whatsapp.com"), ("Detran-CE", "#6366F1", "https://www.detran.ce.gov.br"), ("Mercado Livre", "#FACC15", "https://www.mercadolivre.com.br") })
        {
            var tile = new StackPanel();
            var circle = new Border { Width = 44, Height = 44, CornerRadius = new CornerRadius(14), Background = new LinearGradientBrush(C(c), A(c, 0x80), 45), Child = T(n[..1], 18, "#FFFFFF", FontWeights.Black, Orbitron), HorizontalAlignment = HorizontalAlignment.Center, Effect = new DropShadowEffect { Color = C(c), BlurRadius = 14, ShadowDepth = 0, Opacity = 0.6 } };
            ((TextBlock)circle.Child).HorizontalAlignment = HorizontalAlignment.Center;
            var nm = T(n, 12, "#E9E3FF", FontWeights.SemiBold);
            nm.HorizontalAlignment = HorizontalAlignment.Center;
            nm.Margin = new Thickness(0, 8, 0, 0);
            tile.Children.Add(circle);
            tile.Children.Add(nm);
            var card = new Border { Child = tile, Margin = new Thickness(6), Padding = new Thickness(10, 14, 10, 12), CornerRadius = new CornerRadius(14), Background = BA("#FFFFFF", 0x08), BorderBrush = BA("#22D3EE", 0x30), BorderThickness = new Thickness(1), Cursor = Cursors.Hand };
            var u = url;
            card.MouseLeftButtonUp += (_, _) => { address.Text = u; Go(u); };
            HoverLift(card, "#22D3EE");
            tiles.Children.Add(card);
        }
        start.Children.Add(h);
        start.Children.Add(d);
        start.Children.Add(tiles);
        var stack = new Grid();
        stack.Children.Add(start);
        stack.Children.Add(live);
        page.Child = stack;

        // clicar / rolar / digitar na imagem ao vivo (x e y de 0 a 1 da página)
        Point? Rel(MouseEventArgs e)
        {
            if (live.Source is not BitmapSource bmp || live.ActualWidth <= 0) return null;
            var p = e.GetPosition(live);
            return new Point(Math.Clamp(p.X / live.ActualWidth, 0, 1), Math.Clamp(p.Y / live.ActualHeight, 0, 1));
        }
        live.MouseLeftButtonUp += (_, e) => { live.Focus(); if (Rel(e) is Point p) _ = Api.Send("/api/browser/input", new { type = "click", x = p.X, y = p.Y }); };
        live.MouseWheel += (_, e) => { if (Rel(e) is Point p) _ = Api.Send("/api/browser/input", new { type = "wheel", x = p.X, y = p.Y, dy = -e.Delta }); };
        live.TextInput += (_, e) => { if (e.Text.Length > 0 && !char.IsControl(e.Text[0])) _ = Api.Send("/api/browser/input", new { type = "type", text = e.Text }); };
        live.PreviewKeyDown += (_, e) =>
        {
            var key = e.Key switch { Key.Enter => "Enter", Key.Back => "Backspace", Key.Tab => "Tab", Key.Escape => "Escape", Key.Up => "ArrowUp", Key.Down => "ArrowDown", Key.Left => "ArrowLeft", Key.Right => "ArrowRight", Key.Delete => "Delete", Key.PageDown => "PageDown", Key.PageUp => "PageUp", _ => "" };
            if (key.Length == 0) return;
            e.Handled = true;
            _ = Api.Send("/api/browser/input", new { type = "key", key });
        };

        // recebe o MJPEG e mostra cada quadro
        var decoding = false;
        // a página do navegador fica do tamanho do painel (sem esticar a imagem: fica nítida)
        var sizeTimer = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromMilliseconds(400) };
        sizeTimer.Tick += (_, _) =>
        {
            sizeTimer.Stop();
            if (page.ActualWidth > 200) _ = Api.Send("/api/browser/control", new { action = "resize", width = (int)page.ActualWidth, height = (int)page.ActualHeight });
        };
        page.SizeChanged += (_, _) => { sizeTimer.Stop(); sizeTimer.Start(); };
        RenderOptions.SetBitmapScalingMode(live, BitmapScalingMode.HighQuality);
        async Task Stream()
        {
            await Api.Send("/api/browser/start", new { });
            using var http = new HttpClient { BaseAddress = new Uri(KiraLink.BaseUrl), Timeout = Timeout.InfiniteTimeSpan };
            while (!cts.IsCancellationRequested)
            {
                try
                {
                    using var resp = await http.GetAsync("/api/browser/live", HttpCompletionOption.ResponseHeadersRead, cts.Token);
                    await using var body = await resp.Content.ReadAsStreamAsync(cts.Token);
                    var buf = new MemoryStream();
                    var chunk = new byte[64 * 1024];
                    int n;
                    while ((n = await body.ReadAsync(chunk, cts.Token)) > 0)
                    {
                        buf.Write(chunk, 0, n);
                        var data = buf.GetBuffer();
                        var len = (int)buf.Length;
                        // um JPEG vai de FFD8 até FFD9
                        var startAt = -1;
                        for (var i = 0; i < len - 1; i++) if (data[i] == 0xFF && data[i + 1] == 0xD8) { startAt = i; break; }
                        if (startAt < 0) continue;
                        var endAt = -1;
                        for (var i = startAt + 2; i < len - 1; i++) if (data[i] == 0xFF && data[i + 1] == 0xD9) { endAt = i + 2; break; }
                        if (endAt < 0) continue;
                        var jpg = new byte[endAt - startAt];
                        Buffer.BlockCopy(data, startAt, jpg, 0, jpg.Length);
                        var rest = new MemoryStream();
                        rest.Write(data, endAt, len - endAt);
                        buf = rest;
                        // decodifica FORA da janela (antes travava a WPF a cada quadro); pula quadro se o anterior ainda está
                        if (decoding) continue;
                        decoding = true;
                        var bytes = jpg;
                        _ = Task.Run(() =>
                        {
                            try
                            {
                                var img = new BitmapImage();
                                img.BeginInit();
                                img.StreamSource = new MemoryStream(bytes);
                                img.CacheOption = BitmapCacheOption.OnLoad;
                                img.EndInit();
                                img.Freeze();
                                live.Dispatcher.BeginInvoke(() => { live.Source = img; decoding = false; });
                            }
                            catch (Exception)
                            {
                                decoding = false;
                            }
                        });
                    }
                }
                catch (OperationCanceledException)
                {
                    return;
                }
                catch (Exception)
                {
                    await Task.Delay(1500);
                }
            }
        }
        _ = Stream();
        // endereço atual da página (atualiza enquanto a aba está aberta)
        var timer = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromSeconds(1.5) };
        timer.Tick += async (_, _) =>
        {
            var st = await Api.Get("/api/browser/state");
            var url = st.At("data", "url").Str();
            // 2026-11-22: sem site aberto (about:blank) mostra a tela inicial com os atalhos, nunca a página branca
            var blank = url.Length == 0 || url.StartsWith("about:");
            start.Visibility = blank ? Visibility.Visible : Visibility.Collapsed;
            live.Visibility = blank ? Visibility.Hidden : Visibility.Visible;
            if (!address.IsKeyboardFocusWithin) address.Text = blank ? "" : url;
        };
        timer.Start();
        s.Children.Add(nav);
        s.Children.Add(status);
        s.Children.Add(page);
        Stagger(tiles.Children.Cast<UIElement>().ToArray(), 300, 40);
        var chrome = Chrome(Ic.Globe, "#22D3EE", "#3B82F6", "Internet", "Navegador da Kira", () => { cts.Cancel(); timer.Stop(); close(); }, s, 1180, 620);
        chrome.Unloaded += (_, _) => { cts.Cancel(); timer.Stop(); };
        return chrome;
    }
}
