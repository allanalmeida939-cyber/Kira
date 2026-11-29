using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Abas com os dados de verdade da Kira (2026-11-21): WhatsApp, Instagram, Casa e Música. Mesmo visual das abas de
/// exemplo; os números, listas e botões vêm (e vão) para as rotas da Kira.
/// </summary>
public static partial class Views
{
    static Image? DataImage(string? dataUrl, double size)
    {
        if (string.IsNullOrEmpty(dataUrl)) return null;
        try
        {
            var img = new BitmapImage();
            img.BeginInit();
            if (dataUrl.StartsWith("data:", StringComparison.Ordinal))
                img.StreamSource = new System.IO.MemoryStream(Convert.FromBase64String(dataUrl[(dataUrl.IndexOf(',') + 1)..]));
            else
                img.UriSource = new Uri(dataUrl);
            img.CacheOption = BitmapCacheOption.OnLoad;
            img.DecodePixelWidth = (int)(size * 2);
            img.EndInit();
            var image = new Image { Source = img, Width = size, Height = size, Stretch = Stretch.UniformToFill };
            image.Clip = new EllipseGeometry(new Point(size / 2, size / 2), size / 2, size / 2);
            return image;
        }
        catch (Exception)
        {
            return null;
        }
    }

    // ---------------- WhatsApp ----------------

