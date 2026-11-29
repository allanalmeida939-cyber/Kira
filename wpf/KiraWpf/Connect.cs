using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Media.Imaging;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Instalador, passo 8: cada recurso pede a própria conexão na primeira vez que a aba é aberta, com o passo a passo.
/// WhatsApp (QR na hora), YouTube (login no Chrome da Kira) e Instagram (@ + login no navegador da Kira).
/// </summary>
public static partial class Views
{
    /// <summary>Cartão "Conectar X": ícone colorido, explicação, passos numerados, botão e um espaço extra (QR, campo).</summary>
    public static Border ConnectCard(string icon, string color, string title, string why, string[] steps, string button, Action? click, UIElement? extra = null)
    {
        var g = Glyph(icon, Brushes.White, 24, 2);
        g.HorizontalAlignment = HorizontalAlignment.Center;
        g.VerticalAlignment = VerticalAlignment.Center;
        var tile = new Border { Width = 52, Height = 52, CornerRadius = new CornerRadius(15), Child = g, Margin = new Thickness(0, 0, 14, 0),
            Background = new LinearGradientBrush(C(color), A(color, 0x88), 45), Effect = new DropShadowEffect { Color = C(color), BlurRadius = 24, ShadowDepth = 0, Opacity = 0.55 } };
        var head = new DockPanel { Margin = new Thickness(0, 0, 0, 12) };
        var tt = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        var t1 = T(title, 18, "#FFFFFF", FontWeights.Bold);
        var t2 = T(why, 12.5, "#C4B5FD");
        t2.TextWrapping = TextWrapping.Wrap;
        tt.Children.Add(t1);
        tt.Children.Add(t2);
        DockPanel.SetDock(tile, Dock.Left);
        head.Children.Add(tile);
        head.Children.Add(tt);
        var body = new StackPanel();
        body.Children.Add(head);
        for (var i = 0; i < steps.Length; i++)
        {
            var dot = new Border { Width = 24, Height = 24, CornerRadius = new CornerRadius(12), Background = B(color), Margin = new Thickness(0, 0, 10, 0), VerticalAlignment = VerticalAlignment.Top, Child = T((i + 1).ToString(), 12, "#FFFFFF", FontWeights.Bold) };
            ((TextBlock)dot.Child).HorizontalAlignment = HorizontalAlignment.Center;
            ((TextBlock)dot.Child).VerticalAlignment = VerticalAlignment.Center;
            var x = T(steps[i], 13, "#F3EFFF");
            x.TextWrapping = TextWrapping.Wrap;
            x.VerticalAlignment = VerticalAlignment.Center;
            var row = new DockPanel { Margin = new Thickness(0, 3, 0, 3) };
            DockPanel.SetDock(dot, Dock.Left);
            row.Children.Add(dot);
            row.Children.Add(x);
            body.Children.Add(row);
        }
        if (extra is not null) body.Children.Add(extra);
        if (click is not null)
        {
            var p = Pill(button, color, true, click, 13);
            p.Margin = new Thickness(0, 12, 0, 0);
            body.Children.Add(p);
        }
        return new Border { Child = body, Padding = new Thickness(22), CornerRadius = new CornerRadius(18), MaxWidth = 620, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center,
            Background = new LinearGradientBrush(A(color, 0x1E), A("#0B0716", 0xE8), 90), BorderBrush = BA(color, 0x66), BorderThickness = new Thickness(1.2) };
    }

