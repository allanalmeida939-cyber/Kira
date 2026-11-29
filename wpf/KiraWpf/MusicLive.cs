using System.Text.Json;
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
/// Aba Música, modelo A "Noite" (escolhido pelo usuário, 2026-11-22): estilo Spotify escuro com rosa e ciano. Lateral de
/// playlists com capa que recolhe no ☰ (fica só o nome), ⋮ e botão direito com menu bonito, início com as sugestões do
/// YouTube dele (/api/youtube/feed), playlists em capas, busca, faixa clicada toca, player com barra rosa→ciano.
/// </summary>
public static partial class Views
{
    const string MBg = "#0D0A18", MSide = "#070510", MPink = "#EC4899", MCyan = "#22D3EE";

    static ImageSource? Thumb(string url)
    {
        if (!Uri.TryCreate(url, UriKind.Absolute, out var u)) return null;
        try { var b = new BitmapImage(); b.BeginInit(); b.UriSource = u; b.DecodePixelWidth = 320; b.EndInit(); return b; } catch (Exception) { return null; }
    }

    static Border Cover(string url, double w, double h, double radius, string seed)
    {
        var colors = new[] { ("#EC4899", "#7C3AED"), ("#22D3EE", "#1E3A8A"), ("#F59E0B", "#BE123C"), ("#A3E635", "#047857"), ("#F0ABFC", "#0EA5E9") };
        var (c1, c2) = colors[Math.Abs(seed.GetHashCode()) % colors.Length];
        var b = new Border { Width = w, Height = h, CornerRadius = new CornerRadius(radius), Background = new LinearGradientBrush(C(c1), C(c2), 45), ClipToBounds = true };
        if (Thumb(url) is { } img) b.Background = new ImageBrush(img) { Stretch = Stretch.UniformToFill };
        return b;
    }

    /// <summary>Menu escuro com ícones (⋮ e botão direito).</summary>
    static void NightMenu(UIElement target, params (string Icon, string Label, bool Danger, Action Run)[] items)
    {
        var list = new StackPanel();
        var pop = new Popup { PlacementTarget = target, Placement = PlacementMode.MousePoint, StaysOpen = false, AllowsTransparency = true, PopupAnimation = PopupAnimation.Fade };
        foreach (var (icon, label, danger, run) in items)
        {
            var row = new StackPanel { Orientation = Orientation.Horizontal };
            row.Children.Add(new TextBlock { Text = icon, Width = 26, FontSize = 14, FontFamily = new FontFamily("Segoe UI Emoji, Segoe UI"), Foreground = Brushes.White });
            row.Children.Add(T(label, 13, danger ? "#FB7185" : "#F3EFFF", FontWeights.Medium));
            var b = new Border { Child = row, Padding = new Thickness(12, 9, 14, 9), CornerRadius = new CornerRadius(9), Background = Brushes.Transparent, Cursor = Cursors.Hand };
            b.MouseEnter += (_, _) => b.Background = BA(MPink, 0x2E);
            b.MouseLeave += (_, _) => b.Background = Brushes.Transparent;
            b.MouseLeftButtonUp += (_, _) => { pop.IsOpen = false; run(); };
            list.Children.Add(b);
        }
        pop.Child = new Border { Child = list, MinWidth = 210, Padding = new Thickness(6), CornerRadius = new CornerRadius(14), Background = B("#1C1530"), BorderBrush = BA("#C084FC", 0x40), BorderThickness = new Thickness(1), Effect = new DropShadowEffect { BlurRadius = 30, ShadowDepth = 8, Opacity = 0.6 } };
        pop.IsOpen = true;
    }