    public static async Task<Border> WhatsAppLive(Action close)
    {
        var ov = (await Api.Get("/api/whatsapp/overview")).At("data");
        const string g = "#22C55E";
        var connected = ov.At("connected").Bool();
        // instalador (passo 8): sem conta conectada, a aba mostra o QR e o passo a passo
        if (!connected && ov.At("enabled").Bool(true)) return WhatsAppConnect(close);
        var conta = Card(g, Ic.User, "Conta", "Conexão direta, sem navegador (fica salva).", out var cb);
        var acc = new Border { CornerRadius = new CornerRadius(12), Background = BA(g, 0x14), Padding = new Thickness(10), Margin = new Thickness(0, 0, 0, 8) };
        var ad = new StackPanel { Orientation = Orientation.Horizontal };
        var wa = new Border { Width = 38, Height = 38, CornerRadius = new CornerRadius(19), Background = B(connected ? g : "#6B7280"), Child = Glyph(Ic.Wa, Brushes.White, 18, 2) };
        var at = new StackPanel { Margin = new Thickness(10, 0, 0, 0) };
        at.Add(T("Conectado como " + ov.At("account", "label").Str("—"), 12.5, "#FFFFFF", FontWeights.Bold), T(connected ? "CONECTADO" : "DESCONECTADO", 10.5, connected ? "#4ADE80" : "#FDA4AF", FontWeights.Bold, Orbitron));
        ad.Add(wa, at);
        acc.Child = ad;
        var service = Toggle(ov.At("enabled").Bool(true), g, on => _ = Api.Send("/api/whatsapp/enabled", new { enabled = on }));
        cb.Add(acc, Note(connected ? "WhatsApp ativo e conectado." : "WhatsApp desconectado."), Row("Serviço", "Quando desligado, nada do WhatsApp carrega.", service));
        var hoje = Card(g, Ic.Chart, "Hoje", "Desde que a Kira abriu.", out var hb);
        hb.Children.Add(Cols(3, Stat(ov.At("today", "received").Str("0"), "recebidas", "#86EFAC"), Stat(ov.At("today", "sent").Str("0"), "enviadas", "#86EFAC"), Stat(ov.At("today", "chats").Str("0"), "conversas", "#86EFAC")));
        var modeIndex = ov.At("mode").Str("assistant") switch { "silent" => 0, "secretary" => 2, _ => 1 };
        var modo = Card(g, Ic.Target, "Modo da Kira", "Como ela cuida das mensagens.", out var mb);
        var modeNotes = new[] { "Silenciosa: a Kira não lê nem responde nada.", "Assistente: por voz, a Kira lê, responde e manda mensagens quando você pede. Ela não responde ninguém sozinha.", "Secretária: a Kira responde sozinha, por escrito, quem está em Contatos da Kira." };
        var modeNote = Note(modeNotes[modeIndex]);
        var chips = Chips(g, modeIndex, "Silencioso", "Assistente", "Secretária");
        for (var i = 0; i < chips.Children.Count; i++)
        {
            var idx = i;
            ((UIElement)chips.Children[i]).MouseLeftButtonUp += (_, _) =>
            {
                modeNote.Text = modeNotes[idx];
                _ = Api.Send("/api/whatsapp/mode", new { mode = new[] { "silent", "assistant", "secretary" }[idx] });
            };
        }
        mb.Add(chips, modeNote);
        var conversas = Card(g, Ic.Chat, "Conversas (últimos 7 dias)", null, out var vb);
        var list = new StackPanel();
        foreach (var c in ov.At("recent").Items())
        {
            var row = new DockPanel { Margin = new Thickness(0, 0, 0, 6) };
            var right = new StackPanel { Orientation = Orientation.Horizontal };
            var n = ((JsonElement?)c).At("received_today").Str("");
            if (n is not "" and not "0")
                right.Children.Add(new Border { CornerRadius = new CornerRadius(10), Padding = new Thickness(7, 1, 7, 1), Margin = new Thickness(0, 0, 8, 0), Background = BA(g, 0x26), BorderBrush = BA(g, 0x66), BorderThickness = new Thickness(1), Child = T(n, 10.5, "#86EFAC", FontWeights.Bold) });
            right.Children.Add(T(((JsonElement?)c).At("last").Str(""), 11, "#A99BD6"));
            DockPanel.SetDock(right, Dock.Right);
            var name = T(((JsonElement?)c).At("contact").Str("?"), 12.5, "#FFFFFF", FontWeights.SemiBold);
            name.TextTrimming = TextTrimming.CharacterEllipsis;
            name.TextWrapping = TextWrapping.NoWrap;
            row.Add(right, name);
            // 2026-11-22: clicar abre um quadro com a conversa (cópia que a Kira já recebeu: não marca como lida), que se
            // atualiza sozinho enquanto está aberto
            var contact = ((JsonElement?)c).At("contact").Str();
            var item = new Border { Child = row, Padding = new Thickness(10, 7, 10, 7), Margin = new Thickness(0, 0, 0, 5), CornerRadius = new CornerRadius(10), Background = BA("#FFFFFF", 0x08), Cursor = System.Windows.Input.Cursors.Hand };
            item.MouseEnter += (_, _) => item.Background = BA(g, 0x22);
            item.MouseLeave += (_, _) => item.Background = BA("#FFFFFF", 0x08);
            item.MouseLeftButtonUp += (_, _) => ShowWaChat(contact, g, item);
            item.MouseRightButtonUp += (_, e) =>
            {
                e.Handled = true;
                NightMenu(item,
                    ("💬", "Abrir conversa", false, () => ShowWaChat(contact, g, item)),
                    ("👤", "Adicionar contato na Kira", false, async () =>
                    {
                        var r = await Api.Send("/api/whatsapp/contacts/from-chat", new { contact });
                        WaToast(r.At("success").Bool() ? r.At("data", "message").Str("Contato salvo.") : r.At("error").Str("Não deu para salvar."));
                        if (r.At("success").Bool()) WaReload?.Invoke();
                    }),
                    ("📌", "Fixar conversa na tela (widget)", false, () => WaPinHook?.Invoke(contact)));
            };
            list.Children.Add(item);
        }
        if (list.Children.Count == 0) list.Children.Add(Note("Nenhuma conversa hoje."));
        vb.Children.Add(new ScrollViewer { Content = list, MaxHeight = 320, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
        var contatos = Card(g, Ic.User, $"Contatos da Kira  {ov.At("contacts", "count").Str("0")}", "Ela entende \"manda pra Mãe\"; a Secretária só responde a eles.", out var kb);
        foreach (var c in ov.At("contacts", "items").Items())
        {
            var e = (JsonElement?)c;
            var name = e.At("name").Str("?");
            var who = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 6) };
            var whoT = new StackPanel { Margin = new Thickness(10, 0, 0, 0) };
            whoT.Add(T(name, 12.5, "#FFFFFF", FontWeights.Bold), T(e.At("phone_masked").Str(e.At("phone").Str("")), 10.5, "#A99BD6"));
            who.Add(Avatar(name.Length > 0 ? name[..1].ToUpperInvariant() : "?", "#16A34A", 32), whoT);
            kb.Children.Add(new Border { Child = who, Padding = new Thickness(10, 8, 10, 4), CornerRadius = new CornerRadius(12), Background = BA("#FFFFFF", 0x0A), Margin = new Thickness(0, 0, 0, 6) });
        }
        var grid = new System.Windows.Controls.Grid { Margin = new Thickness(18, 14, 18, 18) };
        for (var c = 0; c < 3; c++) grid.ColumnDefinitions.Add(new ColumnDefinition());
        grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        grid.RowDefinitions.Add(new RowDefinition());
        void Put(FrameworkElement e, int r, int c, int span = 1) { e.Margin = new Thickness(c == 0 ? 0 : 7, r == 0 ? 0 : 14, c + span >= 3 ? 0 : 7, 0); System.Windows.Controls.Grid.SetRow(e, r); System.Windows.Controls.Grid.SetColumn(e, c); System.Windows.Controls.Grid.SetColumnSpan(e, span); grid.Children.Add(e); }
        Put(conta, 0, 0); Put(hoje, 0, 1); Put(modo, 0, 2); Put(conversas, 1, 0, 2); Put(contatos, 1, 2);
        Stagger(new UIElement[] { conta, hoje, modo, conversas, contatos }, 260, 60);
        return Chrome(Ic.Wa, "#22C55E", "#16A34A", "WhatsApp", "Contatos, modos e notificações da Kira", close, grid, 980, 630);
    }

