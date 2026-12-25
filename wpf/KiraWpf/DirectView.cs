using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Instagram > Direct (2026-12-18): lista de conversas com foto de perfil e nomes com emoji colorido (Emoji.Wpf);
/// ao abrir a aba nenhuma conversa é aberta: à direita fica a tela vazia com a raposa da Kira e o símbolo do Instagram.
/// Conversa em balões (minhas à direita, delas à esquerda), cabeçalho com foto e nome, mídia e áudio em cartões.
/// Quatro estilos de tela vazia (DirectEmptyStyle 0..3); prévias em wpf/previews/direct/.
/// </summary>
public static partial class Views
{
    /// <summary>0 Halo · 1 Dupla · 2 Cartão · 3 Minimal. Padrão: Halo.</summary>
    public static int DirectEmptyStyle = 0;

    static readonly FontFamily EmojiFont = new("Segoe UI, Segoe UI Emoji, Segoe UI Symbol, Segoe UI Historic, Cambria Math");

    /// <summary>Texto que mostra emoji colorido (Emoji.Wpf) e letras especiais (fontes de reserva do Windows).</summary>
    static Emoji.Wpf.TextBlock ET(string text, double size, string color, FontWeight? weight = null)
    {
        var t = new Emoji.Wpf.TextBlock
        {
            Text = text, FontSize = size, Foreground = B(color), FontWeight = weight ?? FontWeights.Normal, FontFamily = EmojiFont,
            TextWrapping = TextWrapping.Wrap, VerticalAlignment = VerticalAlignment.Center,
        };
        TextOptions.SetTextFormattingMode(t, TextFormattingMode.Ideal);
        return t;
    }

    static LinearGradientBrush InstaGradient()
    {
        var g = new LinearGradientBrush { StartPoint = new Point(0, 1), EndPoint = new Point(1, 0) };
        g.GradientStops.Add(new GradientStop(C("#FEDA75"), 0));
        g.GradientStops.Add(new GradientStop(C("#FA7E1E"), .25));
        g.GradientStops.Add(new GradientStop(C("#D62976"), .5));
        g.GradientStops.Add(new GradientStop(C("#962FBF"), .75));
        g.GradientStops.Add(new GradientStop(C("#4F5BD5"), 1));
        g.Freeze();
        return g;
    }

    /// <summary>Símbolo do Instagram: quadrado arredondado com o degradê da marca e o contorno branco da câmera.</summary>
    static Border InstaMark(double size) => new()
    {
        Width = size, Height = size, CornerRadius = new CornerRadius(size * .28), Background = InstaGradient(),
        Child = Glyph(Ic.Insta, Brushes.White, size * .62, Math.Max(1.6, size / 26)),
    };

    static Image Fox(double size)
    {
        var img = Img("raposa.png", size, size);
        img.Stretch = Stretch.Uniform;
        return img;
    }

    static string Initial(string name)
    {
        foreach (var r in name.EnumerateRunes())
            if (System.Text.Rune.IsLetterOrDigit(r)) return r.ToString().ToUpperInvariant();
        return "?";
    }

    /// <summary>Foto da conversa por cima da inicial: se a foto não vier (404, sem rede), fica a inicial.</summary>
    static FrameworkElement ThreadAvatar(JsonElement? thread, double size, bool ring = false)
    {
        var name = thread.At("name").Str("?");
        var palette = new[] { "#7C3AED", "#DB2777", "#0EA5E9", "#F59E0B", "#10B981", "#6366F1" };
        var color = palette[Math.Abs(thread.At("id").Str(name).GetHashCode()) % palette.Length];
        var grid = new Grid { Width = size, Height = size };
        grid.Children.Add(Avatar(Initial(name), color, size));
        var url = thread.At("avatar_url").Str();
        if (url.Length > 0)
        {
            try
            {
                var bmp = new BitmapImage();
                bmp.BeginInit();
                bmp.UriSource = new Uri(url.StartsWith('/') ? KiraLink.BaseUrl + url : url);
                bmp.DecodePixelWidth = (int)(size * 2);
                bmp.CacheOption = BitmapCacheOption.OnLoad;
                bmp.EndInit();
                var img = new Image { Source = bmp, Width = size, Height = size, Stretch = Stretch.UniformToFill, Clip = new EllipseGeometry(new Point(size / 2, size / 2), size / 2, size / 2) };
                bmp.DownloadFailed += (_, _) => img.Visibility = Visibility.Collapsed;
                grid.Children.Add(img);
            }
            catch (Exception) { }
        }
        if (!ring) return grid;
        return new Border { Width = size + 6, Height = size + 6, CornerRadius = new CornerRadius((size + 6) / 2), Padding = new Thickness(3), Background = InstaGradient(), Child = grid };
    }

