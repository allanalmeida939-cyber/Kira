using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Media.Imaging;
using Microsoft.Web.WebView2.Core;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// 2026-11-26: player de música/vídeo da própria WPF. Antes tudo ia para a janela web escondida, que não tocava nada.
/// Um cartão arrastável na tela: com o vídeo (16:9) ou compacto (capa, nome e botões). Toca pelo interface/wpf-player.html
/// (YouTube → só o áudio do YouTube → outra versão/SoundCloud). Fila própria; a voz da Kira chega por /api/wpf/music/poll.
/// </summary>
public static class KiraPlayer
{
    public sealed record Track(string VideoId, string Title, string Channel, string Thumbnail, double Duration);

    public static readonly List<Track> Queue = new();
    public static int Index { get; private set; } = -1;
    public static Track? Current => Index >= 0 && Index < Queue.Count ? Queue[Index] : null;
    public static double Position { get; private set; }
    public static double Length { get; private set; }
    public static bool Playing { get; private set; }
    public static string Source { get; private set; } = "";
    public static string Error { get; private set; } = "";
    // 2026-11-29: volume guardado entre aberturas; começa em 55 = 30% do som (70 linear era quase o máximo e o YouTube ficava alto demais)
    public static int Volume { get; private set; } = LoadVolume();
    static readonly string VolFile = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "player-volume.txt");
    static int LoadVolume() { try { return Math.Clamp(int.Parse(System.IO.File.ReadAllText(System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "player-volume.txt")).Trim()), 0, 100); } catch (Exception) { return 55; } }
    /// <summary>Volume que vai para o player: curva (o ouvido percebe o volume assim); 50 no controle = 25% do som.</summary>
    static int Effective => (int)Math.Round((_ducked ? Volume * DuckLevel / 100.0 : Volume) * (_ducked ? Volume * DuckLevel / 100.0 : Volume) / 100.0);

    // 2026-11-29: "Abaixar quando a Kira fala" (Ajustes > Áudio > Música e vídeos) agora vale no player de verdade
    public static bool DuckOn { get; private set; } = LoadSetting("duck-on", 1) == 1;
    public static int DuckLevel { get; private set; } = LoadSetting("duck-level", 30);
    static bool _ducked;
    static int LoadSetting(string name, int fb) { try { return int.Parse(System.IO.File.ReadAllText(System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "player-" + name + ".txt")).Trim()); } catch (Exception) { return fb; } }
    static void SaveSetting(string name, int v) { try { var p = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "player-" + name + ".txt"); System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(p)!); System.IO.File.WriteAllText(p, v.ToString()); } catch (Exception) { } }
    public static void SetDuck(bool on) { DuckOn = on; SaveSetting("duck-on", on ? 1 : 0); if (!on) KiraSpeaking(false); }
    public static void SetDuckLevel(int v) { DuckLevel = Math.Clamp(v, 0, 100); SaveSetting("duck-level", DuckLevel); if (_ducked) Run($"window.kp && kp.volume({Effective})"); }
    /// <summary>A tela principal avisa quando a Kira começa/para de falar: abaixa a música e depois volta.</summary>
    public static void KiraSpeaking(bool speaking)
    {
        var want = speaking && DuckOn;
        if (want == _ducked) return;
        _ducked = want;
        if (Current is not null) Run($"window.kp && kp.volume({Effective})");
    }
    static Grid? _volSlider;
    public static bool VideoVisible { get; private set; } = true;
    public static event Action? Changed;

    static Border? _win;  // painel dentro da interface (FloatPanels), não janela
    static Microsoft.Web.WebView2.Wpf.WebView2CompositionControl? _view;
    static bool _pageReady;
    static readonly List<string> _pendingJs = new();
    static Border? _videoHost;
    static TextBlock? _title, _sub;
    static Border? _cover;
    static System.Windows.Shapes.Path? _playGlyph;
    static Border? _fill;
    static CoreWebView2Environment? _env;
    const string GPlay = "M8 5v14l11-7z", GPause = "M6 5h4v14H6zM14 5h4v14h-4z";

    public static void Init(CoreWebView2Environment env)
    {
        _env = env;
        _ = PollLoop();
    }

    public static Track FromJson(JsonElement? x) => new(
        x.At("videoId").Str(x.At("video_id").Str(x.At("id").Str())),
        x.At("title").Str("Música"),
        x.At("channel").Str(),
        x.At("thumbnail").Str(x.At("videoId").Str() is { Length: > 0 } v ? $"https://i.ytimg.com/vi/{v}/mqdefault.jpg" : ""),
        x.At("durationSeconds").Num(0));

    public static void PlayQueue(IEnumerable<Track> items, int index = 0, bool? video = null)
    {
        var list = items.Where(t => t.VideoId.Length > 0).ToList();
        if (list.Count == 0) return;
        Queue.Clear();
        Queue.AddRange(list);
        if (video is bool v) VideoVisible = v;
        Load(Math.Clamp(index, 0, list.Count - 1));
    }

    public static void Play(Track t, bool? video = null) => PlayQueue(new[] { t }, 0, video);

    public static void Enqueue(Track t)
    {
        if (Current is null) { Play(t); return; }
        Queue.Add(t);
        Changed?.Invoke();
    }

    static void Load(int i)
    {
        Index = i;
        Position = 0;
        Length = Current?.Duration ?? 0;
        Error = "";
        Source = "carregando";
        EnsureWindow();
        Open(0);
        Refresh();
    }

    /// <summary>
    /// Vídeo: a própria página do YouTube (o vídeo embutido dá erro 150 para qualquer vídeo desde 2026-11), mostrando só
    /// o vídeo. Só o áudio (ou o YouTube não tocou): a página da Kira, que toca o áudio do YouTube ou outra fonte.
    /// </summary>
    static void Open(double start, bool forceAudio = false)
    {
        var t = Current;
        if (t is null) return;
        _pageReady = false;
        _pendingJs.Clear();
        _trackAudioOnly = forceAudio;
        Layout();
        // 2026-12-18: abre sempre a página com vídeo (escondida = 1 px) para mostrar/esconder o vídeo sem recarregar o áudio
        if (!forceAudio)
        {
            _mode = "video";
            Navigate($"https://www.youtube.com/watch?v={Uri.EscapeDataString(t.VideoId)}" + (start > 1 ? $"&t={(int)start}s" : ""));
            return;
        }
        _mode = "audio";
        var js = JsonSerializer.Serialize(new { videoId = t.VideoId, title = t.Title, channel = t.Channel, thumbnail = t.Thumbnail, durationSeconds = t.Duration, audioOnly = true, start });
        _pendingJs.Add($"window.kp && kp.load({js})");
        Navigate(KiraLink.BaseUrl + "/wpf-player");
    }

    static string _mode = "audio";
    static bool _trackAudioOnly;
    static string? _navPending;

    static void Navigate(string url)
    {
        if (_view?.CoreWebView2 is null) { _navPending = url; return; }
        _view.CoreWebView2.Navigate(url);
    }

    public static void Toggle() { Run("window.kp && kp.toggle()"); Playing = !Playing; Refresh(); }
    public static void Pause() => Run("window.kp && kp.pause()");
    public static void Resume() => Run("window.kp && kp.play()");
    public static void Next() { if (Index + 1 < Queue.Count) Load(Index + 1); }
    public static void Previous() { if (Position > 5 || Index == 0) Seek(0); else if (Index > 0) Load(Index - 1); }
    public static void Seek(double s) => Run($"window.kp && kp.seek({s.ToString(System.Globalization.CultureInfo.InvariantCulture)})");
    public static void SetVolume(int v) => SetVolume(v, true);
    /// <summary>Ajustes > Áudio > Música e vídeos (sem mexer no controle do cartão do player, que é redesenhado).</summary>
    public static void SetVolumeFromSettings(int v) => SetVolume(v, true);
    static void SetVolume(int v, bool moveSlider)
    {
        Volume = Math.Clamp(v, 0, 100);
        Run($"window.kp && kp.volume({Effective})");
        try { System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(VolFile)!); System.IO.File.WriteAllText(VolFile, Volume.ToString()); } catch (Exception) { }
        if (moveSlider && _volHost is not null) { _volHost.Child = _volSlider = VolumeSlider(); }
    }
    static Border? _volHost;
    static Grid VolumeSlider() => Slider(Volume / 100.0, "#EC4899", "%", v => SetVolume((int)Math.Round(v * 100), false), 150);

    public static void Stop()
    {
        Run("window.kp && kp.stop()");
        Queue.Clear();
        Index = -1;
        Playing = false;
        Position = Length = 0;
        if (_win is not null) FloatPanels.Close(_win);
        Changed?.Invoke();
    }

    public static void SetVideo(bool show)
    {
        var changed = VideoVisible != show;
        VideoVisible = show;
        // 2026-12-18: só mostra/esconde (o WebView2 fica com 1 px e continua tocando no mesmo ponto). Antes reabria a
        // página aqui (Open), o que pausava e recarregava a música a cada clique.
        if (changed) Layout();
    }

    static void Run(string js)
    {
        if (_view?.CoreWebView2 is null || !_pageReady) { _pendingJs.Add(js); return; }
        _ = _view.CoreWebView2.ExecuteScriptAsync(js);
    }

    static void EnsureWindow()
    {
        if (_win is not null)
        {
            FloatPanels.Show(_win, _win, -24, -24, "music-player", snap: true);
            Layout();
            return;
        }
        _view = new Microsoft.Web.WebView2.Wpf.WebView2CompositionControl { DefaultBackgroundColor = System.Drawing.Color.Black };
        _videoHost = new Border { Child = _view, CornerRadius = new CornerRadius(12, 12, 0, 0), ClipToBounds = true, Background = Brushes.Black };

        _cover = new Border { Width = 46, Height = 46, CornerRadius = new CornerRadius(8), Background = new LinearGradientBrush(C("#EC4899"), C("#7C3AED"), 45) };
        _title = T("", 13, "#FFFFFF", FontWeights.SemiBold);
        _title.TextTrimming = TextTrimming.CharacterEllipsis;
        _sub = T("", 11, "#A597C4");
        _sub.TextTrimming = TextTrimming.CharacterEllipsis;
        var txt = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(10, 0, 8, 0) };
        txt.Children.Add(_title);
        txt.Children.Add(_sub);

        _playGlyph = new System.Windows.Shapes.Path { Data = Geometry.Parse(GPlay), Fill = Brushes.White, Width = 14, Height = 14, Stretch = Stretch.Uniform };
        Border Btn(FrameworkElement g, Action a, bool big = false, string tip = "")
        {
            g.HorizontalAlignment = HorizontalAlignment.Center;
            g.VerticalAlignment = VerticalAlignment.Center;
            var b = new Border { Width = big ? 38 : 30, Height = big ? 38 : 30, CornerRadius = new CornerRadius(19), Margin = new Thickness(3, 0, 3, 0), Cursor = Cursors.Hand, Child = g, ToolTip = tip.Length > 0 ? tip : null,
                Background = big ? new LinearGradientBrush(C("#EC4899"), C("#DB2777"), 90) : BA("#FFFFFF", 0x10) };
            b.MouseLeftButtonDown += (_, e) => e.Handled = true; // não arrasta a janela
            b.MouseLeftButtonUp += (_, e) => { e.Handled = true; a(); };
            return b;
        }
        System.Windows.Shapes.Path P(string d, double size = 12) => new() { Data = Geometry.Parse(d), Fill = B("#E9E3FF"), Width = size, Height = size, Stretch = Stretch.Uniform };
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
        buttons.Children.Add(Btn(P("M6 5h2v14H6zM20 5v14L9 12z"), Previous, tip: "Anterior"));
        buttons.Children.Add(Btn(_playGlyph, Toggle, true, "Tocar / pausar"));
        buttons.Children.Add(Btn(P("M16 5h2v14h-2zM4 5v14l11-7z"), Next, tip: "Próxima"));
        buttons.Children.Add(Btn(P("M3 6h14v12H3zM17 10l4-3v10l-4-3z", 13), () => SetVideo(!VideoVisible), tip: "Mostrar / esconder o vídeo"));
        buttons.Children.Add(Btn(StrokeX(P("M6 6l12 12M18 6L6 18", 10)), Stop, tip: "Parar e fechar"));

        var row = new DockPanel { Margin = new Thickness(10, 8, 10, 4) };
        DockPanel.SetDock(_cover, Dock.Left);
        DockPanel.SetDock(buttons, Dock.Right);
        row.Children.Add(_cover);
        row.Children.Add(buttons);
        row.Children.Add(txt);

        var track = new Grid { Height = 4, Margin = new Thickness(12, 2, 12, 9), Cursor = Cursors.Hand, Background = Brushes.Transparent };
        track.Children.Add(new Border { CornerRadius = new CornerRadius(2), Background = BA("#FFFFFF", 0x22) });
        _fill = new Border { CornerRadius = new CornerRadius(2), HorizontalAlignment = HorizontalAlignment.Left, Width = 0, Background = new LinearGradientBrush(C("#EC4899"), C("#22D3EE"), 0) };
        track.Children.Add(_fill);
        track.MouseLeftButtonDown += (_, e) => { e.Handled = true; if (Length > 0) Seek(Length * e.GetPosition(track).X / Math.Max(1, track.ActualWidth)); };

        // 2026-11-29: volume da Kira no próprio cartão (o do YouTube, dentro do vídeo, perdia o mouse e seguia o cursor)
        var spk = new System.Windows.Shapes.Path { Data = Geometry.Parse("M3 9v6h4l5 5V4L7 9H3zm13.5 3A4.5 4.5 0 0 0 14 8v8a4.5 4.5 0 0 0 2.5-4z"), Fill = B("#E9E3FF"), Width = 14, Height = 14, Stretch = Stretch.Uniform, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 8, 0) };
        var lastVol = Volume > 0 ? Volume : 40;
        var mute = new Border { Child = spk, Cursor = Cursors.Hand, Background = Brushes.Transparent, ToolTip = "Sem som / com som" };
        mute.MouseLeftButtonDown += (_, e) => e.Handled = true;
        mute.MouseLeftButtonUp += (_, e) => { e.Handled = true; if (Volume > 0) { lastVol = Volume; SetVolume(0); } else SetVolume(lastVol); };
        _volHost = new Border { Child = _volSlider = VolumeSlider() };
        var volRow = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(14, 0, 12, 2) };
        volRow.Children.Add(mute);
        volRow.Children.Add(_volHost);
        var bar = new StackPanel { Background = Brushes.Transparent };
        bar.Children.Add(row);
        bar.Children.Add(track);
        bar.Children.Add(volRow);
        var col = new DockPanel();
        DockPanel.SetDock(bar, Dock.Bottom);
        col.Children.Add(bar);
        col.Children.Add(_videoHost);

        var shell = new Border { Child = col, CornerRadius = new CornerRadius(14), Background = B("#0D0A18"), BorderBrush = BA("#EC4899", 0x66), BorderThickness = new Thickness(1.2), Margin = new Thickness(12),
            Effect = new DropShadowEffect { BlurRadius = 24, ShadowDepth = 4, Opacity = 0.55, Color = C("#EC4899") } };
        shell.Width = 504;
        _win = shell;
        // 2026-12-18: arrasta só pela faixa de cima (capa + título); solta perto de um canto/borda = encaixa e a posição fica salva.
        // O vídeo e o volume não arrastam mais o cartão.
        row.Background = Brushes.Transparent;
        _cover.Cursor = Cursors.SizeAll;
        txt.Cursor = Cursors.SizeAll;
        _cover.ToolTip = "Segure aqui para mover o player";
        FloatPanels.Show(shell, row, -24, -24, "music-player", snap: true);
        Layout();
        _ = InitView();
    }

    static FrameworkElement StrokeX(System.Windows.Shapes.Path p)
    {
        p.Fill = null;
        p.Stroke = B("#FDA4AF");
        p.StrokeThickness = 2.2;
        return p;
    }

    static async Task InitView()
    {
        if (_view is null || _env is null) return;
        try
        {
            await _view.EnsureCoreWebView2Async(_env);
            var core = _view.CoreWebView2;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.WebMessageReceived += (_, e) => OnMessage(e.WebMessageAsJson);
            await core.AddScriptToExecuteOnDocumentCreatedAsync(YoutubeScript);
            // sem login o YouTube pede "não sou robô": usa os cookies que a Kira já tem do YouTube
            try
            {
                var ck = await Api.Get("/api/wpf/yt-cookies");
                foreach (var c in ck.At("cookies").Items())
                {
                    var x = (JsonElement?)c;
                    var cookie = core.CookieManager.CreateCookie(x.At("name").Str(), x.At("value").Str(), x.At("domain").Str(), x.At("path").Str("/"));
                    cookie.IsSecure = x.At("secure").Bool();
                    cookie.IsHttpOnly = x.At("httpOnly").Bool();
                    var exp = x.At("expires").Num();
                    if (exp > 0) cookie.Expires = DateTimeOffset.FromUnixTimeSeconds((long)exp).UtcDateTime;
                    core.CookieManager.AddOrUpdateCookie(cookie);
                }
            }
            catch (Exception) { }
            if (_navPending is { } url) { _navPending = null; core.Navigate(url); }
        }
        catch (Exception ex) { Error = "Player indisponível: " + ex.Message; Refresh(); }
    }

    // Na página do YouTube: só o vídeo na tela inteira do cartão, e o mesmo controle (kp.*) da página da Kira.
    const string YoutubeScript = """
        (() => {
          if (!/(^|\.)youtube\.com$/.test(location.hostname)) return;
          const send = (m) => { try { chrome.webview.postMessage(m); } catch (e) {} };
          const css = 'html,body{background:#000!important;overflow:hidden!important}' +
            '.ytp-chrome-bottom,.ytp-gradient-bottom,.ytp-volume-panel,ytd-app>*:not(#content),#masthead-container,#secondary,#below,#comments,ytd-popup-container,tp-yt-paper-dialog,.ytp-chrome-top,.ytp-pause-overlay,.ytp-endscreen-content{display:none!important}' +
            '#movie_player,#player-container-outer,#player-container-inner,#player-container,#ytd-player,#container.ytd-player{position:fixed!important;inset:0!important;width:100vw!important;height:100vh!important;max-width:none!important;z-index:99999!important;background:#000}' +
            'video.html5-main-video{width:100vw!important;height:100vh!important;left:0!important;top:0!important;object-fit:contain!important}';
          const addCss = () => { if (document.getElementById('kira-css')) return; const st = document.createElement('style'); st.id = 'kira-css'; st.textContent = css; (document.head || document.documentElement).appendChild(st); };
          const v = () => document.querySelector('video.html5-main-video') || document.querySelector('video');
          let ended = false, started = Date.now(), volume = null;
          window.kp = {
            play: () => v()?.play(), pause: () => v()?.pause(), toggle: () => { const x = v(); if (x) x.paused ? x.play() : x.pause(); },
            stop: () => v()?.pause(), seek: (s) => { const x = v(); if (x) x.currentTime = s; },
            volume: (n) => { volume = n; const x = v(); if (x) x.volume = Math.max(0, Math.min(1, n / 100)); try { const p = document.getElementById('movie_player'); p && p.setVolume && p.setVolume(n); } catch (e) {} },
            load: () => {},
            rate1: () => { const x = v(); if (x) x.playbackRate = 1; try { const p = document.getElementById('movie_player'); p && p.setPlaybackRate && p.setPlaybackRate(1); } catch (e) {} },
          };
          // 2026-12-18: bloqueia os atalhos de velocidade/quadro do YouTube (< > , .) e o clique no vídeo não faz nada estranho
          window.addEventListener('keydown', (e) => { if (['<', '>', ',', '.'].includes(e.key) || ((e.code === 'Comma' || e.code === 'Period') && e.shiftKey)) { e.stopImmediatePropagation(); e.preventDefault(); } }, true);
          try { localStorage.removeItem('yt-player-playback-rate'); sessionStorage.removeItem('yt-player-playback-rate'); } catch (e) {}
          setInterval(() => {
            addCss();
            const x = v();
            const ad = !!document.querySelector('.ad-showing');
            // anúncio: pula quando der e não conta como a música
            if (ad) {
              document.querySelectorAll('[class*="skip"] button, button[class*="skip"], .ytp-skip-ad-button, .ytp-ad-skip-button-modern').forEach((b) => { try { b.click(); } catch (e) {} });
              if (x) { x.muted = true; if (isFinite(x.duration) && x.duration > 0) x.currentTime = Math.max(0, x.duration - 0.1); try { x.playbackRate = 16; } catch (e) {} }
            } else if (x) {
              // 2026-11-29: anúncio pulado pelo botão deixava o vídeo MUDO (e os botões do YouTube estão escondidos): desmuta sempre
              // 2026-12-18: velocidade SEMPRE 1x (o atalho Shift+> do YouTube deixava em 2x sem como voltar)
              if (x.playbackRate !== 1) { x.playbackRate = 1; try { const p = document.getElementById('movie_player'); p && p.setPlaybackRate && p.setPlaybackRate(1); } catch (e) {} }
              if (x.muted && volume !== 0) { x.muted = false; try { const p = document.getElementById('movie_player'); p && p.unMute && p.unMute(); } catch (e) {} }
            }
            if (x && volume != null) x.volume = Math.max(0, Math.min(1, volume / 100));
            if (x && x.paused && !ad && x.currentTime < 1 && Date.now() - started < 15000) x.play().catch(() => {});
            if (x && !ad) send({ type: 'state', mode: 'video', pos: x.currentTime || 0, dur: isFinite(x.duration) ? x.duration : 0, playing: !x.paused });
            if (x && !ad && x.ended && !ended) { ended = true; send({ type: 'ended' }); }
            const err = document.querySelector('.ytp-error, yt-playability-error-supported-renderers');
            if (err && err.offsetParent !== null && (err.innerText || '').trim().length > 3 && Date.now() - started > 3000) { send({ type: 'video_error' }); started = Date.now() + 1e9; }
          }, 500);
          send({ type: 'ready', page: 'youtube' });
        })();
        """;

    static void OnMessage(string json)
    {
        try
        {
            using var doc = JsonDocument.Parse(json);
            var r = (JsonElement?)doc.RootElement.Clone();
            switch (r.At("type").Str())
            {
                case "video_error":
                    // vídeo não toca nem no site: só o áudio (outra fonte se preciso)
                    if (_mode == "video") { Source = "buscando"; Open(Position, forceAudio: true); }
                    break;
                case "ready":
                    _pageReady = true;
                    _ = _view!.CoreWebView2.ExecuteScriptAsync($"kp.volume({Effective})");
                    foreach (var js in _pendingJs.ToList()) _ = _view.CoreWebView2.ExecuteScriptAsync(js);
                    _pendingJs.Clear();
                    break;
                case "state":
                    if (r.At("mode").Str() == "video") Source = "youtube";
                    Position = r.At("pos").Num();
                    var d = r.At("dur").Num();
                    if (d > 0) Length = d;
                    Playing = r.At("playing").Bool();
                    break;
                case "source":
                    Source = r.At("source").Str();
                    if (Source is "youtube_audio" or "soundcloud" or "youtube_alt" or "outra_fonte") { _trackAudioOnly = true; Layout(); } // só áudio nesta faixa: cartão compacto
                    break;
                case "ended":
                    if (Index + 1 < Queue.Count) Load(Index + 1); else { Playing = false; }
                    break;
                case "error":
                    Error = r.At("error").Str();
                    if (Index + 1 < Queue.Count) Load(Index + 1);
                    break;
            }
            Refresh();
        }
        catch (JsonException) { }
    }

    static void Layout()
    {
        if (_videoHost is null || _win is null) return;
        // escondido o vídeo continua tocando (o WebView2 fica com 1 px)
        var show = VideoVisible && !_trackAudioOnly && _mode == "video";
        _videoHost.Height = show ? 270 : 1;
        _videoHost.Opacity = show ? 1 : 0;
        _win.Width = show ? 504 : 444;
    }

    static void Refresh()
    {
        Changed?.Invoke();
        if (_title is null) return;
        var t = Current;
        _title.Text = t?.Title ?? "Nada tocando";
        _sub!.Text = Error.Length > 0 ? Error : Source == "buscando" ? "Procurando outra fonte…" : t?.Channel ?? "";
        _playGlyph!.Data = Geometry.Parse(Playing ? GPause : GPlay);
        _fill!.Width = Length > 0 ? Math.Clamp(Position / Length, 0, 1) * Math.Max(0, (_win?.ActualWidth ?? 480) - 48) : 0;
        if (t is not null && _cover!.Tag as string != t.Thumbnail && Uri.TryCreate(t.Thumbnail, UriKind.Absolute, out var u))
        {
            try { var b = new BitmapImage(); b.BeginInit(); b.UriSource = u; b.DecodePixelWidth = 120; b.EndInit(); _cover.Background = new ImageBrush(b) { Stretch = Stretch.UniformToFill }; _cover.Tag = t.Thumbnail; } catch (Exception) { }
        }
    }

    /// <summary>Diz ao servidor o que está tocando e executa os pedidos da voz/Vitrine.</summary>
    static async Task PollLoop()
    {
        while (true)
        {
            try
            {
                var t = Current;
                var state = new
                {
                    playing = Playing, position = Position, duration = Length, source = Source, volume = Volume, state = t is null ? "idle" : Playing ? "playing" : "paused",
                    track = t is null ? null : new { videoId = t.VideoId, title = t.Title, channel = t.Channel, thumbnail = t.Thumbnail },
                };
                var r = await Api.Send("/api/wpf/music/poll", new { state });
                foreach (var c in r.At("data", "commands").Items())
                    Exec((JsonElement?)c);
            }
            catch (Exception) { }
            await Task.Delay(700);
        }
    }

    static void Exec(JsonElement? c)
    {
        var cmd = c.At("command").Str();
        var v = c.At("value");
        switch (cmd)
        {
            case "play_item": Play(FromJson(v)); break;
            case "play_queue": PlayQueue(v.At("items").Items().Select(i => FromJson(i)), (int)v.At("index").Num()); break;
            case "play_pause": Toggle(); break;
            case "play": Resume(); break;
            case "pause": Pause(); break;
            case "next": Next(); break;
            case "previous": Previous(); break;
            case "stop": case "close": Stop(); break;
            case "set_volume": SetVolume((int)v.Num(Volume)); break;
            case "volume_up": SetVolume(Volume + 10); break;
            case "volume_down": SetVolume(Volume - 10); break;
            case "fullscreen": case "restore": SetVideo(true); break;
            case "minimize": case "exit_fullscreen": SetVideo(false); break;
        }
    }
}
