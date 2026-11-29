using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>Avisos, Estudos e Configurações com os dados de verdade (2026-11-21). Cada mudança grava na hora.</summary>
public static partial class Views
{
    /// <summary>Configurações lidas ao abrir a janela (/api/ui/settings e /api/quickbar/config).</summary>
    public static JsonElement? Settings, QbCfg;

    /// <summary>Ambiente do WebView2 da interface (para as páginas web embutidas).</summary>
    public static Microsoft.Web.WebView2.Core.CoreWebView2Environment? WebEnv;

    /// <summary>
    /// Aba Aparência: a seção ORIGINAL da Kira (mesmas opções e prévias desenhadas pelo código dela). A escolha é
    /// aplicada na Kira de verdade.
    /// </summary>
    static FrameworkElement AparenciaLive()
    {
        var view = new Microsoft.Web.WebView2.Wpf.WebView2CompositionControl();
        view.Loaded += async (_, _) =>
        {
            if (view.CoreWebView2 is not null || WebEnv is null) return;
            view.DefaultBackgroundColor = System.Drawing.Color.Transparent;
            await view.EnsureCoreWebView2Async(WebEnv);
            view.CoreWebView2.Settings.AreDefaultContextMenusEnabled = false;
            var synced = false;
            view.CoreWebView2.NavigationCompleted += async (_, _) =>
            {
                if (synced) return;
                synced = true;
                var cur = await Api.Get("/api/wpf/appearance");
                if (cur.At("prefs") is JsonElement prefs)
                    _ = view.CoreWebView2.ExecuteScriptAsync($"window.kiraPrefs && kiraPrefs({prefs.GetRawText()})");
            };
            view.CoreWebView2.WebMessageReceived += (_, e) =>
            {
                try
                {
                    using var doc = JsonDocument.Parse(e.TryGetWebMessageAsString() ?? "{}");
                    if (doc.RootElement.TryGetProperty("customAccent", out var ca) && ca.ValueKind == JsonValueKind.String && Application.Current.MainWindow is MainWindow mw0)
                    {
                        MainWindow.SaveCustomAccent(ca.GetString() ?? "");
                        _ = mw0.ApplyAccent(ca.GetString() ?? "roxo");
                    }
                    if (doc.RootElement.TryGetProperty("appearance", out var a))
                    {
                        _ = Api.Send("/api/wpf/appearance", new { patch = JsonSerializer.Deserialize<Dictionary<string, object>>(a.GetRawText()) });
                        if (Application.Current.MainWindow is MainWindow mwLook && (a.TryGetProperty("orb", out JsonElement _) || a.TryGetProperty("bg", out JsonElement _) || a.TryGetProperty("ui", out JsonElement _)))
                            _ = mwLook.ApplyLookAsync(a.GetRawText(), a.TryGetProperty("bg", out JsonElement _));
                        if (a.TryGetProperty("accent", out var acc) && acc.ValueKind == JsonValueKind.String && Application.Current.MainWindow is MainWindow mw)
                        {
                            MainWindow.SaveCustomAccent("");  // escolheu uma das cores prontas
                            _ = mw.ApplyAccent(acc.GetString() ?? "roxo");
                        }
                    }
                }
                catch (Exception)
                {
                }
            };
            view.CoreWebView2.Navigate(KiraLink.BaseUrl + "/wpf-appearance");
        };
        return view;
    }

    // 2026-11-26: depois de salvar, relê as configurações (a aba reaberta mostrava a cópia velha da abertura da Kira)
    static void SaveSettings(object patch) => _ = SaveAndReload(patch);
    static async Task SaveAndReload(object patch)
    {
        await Api.Send("/api/ui/settings", patch, "PUT");
        if ((await Api.Get("/api/ui/settings")).At("settings") is JsonElement fresh) Settings = fresh;
    }
    static void SaveQb(object patch) => _ = Api.Send("/api/quickbar/config", patch);