    // ---------------- Instagram ----------------

    public static async Task<FrameworkElement> InstagramLive()
    {
        var mine = await Api.Get("/api/instagram/meu");
        var watch = await Api.Get("/api/instagram/painel");
        var perfis = watch.At("perfis").Items().ToList();
        var root = new DockPanel { Margin = new Thickness(18, 10, 18, 18) };
        var tabs = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 14) };
        var t1 = TabText("Meu Instagram");
        var t2 = TabText($"Vigia · {perfis.Count} perfil" + (perfis.Count == 1 ? "" : "s"));
        tabs.Add(t1, t2);
        var head = new StackPanel();
        head.Add(tabs, new Border { Height = 1, Background = BA("#A78BFA", 0x30), Margin = new Thickness(0, 0, 0, 14) });
        DockPanel.SetDock(head, Dock.Top);
        var host = new ContentControl();
        root.Add(head, host);
        void Show(int i)
        {
            t1.Foreground = B(i == 0 ? "#FFFFFF" : "#A99BD6");
            t2.Foreground = B(i == 1 ? "#FFFFFF" : "#A99BD6");
            var view = i == 0 ? MineView(mine) : WatchView(perfis.Count > 0 ? perfis[0] : null);
            host.Content = view;
            RouteIn(view);
        }
        t1.MouseLeftButtonUp += (_, _) => Show(0);
        t2.MouseLeftButtonUp += (_, _) => Show(1);
        Show(0);
        return Backdrop(root);
    }

    static string When(JsonElement? epoch)
    {
        var s = epoch.Num();
        return s <= 0 ? "—" : DateTimeOffset.FromUnixTimeSeconds((long)s).ToLocalTime().ToString("dd/MM/yyyy 'às' HH:mm");
    }

    static Border LiveProfileHeader(JsonElement? p)
    {
        var d = new DockPanel();
        var right = new StackPanel { Orientation = Orientation.Horizontal };
        right.Add(Num(p.At("totais", "followers").Str("—"), "SEGUIDORES"), Num(p.At("totais", "following").Str("—"), "SEGUINDO"));
        var upd = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(20, 0, 0, 0), VerticalAlignment = VerticalAlignment.Top };
        upd.Add(new Ellipse { Width = 7, Height = 7, Fill = B("#34D399"), Margin = new Thickness(0, 0, 6, 0) }, T("Atualizado em ", 11.5, "#A99BD6"), T(When(p.At("checked")), 11.5, "#67E8F9", FontWeights.Bold));
        right.Children.Add(upd);
        DockPanel.SetDock(right, Dock.Right);
        d.Children.Add(right);
        var name = p.At("nome").Str(p.At("perfil").Str("?"));
        var photo = (UIElement?)DataImage(p.At("foto").Str(), 48) ?? Avatar(name.Length > 0 ? name[..1] : "?", "#7C3AED", 48);
        d.Children.Add(new Border { Width = 54, Height = 54, CornerRadius = new CornerRadius(27), Padding = new Thickness(3), Background = new LinearGradientBrush(C("#F59E0B"), C("#DB2777"), 45), Child = photo, Margin = new Thickness(0, 0, 14, 0) });
        var n = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        n.Add(T(name, 15, "#FFFFFF", FontWeights.Bold), T("@" + p.At("perfil").Str(""), 12, "#A99BD6"));
        d.Children.Add(n);
        return new Border { Child = d, Margin = new Thickness(0, 0, 0, 14) };
    }

    static FrameworkElement MineView(JsonElement? m)
    {
        if (!m.At("ok").Bool() || m.At("perfil").Str().Length == 0) return InstagramConnect(() => { });  // instalador (passo 8)
        var card = Glass(18, 0x9C, "#A78BFA", 0x40);
        card.Padding = new Thickness(18);
        var s = new StackPanel();
        s.Children.Add(LiveProfileHeader(m));
        var novos = m.At("novos").Items().Select(x => x.GetString() ?? "").ToList();
        var perdidos = m.At("perdidos").Items().Select(x => x.GetString() ?? "").ToList();
        var naoSeguem = m.At("nao_seguem").Items().Select(x => x.GetString() ?? "").ToList();
        var tiles = new WrapPanel { Margin = new Thickness(0, 0, 0, 14) };
        foreach (var (v, l, c) in new[] { ($"+{novos.Count}", "GANHOU", "#34D399"), ($"−{perdidos.Count}", "PERDEU", "#FB7185"), (m.At("mensagens_novas").Str("0"), "MENSAGENS NOVAS", "#67E8F9"), (m.At("curtidas_hoje").Str("0"), "CURTIDAS HOJE", "#F472B6"), (naoSeguem.Count.ToString(), "NÃO SEGUEM DE VOLTA", "#FFFFFF") })
        {
            var t = new StackPanel();
            t.Add(T(v, 17, c, FontWeights.Bold), T(l, 10, "#A99BD6"));
            tiles.Children.Add(new Border { Child = t, Width = 118, Padding = new Thickness(12, 8, 12, 8), Margin = new Thickness(0, 0, 10, 0), CornerRadius = new CornerRadius(12), BorderBrush = BA("#A78BFA", 0x35), BorderThickness = new Thickness(1), Background = BA("#0B0818", 0x99) });
        }
        s.Children.Add(tiles);
        var cols = new System.Windows.Controls.Grid();
        cols.ColumnDefinitions.Add(new ColumnDefinition());
        cols.ColumnDefinitions.Add(new ColumnDefinition());
        var left = new StackPanel { Margin = new Thickness(0, 0, 12, 0) };
        var nt = Title("Novidades", 12, "#C4B5FD");
        nt.Margin = new Thickness(0, 0, 0, 10);
        var news = novos.Select(u => ($"@{u} começou a te seguir", (string?)null)).Concat(perdidos.Select(u => ($"@{u} deixou de te seguir", (string?)null))).ToList();
        left.Add(nt, new Border { Height = 340, Child = Scroll(news.Count > 0 ? Novidades(news, "#FB7185") : Note("Nada novo nos últimos 7 dias.")) }); // 2026-11-26: com rolagem
        var right = new StackPanel { Margin = new Thickness(12, 0, 0, 0) };
        var rt = Title("Quem não te segue de volta", 12, "#C4B5FD");
        rt.Margin = new Thickness(0, 0, 0, 10);
        right.Add(rt, ListBox(naoSeguem.Select(u => ("@" + u, (string?)null)), 340));
        System.Windows.Controls.Grid.SetColumn(right, 1);
        cols.Add(left, right);
        s.Add(cols, T("Pergunte: Kira, quem deixou de me seguir? · tem mensagem no Instagram?", 11.5, "#A99BD6"));
        card.Child = s;
        Stagger(tiles.Children.Cast<UIElement>().ToArray(), 160, 50);
        return card;
    }

    static FrameworkElement WatchView(JsonElement? p)
    {
        var card = Glass(18, 0x9C, "#A78BFA", 0x40);
        card.Padding = new Thickness(18);
        if (p is null) { card.Child = Note("Nenhum perfil vigiado. Peça: \"Kira, fica de olho no @perfil\"."); return card; }
        var c = new StackPanel();
        c.Children.Add(LiveProfileHeader(p));
        var following = p.At("following").Items().Select(x => x.GetString() ?? "").ToList();
        var followers = p.At("followers").Items().Select(x => x.GetString() ?? "").ToList();
        var cols = new System.Windows.Controls.Grid();
        cols.ColumnDefinitions.Add(new ColumnDefinition());
        cols.ColumnDefinitions.Add(new ColumnDefinition());
        var left = new StackPanel { Margin = new Thickness(0, 0, 12, 0) };
        var listHost = new ContentControl { Content = ListBox(following.Select(u => ("@" + u, (string?)null)), 300) };
        var seg = Segmented("#67E8F9", 0, $"Seguindo · {following.Count} lidos", $"Seguidores · {followers.Count} lidos");
        foreach (var (cell, idx) in ((UniformGrid)seg.Child).Children.Cast<Border>().Select((b, i) => (b, i)))
            cell.MouseLeftButtonUp += (_, _) => listHost.Content = ListBox((idx == 0 ? following : followers).Select(u => ("@" + u, (string?)null)), 300);
        left.Add(seg, listHost);
        ((FrameworkElement)listHost).Margin = new Thickness(0, 8, 0, 0);
        var right = new StackPanel { Margin = new Thickness(12, 0, 0, 0) };
        var nt = Title("Novidades", 12, "#C4B5FD");
        nt.Margin = new Thickness(0, 0, 0, 10);
        // 2026-11-26: sem repetir o mesmo aviso e sem a frase antiga "o Instagram não mostra a lista inteira"
        var ev = p.At("eventos").Items().Select(e => (((JsonElement?)e).At("txt").Str(), (string?)When(((JsonElement?)e).At("t"))))
            .Where(e => !e.Item1.Contains("não mostra a lista inteira")).DistinctBy(e => e.Item1).Take(60).ToList();
        right.Add(nt, new Border { Height = 340, Child = Scroll(ev.Count > 0 ? Novidades(ev, "#34D399") : Note("Nada novo ainda.")) });
        System.Windows.Controls.Grid.SetColumn(right, 1);
        cols.Add(left, right);
        c.Children.Add(cols);
        c.Children.Add(T($"{p.At("checks").Str("0")} verificações feitas · quem entra no \"seguindo\" aparece no topo da lista e é avisado", 11, "#8F86B8"));
        card.Child = c;
        return card;
    }

    // ---------------- Casa ----------------

    public static async Task<Border> CasaLive(Action close)
    {
        var data = await Api.Get("/api/casa/dispositivos");
        var all = data.At("dispositivos").Items().ToList();
        // instalador (passo 8): nenhum aparelho escolhido ainda -> conectar a TV pelo Wi-Fi
        if (!data.At("meus").Items().Any())
            return Chrome(Ic.Casa, "#34D399", "#059669", "Casa", "Conectar a sua TV", close, new Grid { Children = { TvConnect(() => { }) }, Margin = new Thickness(18) }, 820, 640);
        var g = new System.Windows.Controls.Grid { Margin = new Thickness(16, 12, 16, 16) };
        g.ColumnDefinitions.Add(new ColumnDefinition());
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(262) });
        var left = new StackPanel { Margin = new Thickness(0, 0, 14, 0) };
        var ttl = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 12) };
        ttl.Add(Title("Meus aparelhos", 14), T($"  {all.Count} aparelhos", 11, "#A99BD6"));
        var status = T("", 11.5, "#86EFAC");
        left.Add(ttl);
        var devs = new UniformGrid { Columns = 2 };
        string? tvIp = null;
        foreach (var d in all)
        {
            var e = (JsonElement?)d;
            var control = e.At("control").Str();
            var ip = e.At("ip").Str();
            if (control == "lgtv") tvIp ??= ip;
            var kind = e.At("kind").Str();
            var icon = control == "lgtv" || kind.Contains("TV", StringComparison.OrdinalIgnoreCase) ? Ic.Tv : kind.Contains("roteador", StringComparison.OrdinalIgnoreCase) ? Ic.Wifi : Ic.Phone;
            var dock = new DockPanel();
            var dot = new Ellipse { Width = 9, Height = 9, Fill = B(control.Length > 0 ? "#34D399" : "#6B7280"), VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(6, 4, 0, 0) };
            DockPanel.SetDock(dot, Dock.Right);
            var tile = new Border { Width = 40, Height = 40, CornerRadius = new CornerRadius(12), Background = new LinearGradientBrush(C("#6366F1"), C("#8B5CF6"), 45), Child = Glyph(icon, Brushes.White, 18), Margin = new Thickness(0, 0, 10, 0) };
            var tx = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            var nm = T(e.At("label").Str(ip), 12.5, "#FFFFFF", FontWeights.Bold);
            nm.TextTrimming = TextTrimming.CharacterEllipsis;
            nm.TextWrapping = TextWrapping.NoWrap;
            var sub = T($"{kind} · {ip}", 10.5, "#A99BD6");
            sub.TextTrimming = TextTrimming.CharacterEllipsis;
            sub.TextWrapping = TextWrapping.NoWrap;
            tx.Add(nm, sub);
            dock.Add(dot, tile, tx);
            var card = new Border { Child = dock, Height = 78, Padding = new Thickness(12), Margin = new Thickness(0, 0, 10, 10), CornerRadius = new CornerRadius(14), BorderThickness = new Thickness(1), BorderBrush = BA("#67E8F9", 0x55), Background = BA("#2A1A52", 0x99), Cursor = Cursors.Hand, ToolTip = control.Length > 0 ? "Clique para ligar/desligar" : "Aparelho sem controle pela Kira" };
            HoverLift(card, "#67E8F9");
            var on = false;
            if (control.Length > 0)
                card.MouseLeftButtonUp += async (_, _) =>
                {
                    var r = await Api.Send("/api/casa/comando", new { ip, acao = control == "lgtv" ? "energia" : ((on = !on) ? "ligar" : "desligar") });
                    status.Text = r.At("fala").Str(r.At("mensagem").Str(r.At("ok").Bool() ? "Feito." : "O aparelho não respondeu."));
                };
            devs.Children.Add(card);
        }
        left.Add(new ScrollViewer { Content = devs, MaxHeight = 360, VerticalScrollBarVisibility = ScrollBarVisibility.Auto }, status);
        g.Children.Add(left);
        var remote = Remote();
        // controle remoto de verdade: os botões mandam o comando para a TV encontrada na Casa
        var map = new Dictionary<string, string> { ["Ligar"] = "ligar", ["⏻"] = "desligar", ["+"] = "aumentar", ["−"] = "diminuir", ["TV"] = "ligar" };
        foreach (var pw in FindAll<Border>(remote).Where(b => b.Tag as string == "energia"))
            pw.MouseLeftButtonUp += async (_, _) =>
            {
                if (tvIp is null) { status.Text = "Nenhuma TV encontrada na Casa."; return; }
                status.Text = "Ligando/desligando…";
                var r = await Api.Send("/api/casa/comando", new { ip = tvIp, acao = "energia" });
                status.Text = r.At("fala").Str(r.At("mensagem").Str(r.At("ok").Bool() ? "Feito." : "A TV não respondeu."));
            };
        foreach (var btn in FindAll<Border>(remote).Where(b => b.Child is TextBlock))
        {
            var label = ((TextBlock)btn.Child).Text;
            btn.MouseLeftButtonUp += async (_, _) =>
            {
                if (tvIp is null) { status.Text = "Nenhuma TV encontrada na Casa."; return; }
                var acao = map.GetValueOrDefault(label, label.ToLowerInvariant());
                var r = await Api.Send("/api/casa/comando", new { ip = tvIp, acao });
                status.Text = r.At("fala").Str(r.At("mensagem").Str(r.At("ok").Bool() ? $"TV: {label}" : "A TV não respondeu."));
            };
        }
        System.Windows.Controls.Grid.SetColumn(remote, 1);
        g.Children.Add(remote);
        Stagger(devs.Children.Cast<UIElement>().Append(remote).ToArray(), 220, 50);
        return Chrome(Ic.Spark, "#A855F7", "#67E8F9", "Casa inteligente", null, close, g, 740, 570);
    }

    static IEnumerable<T> FindAll<T>(DependencyObject root) where T : DependencyObject
    {
        if (root is T hit) yield return hit;
        foreach (var child in LogicalTreeHelper.GetChildren(root).OfType<DependencyObject>())
            foreach (var x in FindAll<T>(child))
                yield return x;
    }

    // ---------------- Música ----------------

    /// <summary>Quadro da conversa do WhatsApp dentro da aba (atualiza a cada 4 s enquanto aberto).</summary>
    /// <summary>Fixa a conversa como widget na tela inicial (MainWindow liga isto).</summary>
    public static Action<string>? WaPinHook;
    /// <summary>Recarrega a aba WhatsApp aberta (contato novo aparece em Contatos da Kira).</summary>
    public static Action? WaReload;

    static void WaToast(string text)
    {
        var tip = new System.Windows.Controls.Primitives.Popup { Placement = System.Windows.Controls.Primitives.PlacementMode.Mouse, AllowsTransparency = true, StaysOpen = true, PopupAnimation = System.Windows.Controls.Primitives.PopupAnimation.Fade };
        tip.Child = new Border { Padding = new Thickness(12, 8, 12, 8), CornerRadius = new CornerRadius(10), Background = B("#0B1A12"), BorderBrush = BA("#22C55E", 0x88), BorderThickness = new Thickness(1), Child = T(text, 12.5, "#FFFFFF") };
        tip.IsOpen = true;
        var t = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromSeconds(3) };
        t.Tick += (_, _) => { t.Stop(); tip.IsOpen = false; };
        t.Start();
    }

    internal static void ShowWaChat(string contact, string g, FrameworkElement? anchor = null)
    {
        var msgs = new StackPanel();
        var scroll = new ScrollViewer { Content = msgs, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Height = 360 };
        var head = new DockPanel { Margin = new Thickness(0, 0, 0, 10) };
        // 2026-11-26: janela solta, arrastável para qualquer lugar da tela (antes ficava presa no meio do painel)
        Border pop = null!;
        Action closeChat = () => { };
        var x = RoundIcon(Ic.Close, "#FDA4AF", 28, "#F43F5E", () => closeChat());
        DockPanel.SetDock(x, Dock.Right);
        head.Children.Add(x);
        var pin = RoundIcon(Ic.Pin, "#86EFAC", 28, g, () => { WaPinHook?.Invoke(contact); });
        pin.ToolTip = "Fixar esta conversa na tela (widget)";
        pin.Margin = new Thickness(0, 0, 6, 0);
        DockPanel.SetDock(pin, Dock.Right);
        head.Children.Add(pin);
        var headTitle = T(contact, 15, "#FFFFFF", FontWeights.Bold);
        headTitle.Cursor = System.Windows.Input.Cursors.SizeAll;
        head.Children.Add(headTitle);
        head.Background = Brushes.Transparent;
        var col = new DockPanel();
        DockPanel.SetDock(head, Dock.Top);
        col.Children.Add(head);
        col.Children.Add(scroll);
        pop = new Border { Width = 380, Child = col, Padding = new Thickness(14), CornerRadius = new CornerRadius(16), Background = BA("#0B1A12", 0xF8), BorderBrush = BA(g, 0x88), BorderThickness = new Thickness(1.2), Effect = new System.Windows.Media.Effects.DropShadowEffect { BlurRadius = 28, ShadowDepth = 6, Opacity = 0.6 } };
        var last = "";
        var player = new MediaPlayer();
        var playing = "";
        TextBlock? playingLabel = null;
        player.MediaEnded += (_, _) => { playing = ""; if (playingLabel != null) playingLabel.Text = "▶  Ouvir áudio"; };
        player.MediaFailed += (_, _) => { playing = ""; if (playingLabel != null) playingLabel.Text = "Áudio indisponível"; };
        async Task Fill()
        {
            var ov = (await Api.Get("/api/whatsapp/overview?contact=" + Uri.EscapeDataString(contact))).At("data");
            var entry = ov.At("recent").Items().Select(e => (JsonElement?)e).FirstOrDefault(e => e.At("contact").Str() == contact);
            var key = entry?.GetRawText() ?? "";
            if (key == last) return;
            last = key;
            msgs.Children.Clear();
            var dia = "";
            foreach (var m in entry.At("mensagens").Items())
            {
                var mx = (JsonElement?)m;
                var d = mx.At("dia").Str();
                if (d != "" && d != dia)
                {
                    // 2026-11-26: separador do dia, como no celular (a conversa guarda 7 dias)
                    dia = d;
                    var sep = T(d, 10.5, "#A7F3D0", FontWeights.SemiBold);
                    msgs.Children.Add(new Border { Child = sep, Padding = new Thickness(10, 3, 10, 3), Margin = new Thickness(0, 6, 0, 8), CornerRadius = new CornerRadius(8), Background = BA("#FFFFFF", 0x14), HorizontalAlignment = HorizontalAlignment.Center });
                }
                var me = mx.At("eu").Bool();
                var txt = T(mx.At("texto").Str("[mídia]"), 12.5, "#FFFFFF");
                txt.TextWrapping = TextWrapping.Wrap;
                var bubble = new StackPanel();
                var midia = mx.At("midia");
                var tipo = midia.At("tipo").Str();
                var murl = KiraLink.BaseUrl + midia.At("url").Str();
                if (tipo == "foto")
                {
                    // 2026-11-26: foto normal aparece no balão (visualização única nunca é baixada); clique abre grande
                    try
                    {
                        var bmp = new BitmapImage();
                        bmp.BeginInit();
                        bmp.UriSource = new Uri(murl);
                        bmp.DecodePixelWidth = 480;
                        bmp.CacheOption = BitmapCacheOption.OnLoad;
                        bmp.EndInit();
                        var foto = new Image { Source = bmp, MaxWidth = 240, MaxHeight = 260, Stretch = Stretch.Uniform, Cursor = System.Windows.Input.Cursors.Hand, Margin = new Thickness(0, 2, 0, 4), HorizontalAlignment = HorizontalAlignment.Left };
                        foto.MouseLeftButtonUp += (_, _) => { try { System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(murl) { UseShellExecute = true }); } catch { } };
                        bubble.Children.Add(foto);
                    }
                    catch { }
                }
                else if (tipo == "audio")
                {
                    // áudio tocado aqui mesmo (a Kira converte o ogg do WhatsApp em mp3 uma vez)
                    var label = T("▶  Ouvir áudio", 12.5, "#FFFFFF", FontWeights.SemiBold);
                    var btn = new Border { Child = label, Padding = new Thickness(12, 6, 12, 6), Margin = new Thickness(0, 2, 0, 4), CornerRadius = new CornerRadius(10), Background = BA(g, 0x66), Cursor = System.Windows.Input.Cursors.Hand, HorizontalAlignment = HorizontalAlignment.Left };
                    btn.MouseLeftButtonUp += (_, _) =>
                    {
                        if (playing == murl) { player.Stop(); playing = ""; label.Text = "▶  Ouvir áudio"; return; }
                        if (playingLabel != null) playingLabel.Text = "▶  Ouvir áudio";
                        player.Open(new Uri(murl));
                        player.Play();
                        playing = murl;
                        playingLabel = label;
                        label.Text = "■  Parar";
                    };
                    bubble.Children.Add(btn);
                }
                if (tipo != "audio" || !txt.Text.StartsWith("[áudio]") || txt.Text.Length > 8) bubble.Children.Add(txt);
                bubble.Children.Add(T(mx.At("hora").Str(), 9.5, "#A7F3D0"));
                msgs.Children.Add(new Border { Child = bubble, Padding = new Thickness(10, 6, 10, 6), Margin = new Thickness(me ? 50 : 0, 0, me ? 0 : 50, 6), CornerRadius = new CornerRadius(12), Background = me ? BA(g, 0x55) : BA("#FFFFFF", 0x16), HorizontalAlignment = me ? HorizontalAlignment.Right : HorizontalAlignment.Left });
            }
            if (msgs.Children.Count == 0) msgs.Children.Add(Note("Sem mensagens nos últimos 7 dias."));
            scroll.ScrollToEnd();
        }
        var timer = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromSeconds(4) };
        timer.Tick += async (_, _) => await Fill();
        closeChat = () => { timer.Stop(); player.Stop(); player.Close(); FloatPanels.Close(pop); };
        FloatPanels.Show(pop, head, 120, 90); // painel dentro da Kira, arrastável pelo topo
        _ = Fill();
        timer.Start();
    }

    public static Task<Border> MusicaLive(Action close)
    {
        // 2026-11-22: o painel abre NA HORA (antes esperava as leituras do servidor e a animação de abertura engasgava);
        // os dados reais entram logo depois
        var panel = Musica(close);
        async void Fill()
        {
            await Task.Delay(450);  // deixa a animação de abertura terminar lisa antes de mexer no conteúdo
            var statusTask = Api.Get("/api/music/status");
            var listsTask = Api.Get("/api/music/playlists");
            var status = (await statusTask).At("data");
            var lists = (await listsTask).At("data", "playlists").Items().ToList();

            // troca o conteúdo de exemplo pelos dados reais, mantendo a mesma montagem
            var track = status.At("track");
            var title = track.At("title").Str(status.At("title").Str("Nada tocando"));
            var channel = track.At("channel").Str("Peça uma música ou escolha uma playlist");
            foreach (var tb in FindAll<TextBlock>(panel))
            {
                if (tb.Text == "Charlie Brown Jr – Céu Azul") tb.Text = title;
                else if (tb.Text == "Radar Records Oficial · YouTube") tb.Text = channel;
                else if (tb.Text == "Funk" && lists.Count > 0) tb.Text = lists[0].TryGetProperty("name", out var n) ? n.GetString() ?? "" : "";
                else if (tb.Text.EndsWith(" faixas · sua playlist", StringComparison.Ordinal) && lists.Count > 0) tb.Text = $"{((JsonElement?)lists[0]).At("items").Items().Count()} faixas · sua playlist";
                else if (tb.Text == "U AZUL") tb.Text = "";
            }
            foreach (var b in FindAll<Border>(panel))
            {
                if (b.Child is TextBlock t && t.Text.StartsWith("▶  Tocar", StringComparison.Ordinal) && lists.Count > 0)
                {
                    var id = ((JsonElement?)lists[0]).At("id").Str();
                    b.MouseLeftButtonUp += (_, _) => _ = Api.Send("/api/music/play", new { playlist_id = id });
                }
                if (b.Child is Path p)
                {
                    var data = p.Data?.ToString() ?? "";
                    if (b.Width == 34 && p.Data is not null)
                    {
                        // anterior / próxima
                        var cmd = data.Contains("19,20") || data.StartsWith("M19", StringComparison.Ordinal) ? "previous" : "next";
                        b.MouseLeftButtonUp += (_, _) => _ = Api.Send("/api/music/command", new { command = cmd });
                    }
                    else if (b.Width == 42)
                    {
                        var playing = status.At("playing").Bool();
                        b.MouseLeftButtonUp += (_, _) => { playing = !playing; _ = Api.Send("/api/music/command", new { command = playing ? "resume" : "pause" }); };
                    }
                }
            }
            // vitrine no lugar de "Nenhuma música tocada ainda" (com rolagem)
            var empty = FindAll<TextBlock>(panel).FirstOrDefault(t => t.Text == "Nenhuma música tocada ainda.");
            if (empty?.Parent is StackPanel ms)
            {
                ms.Children.Remove(empty);
                var rec = ms.Children.OfType<DockPanel>().LastOrDefault();
                if (rec is not null) ms.Children.Remove(rec);
                var vit = new StackPanel();
                var host = (Border)ms.Parent;
                host.Child = null;
                var stack = new DockPanel();
                foreach (var child in ms.Children.Cast<UIElement>().ToList()) { ms.Children.Remove(child); DockPanel.SetDock(child, Dock.Top); stack.Children.Add(child); }
                stack.Children.Add(new ScrollViewer { Content = vit, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Margin = new Thickness(0, 4, 0, 0) });
                host.Child = stack;
                FillVitrine(vit, lists.Count > 0 ? ((JsonElement?)lists[0]).At("name").Str() : null);
            }
            var thumb = track.At("thumbnail").Str();
            if (thumb.Length > 0)
                foreach (var b in FindAll<Border>(panel).Where(b => b.Width == 54 && b.Height == 54))
                    b.Background = new ImageBrush(new BitmapImage(new Uri(thumb))) { Stretch = Stretch.UniformToFill };

        }
        Fill();
        return Task.FromResult(panel);
    }
}