    static List<JsonElement> RecentMessages(JsonElement? thread) => thread.At("messages").Items()
        .Where(m => ((JsonElement?)m).At("timestamp").Num() >= DateTimeOffset.UtcNow.ToUnixTimeSeconds() - 3 * 86400)
        .OrderBy(m => ((JsonElement?)m).At("timestamp").Num()).ToList();

    static string Preview(JsonElement? msg)
    {
        if (msg is null) return "";
        var who = msg.At("mine").Bool() ? "Você: " : "";
        if (msg.At("deleted").Bool()) return who + "mensagem apagada";
        var text = msg.At("text").Str();
        if (!string.IsNullOrWhiteSpace(text)) return who + text.ReplaceLineEndings(" ");
        return who + (msg.At("media_kind").Str() switch { "audio" => "🎤 Áudio", "foto" => "📷 Foto", "video" => "🎬 Vídeo", _ => msg.At("link").Str().Length > 0 ? "🔗 Link" : "Mensagem" });
    }

    static string ShortWhen(double epoch)
    {
        if (epoch <= 0) return "";
        var d = DateTimeOffset.FromUnixTimeSeconds((long)epoch).ToLocalTime();
        var today = DateTimeOffset.Now.Date;
        return d.Date == today ? d.ToString("HH:mm") : d.Date == today.AddDays(-1) ? "ontem" : d.ToString("dd/MM");
    }