    static int Index(string value, params string[] options) => Math.Max(0, Array.IndexOf(options, value));

    /// <summary>Chips de escolha única que gravam o valor escolhido.</summary>
    static WrapPanel ChipsSave(string accent, string[] values, string[] labels, string current, Action<string> save)
    {
        var w = Chips(accent, Index(current, values), labels);
        for (var i = 0; i < w.Children.Count; i++)
        {
            var v = values[i];
            ((UIElement)w.Children[i]).MouseLeftButtonUp += (_, _) => save(v);
        }
        return w;
    }

    /// <summary>Chips de várias escolhas que gravam a lista marcada.</summary>
    static WrapPanel ChipsMultiSave(string accent, string[] values, string[] labels, ICollection<string> current, Action<List<string>> save)
    {
        var on = new HashSet<string>(current);
        var w = ChipsMulti(accent, values.Select((v, i) => (v, i)).Where(x => on.Contains(x.v)).Select(x => x.i).ToArray(), true, labels);
        for (var i = 0; i < w.Children.Count; i++)
        {
            var v = values[i];
            ((UIElement)w.Children[i]).MouseLeftButtonUp += (_, _) => { if (!on.Remove(v)) on.Add(v); save(values.Where(on.Contains).ToList()); };
        }
        return w;
    }

    // ---------------- Kira ----------------