    /// <summary>Prévia (--previa-conexoes): os três cartões lado a lado, por cima da janela, sem servidor.</summary>
    public static void ShowConnectPreview(Grid root)
    {
        var layer = new Grid { Background = new SolidColorBrush(Color.FromArgb(0xF0, 0x07, 0x04, 0x12)) };
        Panel.SetZIndex(layer, 5000);
        Grid.SetRowSpan(layer, 99);
        Grid.SetColumnSpan(layer, 99);
        var qr = new Border { Width = 200, Height = 200, CornerRadius = new CornerRadius(14), Background = Brushes.White, Margin = new Thickness(0, 14, 0, 4), HorizontalAlignment = HorizontalAlignment.Left,
            Child = T("(aqui aparece o QR)", 12, "#111111") };
        ((TextBlock)qr.Child).HorizontalAlignment = HorizontalAlignment.Center;
        ((TextBlock)qr.Child).VerticalAlignment = VerticalAlignment.Center;
        var wa = ConnectCard(Ic.Wa, "#22C55E", "Conectar o WhatsApp", "Assim eu leio, respondo e mando mensagens por você. A conexão fica salva neste PC.",
            new[] { "Abra o WhatsApp no celular.", "Toque nos três pontinhos (ou em Configurações) > Dispositivos conectados > Conectar um dispositivo.", "Aponte a câmera do celular para o código abaixo." }, "", null, qr);
        var wrap = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
        foreach (var c in new[] { wa, YouTubeConnect(() => { }), InstagramConnect(() => { }), TvConnect(() => { }) })
        {
            c.Width = 420;
            c.Margin = new Thickness(10);
            c.VerticalAlignment = VerticalAlignment.Top;
            wrap.Children.Add(c);
        }
        layer.Children.Add(new ScrollViewer { Content = wrap, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
        root.Children.Add(layer);
    }

    /// <summary>Casa sem aparelho: procura TVs no Wi-Fi e escolhe a sua (LG webOS pede para aceitar na tela; Chromecast não).</summary>
    public static Border TvConnect(Action reload)
    {
        const string c = "#34D399";
        var list = new StackPanel { Margin = new Thickness(0, 10, 0, 0) };
        var msg = T("", 12.5, "#A7F3D0");
        msg.TextWrapping = TextWrapping.Wrap;
        var ipBox = new TextBox { FontSize = 13, Padding = new Thickness(10, 6, 10, 6), Width = 170, Foreground = Brushes.White, CaretBrush = Brushes.White, Background = BA("#FFFFFF", 0x10), BorderBrush = BA(c, 0x77), ToolTip = "IP da TV, ex.: 192.168.0.25" };
        async Task Usar(string ip, string nome)
        {
            msg.Text = "Conectando…";
            await Api.Send("/api/casa/renomear", new { ip, nome = string.IsNullOrWhiteSpace(nome) ? "TV" : nome });
            var r = await Api.Send("/api/casa/comando", new { ip, acao = "aumentar" });  // 1º comando: a LG mostra o pedido na tela
            if (r.At("ok").Bool()) { await Api.Send("/api/casa/comando", new { ip, acao = "diminuir" }); msg.Text = "Pronto! A TV está conectada. Feche e abra a aba Casa de novo."; reload(); }
            else msg.Text = "Se apareceu um pedido na tela da TV, aceite com o controle e clique em \"Usar esta TV\" de novo. " + r.At("message").Str("");
        }
        var manual = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 10, 0, 0) };
        manual.Children.Add(ipBox);
        var add = Pill("Adicionar pelo IP", c, false, async () =>
        {
            var ip = ipBox.Text.Trim();
            var r = await Api.Send("/api/casa/adicionar", new { ip, nome = "TV" });
            if (!r.At("ok").Bool()) { msg.Text = r.At("message").Str("IP inválido."); return; }
            await Usar(ip, "TV");
        });
        add.Margin = new Thickness(8, 0, 0, 0);
        manual.Children.Add(add);
        var extra = new StackPanel();
        extra.Children.Add(list);
        extra.Children.Add(T("Não apareceu? Coloque o IP da TV (na TV: Configurações > Rede > Status):", 12, "#C4B5FD"));
        extra.Children.Add(manual);
        extra.Children.Add(msg);
        return ConnectCard(Ic.Tv, c, "Conectar a sua TV",
            "Pelo Wi-Fi eu ligo, desligo, mudo o volume, pauso e mostro coisas na TV (LG webOS, Chromecast / Google TV).",
            new[] { "Ligue a TV e deixe no mesmo Wi-Fi deste PC.", "Clique em Procurar TVs e depois em \"Usar esta TV\" na sua.", "TV LG: aparece um pedido na tela da TV. Aceite com o controle (só na primeira vez)." },
            "Procurar TVs", async () =>
            {
                msg.Text = "Procurando no Wi-Fi… (uns 10 segundos)";
                list.Children.Clear();
                var r = await Api.Get("/api/casa/dispositivos?fresh=true");
                var tvs = r.At("dispositivos").Items().Select(x => (JsonElement?)x)
                    .Where(x => x.At("control").Str().Length > 0 || x.At("kind").Str().Contains("TV", StringComparison.OrdinalIgnoreCase)).ToList();
                msg.Text = tvs.Count == 0 ? "Nenhuma TV encontrada. Confira se ela está ligada e no mesmo Wi-Fi, ou use o IP abaixo." : "";
                foreach (var tv in tvs)
                {
                    var ip = tv.At("ip").Str();
                    var label = tv.At("label").Str(tv.At("name").Str("TV"));
                    var row = new DockPanel { Margin = new Thickness(0, 4, 0, 4) };
                    var use = Pill("Usar esta TV", c, true, async () => await Usar(ip, label));
                    DockPanel.SetDock(use, Dock.Right);
                    row.Children.Add(use);
                    row.Children.Add(T($"{label}   ·   {ip}", 13, "#FFFFFF"));
                    list.Children.Add(new Border { Child = row, Padding = new Thickness(12, 6, 8, 6), CornerRadius = new CornerRadius(10), Background = BA("#FFFFFF", 0x0C), Margin = new Thickness(0, 0, 0, 4) });
                }
            }, extra);
    }