    public static Task<Border> MusicaNova(Action close)
    {
        var root = new Grid { Background = B(MBg) };
        root.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(240) });
        root.ColumnDefinitions.Add(new ColumnDefinition());
        root.RowDefinitions.Add(new RowDefinition());
        root.RowDefinitions.Add(new RowDefinition { Height = new GridLength(78) });

        // ---------- lateral ----------
        var side = new DockPanel { Background = B(MSide) };
        var sideTop = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(12, 12, 12, 8) };
        var burger = new Border { Width = 34, Height = 34, CornerRadius = new CornerRadius(10), Background = BA("#FFFFFF", 0x14), Cursor = Cursors.Hand, Child = T("☰", 15, "#FFFFFF") };
        ((TextBlock)burger.Child).HorizontalAlignment = HorizontalAlignment.Center;
        ((TextBlock)burger.Child).VerticalAlignment = VerticalAlignment.Center;
        var sideTitle = T("PLAYLISTS", 11, "#F3EFFF", FontWeights.Bold, Orbitron);
        sideTitle.VerticalAlignment = VerticalAlignment.Center;
        sideTitle.Margin = new Thickness(10, 0, 0, 0);
        sideTop.Children.Add(burger);
        sideTop.Children.Add(sideTitle);
        DockPanel.SetDock(sideTop, Dock.Top);
        side.Children.Add(sideTop);
        var lists = new StackPanel { Margin = new Thickness(8, 0, 8, 8) };
        side.Children.Add(new ScrollViewer { Content = lists, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
        Grid.SetRow(side, 0);
        root.Children.Add(side);
        var mini = false;

        // ---------- principal ----------
        var main = new StackPanel { Margin = new Thickness(20, 16, 20, 16) };
        var mainScroll = new ScrollViewer { Content = main, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };
        Grid.SetColumn(mainScroll, 1);
        root.Children.Add(mainScroll);

        // ---------- player ----------
        var nowCover = Cover("", 48, 48, 8, "x");
        var nowTitle = T("Nada tocando", 13, "#FFFFFF", FontWeights.SemiBold);
        nowTitle.TextTrimming = TextTrimming.CharacterEllipsis;
        var nowSub = T("Escolha uma música", 11, "#A597C4");
        var nowCol = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(10, 0, 0, 0), MaxWidth = 260 };
        nowCol.Children.Add(nowTitle);
        nowCol.Children.Add(nowSub);
        var now = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
        now.Children.Add(nowCover);
        now.Children.Add(nowCol);
        // ícones desenhados (os símbolos de texto viravam quadradinhos)
        const string GPlay = "M8 5v14l11-7z", GPause = "M6 5h4v14H6zM14 5h4v14h-4z", GPrev = "M6 5h2v14H6zM20 5v14L9 12z", GNext = "M16 5h2v14h-2zM4 5v14l11-7z";
        var playGlyph = new System.Windows.Shapes.Path { Data = Geometry.Parse(GPlay), Fill = Brushes.White, Width = 16, Height = 16, Stretch = Stretch.Uniform, Margin = new Thickness(2, 0, 0, 0) };
        Border PBtn(string icon, string cmd, bool big = false)
        {
            FrameworkElement g = big ? playGlyph : new System.Windows.Shapes.Path { Data = Geometry.Parse(icon), Fill = B("#E9E3FF"), Width = 15, Height = 15, Stretch = Stretch.Uniform };
            g.HorizontalAlignment = HorizontalAlignment.Center;
            g.VerticalAlignment = VerticalAlignment.Center;
            var b = new Border { Width = big ? 44 : 36, Height = big ? 44 : 36, CornerRadius = new CornerRadius(22), Margin = new Thickness(8, 0, 8, 0), Cursor = Cursors.Hand, Background = big ? new LinearGradientBrush(C(MPink), C("#DB2777"), 90) : BA("#FFFFFF", 0x00), Child = g };
            b.Effect = big ? new DropShadowEffect { Color = C(MPink), BlurRadius = 18, ShadowDepth = 0, Opacity = 0.65 } : null;
            if (!big)
            {
                b.MouseEnter += (_, _) => { b.Background = BA("#FFFFFF", 0x18); ((System.Windows.Shapes.Path)g).Fill = Brushes.White; };
                b.MouseLeave += (_, _) => { b.Background = BA("#FFFFFF", 0x00); ((System.Windows.Shapes.Path)g).Fill = B("#E9E3FF"); };
            }
            else
            {
                b.RenderTransformOrigin = new Point(0.5, 0.5);
                b.RenderTransform = new ScaleTransform(1, 1);
                b.MouseEnter += (_, _) => { ((ScaleTransform)b.RenderTransform).ScaleX = ((ScaleTransform)b.RenderTransform).ScaleY = 1.08; };
                b.MouseLeave += (_, _) => { ((ScaleTransform)b.RenderTransform).ScaleX = ((ScaleTransform)b.RenderTransform).ScaleY = 1; };
            }
            b.MouseLeftButtonUp += (_, _) =>
            {
                // 2026-11-26: o player é o da própria WPF (KiraPlayer); antes mandava para a janela web escondida, muda
                if (cmd == "toggle") KiraPlayer.Toggle();
                else if (cmd == "next") KiraPlayer.Next();
                else if (cmd == "previous") KiraPlayer.Previous();
            };
            return b;
        }
        var btns = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center };
        btns.Children.Add(PBtn(GPrev, "previous"));
        btns.Children.Add(PBtn("", "toggle", true));
        btns.Children.Add(PBtn(GNext, "next"));
        var track = new Grid { Width = 340, Height = 4, Margin = new Thickness(0, 6, 0, 0) };
        track.Children.Add(new Border { CornerRadius = new CornerRadius(2), Background = BA("#FFFFFF", 0x26) });
        var fill = new Border { CornerRadius = new CornerRadius(2), HorizontalAlignment = HorizontalAlignment.Left, Width = 0, Background = new LinearGradientBrush(C(MPink), C(MCyan), 0) };
        track.Children.Add(fill);
        var ctl = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        ctl.Children.Add(btns);
        ctl.Children.Add(track);
        var player = new Grid { Background = B("#05030B") };
        player.ColumnDefinitions.Add(new ColumnDefinition());
        player.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        player.ColumnDefinitions.Add(new ColumnDefinition());
        now.Margin = new Thickness(16, 0, 0, 0);
        player.Children.Add(now);
        Grid.SetColumn(ctl, 1);
        player.Children.Add(ctl);
        Grid.SetRow(player, 1);
        Grid.SetColumnSpan(player, 2);
        root.Children.Add(player);

        List<JsonElement> playlists = new();
        var search = new TextBox { Height = 38, FontSize = 13, Padding = new Thickness(16, 8, 16, 8), Foreground = Brushes.White, CaretBrush = Brushes.White, Background = BA("#FFFFFF", 0x0F), BorderBrush = BA("#C084FC", 0x40), Margin = new Thickness(0, 0, 0, 6) };
        search.Resources.Add(typeof(Border), new Style(typeof(Border)) { Setters = { new Setter(Border.CornerRadiusProperty, new CornerRadius(19)) } });
        // dica "Pesquisar…" enquanto a caixa está vazia
        var hint = new VisualBrush(new TextBlock { Text = "🔎  Pesquisar músicas e vídeos (Enter)", Foreground = BA("#FFFFFF", 0x66), FontSize = 13, Margin = new Thickness(18, 0, 0, 0) }) { AlignmentX = AlignmentX.Left, Stretch = Stretch.None };
        var plain = BA("#FFFFFF", 0x0F);
        void Hint() => search.Background = search.Text.Length == 0 && !search.IsKeyboardFocused ? hint : plain;
        search.TextChanged += (_, _) => Hint();
        search.GotKeyboardFocus += (_, _) => Hint();
        search.LostKeyboardFocus += (_, _) => Hint();
        Hint();
        KiraPlayer.Track Tr(JsonElement? x) => KiraPlayer.FromJson(x);
        List<KiraPlayer.Track> Tracks(JsonElement? p) => p.At("items").Items().Select(i => Tr(i)).ToList();
        void PlayList(JsonElement? p, int index = 0) => KiraPlayer.PlayQueue(Tracks(p), index);
        (string, string, bool, Action)[] TrackMenu(JsonElement? x, string url, params (string, string, bool, Action)[] extra)
        {
            var t = Tr(x);
            var items = new List<(string, string, bool, Action)>
            {
                ("▶", "Ver o vídeo", false, () => KiraPlayer.Play(t, true)),
                ("🎵", "Só ouvir (sem vídeo)", false, () => KiraPlayer.Play(t, false)),
                ("⏭", "Tocar depois", false, () => KiraPlayer.Enqueue(t)),
            };
            foreach (var pl in playlists)
            {
                var plId = ((JsonElement?)pl).At("id").Str();
                var plName = ((JsonElement?)pl).At("name").Str("Playlist");
                items.Add(("➕", $"Adicionar em {plName}", false, async () => { await Api.Send($"/api/music/playlists/{plId}/items", new { video_id = t.VideoId }); await LoadLists(); }));
            }
            items.Add(("✚", "Nova playlist com esta", false, () => NewPlaylist(t.VideoId)));
            if (url.Length > 0) items.Add(("↗", "Abrir no YouTube", false, () => { try { System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(url) { UseShellExecute = true }); } catch (Exception) { } }));
            items.AddRange(extra);
            return items.ToArray();
        }
        void NewPlaylist(string videoId)
        {
            var box = new TextBox { Width = 220, FontSize = 13, Padding = new Thickness(8, 5, 8, 5), Foreground = Brushes.White, CaretBrush = Brushes.White, Background = BA("#FFFFFF", 0x12), BorderBrush = BA(MPink, 0x66) };
            var pop = new Popup { PlacementTarget = main, Placement = PlacementMode.Center, StaysOpen = false, AllowsTransparency = true };
            var col = new StackPanel();
            col.Children.Add(T("Nome da playlist", 12, "#F9A8D4", FontWeights.Bold));
            box.Margin = new Thickness(0, 6, 0, 8);
            col.Children.Add(box);
            col.Children.Add(Pill("Criar", MPink, true, async () =>
            {
                if (box.Text.Trim().Length == 0) return;
                pop.IsOpen = false;
                var r = await Api.Send("/api/music/playlists", new { name = box.Text.Trim() });
                var id = r.At("data", "playlist", "id").Str(r.At("data", "id").Str());
                if (id.Length > 0 && videoId.Length > 0) await Api.Send($"/api/music/playlists/{id}/items", new { video_id = videoId });
                await LoadLists();
            }));
            pop.Child = new Border { Child = col, Padding = new Thickness(14), CornerRadius = new CornerRadius(12), Background = B("#1C1530"), BorderBrush = BA("#C084FC", 0x40), BorderThickness = new Thickness(1) };
            pop.IsOpen = true;
            box.Focus();
        }
        FrameworkElement Back()
        {
            // volta para o início da aba (sugestões e playlists)
            var b = Pill("←  Voltar", MCyan, false, () => { search.Text = ""; _ = ShowHome(); });
            b.HorizontalAlignment = HorizontalAlignment.Left;
            b.Margin = new Thickness(0, 4, 0, 6);
            return b;
        }

        FrameworkElement Card(string title, string sub, string thumb, double w, double h, Action play, Action<UIElement> menu)
        {
            var cover = Cover(thumb, w, h, 10, title);
            var hoverPlay = new Border { Width = 36, Height = 36, CornerRadius = new CornerRadius(18), Background = B(MPink), HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Bottom, Margin = new Thickness(0, 0, 8, 8), Opacity = 0, Child = T("▶", 13, "#FFFFFF"), Effect = new DropShadowEffect { BlurRadius = 12, ShadowDepth = 3, Opacity = 0.6 } };
            ((TextBlock)hoverPlay.Child).HorizontalAlignment = HorizontalAlignment.Center;
            ((TextBlock)hoverPlay.Child).VerticalAlignment = VerticalAlignment.Center;
            var pic = new Grid();
            pic.Children.Add(cover);
            pic.Children.Add(hoverPlay);
            var tt = T(title, 12.5, "#FFFFFF", FontWeights.SemiBold);
            tt.TextWrapping = TextWrapping.Wrap;
            tt.MaxHeight = 34;
            tt.Margin = new Thickness(0, 8, 0, 0);
            var col = new StackPanel { Width = w };
            col.Children.Add(pic);
            col.Children.Add(tt);
            col.Children.Add(T(sub, 11, "#A597C4"));
            var card = new Border { Child = col, Padding = new Thickness(10), Margin = new Thickness(0, 0, 12, 12), CornerRadius = new CornerRadius(14), Background = BA("#FFFFFF", 0x0A), Cursor = Cursors.Hand };
            card.MouseEnter += (_, _) => { card.Background = BA("#FFFFFF", 0x17); hoverPlay.Opacity = 1; };
            card.MouseLeave += (_, _) => { card.Background = BA("#FFFFFF", 0x0A); hoverPlay.Opacity = 0; };
            card.MouseLeftButtonUp += (_, _) => play();
            card.MouseRightButtonUp += (_, e) => { e.Handled = true; menu(card); };
            return card;
        }

        TextBlock Section(string t) { var x = T(t, 16, "#FFFFFF", FontWeights.Bold); x.Margin = new Thickness(0, 10, 0, 12); return x; }

        // 2026-11-29 (instalador): sem chave do YouTube a música já funciona; o cartão explica como pôr a chave (opcional)
        async Task<Border?> YtKeyCard()
        {
            var hideFile = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "yt-key-card-hidden");
            if (System.IO.File.Exists(hideFile)) return null;
            var st = await Api.Get("/api/keys/status");
            var yt = st.At("data", "keys").Items().Select(k => (JsonElement?)k).FirstOrDefault(k => k.At("name").Str() == "YOUTUBE_API_KEY");
            if (yt is null || yt.At("set").Bool()) return null;
            var col = new StackPanel();
            col.Children.Add(T("🔑  Chave do YouTube (opcional)", 14, "#FFFFFF", FontWeights.Bold));
            var info = T("A música já funciona sem ela. Com a chave, as buscas ficam mais rápidas e vêm sugestões melhores.", 12.5, "#C9BEEA");
            info.TextWrapping = TextWrapping.Wrap;
            info.Margin = new Thickness(0, 4, 0, 8);
            col.Children.Add(info);
            string[] steps =
            {
                "1. Clique em \"Abrir o Google Cloud\" e entre com sua conta Google.",
                "2. Crie um projeto (qualquer nome) se pedir.",
                "3. Em \"Biblioteca\", procure YouTube Data API v3 e clique em Ativar.",
                "4. Em \"Credenciais\", clique em Criar credenciais > Chave de API.",
                "5. Copie a chave (começa com AIza) e cole aqui embaixo.",
            };
            foreach (var s in steps) { var t = T(s, 12, "#A99BD6"); t.TextWrapping = TextWrapping.Wrap; t.Margin = new Thickness(0, 1, 0, 1); col.Children.Add(t); }
            var box = new TextBox { Margin = new Thickness(0, 10, 0, 8), Padding = new Thickness(10, 7, 10, 7), Background = BA("#000000", 0x55), Foreground = Brushes.White, BorderBrush = BA("#A855F7", 0x88), CaretBrush = Brushes.White, FontSize = 13 };
            col.Children.Add(box);
            var status = T("", 12, "#FBBF24");
            status.TextWrapping = TextWrapping.Wrap;
            var card = new Border { Child = col, Padding = new Thickness(16, 14, 16, 14), Margin = new Thickness(0, 4, 0, 6), CornerRadius = new CornerRadius(14), Background = BA("#A855F7", 0x1C), BorderBrush = BA("#A855F7", 0x66), BorderThickness = new Thickness(1) };
            var row = new WrapPanel();
            row.Children.Add(K.Pill("Abrir o Google Cloud", "#A855F7", false, () =>
            {
                try { System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo("https://console.cloud.google.com/apis/library/youtube.googleapis.com") { UseShellExecute = true }); } catch (Exception) { }
            }));
            row.Children.Add(K.Pill("Salvar chave", "#A855F7", true, async () =>
            {
                var key = box.Text.Trim();
                if (key.Length < 20) { status.Text = "Cole a chave inteira (começa com AIza)."; return; }
                var r = await Api.Send("/api/keys/save", new { keys = new Dictionary<string, string> { ["YOUTUBE_API_KEY"] = key } });
                if (r.At("success").Bool()) { status.Foreground = BA("#4ADE80", 0xFF); status.Text = "Chave salva! Já está valendo."; await Task.Delay(1500); main.Children.Remove(card); }
                else status.Text = "Não aceitei essa chave. Confira se copiou certo.";
            }).Also2(p => p.Margin = new Thickness(8, 0, 0, 0)));
            row.Children.Add(K.Pill("Agora não", "#A855F7", false, () =>
            {
                try { System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(hideFile)!); System.IO.File.WriteAllText(hideFile, "1"); } catch (Exception) { }
                main.Children.Remove(card);
            }).Also2(p => p.Margin = new Thickness(8, 0, 0, 0)));
            col.Children.Add(row);
            col.Children.Add(status);
            return card;
        }

        async Task LoadLists()
        {
            playlists = (await Api.Get("/api/music/playlists")).At("data", "playlists").Items().ToList();
            lists.Children.Clear();
            foreach (var pl in playlists)
            {
                var p = (JsonElement?)pl;
                var id = p.At("id").Str();
                var name = p.At("name").Str("Playlist");
                var first = p.At("items").Items().Select(i => ((JsonElement?)i).At("thumbnail").Str()).FirstOrDefault() ?? "";
                var count = p.At("items").Items().Count();
                var cover = Cover(first, 44, 44, 8, name);
                cover.Margin = new Thickness(0, 0, 10, 0);
                cover.Visibility = mini ? Visibility.Collapsed : Visibility.Visible;
                var nm = T(name, 13, "#FFFFFF", FontWeights.SemiBold);
                nm.TextTrimming = TextTrimming.CharacterEllipsis;
                var sub = T($"Playlist · {count} faixa{(count == 1 ? "" : "s")}", 11, "#A597C4");
                var tx = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
                tx.Children.Add(nm);
                tx.Children.Add(sub);
                var dots = new Border { Width = 26, Height = 26, CornerRadius = new CornerRadius(13), Background = BA("#FFFFFF", 0x14), Opacity = 0, Cursor = Cursors.Hand, Child = T("⋮", 14, "#FFFFFF") };
                ((TextBlock)dots.Child).HorizontalAlignment = HorizontalAlignment.Center;
                ((TextBlock)dots.Child).VerticalAlignment = VerticalAlignment.Center;
                var row = new DockPanel();
                DockPanel.SetDock(cover, Dock.Left);
                DockPanel.SetDock(dots, Dock.Right);
                row.Children.Add(cover);
                row.Children.Add(dots);
                row.Children.Add(tx);
                var item = new Border { Child = row, Padding = new Thickness(7), Margin = new Thickness(0, 0, 0, 4), CornerRadius = new CornerRadius(12), Background = Brushes.Transparent, Cursor = Cursors.Hand, Tag = (cover, sub) };
                void Menu(UIElement t) => NightMenu(t,
                    ("▶", "Tocar agora", false, () => PlayList(p)),
                    ("🔀", "Tocar embaralhado", false, () => KiraPlayer.PlayQueue(Tracks(p).OrderBy(_ => Random.Shared.Next()))),
                    ("📂", "Abrir", false, () => ShowPlaylist(p)),
                    ("🗑", "Apagar playlist", true, async () => { await Api.Send("/api/music/playlists/" + id, new { }, "DELETE"); await LoadLists(); await ShowHome(); }));
                item.MouseEnter += (_, _) => { item.Background = BA("#FFFFFF", 0x12); dots.Opacity = 1; };
                item.MouseLeave += (_, _) => { item.Background = Brushes.Transparent; dots.Opacity = 0; };
                item.MouseLeftButtonUp += (_, _) => ShowPlaylist(p);
                item.MouseRightButtonUp += (_, e) => { e.Handled = true; Menu(item); };
                dots.MouseLeftButtonUp += (_, e) => { e.Handled = true; Menu(dots); };
                lists.Children.Add(item);
            }
        }

        burger.MouseLeftButtonUp += (_, _) =>
        {
            // ☰: recolhida mostra só o nome da playlist (sem capa)
            mini = !mini;
            root.ColumnDefinitions[0].Width = new GridLength(mini ? 150 : 240);
            sideTitle.Visibility = mini ? Visibility.Collapsed : Visibility.Visible;
            foreach (Border it in lists.Children.OfType<Border>())
                if (it.Tag is ValueTuple<Border, TextBlock> t) { t.Item1.Visibility = mini ? Visibility.Collapsed : Visibility.Visible; t.Item2.Visibility = mini ? Visibility.Collapsed : Visibility.Visible; }
        };


        WrapPanel Grid0() => new();

        async Task ShowHome()
        {
            main.Children.Clear();
            main.Children.Add(search);
            if (await YtKeyCard() is Border keyCard) main.Children.Add(keyCard);
            main.Children.Add(Section("Sugestões do seu YouTube"));
            var g = Grid0();
            main.Children.Add(g);
            g.Children.Add(Note("Carregando…"));
            main.Children.Add(Section("Suas playlists"));
            var pg = Grid0();
            foreach (var pl in playlists)
            {
                var p = (JsonElement?)pl;
                var first = p.At("items").Items().Select(i => ((JsonElement?)i).At("thumbnail").Str()).FirstOrDefault() ?? "";
                var id = p.At("id").Str();
                pg.Children.Add(Card(p.At("name").Str("Playlist"), $"{p.At("items").Items().Count()} faixas", first, 150, 150, () => ShowPlaylist(p),
                    t => NightMenu(t, ("▶", "Tocar agora", false, () => PlayList(p)), ("📂", "Abrir", false, () => ShowPlaylist(p)))));
            }
            main.Children.Add(pg);
            var feed = await Api.Get("/api/youtube/feed");
            var rows = feed.At("data", "rows").Items().ToList();
            if (rows.Count == 0) rows = feed.At("rows").Items().ToList();
            g.Children.Clear();
            foreach (var it in rows.SelectMany(r => ((JsonElement?)r).At("items").Items()).Take(12))
            {
                var x = (JsonElement?)it;
                var vid = x.At("videoId").Str();
                var url = x.At("watchUrl").Str();
                g.Children.Add(Card(x.At("title").Str(), x.At("channel").Str(), x.At("thumbnail").Str(), 190, 107, () => KiraPlayer.Play(Tr(x), true),
                    t => NightMenu(t, TrackMenu(x, url))));
            }
            if (g.Children.Count == 0)
            {
                if (!feed.At("logged").Bool()) g.Children.Add(YouTubeConnect(() => _ = ShowHome()));  // instalador (passo 8)
                else g.Children.Add(Note("Sem sugestões agora. Pesquise acima."));
            }
        }

        void ShowPlaylist(JsonElement? p)
        {
            main.Children.Clear();
            main.Children.Add(search);
            main.Children.Add(Back());
            var first = p.At("items").Items().Select(i => ((JsonElement?)i).At("thumbnail").Str()).FirstOrDefault() ?? "";
            var head = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 10, 0, 16) };
            var big = Cover(first, 150, 150, 12, p.At("name").Str());
            big.Effect = new DropShadowEffect { BlurRadius = 30, ShadowDepth = 10, Opacity = 0.6 };
            head.Children.Add(big);
            var info = new StackPanel { VerticalAlignment = VerticalAlignment.Bottom, Margin = new Thickness(18, 0, 0, 0) };
            info.Children.Add(T("PLAYLIST", 11, "#F9A8D4", FontWeights.Bold, Orbitron));
            info.Children.Add(T(p.At("name").Str(), 34, "#FFFFFF", FontWeights.Black));
            info.Children.Add(T($"{p.At("items").Items().Count()} faixas", 12, "#A597C4"));
            var acts = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 10, 0, 0) };
            var tocar = Pill("▶  Tocar", MPink, true, () => PlayList(p));
            var mix = Pill("🔀  Embaralhar", MCyan, false, () => KiraPlayer.PlayQueue(Tracks(p).OrderBy(_ => Random.Shared.Next())));
            mix.Margin = new Thickness(8, 0, 0, 0);
            acts.Children.Add(tocar);
            acts.Children.Add(mix);
            info.Children.Add(acts);
            head.Children.Add(info);
            main.Children.Add(head);
            var n = 0;
            foreach (var it in p.At("items").Items())
            {
                var x = (JsonElement?)it;
                var vid = x.At("videoId").Str();
                var pos = n;
                n++;
                var num = T(n.ToString(), 12, "#A597C4");
                num.Width = 26;
                num.VerticalAlignment = VerticalAlignment.Center;
                var cv = Cover(x.At("thumbnail").Str(), 56, 32, 6, vid);
                cv.Margin = new Thickness(0, 0, 12, 0);
                var tx = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
                var tt = T(x.At("title").Str(), 13, "#FFFFFF", FontWeights.SemiBold);
                tt.TextTrimming = TextTrimming.CharacterEllipsis;
                tx.Children.Add(tt);
                tx.Children.Add(T(x.At("channel").Str(), 11, "#A597C4"));
                var dur = T(x.At("duration").Str(), 11.5, "#A597C4");
                dur.VerticalAlignment = VerticalAlignment.Center;
                var row = new DockPanel();
                DockPanel.SetDock(num, Dock.Left);
                DockPanel.SetDock(cv, Dock.Left);
                DockPanel.SetDock(dur, Dock.Right);
                row.Children.Add(num);
                row.Children.Add(cv);
                row.Children.Add(dur);
                row.Children.Add(tx);
                var b = new Border { Child = row, Padding = new Thickness(8), CornerRadius = new CornerRadius(10), Background = Brushes.Transparent, Cursor = Cursors.Hand };
                b.MouseEnter += (_, _) => b.Background = BA("#FFFFFF", 0x10);
                b.MouseLeave += (_, _) => b.Background = Brushes.Transparent;
                b.MouseLeftButtonUp += (_, _) => PlayList(p, pos); // toca a faixa e segue a playlist
                b.MouseRightButtonUp += (_, e) => { e.Handled = true; NightMenu(b, TrackMenu(x, x.At("watchUrl").Str(), ("🗑", "Tirar da playlist", true, async () => { await Api.Send($"/api/music/playlists/{p.At("id").Str()}/items/{x.At("id").Str()}", new { }, "DELETE"); await LoadLists(); await ShowHome(); }))); };
                main.Children.Add(b);
            }
        }

        async Task Search(string q)
        {
            if (q.Trim().Length == 0) { await ShowHome(); return; }
            main.Children.Clear();
            main.Children.Add(search);
            main.Children.Add(Back());
            main.Children.Add(Section($"Resultados para \"{q.Trim()}\""));
            var g = Grid0();
            main.Children.Add(g);
            var r = await Api.Get("/api/music/search?q=" + Uri.EscapeDataString(q.Trim()));
            foreach (var it in r.At("data", "results").Items())
            {
                var x = (JsonElement?)it;
                var vid = x.At("videoId").Str(x.At("id").Str());
                var found = x;
                g.Children.Add(Card(x.At("title").Str(), x.At("channel").Str(), x.At("thumbnail").Str(), 190, 107, () => KiraPlayer.Play(Tr(found), true),
                    t => NightMenu(t, TrackMenu(found, x.At("watchUrl").Str()))));
            }
            if (g.Children.Count == 0) g.Children.Add(Note("Nada encontrado."));
        }
        search.KeyDown += async (_, e) => { if (e.Key == Key.Enter) await Search(search.Text); };

        var timer = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromSeconds(2) };
        var lastThumb = "";
        timer.Interval = TimeSpan.FromMilliseconds(500);
        timer.Tick += (_, _) =>
        {
            var tr = KiraPlayer.Current;
            nowTitle.Text = tr?.Title ?? "Nada tocando";
            nowSub.Text = tr is null ? "Escolha uma música" : KiraPlayer.Error.Length > 0 ? KiraPlayer.Error : KiraPlayer.Source == "buscando" ? "Procurando outra fonte…" : tr.Channel;
            playGlyph.Data = Geometry.Parse(KiraPlayer.Playing ? GPause : GPlay);
            fill.Width = KiraPlayer.Length > 0 ? 340 * Math.Clamp(KiraPlayer.Position / KiraPlayer.Length, 0, 1) : 0;
            if (tr is not null && tr.Thumbnail != lastThumb && Thumb(tr.Thumbnail) is { } img) { nowCover.Background = new ImageBrush(img) { Stretch = Stretch.UniformToFill }; lastThumb = tr.Thumbnail; }
        };
        track.Cursor = Cursors.Hand;
        track.Background = Brushes.Transparent;
        track.MouseLeftButtonDown += (_, e) => { if (KiraPlayer.Length > 0) KiraPlayer.Seek(KiraPlayer.Length * e.GetPosition(track).X / 340); };
        timer.Start();
        var panel = Chrome(Ic.Music, MPink, MCyan, "Música · Vídeos", "Suas playlists, sugestões e o que está tocando", () => { timer.Stop(); close(); }, new Border { Child = root, CornerRadius = new CornerRadius(14), ClipToBounds = true, Margin = new Thickness(12, 10, 12, 12) }, 1140, 660);
        panel.Unloaded += (_, _) => timer.Stop();
        panel.Loaded += async (_, _) => { await Task.Delay(250); await LoadLists(); await ShowHome(); };
        return Task.FromResult(panel);
    }
}