    static FrameworkElement KiraTabLive()
    {
        var s = Settings;
        var rec = Card("#22D3EE", Ic.Target, "Recursos", "Ligue só o que você usa.", out var a);
        a.Add(Row("Agenda", "Google Agenda, só leitura.", Toggle(s.At("agenda_enabled").Bool(), "#22D3EE", v => SaveSettings(new { agenda_enabled = v }))),
            Row("E-mail", "Gmail recente, só leitura.", Toggle(s.At("email_enabled").Bool(), "#22D3EE", v => SaveSettings(new { email_enabled = v }))),
            Row("Saúde", "Dados que você importou.", Toggle(s.At("health_enabled").Bool(), "#22D3EE", v => SaveSettings(new { health_enabled = v }))));
        var conn = new WrapPanel();
        conn.Add(Pill("Conectar Agenda", "#22D3EE", false, () => _ = Api.Send("/api/google/connect", new { })), Pill("Conectar Gmail", "#22D3EE", false, () => _ = Api.Send("/api/google/connect", new { })));
        a.Children.Add(conn);
        var voz = Card("#FBBF24", Ic.Bell, "Avisos por voz", "Lembretes e alarmes falados.", out var b);
        var quiet = s.At("quiet_hours");
        var start = Field("22:00", 34);
        BoxOf(start).Text = quiet.At("start").Str("22:00");
        var end = Field("07:00", 34);
        BoxOf(end).Text = quiet.At("end").Str("07:00");
        BoxOf(start).LostFocus += (_, _) => SaveSettings(new { quiet_hours = new { start = BoxOf(start).Text } });
        BoxOf(end).LostFocus += (_, _) => SaveSettings(new { quiet_hours = new { end = BoxOf(end).Text } });
        var times = Cols(2, new StackPanel().Also(p => p.Add(Label("Início do silêncio"), start)), new StackPanel().Also(p => p.Add(Label("Fim do silêncio"), end)));
        b.Add(Row("Horário de silêncio", "Os avisos esperam e falam depois.", Toggle(quiet.At("enabled").Bool(), "#FBBF24", v => SaveSettings(new { quiet_hours = new { enabled = v } }))), times,
            Row("Falar lembretes", "Sem isso, só o sininho.", Toggle(s.At("reminders_voice").Bool(true), "#FBBF24", v => SaveSettings(new { reminders_voice = v }))),
            Row("Proatividade", "Oferece lembrete de compromissos.", Toggle(s.At("proactive_offers").Bool(true), "#FBBF24", v => SaveSettings(new { proactive_offers = v }))));
        var brief = Card("#34D399", Ic.Bars, "Briefing e notícias", "O que entra no \"bom dia\".", out var c);
        var secValues = new[] { "clima", "agenda", "noticias", "cotacoes", "historia", "lembretes" };
        var secOn = secValues.Where(k => s.At("briefing_sections", k).Bool()).ToList();
        c.Add(Label("Quantas notícias"), ChipsSave("#34D399", new[] { "3", "4", "6" }, new[] { "3", "4", "6" }, s.At("briefing_news_count").Str("4"), v => SaveSettings(new { briefing_news_count = int.Parse(v) })),
            Label("Seções do briefing"), ChipsMultiSave("#34D399", secValues, new[] { "Clima", "Agenda", "Notícias", "Cotações", "Hoje na história", "Lembretes" }, secOn,
                list => SaveSettings(new { briefing_sections = secValues.ToDictionary(k => k, k => list.Contains(k)) })),
            Label("Temas das notícias"), ChipsMultiSave("#34D399", new[] { "geral", "tecnologia", "games", "esportes", "ciencia", "economia" }, new[] { "Geral", "Tecnologia", "Games", "Esportes", "Ciência", "Economia" },
                s.At("news_topics").Items().Select(x => x.GetString() ?? "").ToList(), list => SaveSettings(new { news_topics = list })));
        var at = Card("#A78BFA", Ic.Strip, "Atalhos", "Valem com a Kira minimizada.", out var g);
        g.Add(Row("Tela", "Liga/desliga a visão.", Pill(s.At("shortcuts", "screen_share").Str("Definir") is { Length: > 0 } x ? x : "Definir", "#A78BFA")),
            Row("Microfone", "Liga ou desliga.", Pill(s.At("shortcuts", "mic").Str("Definir") is { Length: > 0 } y ? y : "Definir", "#A78BFA")),
            Label("Modo do microfone"), ChipsSave("#A78BFA", new[] { "toggle", "hold" }, new[] { "Apertar liga/desliga", "Segurar para falar" }, s.At("shortcuts", "mic_mode").Str("toggle"), v => SaveSettings(new { shortcuts = new { mic_mode = v } })));
        // instalador: versão, procurar atualização e refazer a configuração inicial (trocar chave do Gemini, nome, voz...)
        var inst = Card("#38BDF8", Ic.Gear, "Instalação", "Versão, atualizações e configuração inicial.", out var h);
        var verText = T("Versão: …", 13, "#FFFFFF", FontWeights.SemiBold);
        var updText = T("", 12, "#A99BD6");
        updText.TextWrapping = TextWrapping.Wrap;
        _ = Task.Run(async () =>
        {
            var u = (await Api.Get("/api/update/status")).At("data");
            Application.Current.Dispatcher.Invoke(() => verText.Text = "Versão: " + u.At("versao").Str("?"));
        });
        var instBtns = new WrapPanel();
        instBtns.Add(Pill("Procurar atualização", "#38BDF8", false, async () =>
        {
            updText.Text = "Procurando…";
            var u = (await Api.Get("/api/update/status?check=true")).At("data");
            if (!u.At("disponivel").Bool()) { updText.Text = u.At("erro").Str() is { Length: > 0 } ? "Sem internet agora; tento mais tarde." : "Você já está na versão mais nova."; return; }
            // 2026-11-29: atualiza daqui mesmo (antes só avisava "o aviso aparece no canto" e o aviso demorava até 10 min)
            updText.Text = $"Tem a versão {u.At("nova").Str()}!";
            var go = Pill("Atualizar agora", "#38BDF8", true, async () =>
            {
                updText.Text = "Baixando a atualização…";
                var bar = MainWindow.UpdateBar();
                bar.Visibility = Visibility.Visible;
                h.Children.Insert(h.Children.IndexOf(updText), bar);
                await Api.Send("/api/update/apply", new { });
                for (var i = 0; i < 600; i++)
                {
                    await Task.Delay(1500);
                    var s = (await Api.Get("/api/update/status")).At("data");
                    if (s.At("erro").Str() is { Length: > 0 } err) { updText.Text = "Não deu para atualizar: " + err; return; }
                    if (s.At("progresso").Str() is { Length: > 0 } p) updText.Text = p; bar.Value = s.At("percent").Num();
                }
            });
            go.Margin = new Thickness(0, 8, 0, 0);
            h.Children.Add(go);
        }), Pill("Refazer configuração inicial", "#38BDF8", false, () => { if (Application.Current.MainWindow is MainWindow mw) _ = Onboarding.Reopen(mw.Root); }));
        h.Add(verText, Label("Chave do Gemini, nome, personalidade, voz e rosto ficam na configuração inicial."), instBtns, updText);
        return Staggered(Columns(2, rec, voz, brief, at, inst));
    }