    static FrameworkElement DirectView(JsonElement? archive)
    {
        var card = Glass(18, 0x9C, "#A78BFA", 0x40);
        card.Padding = new Thickness(0);
        var threads = archive.At("threads").Items().ToList();
        var layout = new Grid { Height = 620 };
        layout.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(290) });
        layout.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });

        var left = new DockPanel { Margin = new Thickness(14, 14, 0, 14) };
        var head = new DockPanel { Margin = new Thickness(4, 0, 12, 10) };
        var count = T($"{threads.Count}", 11, "#A99BD6", FontWeights.SemiBold);
        DockPanel.SetDock(count, Dock.Right);
        head.Add(count, Title("Conversas", 12, "#C4B5FD"));
        DockPanel.SetDock(head, Dock.Top);
        left.Children.Add(head);
        var captureError = archive.At("capture_error").Str();
        FrameworkElement? warn = null;
        if (captureError == "instagram_login_required")
        {
            var w = new StackPanel();
            w.Children.Add(Note("A sessão do Instagram no navegador da Kira está desconectada. Entre na conta para liberar a captura dos directs."));
            var login = Pill("Conectar Instagram", "#FB7185", true);
            login.MouseLeftButtonUp += async (_, _) => await Api.Send("/api/instagram/login", new { });
            w.Children.Add(login);
            warn = w;
        }
        else if (captureError == "instagram_rate_limited") warn = Note("O Instagram limitou a consulta. A Kira respeitará a pausa e tentará novamente.");
        else if (captureError == "capture_failed") warn = Note("Falha ao consultar o Direct: " + archive.At("capture_detail").Str("erro sem detalhe") + ". A Kira tentará novamente.");
        if (warn is not null) { warn.Margin = new Thickness(4, 0, 12, 8); DockPanel.SetDock(warn, Dock.Top); left.Children.Add(warn); }

        var list = new StackPanel();
        var rightHost = new Border { Margin = new Thickness(0), BorderBrush = BA("#A78BFA", 0x26), BorderThickness = new Thickness(1, 0, 0, 0) };
        Grid.SetColumn(rightHost, 1);
        Border? selectedRow = null;
        foreach (var thread in threads)
        {
            var t = (JsonElement?)thread;
            var msgs = RecentMessages(t);
            var last = msgs.Count > 0 ? (JsonElement?)msgs[^1] : null;
            var row = new DockPanel();
            var avatar = ThreadAvatar(t, 42);
            avatar.Margin = new Thickness(0, 0, 10, 0);
            DockPanel.SetDock(avatar, Dock.Left);
            var side = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(8, 0, 0, 0) };
            side.Children.Add(T(ShortWhen(last.At("timestamp").Num()), 10.5, "#8F86B8"));
            if (msgs.Count > 0)
                side.Children.Add(new Border { HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 4, 0, 0), MinWidth = 20, CornerRadius = new CornerRadius(9), Padding = new Thickness(6, 1, 6, 1), Background = InstaGradient(), Child = T(msgs.Count.ToString(), 10, "#FFFFFF", FontWeights.Bold) });
            DockPanel.SetDock(side, Dock.Right);
            var text = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            var nameT = ET(t.At("name").Str("Conversa"), 13, "#FFFFFF", FontWeights.SemiBold);
            nameT.TextWrapping = TextWrapping.NoWrap; nameT.TextTrimming = TextTrimming.CharacterEllipsis;
            var prev = ET(Preview(last), 11.5, last.At("deleted").Bool() ? "#FBBF24" : "#A99BD6");
            prev.TextWrapping = TextWrapping.NoWrap; prev.TextTrimming = TextTrimming.CharacterEllipsis;
            text.Add(nameT, prev);
            row.Add(avatar, side, text);
            var item = new Border { Child = row, Padding = new Thickness(10, 8, 10, 8), Margin = new Thickness(0, 0, 8, 4), CornerRadius = new CornerRadius(14), Background = Brushes.Transparent, Cursor = Cursors.Hand };
            item.MouseEnter += (_, _) => { if (item != selectedRow) item.Background = BA("#FFFFFF", 0x0C); };
            item.MouseLeave += (_, _) => { if (item != selectedRow) item.Background = Brushes.Transparent; };
            item.MouseLeftButtonUp += (_, _) =>
            {
                if (selectedRow is not null) selectedRow.Background = Brushes.Transparent;
                selectedRow = item;
                item.Background = BA("#A78BFA", 0x2A);
                var view = DirectConversation(t);
                rightHost.Child = view;
                RouteIn(view);
            };
            list.Children.Add(item);
        }
        if (threads.Count == 0) list.Children.Add(Note("Nenhuma conversa capturada nos últimos dias."));
        left.Children.Add(Scroll(list));
        rightHost.Child = DirectEmpty(DirectEmptyStyle, threads.Count);
        layout.Add(left, rightHost);
        card.Child = layout;
        return card;
    }

    /// <summary>Tela vazia do Direct (nenhuma conversa aberta). Quatro estilos.</summary>
    public static FrameworkElement DirectEmpty(int style, int threadCount)
    {
        var center = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
        var sub = threadCount > 0 ? "Selecione uma conversa à esquerda para ver as mensagens." : "As conversas aparecem aqui assim que a Kira capturar o Direct.";
        TextBlock Hint() { var h = T("A Kira guarda uma cópia dos últimos dias — inclusive mensagens apagadas.", 11, "#8F86B8"); h.HorizontalAlignment = HorizontalAlignment.Center; h.TextAlignment = TextAlignment.Center; h.Margin = new Thickness(0, 6, 0, 0); return h; }
        TextBlock Sub() { var s = T(sub, 12.5, "#C9C0EE"); s.HorizontalAlignment = HorizontalAlignment.Center; s.TextAlignment = TextAlignment.Center; s.MaxWidth = 360; return s; }
        switch (style)
        {
            case 1: // Dupla: raposa e Instagram lado a lado, ligados por pontos
            {
                var pair = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 0, 0, 22) };
                var foxCircle = new Border { Width = 96, Height = 96, CornerRadius = new CornerRadius(48), Background = BA("#7C3AED", 0x33), BorderBrush = BA("#A78BFA", 0x80), BorderThickness = new Thickness(1.5), Child = Fox(70) };
                var dots = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(14, 0, 14, 0) };
                foreach (var a in new byte[] { 0x55, 0x99, 0xDD }) dots.Children.Add(new Ellipse { Width = 7, Height = 7, Margin = new Thickness(4, 0, 4, 0), Fill = BA("#F472B6", a) });
                pair.Add(foxCircle, dots, InstaMark(80));
                var title = T("Direct", 24, "#FFFFFF", FontWeights.Bold); title.HorizontalAlignment = HorizontalAlignment.Center;
                center.Add(pair, title, Sub(), Hint());
                break;
            }
            case 2: // Cartão: cartão de vidro com a raposa grande e o selo do Instagram no canto
            {
                var art = new Grid { Width = 130, Height = 130, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 4, 0, 16) };
                art.Children.Add(Fox(124));
                var badge = InstaMark(46); badge.HorizontalAlignment = HorizontalAlignment.Right; badge.VerticalAlignment = VerticalAlignment.Bottom; badge.BorderBrush = B("#140E26"); badge.BorderThickness = new Thickness(3);
                art.Children.Add(badge);
                var inner = new StackPanel();
                var title = T("DIRECT", 20, "#FFFFFF", FontWeights.Bold, Orbitron); title.HorizontalAlignment = HorizontalAlignment.Center;
                var line = new Border { Height = 3, Width = 46, CornerRadius = new CornerRadius(2), Background = InstaGradient(), Margin = new Thickness(0, 8, 0, 12), HorizontalAlignment = HorizontalAlignment.Center };
                inner.Add(art, title, line, Sub(), Hint());
                center.Children.Add(new Border { Padding = new Thickness(36, 28, 36, 28), CornerRadius = new CornerRadius(24), Background = BA("#140E26", 0xCC), BorderBrush = BA("#A78BFA", 0x40), BorderThickness = new Thickness(1), Child = inner });
                break;
            }
            case 3: // Minimal: ícones pequenos e título grande em degradê
            {
                var icons = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 0, 0, 14) };
                var f = Fox(40); f.Margin = new Thickness(0, 0, 10, 0);
                icons.Add(f, T("×", 18, "#8F86B8"), new Border { Width = 10 }, InstaMark(34));
                var title = new TextBlock { Text = "Direct", FontSize = 44, FontWeight = FontWeights.Bold, FontFamily = Body, Foreground = InstaGradient(), HorizontalAlignment = HorizontalAlignment.Center };
                var dot = T("selecione uma conversa", 13, "#C9C0EE"); dot.HorizontalAlignment = HorizontalAlignment.Center; dot.Margin = new Thickness(0, 2, 0, 0);
                center.Add(icons, title, dot, Hint());
                break;
            }
            default: // Halo: raposa dentro de um anel com o degradê do Instagram, selo da marca no anel
            {
                var art = new Grid { Width = 150, Height = 150, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 0, 0, 20) };
                art.Children.Add(new Ellipse { Width = 150, Height = 150, Fill = new RadialGradientBrush(A("#DB2777", 0x40), A("#7C3AED", 0x00)) });
                art.Children.Add(new Ellipse { Width = 124, Height = 124, Stroke = InstaGradient(), StrokeThickness = 4 });
                art.Children.Add(new Ellipse { Width = 112, Height = 112, Fill = BA("#140E26", 0xE6) });
                art.Children.Add(Fox(86));
                var badge = InstaMark(38); badge.HorizontalAlignment = HorizontalAlignment.Right; badge.VerticalAlignment = VerticalAlignment.Bottom; badge.Margin = new Thickness(0, 0, 14, 14); badge.BorderBrush = B("#140E26"); badge.BorderThickness = new Thickness(3);
                art.Children.Add(badge);
                var title = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 0, 0, 6) };
                title.Add(T("Direct", 22, "#FFFFFF", FontWeights.Bold), T("  ·  ", 22, "#8F86B8"), T("selecione uma conversa", 22, "#C4B5FD", FontWeights.Light));
                center.Add(art, title, Sub(), Hint());
                break;
            }
        }
        var bg = new Grid { ClipToBounds = true };
        bg.Children.Add(new Ellipse { Width = 420, Height = 420, Fill = new RadialGradientBrush(A("#7C3AED", 0x22), A("#7C3AED", 0x00)), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, IsHitTestVisible = false });
        bg.Children.Add(center);
        return bg;
    }

    static FrameworkElement DirectConversation(JsonElement? thread)
    {
        var root = new DockPanel();
        var title = thread.At("name").Str("Direct");
        var people = thread.At("participants").Items().ToList();
        var names = people.ToDictionary(p => ((JsonElement?)p).At("id").Str(), p => { var e = (JsonElement?)p; return e.At("full_name").Str(e.At("username").Str("")); });
        var group = people.Count > 1;

        // cabeçalho: foto, nome, @usuário
        var header = new DockPanel { Margin = new Thickness(18, 14, 18, 12) };
        var av = ThreadAvatar(thread, 44, ring: true);
        av.Margin = new Thickness(0, 0, 12, 0);
        DockPanel.SetDock(av, Dock.Left);
        var info = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        var nameT = ET(title, 15, "#FFFFFF", FontWeights.Bold);
        nameT.TextWrapping = TextWrapping.NoWrap; nameT.TextTrimming = TextTrimming.CharacterEllipsis;
        var handle = group ? $"{people.Count} participantes" : "@" + ((JsonElement?)people.FirstOrDefault()).At("username").Str("");
        info.Add(nameT, T(handle + "  ·  últimos 3 dias", 11, "#A99BD6"));
        header.Add(av, info);
        DockPanel.SetDock(header, Dock.Top);
        var sep = new Border { Height = 1, Background = BA("#A78BFA", 0x26) };
        DockPanel.SetDock(sep, Dock.Top);
        root.Add(header, sep);

        if (thread is null || thread.Value.ValueKind != JsonValueKind.Object)
        {
            root.Children.Add(Note("Nenhuma conversa capturada desde que o espelho foi iniciado."));
            return root;
        }
        var messages = RecentMessages(thread);
        const int pageSize = 100;
        var visibleStart = Math.Max(0, messages.Count - pageSize);
        var feed = new StackPanel { Margin = new Thickness(16, 10, 10, 10) };
        string lastDay = "";
        UIElement Bubble(JsonElement? msg, JsonElement? prevMsg)
        {
            var mine = msg.At("mine").Bool();
            var deleted = msg.At("deleted").Bool();
            if (deleted && msg.At("type").Str().Contains("AdminText", StringComparison.OrdinalIgnoreCase)) deleted = false;
            var bubble = new StackPanel();
            var sameAuthor = prevMsg is not null && prevMsg.At("mine").Bool() == mine && prevMsg.At("from").Str() == msg.At("from").Str();
            if (group && !mine && !sameAuthor)
                bubble.Children.Add(ET(names.GetValueOrDefault(msg.At("from").Str(), "") is { Length: > 0 } who ? who : "Participante", 10.5, "#F9A8D4", FontWeights.SemiBold));
            var text = msg.At("text").Str();
            if (!string.IsNullOrWhiteSpace(text))
            {
                var tb = ET(text, 13, "#FFFFFF");
                if (deleted) tb.Opacity = .8;
                bubble.Children.Add(tb);
            }
            var link = msg.At("link").Str();
            if (link.StartsWith("http://", StringComparison.OrdinalIgnoreCase) || link.StartsWith("https://", StringComparison.OrdinalIgnoreCase))
            {
                var linkTitle = msg.At("link_title").Str(link.Contains("/reel/") ? "Abrir reel" : link.Contains("/p/") ? "Abrir post" : link);
                var chip = new Border { CornerRadius = new CornerRadius(10), Background = BA("#000000", 0x33), Padding = new Thickness(10, 6, 10, 6), Margin = new Thickness(0, 4, 0, 0), Cursor = Cursors.Hand, ToolTip = link };
                var lt = ET("🔗 " + linkTitle, 11.5, "#A5F3FC", FontWeights.SemiBold);
                lt.MaxWidth = 300;
                chip.Child = lt;
                chip.MouseLeftButtonUp += (_, _) => { try { System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(link) { UseShellExecute = true }); } catch { } };
                bubble.Children.Add(chip);
            }
            var mediaKind = msg.At("media_kind").Str();
            var media = msg.At("media_play_url").Str(msg.At("media_url").Str());
            if (mediaKind == "foto" && !string.IsNullOrWhiteSpace(media))
            {
                var image = DataImage(media.StartsWith('/') ? KiraLink.BaseUrl + media : media, 230, false);
                if (image is not null) bubble.Children.Add(new Border { CornerRadius = new CornerRadius(12), ClipToBounds = true, Margin = new Thickness(0, 4, 0, 0), Child = image });
                else bubble.Children.Add(T("📷 Foto", 12, "#E9D5FF", FontWeights.SemiBold));
            }
            else if (mediaKind == "foto") bubble.Children.Add(ET("📷 Foto", 12, "#E9D5FF", FontWeights.SemiBold));
            else if (mediaKind == "video" && !string.IsNullOrWhiteSpace(media))
            {
                var uri = media.StartsWith('/') ? KiraLink.BaseUrl + media : media;
                var ext = System.IO.Path.GetExtension(msg.At("media_file").Str()).ToLowerInvariant();
                if (ext is ".jpg" or ".jpeg" or ".png" or ".webp")
                {
                    var preview = DataImage(uri, 230, false);
                    if (preview is not null) bubble.Children.Add(new Border { CornerRadius = new CornerRadius(12), ClipToBounds = true, Margin = new Thickness(0, 4, 0, 0), Child = preview });
                    bubble.Children.Add(T("Prévia do vídeo (o arquivo completo não veio).", 10.5, "#FBBF24"));
                }
                else
                {
                    var video = new MediaElement { Source = new Uri(uri), LoadedBehavior = MediaState.Manual, UnloadedBehavior = MediaState.Close, Height = 150, Width = 240, Stretch = Stretch.Uniform, Volume = .9 };
                    var playing = false;
                    var play = MediaButton("▶", "Vídeo", out var label);
                    play.MouseLeftButtonUp += (_, _) =>
                    {
                        if (playing) { video.Stop(); playing = false; label.Text = "▶"; return; }
                        video.Position = TimeSpan.Zero; video.Play(); playing = true; label.Text = "■";
                    };
                    video.MediaEnded += (_, _) => { playing = false; label.Text = "▶"; };
                    video.MediaFailed += (_, _) => { playing = false; label.Text = "!"; play.ToolTip = "Vídeo indisponível"; };
                    bubble.Add(new Border { CornerRadius = new CornerRadius(12), ClipToBounds = true, Background = B("#000000"), Margin = new Thickness(0, 4, 0, 4), Child = video }, play);
                }
            }
            else if (mediaKind == "video") bubble.Children.Add(ET("🎬 Vídeo", 12, "#E9D5FF", FontWeights.SemiBold));
            var audio = msg.At("audio_play_url").Str(msg.At("audio_url").Str());
            Uri? audioUri = null;
            if (Uri.TryCreate(audio, UriKind.Absolute, out var absolute)) audioUri = absolute;
            else if (audio.StartsWith('/')) Uri.TryCreate(KiraLink.BaseUrl + audio, UriKind.Absolute, out audioUri);
            if (!string.IsNullOrWhiteSpace(audio) && audioUri is not null)
            {
                var player = new MediaElement { Source = audioUri, LoadedBehavior = MediaState.Manual, UnloadedBehavior = MediaState.Close, Width = 0, Height = 0, Volume = 1.0 };
                var playing = false;
                var play = MediaButton("▶", "Mensagem de voz", out var label);
                play.MouseLeftButtonUp += (_, _) =>
                {
                    if (playing) { player.Stop(); playing = false; label.Text = "▶"; return; }
                    player.Position = TimeSpan.Zero; player.Play(); playing = true; label.Text = "■";
                };
                player.MediaEnded += (_, _) => { playing = false; label.Text = "▶"; };
                player.MediaFailed += (_, _) => { playing = false; label.Text = "!"; play.ToolTip = "Áudio indisponível"; };
                bubble.Add(play, player);
            }
            else if (mediaKind == "audio" || msg.At("type").Str().Contains("audio", StringComparison.OrdinalIgnoreCase) || msg.At("type").Str().Contains("voice", StringComparison.OrdinalIgnoreCase))
                bubble.Children.Add(T("🎤 Áudio — o Instagram não entregou o arquivo.", 11, "#FBBF24"));
            if (bubble.Children.Count == 0) bubble.Children.Add(T(deleted ? "(conteúdo não guardado)" : "Mensagem", 12, "#C4B5FD"));

            var meta = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 4, 0, 0) };
            if (deleted) meta.Children.Add(new Border { CornerRadius = new CornerRadius(6), Background = BA("#F59E0B", 0x33), BorderBrush = BA("#FBBF24", 0x88), BorderThickness = new Thickness(1), Padding = new Thickness(6, 0, 6, 1), Margin = new Thickness(0, 0, 6, 0), Child = T("apagada · cópia da Kira", 9.5, "#FDE68A", FontWeights.SemiBold) });
            var ts = msg.At("timestamp").Num();
            meta.Children.Add(T(ts > 0 ? DateTimeOffset.FromUnixTimeSeconds((long)ts).ToLocalTime().ToString("HH:mm") : "", 9.5, mine ? "#F5E8FF" : "#8F86B8", opacity: .85));
            bubble.Children.Add(meta);

            var shape = new Border
            {
                Child = bubble, MaxWidth = 380, Padding = new Thickness(12, 8, 12, 7),
                Margin = new Thickness(mine ? 60 : 0, sameAuthor ? 2 : 8, mine ? 0 : 60, 0),
                HorizontalAlignment = mine ? HorizontalAlignment.Right : HorizontalAlignment.Left,
                CornerRadius = mine ? new CornerRadius(18, 18, 4, 18) : new CornerRadius(18, 18, 18, 4),
                Background = mine ? new LinearGradientBrush(C("#8B5CF6"), C("#DB2777"), 20) : (Brush)BA("#2A2145", 0xE6),
                BorderBrush = deleted ? BA("#FBBF24", 0xAA) : null, BorderThickness = new Thickness(deleted ? 1.2 : 0),
            };
            if (deleted && !mine) shape.Background = BA("#3A2A12", 0xE6);
            return shape;
        }
        UIElement? DaySeparator(JsonElement? msg)
        {
            var ts = msg.At("timestamp").Num();
            var day = ts > 0 ? DateTimeOffset.FromUnixTimeSeconds((long)ts).ToLocalTime().Date : DateTime.MinValue;
            var key = day.ToString("yyyyMMdd");
            if (key == lastDay) return null;
            lastDay = key;
            var label = day == DateTime.Today ? "Hoje" : day == DateTime.Today.AddDays(-1) ? "Ontem" : day.ToString("dd 'de' MMMM", new System.Globalization.CultureInfo("pt-BR"));
            return new Border { HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 12, 0, 4), CornerRadius = new CornerRadius(10), Padding = new Thickness(10, 2, 10, 3), Background = BA("#FFFFFF", 0x10), Child = T(label, 10.5, "#C4B5FD", FontWeights.SemiBold) };
        }
        void Render(int from, int to, bool prepend)
        {
            var rendered = new List<UIElement>();
            var saveDay = lastDay;
            if (prepend) lastDay = "";
            for (var i = from; i < to; i++)
            {
                var msg = (JsonElement?)messages[i];
                if (DaySeparator(msg) is { } sepEl) rendered.Add(sepEl);
                rendered.Add(Bubble(msg, i > from ? (JsonElement?)messages[i - 1] : null));
            }
            if (prepend) { lastDay = saveDay; for (var k = rendered.Count - 1; k >= 0; k--) feed.Children.Insert(0, rendered[k]); }
            else foreach (var e in rendered) feed.Children.Add(e);
        }
        Render(visibleStart, messages.Count, false);
        if (messages.Count == 0) feed.Children.Add(Note("Sem mensagens nos últimos 3 dias."));
        var scroll = Scroll(feed);
        scroll.Margin = new Thickness(0, 0, 6, 6);
        scroll.Loaded += (_, _) => scroll.ScrollToEnd();
        if (visibleStart > 0)
        {
            var loadOlder = Pill($"Carregar anteriores ({visibleStart})", "#C4B5FD", false);
            loadOlder.HorizontalAlignment = HorizontalAlignment.Center;
            loadOlder.Margin = new Thickness(0, 8, 0, 0);
            DockPanel.SetDock(loadOlder, Dock.Top);
            loadOlder.MouseLeftButtonUp += (_, _) =>
            {
                var next = Math.Max(0, visibleStart - pageSize);
                Render(next, visibleStart, true);
                visibleStart = next;
                if (visibleStart == 0) root.Children.Remove(loadOlder);
                else ((TextBlock)loadOlder.Child).Text = $"Carregar anteriores ({visibleStart})";
            };
            root.Children.Add(loadOlder);
        }
        root.Children.Add(scroll);
        return root;
    }

    static Border MediaButton(string icon, string caption, out TextBlock label)
    {
        var row = new StackPanel { Orientation = Orientation.Horizontal };
        label = T(icon, 12, "#FFFFFF", FontWeights.Bold);
        label.HorizontalAlignment = HorizontalAlignment.Center;
        var circle = new Border { Width = 30, Height = 30, CornerRadius = new CornerRadius(15), Background = BA("#FFFFFF", 0x2A), Child = label };
        var wave = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(10, 0, 10, 0) };
        foreach (var h in new[] { 6, 12, 18, 10, 16, 8, 14, 20, 12, 7, 15, 9, 13, 6 })
            wave.Children.Add(new Border { Width = 3, Height = h, CornerRadius = new CornerRadius(1.5), Margin = new Thickness(1.5, 0, 1.5, 0), Background = BA("#FFFFFF", 0x99) });
        row.Add(circle, wave, T(caption, 11, "#F5E8FF"));
        return new Border { Child = row, Cursor = Cursors.Hand, Margin = new Thickness(0, 4, 0, 0), Padding = new Thickness(2), Background = Brushes.Transparent };
    }

    /// <summary>KiraWpf.exe --render-direct-previews &lt;pasta&gt;: salva PNGs dos 4 estilos da tela vazia + uma conversa de exemplo.</summary>
    public static void RenderDirectPreviews(string dir)
    {
        System.IO.Directory.CreateDirectory(dir);
        var names = new[] { "1-halo", "2-dupla", "3-cartao", "4-minimal" };
        var sample = JsonDocument.Parse("""
        {"threads":[
         {"id":"a","name":"Dixon 🦊","participants":[{"id":"1","username":"dixon","full_name":"Dixon 🦊"}],"messages":[]},
         {"id":"b","name":"Anikki Jane🖤","participants":[{"id":"2","username":"anikki","full_name":"Anikki Jane🖤"}],"messages":[]},
         {"id":"c","name":"Vitor, braga, Brito 🇧🇷 e outras 6","participants":[{"id":"3"},{"id":"4"}],"messages":[]},
         {"id":"d","name":"ᚾᛁᛖᛚ ✨","participants":[{"id":"5","username":"niel"}],"messages":[]}
        ]}
        """).RootElement;
        var now = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        var convo = JsonDocument.Parse($$"""
        {"id":"a","name":"Dixon 🦊","participants":[{"id":"1","username":"dixon","full_name":"Dixon 🦊"}],"messages":[
         {"id":"1","from":"1","mine":false,"text":"oii, viu o reel que te mandei? 😂🔥","timestamp":{{now - 4000}}},
         {"id":"2","from":"1","mine":false,"text":"","link":"https://www.instagram.com/reel/x/","timestamp":{{now - 3990}}},
         {"id":"3","from":"me","mine":true,"text":"vi sim kkkk muito bom 🤣","timestamp":{{now - 3000}}},
         {"id":"4","from":"1","mine":false,"text":"vou te mandar outra coisa","deleted":true,"timestamp":{{now - 2000}}},
         {"id":"5","from":"1","mine":false,"media_kind":"audio","audio_url":"https://example.invalid/a.mp3","timestamp":{{now - 1500}}},
         {"id":"6","from":"me","mine":true,"text":"depois eu escuto 👍","timestamp":{{now - 1000}}}
        ]}
        """).RootElement;
        for (var i = 0; i < 4; i++)
        {
            DirectEmptyStyle = i;
            Save(DirectView(sample), System.IO.Path.Combine(dir, names[i] + ".png"));
        }
        DirectEmptyStyle = 0;
        var view = (Border)DirectView(sample);
        var layout = (Grid)view.Child;
        ((Border)layout.Children[1]).Child = DirectConversation(convo);
        Save(view, System.IO.Path.Combine(dir, "5-conversa.png"));

        static void Save(FrameworkElement el, string file)
        {
            var host = new Border { Background = new LinearGradientBrush(C("#0B0818"), C("#1A0F33"), 45), Padding = new Thickness(18), Child = el, Width = 1000 };
            host.Measure(new Size(1000, 2000));
            host.Arrange(new Rect(host.DesiredSize));
            host.UpdateLayout();
            System.Windows.Threading.Dispatcher.CurrentDispatcher.Invoke(() => { }, System.Windows.Threading.DispatcherPriority.ApplicationIdle);
            var rtb = new RenderTargetBitmap((int)host.ActualWidth, (int)host.ActualHeight, 96, 96, PixelFormats.Pbgra32);
            rtb.Render(host);
            var enc = new PngBitmapEncoder();
            enc.Frames.Add(BitmapFrame.Create(rtb));
            using var fs = System.IO.File.Create(file);
            enc.Save(fs);
        }
    }
}
