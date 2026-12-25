using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Effects;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Configurações com dados reais, parte 2 (2026-11-21): Áudio (os mesmos controles da página web escondida, via
/// /api/wpf/dom), Modo econômico (/api/economy/*), Memória (/api/memory/*) e Celular (/api/remote/*).
/// </summary>
public static partial class Views
{
    /// <summary>Monta a aba quando os dados chegam (mostra "carregando" até lá).</summary>
    static FrameworkElement Async(Func<Task<FrameworkElement>> build)
    {
        var host = new ContentControl { Content = Note("Carregando…") };
        host.Loaded += async (_, _) =>
        {
            if (host.Tag is not null) return;
            host.Tag = true;
            try { host.Content = await build(); }
            catch (Exception ex) { host.Content = Note("Não consegui carregar agora: " + ex.Message); }
        };
        return host;
    }

    /// <summary>Lista suspensa no padrão da Kira (vidro escuro), no lugar da caixa branca do Windows.</summary>
    static Border Dropdown(IList<(string Value, string Text)> options, string current, string accent, Action<string> pick)
    {
        var label = T(options.FirstOrDefault(o => o.Value == current).Text ?? options.FirstOrDefault().Text ?? "—", 12.5, "#F3EFFF", FontWeights.SemiBold);
        label.TextTrimming = TextTrimming.CharacterEllipsis;
        var box = Select("", accent);
        var dock = (DockPanel)box.Child;
        dock.Children.RemoveAt(1);
        dock.Children.Add(label);
        var list = new StackPanel();
        var pop = new Popup
        {
            PlacementTarget = box, Placement = PlacementMode.Bottom, StaysOpen = false, AllowsTransparency = true, PopupAnimation = PopupAnimation.Fade,
            Child = new Border
            {
                CornerRadius = new CornerRadius(12), Background = BA("#140C28", 0xF5), BorderBrush = BA(accent, 0x66), BorderThickness = new Thickness(1), Padding = new Thickness(4),
                Effect = new DropShadowEffect { Color = Colors.Black, BlurRadius = 24, ShadowDepth = 6, Opacity = 0.5 },
                Child = new ScrollViewer { MaxHeight = 280, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = list },
            },
        };
        foreach (var (value, text) in options)
        {
            var item = new Border { Padding = new Thickness(10, 7, 10, 7), CornerRadius = new CornerRadius(8), Cursor = Cursors.Hand, Background = value == current ? BA(accent, 0x40) : Brushes.Transparent, Child = T(text, 12.5, "#ECE8FF") };
            item.MouseEnter += (_, _) => { if (label.Text != text) item.Background = BA(accent, 0x22); };
            item.MouseLeave += (_, _) => item.Background = label.Text == text ? BA(accent, 0x40) : Brushes.Transparent;
            item.MouseLeftButtonUp += (_, _) =>
            {
                label.Text = text;
                foreach (Border b in list.Children) b.Background = Brushes.Transparent;
                item.Background = BA(accent, 0x40);
                pop.IsOpen = false;
                pick(value);
            };
            list.Children.Add(item);
        }
        box.MouseLeftButtonUp += (_, _) => { ((Border)pop.Child).MinWidth = box.ActualWidth; pop.IsOpen = !pop.IsOpen; };
        return box;
    }

    static Task<JsonElement?> Dom(object body) => Api.Send("/api/wpf/dom", body);

    // ---------------- Áudio ----------------

    static FrameworkElement AudioLive() => Async(async () =>
    {
        var ids = new[] { "audio-output-select", "volume-slider", "audio-input-select", "voice-profile-list", "audio-music-volume", "audio-duck-toggle", "audio-duck-volume", "audio-alarm-volume" };
        var r = await Dom(new { read = ids });
        var d = r.At("dom");
        IList<(string, string)> Opts(string id) => d.At(id, "options").Items().Select(o => (((JsonElement?)o).At("v").Str(), ((JsonElement?)o).At("t").Str())).ToList();
        double Pct(string id, double fb) => double.TryParse(d.At(id, "value").Str(), System.Globalization.NumberStyles.Any, System.Globalization.CultureInfo.InvariantCulture, out var v) ? v / 100.0 : fb;
        void Set(string id, double frac) => _ = Dom(new { set = new Dictionary<string, string> { [id] = Math.Round(frac * 100).ToString(System.Globalization.CultureInfo.InvariantCulture) } });

        var saida = Card("#22D3EE", Ic.Speaker, "Saída de som", "Por onde a voz da Kira toca.", out var a);
        var outs = Opts("audio-output-select");
        a.Add(outs.Count > 0 ? Dropdown(outs, d.At("audio-output-select", "value").Str(), "#22D3EE", v => _ = Dom(new { set = new Dictionary<string, string> { ["audio-output-select"] = v } })) : Note("Nenhuma saída encontrada."),
            Pill("Testar som", "#22D3EE", false, () => _ = Dom(new { call = new object[] { "kiraAudioTest" } })), Note("Toca um aviso curto aqui, no volume da Kira."));
        var voz = Card("#A78BFA", Ic.Bars, "Volume da voz", "Só a voz da Kira; música e vídeos têm o próprio volume.", out var b);
        b.Add(Slider(Pct("volume-slider", 1), "#A78BFA", "%", v => Set("volume-slider", v)),
            ChipsSave("#A78BFA", new[] { "40", "70", "100" }, new[] { "Baixo", "Médio", "Alto" }, "", v => _ = Dom(new { call = new object[] { "kiraSetVoiceVolume", int.Parse(v) } })),
            Note("Fica guardado: a Kira volta neste volume quando abrir de novo."));
        var mic = Card("#34D399", Ic.Mic, "Microfone", "O que a Kira usa para ouvir você.", out var c);
        var ins = Opts("audio-input-select");
        c.Add(ins.Count > 0 ? Dropdown(ins, d.At("audio-input-select", "value").Str(), "#34D399", v => _ = Dom(new { set = new Dictionary<string, string> { ["audio-input-select"] = v } })) : Note("Nenhum microfone encontrado."),
            MicMeter(), Note("Fale algo: a barra mostra o volume que chega na Kira."));
        var rec = Card("#F472B6", Ic.Mic, "Reconhecimento de voz", "Só vozes cadastradas dão comandos.", out var e);
        var people = (await Api.Get("/api/ui/voice-profile")).At("profiles").Items().ToList();
        foreach (var person in people)
        {
            var x = (JsonElement?)person;
            var row = new DockPanel();
            var n = new Border { CornerRadius = new CornerRadius(10), Padding = new Thickness(8, 2, 8, 2), Background = BA("#F472B6", 0x30), Child = T($"{x.At("samples").Num():0} amostras", 10.5, "#FBCFE8", FontWeights.Bold) };
            DockPanel.SetDock(n, System.Windows.Controls.Dock.Right);
            row.Add(n, T(x.At("name").Str("?"), 13, "#FFFFFF", FontWeights.Bold));
            e.Children.Add(new Border { Child = row, Padding = new Thickness(10, 8, 10, 8), CornerRadius = new CornerRadius(10), Background = BA("#FFFFFF", 0x0A), Margin = new Thickness(0, 0, 0, 8) });
        }
        if (people.Count == 0) e.Children.Add(Note("Nenhuma voz cadastrada: qualquer voz pode dar comandos."));
        e.Children.Add(Note($"Para cadastrar ou treinar de novo, diga: \"Kira, cadastra minha voz, sou o {KiraUser.Name}\"."));
        var mus = Card("#FB7185", Ic.Music, "Música e vídeos", "O player e o que acontece quando a Kira fala.", out var f);
        // 2026-11-29: estes controles eram enfeite (mexiam na página web escondida); agora comandam o player da WPF
        f.Add(Slider(KiraPlayer.Volume / 100.0, "#FB7185", "%", v => KiraPlayer.SetVolumeFromSettings((int)Math.Round(v * 100))),
            Row("Abaixar quando a Kira fala", "A música volta sozinha quando ela termina.", Toggle(KiraPlayer.DuckOn, "#FB7185", on => KiraPlayer.SetDuck(on))),
            T("Volume enquanto ela fala", 12.5, "#F3EFFF", FontWeights.SemiBold), Slider(KiraPlayer.DuckLevel / 100.0, "#FB7185", "%", v => KiraPlayer.SetDuckLevel((int)Math.Round(v * 100))));
        var avisos = Card("#FBBF24", Ic.Bell, "Avisos sonoros", "O som e a voz de lembretes e alarmes.", out var g);
        var tests = new WrapPanel();
        tests.Add(Pill("Testar lembrete", "#FBBF24", false, () => _ = Dom(new { call = new object[] { "kiraAlarmTest", "reminder" } })),
                  Pill("Testar alarme", "#FBBF24", false, () => _ = Dom(new { call = new object[] { "kiraAlarmTest", "alarm" } })));
        g.Add(Slider(Pct("audio-alarm-volume", 1), "#FBBF24", "%", v => Set("audio-alarm-volume", v)), tests, Note("O alarme de verdade toca até você dispensar (no máximo 1 minuto); o teste para em 4 s."));
        // 2026-11-26: "Definir som" — o mesmo som para lembrete e alarme; a Kira também fala o aviso
        var somT = T("Definir som", 12.5, "#F3EFFF", FontWeights.SemiBold);
        somT.Margin = new Thickness(0, 12, 0, 6);
        var sons = new WrapPanel();
        var atual = AlarmStyle.Load();
        var chips = new List<(string Key, Border Chip)>();
        void Paint() { foreach (var (k, c) in chips) { var on = k == atual; c.Background = on ? BA("#FBBF24", 0x55) : BA("#FFFFFF", 0x0C); c.BorderBrush = on ? B("#FBBF24") : BA("#FBBF24", 0x33); } }
        foreach (var (key, label, icon) in AlarmStyle.All)
        {
            var k = key;
            var chip = new Border { Padding = new Thickness(10, 5, 10, 5), Margin = new Thickness(0, 0, 6, 6), CornerRadius = new CornerRadius(10), BorderThickness = new Thickness(1), Cursor = System.Windows.Input.Cursors.Hand,
                Child = new TextBlock { Text = $"{icon}  {label}", FontSize = 12, Foreground = Brushes.White, FontFamily = new FontFamily("Segoe UI Emoji, Segoe UI") } };
            chip.MouseLeftButtonUp += (_, _) => { atual = k; AlarmStyle.Save(k); Paint(); _ = Dom(new { call = new object[] { "kiraAlarmStyle", k } }); };
            chips.Add((key, chip));
            sons.Children.Add(chip);
        }
        Paint();
        g.Add(somT, sons, Note("Clique para ouvir e escolher. Além do som, a Kira fala o lembrete ou o alarme em voz alta."));
        return Staggered(Columns(3, saida, voz, mic, rec, mus, avisos));
    });

    // ---------------- Modo econômico ----------------

    static StackPanel MinutesLive(string label, JsonElement? value, string key)
    {
        var s = Minutes(label, value.Num(60).ToString("0"));
        var box = BoxOf((Border)s.Children[1]);
        box.LostFocus += (_, _) =>
        {
            if (int.TryParse(box.Text, out var n))
                _ = Api.Send("/api/economy/config", new Dictionary<string, object> { [key] = Math.Clamp(n, 1, 1440) });
        };
        return s;
    }

    static FrameworkElement EconomiaLive() => Async(async () =>
    {
        var cfg = (await Api.Get("/api/economy/config")).At("config");
        var wakeOnly = await Api.Get("/api/economy/wake-only");
        void Save(string k, object v) => _ = Api.Send("/api/economy/config", new Dictionary<string, object> { [k] = v });
        var msg = Note("Configurações carregadas.");

        var a = Card("#34D399", Ic.Leaf, "Modo econômico e Kira 24/7", "Quando a Kira descansa e como ela acorda.", out var b);
        b.Add(MinutesLive("Parada na nuvem: trocar para o LiveKit local após", cfg.At("cloud_to_local_after_minutes"), "cloud_to_local_after_minutes"),
            Note("O LiveKit local não gasta minutos da conta na nuvem."),
            Row("Trocar sozinha", null, Toggle(cfg.At("enable_real_cloud_to_local_handoff").Bool(), "#34D399", v => Save("enable_real_cloud_to_local_handoff", v))),
            Label("LiveKit na próxima inicialização"),
            ChipsSave("#34D399", new[] { "auto", "local", "cloud" }, new[] { "Automático (nuvem; se falhar, o local)", "Local (deste PC)", "Nuvem (LiveKit Cloud)" }, cfg.At("next_boot_livekit").Str("auto"), v => Save("next_boot_livekit", v)),
            MinutesLive("Tempo para entrar em standby", cfg.At("gemini_standby_after_minutes"), "gemini_standby_after_minutes"),
            MinutesLive("Voltar ao econômico depois de acordada, após", cfg.At("return_to_economy_after_minutes"), "return_to_economy_after_minutes"));
        var c = Card("#22D3EE", Ic.Mic, "Só responder quando chamada", "Ela ouve tudo, mas só responde a falas com uma palavra de ativação.", out var d);
        var words = Field("kira", 110, true);
        BoxOf(words).Text = string.Join("\n", cfg.At("wake_words").Items().Select(x => x.GetString()));
        BoxOf(words).LostFocus += (_, _) => Save("wake_words", BoxOf(words).Text.Split('\n').Select(x => x.Trim()).Where(x => x.Length > 0).ToList());
        d.Add(Row("Ativado", "Por voz: \"Kira, entra no modo economia\" / \"pode conversar normal\".", Toggle(wakeOnly.At("active").Bool(), "#22D3EE", v => _ = Api.Send("/api/economy/wake-only", new { active = v }))),
            Label("Palavras de ativação"), words, Note("Uma expressão por linha. Acordam a Kira e valem para o modo \"só quando chamada\"."));
        var e = Card("#F59E0B", Ic.Gear, "Avançado (técnico)", null, out var f);
        f.Add(Row("Ativar modo econômico", "Liga as regras de tempo acima.", Toggle(cfg.At("enabled").Bool(), "#F59E0B", v => Save("enabled", v))),
            Row("Standby do Gemini", "Deixa a Kira desligar o Gemini após o tempo de standby (só no LiveKit local).", Toggle(cfg.At("gemini_standby_enabled").Bool(), "#F59E0B", v => Save("gemini_standby_enabled", v))),
            Label("Tipo de standby"), ChipsSave("#F59E0B", new[] { "dry_run", "real" }, new[] { "Simulação (só registra)", "Real (fecha o Gemini)" }, cfg.At("gemini_standby_mode").Str("dry_run"), v => Save("gemini_standby_mode", v)),
            Row("Permitir standby real", "Trava de segurança: sem ela o standby real nunca acontece.", Toggle(cfg.At("allow_real_gemini_standby").Bool(), "#F59E0B", v => Save("allow_real_gemini_standby", v))),
            Row("Acordar por texto", "Mensagem digitada com palavra de ativação acorda a Kira.", Toggle(cfg.At("wake_text_enabled").Bool(), "#F59E0B", v => Save("wake_text_enabled", v))));
        var g = Card("#A855F7", Ic.Power, "Ações", "Standby real fecha o Gemini até a Kira ser acordada por texto.", out var h);
        var w = new WrapPanel();
        async void Act(string path, object body, string ok) { var r = await Api.Send(path, body); msg.Text = r.At("ok").Bool() || r.At("success").Bool() ? ok : "Não deu certo agora."; }
        w.Add(Pill("ENTRAR EM STANDBY AGORA", "#A855F7", false, () => Act("/api/economy/gemini-standby", new { source = "settings_ui", force = true }, "Standby pedido.")),
              Pill("ACORDAR GEMINI AGORA", "#A855F7", false, () => Act("/api/economy/gemini-wake", new { source = "settings_ui", force = true }, "Gemini acordado.")),
              Pill("RESTAURAR PADRÃO", "#F43F5E", false, () => Act("/api/economy/config", new { wake_words = Array.Empty<string>(), enabled = true, gemini_standby_enabled = false, gemini_standby_mode = "dry_run", allow_real_gemini_standby = false, wake_text_enabled = true }, "Padrão restaurado (reabra a aba).")));
        h.Add(w, Note("Tudo grava na hora em que você muda."), msg);
        return Staggered(Columns(2, a, c, e, g));
    });

    // ---------------- Memória ----------------

    static FrameworkElement MemoriaLive() => Async(async () =>
    {
        var m = await Api.Get("/api/memory/manager");
        var sum = m.At("summary");
        var prefs = Card("#A78BFA", Ic.Brain, "O que a Kira sabe de você", "Preferências salvas. Edite ou esqueça.", out var a);
        var prefList = m.At("preferences").Items().ToList();
        if (prefList.Count == 0) a.Children.Add(Note("Nenhuma preferência ensinada ainda."));
        foreach (var p in prefList)
        {
            var item = (JsonElement?)p;
            var r = new DockPanel { Margin = new Thickness(0, 0, 0, 6) };
            var x = RoundIcon(Ic.Close, "#FDA4AF", 24);
            DockPanel.SetDock(x, System.Windows.Controls.Dock.Right);
            var txt = T(item.At("content").Str(item.At("value").Str()), 12, "#E9E3FF");
            txt.TextWrapping = TextWrapping.Wrap;
            r.Add(x, txt);
            var row = new Border { Child = r, Padding = new Thickness(10, 7, 8, 7), CornerRadius = new CornerRadius(10), Background = BA("#FFFFFF", 0x0A), Margin = new Thickness(0, 0, 0, 6) };
            x.Cursor = Cursors.Hand;
            x.MouseLeftButtonUp += (_, _) => { _ = Api.Send("/api/memory/preference/" + item.At("id").Str(), new { }, "DELETE"); a.Children.Remove(row); };
            a.Children.Add(row);
        }
        var teach = Card("#F472B6", Ic.Spark, "Ensinar uma preferência", null, out var b);
        var field = Field("Ensine algo: \"quando eu pedir série na TV, use a Netflix\"", 70, true);
        var saved = Note("");
        var save = Pill("Guardar", "#F472B6", true, async () =>
        {
            var text = BoxOf(field).Text.Trim();
            if (text.Length == 0) return;
            var r = await Api.Send("/api/memory/preferences", new Dictionary<string, object> { ["content"] = text, ["scope"] = "", ["context"] = new { }, ["source"] = "settings", ["explicit"] = true });
            saved.Text = r is null ? "Não consegui guardar." : "Guardado. Reabra a aba para ver na lista.";
            BoxOf(field).Text = "";
        });
        save.Margin = new Thickness(0, 8, 0, 0);
        b.Add(field, save, saved);
        var proc = Card("#22D3EE", Ic.Target, "Procedimentos aprendidos", $"{sum.At("procedures").Num():0} estratégias guardadas.", out var c);
        foreach (var p in m.At("procedures").Items().Take(8))
        {
            var item = (JsonElement?)p;
            c.Children.Add(Row(item.At("goal").Str(), $"{item.At("success_count").Num():0} acertos · {item.At("failure_count").Num():0} falhas · confiança {item.At("confidence").Num() * 100:0}%", new Border()));
        }
        var pad = Card("#34D399", Ic.Chart, "Padrões observados", "Resumo de acertos e falhas confirmados.", out var d);
        var pt = System.Globalization.CultureInfo.GetCultureInfo("pt-BR");
        d.Add(Row("Acertos", null, T(sum.At("confirmed_successes").Num().ToString("N0", pt), 18, "#34D399", FontWeights.Black, Orbitron)),
              Row("Falhas", null, T(sum.At("confirmed_failures").Num().ToString("N0", pt), 18, "#FB7185", FontWeights.Black, Orbitron)),
              Row("Taxa de acerto", null, T($"{sum.At("success_rate").Num() * 100:0}%", 18, "#22D3EE", FontWeights.Black, Orbitron)));
        var exp = Card("#FBBF24", Ic.Clock, "Experiências recentes", "O que foi tentado e com qual evidência.", out var e);
        e.Children.Add(Note($"{sum.At("experiences").Num():0} experiências registradas."));
        var ctl = Card("#A855F7", Ic.Gear, "Controle do aprendizado", null, out var f);
        var st = sum.At("settings");
        var ret = Field("30", 34);
        BoxOf(ret).Text = st.At("retention_days").Str("");
        BoxOf(ret).LostFocus += (_, _) => _ = Api.Send("/api/memory/settings", new { retention_days = int.TryParse(BoxOf(ret).Text, out var n) ? n : (int?)null }, "PUT");
        f.Add(Row("Aprendizado automático", null, Toggle(st.At("auto_learning_enabled").Bool(), "#A855F7", v => _ = Api.Send("/api/memory/settings", new { auto_learning_enabled = v }, "PUT"))),
            Row("Registrar resultados das ferramentas", null, Toggle(st.At("record_tool_outcomes").Bool(), "#A855F7", v => _ = Api.Send("/api/memory/settings", new { record_tool_outcomes = v }, "PUT"))),
            Label("Guardar experiências por (dias, vazio = sempre)"), ret);
        return Staggered(Columns(3, prefs, teach, ctl, proc, pad, exp));
    });

    // ---------------- Celular ----------------

    static FrameworkElement CelularLive() => Async(async () =>
    {
        var s = (await Api.Get("/api/remote/settings")).At("data");
        var status = Note(s.At("running").Bool() ? "Acesso ligado e funcionando." : "Acesso parado.");
        async void Save(object body, string ok) { var r = await Api.Send("/api/remote/settings", body); status.Text = r.At("success").Bool() ? ok : r.At("error").Str("Não consegui salvar."); }
        var acc = Card("#22D3EE", Ic.Phone, "Acesso pelo celular", "A Kira inteira no celular, com senha.", out var a);
        var pass = Field("Nova senha (mín. 6)", 34);
        pass.Margin = new Thickness(0, 4, 0, 8);
        a.Add(Row("Ligado", "Com a senha certa, a Kira abre no celular.", Toggle(s.At("enabled").Bool(), "#22D3EE", v => Save(new { enabled = v }, v ? "Acesso ligado." : "Acesso desligado."))),
            Row("Rede de casa", "Também pelo mesmo Wi-Fi, sem Tailscale (sem microfone).", Toggle(s.At("lan").Bool(), "#22D3EE", v => Save(new { lan = v }, "Salvo."))),
            Row("Link público", "Pelos dados móveis, sem o app do Tailscale (com senha).", Toggle(s.At("public_link").Bool(), "#22D3EE", v => Save(new { public_link = v }, "Salvo."))),
            pass,
            Pill("Salvar senha", "#22D3EE", true, () =>
            {
                var p = BoxOf(pass).Text;
                if (p.Length < 6) { status.Text = "A senha precisa de pelo menos 6 caracteres."; return; }
                BoxOf(pass).Text = "";
                Save(new { password = p }, "Senha trocada.");
            }),
            Pill("Sair de todos os aparelhos", "#F43F5E", false, async () => { await Api.Send("/api/remote/logout-all", new { }); status.Text = "Todos os aparelhos saíram."; }),
            status);
        var link = Card("#A855F7", Ic.Globe, "Seu link", "Abra no celular e entre com a senha.", out var b);
        var url = s.At("links", "fixo").Str(s.At("lan_preview").Str("—"));
        b.Add(new Border { CornerRadius = new CornerRadius(10), Background = BA("#05030C", 0x99), Padding = new Thickness(12, 9, 12, 9), Child = T(url, 12.5, "#C4B5FD", FontWeights.SemiBold, new FontFamily("Consolas")), Margin = new Thickness(0, 0, 0, 8) },
            Pill("Copiar link", "#A855F7", false, () => { try { Clipboard.SetText(url); } catch (Exception) { } }),
            Note(s.At("tailscale", "running").Bool() ? "Tailscale ligado: " + s.At("tailscale", "name").Str() : "Tailscale desligado no PC."));
        var perf = Card("#F472B6", Ic.User, "Perfis", "Até 3, cada um com a sua senha. O seu vê tudo; os outros só o que você liberar.", out var c);
        var list = new StackPanel();
        var pmsg = Note("");
        var features = new[] { ("voz", "Voz da Kira"), ("clima", "Clima"), ("noticias", "Notícias e resumo"), ("cozinha", "Cozinha"), ("musica", "Música"), ("lembretes", "Lembretes") };
        void Render(IEnumerable<JsonElement> profiles)
        {
            list.Children.Clear();
            foreach (var p in profiles)
            {
                var item = (JsonElement?)p;
                var pid = item.At("id").Str();
                var owner = item.At("role").Str() == "owner";
                var box = new StackPanel();
                var me = new DockPanel();
                var tag = new Border { CornerRadius = new CornerRadius(10), Padding = new Thickness(8, 2, 8, 2), Background = BA("#F472B6", 0x30), Child = T(owner ? "dono" : "convidado", 10.5, "#FBCFE8", FontWeights.Bold) };
                DockPanel.SetDock(tag, System.Windows.Controls.Dock.Right);
                var name = item.At("name").Str("?");
                var who = new StackPanel { Orientation = Orientation.Horizontal };
                who.Add(Avatar(name[..1].ToUpperInvariant(), owner ? "#7C3AED" : "#DB2777", 30), T("  " + name, 13, "#FFFFFF", FontWeights.Bold));
                me.Add(tag, who);
                box.Children.Add(me);
                if (!owner)
                {
                    // o que este perfil pode usar
                    var on = features.Where(f => item.At("features", f.Item1).Bool()).Select(f => f.Item1).ToList();
                    box.Children.Add(ChipsMultiSave("#F472B6", features.Select(f => f.Item1).ToArray(), features.Select(f => f.Item2).ToArray(), on, async chosen =>
                    {
                        var all = features.ToDictionary(f => f.Item1, f => chosen.Contains(f.Item1));
                        var r = await Api.Send($"/api/remote/profiles/{Uri.EscapeDataString(pid)}/features", new { features = all });
                        pmsg.Text = r.At("success").Bool() ? $"Permissões de {name} salvas." : r.At("error").Str("Não consegui salvar.");
                    }).Also(w => w.Margin = new Thickness(0, 8, 0, 4)));
                    var pw = Field("Nova senha (mín. 6)", 32);
                    var actions = new WrapPanel { Margin = new Thickness(0, 4, 0, 0) };
                    actions.Add(Pill("Trocar senha", "#F472B6", false, async () =>
                    {
                        var r = await Api.Send($"/api/remote/profiles/{Uri.EscapeDataString(pid)}/password", new { password = BoxOf(pw).Text });
                        BoxOf(pw).Text = "";
                        pmsg.Text = r.At("success").Bool() ? "Senha trocada." : r.At("error").Str("Não consegui trocar.");
                    }), Pill("Apagar perfil", "#F43F5E", false, async () =>
                    {
                        var r = await Api.Send($"/api/remote/profiles/{Uri.EscapeDataString(pid)}", new { }, "DELETE");
                        pmsg.Text = r.At("success").Bool() ? $"{name} apagado." : r.At("error").Str("Não consegui apagar.");
                        Render(r.At("profiles").Items());
                    }));
                    box.Children.Add(pw);
                    box.Children.Add(actions);
                }
                list.Children.Add(new Border { Child = box, Padding = new Thickness(10, 8, 10, 8), CornerRadius = new CornerRadius(10), Background = BA("#FFFFFF", 0x0A), Margin = new Thickness(0, 0, 0, 8) });
            }
        }
        Render((await Api.Get("/api/remote/profiles")).At("profiles").Items());
        var newName = Field("Nome", 32);
        var newPass = Field("Senha (mín. 6)", 32);
        newPass.Margin = new Thickness(0, 4, 0, 6);
        c.Add(list, Label("Adicionar perfil"), newName, newPass, Pill("Adicionar", "#F472B6", true, async () =>
        {
            var r = await Api.Send("/api/remote/profiles", new { name = BoxOf(newName).Text.Trim(), password = BoxOf(newPass).Text });
            pmsg.Text = r.At("success").Bool() ? "Perfil criado." : r.At("error").Str("Não consegui criar.");
            if (r.At("success").Bool()) { BoxOf(newName).Text = ""; BoxOf(newPass).Text = ""; Render(r.At("profiles").Items()); }
        }), pmsg);
        return Staggered(Columns(3, acc, link, perf));
    });
}


/// <summary>Som escolhido para lembrete e alarme (2026-11-26); a página da Kira guarda o mesmo em kiraAlarmStyle.</summary>
public static class AlarmStyle
{
    public static readonly (string Key, string Label, string Icon)[] All =
    {
        ("classico", "Clássico", "🔔"), ("suave", "Suave", "🎐"), ("sino", "Sino", "🛎"), ("digital", "Digital", "⌚"), ("despertador", "Despertador", "⏰"),
        ("marimba", "Marimba", "🎵"), ("sonar", "Sonar", "📡"), ("subindo", "Subindo", "📈"), ("sirene", "Sirene suave", "🚨"), ("gotas", "Gotas", "💧"),
    };

    static string File => System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "alarm_style.txt");

    public static string Load()
    {
        try { var v = System.IO.File.ReadAllText(File).Trim(); return All.Any(a => a.Key == v) ? v : "classico"; } catch (Exception) { return "classico"; }
    }

    public static void Save(string key)
    {
        try { System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(File)!); System.IO.File.WriteAllText(File, key); } catch (Exception) { }
    }
}