    // ---------------- Personalidade ----------------

    static readonly (string Name, string Color, (string Key, string Label)[] Traits)[] TraitGroups =
    {
        ("Comportamento e temperamento", "#FB7185", new[] { ("grosseria", "Grosseria"), ("brutalidade", "Brutalidade"), ("ignorancia_teatral", "Ignorância teatral"), ("impaciencia", "Impaciência"), ("teimosia", "Teimosia"), ("provocacoes", "Provocações"), ("deboche", "Deboche") }),
        ("Humor", "#FBBF24", new[] { ("sarcasmo", "Sarcasmo"), ("ironia", "Ironia"), ("humor_acido", "Humor ácido"), ("palavroes", "Palavrões"), ("espontaneidade", "Espontaneidade") }),
        ("Afetividade", "#F472B6", new[] { ("carinho", "Carinho"), ("meiguice", "Meiguice"), ("sensibilidade", "Sensibilidade"), ("ciumes_simulados", "Ciúmes simulados"), ("elogios", "Elogios"), ("bajulacao", "Bajulação"), ("intimidade", "Intimidade") }),
        ("Comunicação", "#22D3EE", new[] { ("formalidade", "Formalidade"), ("paciencia", "Paciência"), ("proatividade", "Proatividade"), ("intensidade_intervencoes", "Intensidade das intervenções") }),
    };

    static FrameworkElement PersonalidadeLive()
    {
        var p = Settings.At("personality");
        var pre = Card("#F472B6", Ic.Spark, "Personalidade", "Aplicada imediatamente às respostas reais. Só muda pelos seus controles.", out var a);
        a.Children.Add(ChipsSave("#F472B6", new[] { "padrao", "bruta", "carinhosa", "sarcástica", "profissional", "personalizado" }, new[] { "Padrão", "Bruta", "Carinhosa", "Sarcástica", "Profissional", "Personalizada" },
            p.At("preset").Str("padrao"), v => SaveSettings(new { personality = new { preset = v } })));
        var cards = new List<UIElement>();
        foreach (var (name, color, traits) in TraitGroups)
        {
            var card = Card(color, Ic.Spark, name, null, out var body);
            foreach (var (key, label) in traits)
            {
                var k = key;
                var row = Trait(label, p.At(key).Num(50) / 100.0, color);
                var slider = row.Children.OfType<System.Windows.Controls.Grid>().First();
                // grava quando solta o mouse (não a cada pixel)
                slider.PreviewMouseLeftButtonUp += (_, _) =>
                {
                    var txt = slider.Children.OfType<TextBlock>().FirstOrDefault()?.Text?.TrimEnd('%') ?? "50";
                    if (int.TryParse(txt, out var v)) SaveSettings(new { personality = new Dictionary<string, object> { [k] = v, ["preset"] = "personalizado" } });
                };
                body.Children.Add(row);
            }
            cards.Add(card);
        }
        var s = new StackPanel();
        pre.Margin = new Thickness(0, 0, 0, 14);
        s.Children.Add(pre);
        s.Children.Add(Columns(2, cards.ToArray()));
        Stagger(cards.Prepend(pre).ToArray(), 120, 50);
        return s;
    }