    static Image? QrImage(string? dataUrl)
    {
        if (string.IsNullOrEmpty(dataUrl) || !dataUrl.Contains(',')) return null;
        try
        {
            var img = new BitmapImage();
            img.BeginInit();
            img.StreamSource = new System.IO.MemoryStream(Convert.FromBase64String(dataUrl[(dataUrl.IndexOf(',') + 1)..]));
            img.CacheOption = BitmapCacheOption.OnLoad;
            img.EndInit();
            return new Image { Source = img, Width = 230, Height = 230 };
        }
        catch (Exception) { return null; }
    }

    /// <summary>WhatsApp desconectado: QR na tela (atualiza a cada 3 s) e o passo a passo; conectou, a aba recarrega.</summary>
    public static Border WhatsAppConnect(Action close)
    {
        const string g = "#22C55E";
        var qrBox = new Border { Width = 250, Height = 250, CornerRadius = new CornerRadius(14), Background = Brushes.White, Margin = new Thickness(0, 14, 0, 4), HorizontalAlignment = HorizontalAlignment.Left, Padding = new Thickness(10) };
        var status = T("Gerando o código…", 12, "#A7F3D0");
        var extra = new StackPanel();
        extra.Children.Add(qrBox);
        extra.Children.Add(status);
        var card = ConnectCard(Ic.Wa, g, "Conectar o WhatsApp", "Assim eu leio, respondo e mando mensagens por você. A conexão fica salva neste PC.",
            new[] { "Abra o WhatsApp no celular.", "Toque nos três pontinhos (ou em Configurações) > Dispositivos conectados > Conectar um dispositivo.", "Aponte a câmera do celular para o código abaixo." },
            "", null, extra);
        var timer = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromSeconds(3) };
        async Task Tick()
        {
            var st = (await Api.Get("/api/connect/status")).At("data", "whatsapp");
            if (st.At("connected").Bool()) { timer.Stop(); status.Text = "Conectado! Abrindo…"; WaReload?.Invoke(); return; }
            if (QrImage(st.At("qr").Str()) is { } img) { qrBox.Child = img; status.Text = "Código pronto: escaneie com o celular (ele muda a cada minuto)."; }
            else status.Text = st.At("state").Str() == "off" ? "Ligando o WhatsApp da Kira…" : "Gerando o código…";
        }
        timer.Tick += async (_, _) => await Tick();
        timer.Start();
        _ = Tick();
        var panel = Chrome(Ic.Wa, g, "#16A34A", "WhatsApp", "Conectar a sua conta", () => { timer.Stop(); close(); }, new Grid { Children = { card }, Margin = new Thickness(18) }, 760, 640);
        panel.Unloaded += (_, _) => timer.Stop();
        return panel;
    }

    /// <summary>YouTube sem login: sugestões e vídeos pedem login no Chrome da Kira.</summary>
    public static Border YouTubeConnect(Action reload) => ConnectCard(Ic.Play, "#EF4444", "Conectar o YouTube",
        "Com a sua conta eu mostro as suas sugestões e toco vídeos sem o YouTube pedir \"não sou robô\".",
        new[] { "Clique no botão abaixo: abre o Chrome da Kira na página de login do Google.", "Entre com a sua conta Google (a mesma do YouTube).", "Feche o Chrome quando aparecer o YouTube e volte aqui." },
        "Entrar no YouTube  ↗", async () => { await Api.Send("/api/youtube/browser-login", new { }); await Task.Delay(1500); reload(); });

    /// <summary>"Meu Instagram" sem conta: pede o @ e o login no navegador da Kira (o Instagram recusa login automático).</summary>
    public static Border InstagramConnect(Action reload)
    {
        var box = new TextBox { FontSize = 14, Padding = new Thickness(12, 8, 12, 8), Foreground = Brushes.White, CaretBrush = Brushes.White, Background = BA("#FFFFFF", 0x10), BorderBrush = BA("#E1306C", 0x77), Margin = new Thickness(0, 12, 0, 0), ToolTip = "@seu_perfil" };
        var msg = T("", 12, "#FDA4AF");
        var extra = new StackPanel();
        extra.Children.Add(T("Seu @ do Instagram", 12.5, "#F9A8D4", FontWeights.SemiBold));
        extra.Children.Add(box);
        extra.Children.Add(msg);
        return ConnectCard(Ic.Insta, "#E1306C", "Conectar o seu Instagram",
            "Eu acompanho quem começou e quem deixou de te seguir, mensagens novas e quem não te segue de volta.",
            new[] { "Escreva o seu @ abaixo.", "Clique em Conectar: abre a página de login do Instagram na aba Internet da Kira.", "Faça o login lá, você mesmo (o Instagram não deixa a Kira logar sozinha).", "Volte aqui: eu começo a acompanhar em alguns minutos." },
            "Conectar  ↗", async () =>
            {
                var r = await Api.Send("/api/connect/instagram", new { user = box.Text.Trim(), login = true });
                if (!r.At("success").Bool()) { msg.Text = r.At("error").Str("Não deu certo."); return; }
                Application.Current.Dispatcher.Invoke(() => (Application.Current.MainWindow as MainWindow)?.OpenInternet());
                reload();
            }, extra);
    }
}