    // ---------------- Barra rápida ----------------

    static FrameworkElement BarraRapidaLive()
    {
        var q = QbCfg;
        const string pc = "#A26BFF";
        var main = Card(pc, Ic.Strip, "Barra rápida", "A faixa fina na borda da tela, com atalhos e um painel que abre pela setinha.", out var a);
        a.Add(Row("Mostrar a barra rápida", "Também pelo ícone perto do relógio.", Toggle(true, pc, v => SaveQb(new { aberta = v }))),
            Row("Abrir junto com a Kira", null, Toggle(q.At("start_with_kira").Bool(), pc, v => SaveQb(new { start_with_kira = v }))),
            Row("Iniciar a Kira com o Windows", null, Toggle(q.At("start_with_windows").Bool(), pc, v => SaveQb(new { start_with_windows = v }))),
            Label("Atalho de teclado para abrir o painel"), ChipsSave(pc, new[] { "", "ctrl+alt+k", "ctrl+space", "win+alt+k", "ctrl+shift+q" }, new[] { "Nenhum", "Ctrl+Alt+K", "Ctrl+Espaço", "Win+Alt+K", "Ctrl+Shift+Q" }, q.At("hotkey").Str(""), v => SaveQb(new { hotkey = v })),
            Label("Aba que abre primeiro"), ChipsSave(pc, new[] { "conversa", "lembretes", "casa", "musica", "whatsapp" }, new[] { "Conversa", "Lembretes", "Casa", "Música", "WhatsApp" }, q.At("first_tab").Str("conversa"), v => SaveQb(new { first_tab = v })));
        var look = Card("#F472B6", Ic.Sun, "Aparência", "Tamanho, cor e o que aparece na faixa.", out var b);
        b.Add(Label("Tamanho"), ChipsSave("#F472B6", new[] { "p", "m", "g" }, new[] { "Pequena", "Média", "Grande" }, q.At("scale").Str("m"), v => SaveQb(new { scale = v })),
            Label("Cor do neon"), ChipsSave("#F472B6", new[] { "#a26bff", "#4fd6ff", "#ff4fd8", "#4fff8a", "#ffb84f", "#ff4f6d" }, new[] { "Roxo", "Azul", "Rosa", "Verde", "Laranja", "Vermelho" }, q.At("neon").Str("#a26bff"), v => SaveQb(new { neon = v })),
            Row("Anel arco-íris nos botões ligados", "Desligado: o anel fica na cor do neon.", Toggle(q.At("rainbow").Bool(true), "#F472B6", v => SaveQb(new { rainbow = v }))),
            Row("Mostrar a raposa", "É por ela que você arrasta a barra.", Toggle(q.At("fox").Bool(true), "#F472B6", v => SaveQb(new { fox = v }))),
            Row("Raposa mostra a voz da Kira", "Verde ouvindo, laranja pensando, azul falando.", Toggle(q.At("show_voice").Bool(true), "#F472B6", v => SaveQb(new { show_voice = v }))),
            Row("Número de lembretes de hoje", "Bolinha vermelha na raposa.", Toggle(q.At("badges").Bool(true), "#F472B6", v => SaveQb(new { badges = v }))),
            Row("Relógio na faixa", null, Toggle(q.At("show_clock").Bool(), "#F472B6", v => SaveQb(new { show_clock = v }))),
            Row("Música tocando na faixa", "Nome da música ao lado da setinha.", Toggle(q.At("show_music").Bool(), "#F472B6", v => SaveQb(new { show_music = v }))));
        var btnValues = new[] { "mic", "screen", "webcam", "music", "mute", "animations", "transcription", "tv", "desktop", "lock", "godseye" };
        var tabValues = new[] { "conversa", "lembretes", "casa", "musica", "whatsapp", "instagram", "janelas", "olho", "ajustes" };
        var btn = Card("#60A5FA", Ic.Target, "Botões e abas", "O que fica na faixa (até 6) e o que aparece no menu do painel.", out var c);
        c.Add(Label("Botões da faixa"), Note("No máximo 6 botões."),
            ChipsMultiSave("#60A5FA", btnValues, new[] { "Microfone", "Compartilhar tela", "Webcam", "Tocar/pausar música", "Mudo do PC", "Animações", "Legenda", "TV da sala", "Área de trabalho", "Bloquear o PC", "Olho de Deus" },
                q.At("buttons").Items().Select(x => x.GetString() ?? "").ToList(), list => SaveQb(new { buttons = list.Take(6).ToList() })),
            Label("Abas do painel"), ChipsMultiSave("#60A5FA", tabValues, new[] { "Conversa", "Lembretes", "Casa", "Música", "WhatsApp", "Instagram", "Janelas", "Olho de Deus", "Ajustes" },
                q.At("tabs").Items().Select(x => x.GetString() ?? "").ToList(), list => SaveQb(new { tabs = list })));
        var pos = Card("#34D399", Ic.Move, "Posição", "Onde a faixa fica. Também dá para segurar a raposa e arrastar.", out var d);
        d.Add(Label("Borda da tela"), ChipsSave("#34D399", new[] { "top", "bottom", "left", "right" }, new[] { "Em cima", "Embaixo", "Esquerda", "Direita" }, q.At("edge").Str("top"), v => SaveQb(new { edge = v })));
        var beh = Card("#FBBF24", Ic.Gear, "Comportamento", "Como a barra abre, fecha e some.", out var e);
        e.Add(Label("Esconder sozinha"), ChipsSave("#FBBF24", new[] { "0", "3", "5", "10" }, new[] { "Nunca", "3 s", "5 s", "10 s" }, q.At("autohide").Str("0"), v => SaveQb(new { autohide = int.Parse(v) })),
            Row("Abrir o painel ao passar o mouse na raposa", "Sem precisar clicar na setinha.", Toggle(q.At("hover_open").Bool(), "#FBBF24", v => SaveQb(new { hover_open = v }))),
            Row("Fechar o painel ao clicar fora", null, Toggle(q.At("close_outside").Bool(), "#FBBF24", v => SaveQb(new { close_outside = v }))),
            Row("Sumir em tela cheia", "Jogo, vídeo ou apresentação em tela cheia.", Toggle(q.At("hide_fullscreen").Bool(true), "#FBBF24", v => SaveQb(new { hide_fullscreen = v }))),
            Row("Ficar por cima da janela da Kira", "Desligado: com a Kira na frente, a barra fica por baixo.", Toggle(q.At("over_kira").Bool(), "#FBBF24", v => SaveQb(new { over_kira = v }))));
        return Staggered(Columns(3, main, look, btn, pos, beh));
    }

    // ---------------- Avisos ----------------

    public static async Task<Border> AvisosLive(Action close)
    {
        var ev = await Api.Get("/api/reminders/events?since=0");
        var rem = await Api.Get("/api/reminders");
        var s = new StackPanel { Margin = new Thickness(18, 14, 18, 18) };
        var list = new StackPanel();
        // avisos = lembretes que já tocaram e ainda não foram dispensados + eventos recentes
        foreach (var r in rem.At("items").Items().Where(x => ((JsonElement?)x).At("status").Str() is "fired" or "snoozed"))
        {
            var e = (JsonElement?)r;
            var row = new DockPanel();
            var when = T(DateTimeOffset.TryParse(e.At("due_at").Str(), out var d) ? d.ToLocalTime().ToString("dd/MM HH:mm") : "", 11, "#A99BD6");
            DockPanel.SetDock(when, Dock.Right);
            row.Add(when, T((e.At("kind").Str() == "alarm" ? "⏰ " : "🔔 ") + e.At("text").Str(), 12.5, "#FFFFFF", FontWeights.SemiBold));
            list.Children.Add(new Border { Child = row, Padding = new Thickness(12, 9, 12, 9), Margin = new Thickness(0, 0, 0, 8), CornerRadius = new CornerRadius(12), Background = BA("#A855F7", 0x18), BorderBrush = BA("#A855F7", 0x55), BorderThickness = new Thickness(3, 0, 0, 0) });
        }
        foreach (var x in ev.At("events").Items().Reverse().Take(30))
        {
            var e = (JsonElement?)x;
            var txt = e.At("text").Str(e.At("message").Str(e.At("title").Str()));
            if (txt.Length > 0)
                list.Children.Add(new Border { Child = T(txt, 12.5, "#E9E3FF"), Padding = new Thickness(12, 9, 12, 9), Margin = new Thickness(0, 0, 0, 8), CornerRadius = new CornerRadius(12), Background = BA("#FFFFFF", 0x0A) });
        }
        var empty = new Border { Height = 66, CornerRadius = new CornerRadius(12), Background = BA("#A855F7", 0x10), Margin = new Thickness(0, 14, 0, 0), Child = T("Nenhum aviso por enquanto.", 12.5, "#C4B5FD").Also(t => t.HorizontalAlignment = HorizontalAlignment.Center) };
        s.Add(Pill("Limpar avisos", "#A855F7", false, () =>
        {
            list.Children.Clear();
            if (!s.Children.Contains(empty)) s.Children.Add(empty);
            foreach (var r in rem.At("items").Items().Where(x => ((JsonElement?)x).At("status").Str() is "fired" or "snoozed"))
                _ = Api.Send("/api/reminders/" + ((JsonElement?)r).At("id").Str() + "/dismiss", new { });
        }));
        s.Children.Add(list.Children.Count > 0 ? Scroll(list) : empty);
        return Chrome(Ic.Bell, "#A855F7", "#7C3AED", "Avisos", "Caixa de entrada da Kira", close, s, 410, 520);
    }

    // ---------------- Estudos ----------------

    public static async Task<FrameworkElement> EstudosLive()
    {
        var w = await Api.Get("/api/education/workspace");
        StudySection = name => StudyLiveSection(name, w);
        var view = Estudos();
        var sum = w.At("summary");
        var course = w.At("detail", "course");
        var map = new Dictionary<string, string>
        {
            ["PMCE"] = course.At("name").Str("—"),
            ["Dados persistidos de PMCE."] = $"Dados persistidos de {course.At("name").Str("—")}.",
        };
        var tileValues = new Dictionary<string, string>
        {
            ["Cursos ativos"] = sum.At("courses").Str("0"), ["Horas estudadas"] = sum.At("study_hours").Num().ToString("0.0"),
            ["Aulas concluídas"] = sum.At("lessons_completed").Str("0"), ["Simulados concluídos"] = sum.At("quizzes_completed").Str("0"),
            ["Média"] = sum.At("average_score").Num().ToString("0.0"), ["Acurácia"] = sum.At("accuracy").Num().ToString("0.0") + "%",
            ["Sequência"] = sum.At("streak_days").Str("0") + " dia(s)", ["Revisões para hoje"] = sum.At("reviews_due").Str("0"),
        };
        void Apply()
        {
            foreach (var t in FindAll<TextBlock>(view).ToList())
            {
                if (map.TryGetValue(t.Text, out var v)) t.Text = v;
                if (t.Parent is StackPanel sp && sp.Children.Count >= 2 && sp.Children[0] is TextBlock label && tileValues.TryGetValue(label.Text, out var value) && sp.Children[1] == t)
                    t.Text = value;
            }
        }
        view.Loaded += (_, _) => Apply();
        Apply();
        return view;
    }
}

internal static class AlsoExt
{
    public static T Also<T>(this T x, Action<T> a) { a(x); return x; }
}
