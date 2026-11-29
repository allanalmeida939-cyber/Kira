using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Effects;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Instalador, passo 7: primeira abertura da Kira (só na WPF). Aparece por cima de tudo enquanto a configuração inicial
/// não foi concluída: 1 boas-vindas, 2 chaves do Gemini, 3 nome e tratamento, 4 personalidade, 5 voz, 6 rosto, 7 pronto.
/// Grava por /api/keys/*, /api/onboarding/* e /api/ui/settings; no fim reinicia o agente (ele subiu sem chave) e inicia a sessão.
/// </summary>
public static class Onboarding
{
    const string Pink = "#EC4899", Violet = "#A855F7", Cyan = "#22D3EE", Green = "#34D399", Red = "#FB7185";
    static Grid? _layer;
    /// <summary>Prévia para aprovar o visual: as telas de verdade, mas nada é gravado e "Avançar" sempre passa.</summary>
    public static bool Preview;

    public static void ShowPreview(Grid root)
    {
        Preview = true;
        Show(root, null);
    }

    /// <summary>Confere se a configuração inicial já foi feita; se não, mostra as telas por cima da janela.</summary>
    public static async Task CheckAndShow(Grid root)
    {
        JsonElement? st = null;
        for (var i = 0; i < 120 && st is null; i++)  // espera o servidor subir (até ~2 min)
        {
            st = (await Api.Get("/api/onboarding/status")).At("data");
            if (st is null) await Task.Delay(1000);
        }
        if (st is null || st.At("done").Bool()) return;
        Show(root, st);
    }

    /// <summary>Ajustes → "Refazer configuração inicial": mostra as telas de novo (chaves, nome, voz...) mesmo já feitas.</summary>
    public static async Task Reopen(Grid root) => Show(root, (await Api.Get("/api/onboarding/status")).At("data"));

    static void Show(Grid root, JsonElement? st)
    {
        _layer = new Grid { Background = new SolidColorBrush(Color.FromArgb(0xF0, 0x07, 0x04, 0x12)) };
        Panel.SetZIndex(_layer, 5000);
        Grid.SetRowSpan(_layer, 99);
        Grid.SetColumnSpan(_layer, 99);
        root.Children.Add(_layer);

        var body = new ContentControl();
        var dots = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 0, 0, 14) };
        var back = Pill("←  Voltar", Violet, false, () => { });
        var next = Pill("Avançar  →", Pink, true, () => { });
        var nav = new DockPanel { Margin = new Thickness(0, 18, 0, 0), LastChildFill = false };
        DockPanel.SetDock(back, Dock.Left);
        DockPanel.SetDock(next, Dock.Right);
        nav.Children.Add(back);
        nav.Children.Add(next);
        var col = new DockPanel();
        DockPanel.SetDock(dots, Dock.Top);
        DockPanel.SetDock(nav, Dock.Bottom);
        col.Children.Add(dots);
        col.Children.Add(nav);
        col.Children.Add(new ScrollViewer { Content = body, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
        var card = new Border
        {
            Width = 780, MaxHeight = 640, Padding = new Thickness(34, 24, 34, 24), CornerRadius = new CornerRadius(24), Child = col,
            Background = new LinearGradientBrush(A("#1A1030", 0xFA), A("#0B0716", 0xFA), 90), BorderBrush = BA(Violet, 0x77), BorderThickness = new Thickness(1.3),
            HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center,
            Effect = new DropShadowEffect { Color = C(Violet), BlurRadius = 50, ShadowDepth = 0, Opacity = 0.45 },
        };
        _layer.Children.Add(card);

        // ---------- estado ----------
        var nome = st.At("name").Str();
        var apelido = st.At("apelido").Str();
        var tratamento = "";
        var keyBoxes = new TextBox[4];
        var keyOk = new bool[4];
        var preset = "padrao";
        var sliders = new Dictionary<string, double>(PresetValores["padrao"]);

        var steps = new List<(Func<FrameworkElement> Build, Func<Task<bool>> Leave)>();
        var at = 0;

        void Go(int i)
        {
            at = Math.Clamp(i, 0, steps.Count - 1);
            body.Content = steps[at].Build();
            dots.Children.Clear();
            for (var d = 0; d < steps.Count; d++)
                dots.Children.Add(new Border { Width = d == at ? 26 : 9, Height = 9, CornerRadius = new CornerRadius(5), Margin = new Thickness(4, 0, 4, 0), Background = d <= at ? B(Pink) : BA("#FFFFFF", 0x22) });
            back.Visibility = at == 0 || at == steps.Count - 1 ? Visibility.Hidden : Visibility.Visible;
            next.Visibility = at == steps.Count - 1 ? Visibility.Collapsed : Visibility.Visible;
            ((TextBlock)Inner(next)).Text = at == 0 ? "Começar  →" : "Avançar  →";
        }
        back.MouseLeftButtonUp += (_, _) => Go(at - 1);
        next.MouseLeftButtonUp += async (_, _) => { if (Preview || await steps[at].Leave()) Go(at + 1); };

        // ---------- 1. boas-vindas ----------
        steps.Add((() => Stack(
            Head(Ic.Spark, Pink, "#7C3AED", "Oi! Eu sou a Kira."),
            Text("Sou a sua assistente de voz: converso com você, mexo no PC, toco música e vídeos, cuido do WhatsApp, vigio o Instagram, ajudo nos estudos e na casa inteligente."),
            Text("Vou te ajudar a me configurar. Leva uns 3 minutos."),
            Tip("Você vai precisar de uma conta Google para criar a chave gratuita do Gemini (o meu cérebro).")),
            () => Task.FromResult(true)));

        // ---------- 2. chaves do Gemini ----------
        steps.Add((() =>
        {
            var s = Stack(Head(Ic.Brain, Cyan, "#2563EB", "O meu cérebro: chaves do Gemini"),
                Text("O Gemini é a inteligência do Google que eu uso para pensar e falar. A chave é GRATUITA. Faça assim:"),
                Numbered(1, "Clique no botão abaixo (abre o Google AI Studio no navegador)."),
                Numbered(2, "Entre com a sua conta Google."),
                Numbered(3, "Clique em \"Criar chave de API\" (\"Create API key\")."),
                Numbered(4, "Copie a chave (começa com AIza…) e cole na Chave 1. Depois clique em Testar."));
            var open = Pill("Abrir o Google AI Studio  ↗", Cyan, true, () => OpenUrl("https://aistudio.google.com/apikey"));
            open.HorizontalAlignment = HorizontalAlignment.Left;
            open.Margin = new Thickness(0, 8, 0, 12);
            s.Children.Add(open);
            for (var i = 0; i < 4; i++)
                s.Children.Add(KeyRow(i, keyBoxes, keyOk));
            s.Children.Add(Tip("Por que 4 chaves? Cada chave grátis tem um limite de uso por minuto e por dia. Com 4, eu reveso entre elas e não paro de responder. Só a Chave 1 é obrigatória; para ter mais, crie em contas Google diferentes ou em projetos diferentes no AI Studio."));
            s.Children.Add(Text("As chaves ficam guardadas só neste PC, criptografadas pelo Windows."));
            return s;
        }, async () =>
        {
            var keys = new Dictionary<string, string>();
            for (var i = 0; i < 4; i++)
                if ((keyBoxes[i]?.Text ?? "").Trim() is { Length: > 0 } v) keys[$"GEMINI_{i + 1}_API_KEY"] = v;
            if (!keyOk.Any(x => x))
            {
                // não testou: testa a primeira preenchida agora
                var first = keys.Values.FirstOrDefault();
                if (first is null) { Flash("Cole pelo menos a Chave 1."); return false; }
                var t = await Api.Send("/api/keys/test", new { key = first });
                if (!t.At("data", "ok").Bool()) { Flash("A chave não funcionou: " + t.At("data", "message").Str("verifique")); return false; }
            }
            var r = await Api.Send("/api/keys/save", new { keys });
            if (!r.At("success").Bool()) { Flash(r.At("error").Str("Não consegui guardar as chaves.")); return false; }
            return true;
        }));

        // ---------- 3. nome ----------
        steps.Add((() =>
        {
            var boxNome = Box(nome, "Seu nome (ex.: João)");
            var boxApelido = Box(apelido, "Apelido (opcional, ex.: Jão)");
            boxNome.TextChanged += (_, _) => nome = boxNome.Text.Trim();
            boxApelido.TextChanged += (_, _) => apelido = boxApelido.Text.Trim();
            var chips = new WrapPanel { Margin = new Thickness(0, 6, 0, 0) };
            var outro = Box(tratamento, "Outro jeito (ex.: mestre)");
            outro.Visibility = Visibility.Collapsed;
            outro.TextChanged += (_, _) => tratamento = outro.Text.Trim();
            foreach (var (label, value) in new[] { ("Pelo nome", ""), ("Chefe", "chefe"), ("Parceiro", "parceiro"), ("Outro…", "*") })
            {
                var v = value;
                var c = Chip(label, tratamento == v || (v == "" && tratamento == ""), () =>
                {
                    tratamento = v == "*" ? outro.Text.Trim() : v;
                    outro.Visibility = v == "*" ? Visibility.Visible : Visibility.Collapsed;
                });
                chips.Children.Add(c);
            }
            Radio(chips);
            return Stack(Head(Ic.User, Violet, "#DB2777", "Como você quer ser chamado?"),
                Label("Seu nome"), boxNome, Label("Apelido"), boxApelido,
                Label("Como eu te chamo no dia a dia"), chips, outro,
                Tip("Com o tempo eu aprendo como você gosta de ser tratado e ajusto sozinha."));
        }, async () =>
        {
            if (nome.Length == 0) { Flash("Escreva o seu nome."); return false; }
            var r = await Api.Send("/api/onboarding/profile", new { nome, apelido, tratamento });
            if (!r.At("success").Bool()) { Flash(r.At("error").Str("Não consegui salvar.")); return false; }
            return true;
        }));

        // ---------- 4. personalidade ----------
        steps.Add((() =>
        {
            var example = Text(Exemplo(sliders));
            example.FontStyle = FontStyles.Italic;
            example.FontSize = 14.5;
            var exBox = new Border { Child = example, Padding = new Thickness(16, 12, 16, 12), Margin = new Thickness(0, 4, 0, 6), CornerRadius = new CornerRadius(14),
                Background = new LinearGradientBrush(A(Pink, 0x22), A(Violet, 0x14), 0), BorderBrush = BA(Pink, 0x55), BorderThickness = new Thickness(1) };
            var cards = new WrapPanel();
            foreach (var (label, key, icon, color) in Estilos)
            {
                var k = key;
                cards.Children.Add(StyleChip(icon, color, label, preset == k, () =>
                {
                    preset = k;
                    foreach (var kv in PresetValores[k]) sliders[kv.Key] = kv.Value;
                    Go(at);  // redesenha com os controles do estilo escolhido
                }));
            }
            Radio(cards);
            var s = Stack(Head(Ic.Heart, Pink, "#7C3AED", "De que jeito eu sou?"),
                Text("Escolha um estilo e ajuste os detalhes. Dá para mudar quando quiser em Configurações > Personalidade."), cards,
                Label("Exemplo de como eu falaria (muda conforme você ajusta):"), exBox);
            var grid = new System.Windows.Controls.Grid();
            grid.ColumnDefinitions.Add(new ColumnDefinition());
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(24) });
            grid.ColumnDefinitions.Add(new ColumnDefinition());
            var n = 0;
            foreach (var (key, label, color) in Tracos)
            {
                var k = key;
                var cell = new StackPanel();
                cell.Children.Add(Label(label));
                ((TextBlock)cell.Children[0]).Foreground = B(color);
                cell.Children.Add(Slider(sliders[k], color, "%", v => { sliders[k] = v; preset = "personalizado"; example.Text = Exemplo(sliders); }));
                if (grid.RowDefinitions.Count <= n / 2) grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
                System.Windows.Controls.Grid.SetRow(cell, n / 2);
                System.Windows.Controls.Grid.SetColumn(cell, n % 2 == 0 ? 0 : 2);
                grid.Children.Add(cell);
                n++;
            }
            s.Children.Add(grid);
            return s;
        }, async () =>
        {
            if (preset != "personalizado") await Api.Send("/api/ui/settings", new { personality = new { preset } }, "PUT");
            var traits = sliders.ToDictionary(x => x.Key, x => (object)(int)Math.Round(x.Value * 100));
            await Api.Send("/api/ui/settings", new { personality = traits }, "PUT");
            return true;
        }));

        // ---------- 5. voz ----------
        steps.Add((() => Stack(Head(Ic.Mic, Green, "#059669", "Sua voz"),
            Text("Eu posso aprender a sua voz para saber quando é você falando (e não a TV ou outra pessoa)."),
            Numbered(1, "Depois de terminar aqui, clique em Iniciar sessão."),
            Numbered(2, $"Diga: \"Kira, cadastra minha voz, sou o {(nome.Length > 0 ? nome : "seu nome")}\"."),
            Numbered(3, "Repita as frases que eu pedir (umas 3)."),
            Tip("O microfone usado é o padrão do Windows. Para trocar: Configurações > Áudio. Isso é opcional: dá para pular.")),
            () => Task.FromResult(true)));

        // ---------- 6. rosto ----------
        steps.Add((() => Stack(Head(Ic.Cam, Cyan, "#7C3AED", "Seu rosto (opcional)"),
            Text("Com a câmera eu posso desbloquear a tela da Kira quando reconhecer o seu rosto."),
            Text("Para cadastrar depois: Configurações > Tela de bloqueio, ou peça \"Kira, aprende o meu rosto\"."),
            Tip("As fotos do rosto ficam só neste PC. Se não quiser, é só avançar.")),
            () => Task.FromResult(true)));

        // ---------- 7. pronto ----------
        steps.Add((() =>
        {
            var status = Text("");
            var go = Pill("▶  Iniciar sessão", Pink, true, () => { });
            go.HorizontalAlignment = HorizontalAlignment.Left;
            go.Margin = new Thickness(0, 14, 0, 0);
            var busy = false;
            go.MouseLeftButtonUp += async (_, _) =>
            {
                if (busy) return;
                if (Preview) { status.Text = "(prévia) Aqui a Kira reiniciaria o cérebro e iniciaria a sessão."; return; }
                busy = true;
                status.Text = "Preparando o meu cérebro com as suas chaves… (uns 30 segundos)";
                var r = await Api.Send("/api/onboarding/finish", new { });
                if (r is not null && !r.At("success").Bool()) { status.Text = r.At("error").Str("Algo deu errado. Tente de novo."); busy = false; return; }
                await Task.Delay(6000);  // o agente velho ainda conta como pronto nos primeiros segundos do reinício
                for (var i = 0; i < 80; i++)  // espera o agente novo ficar pronto
                {
                    status.Text = "Preparando o meu cérebro com as suas chaves… " + (i * 3 / 2 + 6) + " s";
                    var b = await Api.Get("/api/boot/state");
                    if (b.At("state", "agent_worker_ready").Bool()) break;
                    await Task.Delay(1500);
                }
                await Api.Send("/api/kira-ui/control", new { action = "session", enabled = true });
                Close();
            };
            return Stack(Head(Ic.Heart, "#FBBF24", Pink, "Tudo pronto!"),
                Text($"Prazer, {(nome.Length > 0 ? nome : "você")}! Já tenho o que preciso para começar."),
                Tip("WhatsApp, YouTube, Instagram e casa inteligente você conecta depois, em cada aba. Cada um pede o que precisa na primeira vez e explica o passo a passo."),
                go, status);
        }, () => Task.FromResult(true)));

        Go(0);
    }

    static void Close()
    {
        if (_layer?.Parent is Panel p) p.Children.Remove(_layer);
        _layer = null;
    }

    // ---------- peças ----------
    static StackPanel Stack(params UIElement[] items) { var s = new StackPanel(); foreach (var i in items) s.Children.Add(i); return s; }
    static TextBlock Big(string t) { var x = T(t, 26, "#FFFFFF", FontWeights.Bold); x.Margin = new Thickness(0, 0, 0, 12); x.TextWrapping = TextWrapping.Wrap; return x; }
    /// <summary>Título com ícone vetorial num quadradinho em degradê com brilho (no lugar dos emojis).</summary>
    static FrameworkElement Head(string icon, string c1, string c2, string title)
    {
        var g = Glyph(icon, Brushes.White, 22, 2);
        g.HorizontalAlignment = HorizontalAlignment.Center;
        g.VerticalAlignment = VerticalAlignment.Center;
        var tile = new Border { Width = 48, Height = 48, CornerRadius = new CornerRadius(14), Child = g, Margin = new Thickness(0, 0, 14, 0),
            Background = new LinearGradientBrush(C(c1), C(c2), 45), Effect = new DropShadowEffect { Color = C(c1), BlurRadius = 22, ShadowDepth = 0, Opacity = 0.6 } };
        var t = Big(title);
        t.Margin = new Thickness(0);
        t.VerticalAlignment = VerticalAlignment.Center;
        var d = new DockPanel { Margin = new Thickness(0, 0, 0, 14) };
        DockPanel.SetDock(tile, Dock.Left);
        d.Children.Add(tile);
        d.Children.Add(t);
        return d;
    }

    static TextBlock Text(string t) { var x = T(t, 14, "#DDD6FE"); x.TextWrapping = TextWrapping.Wrap; x.Margin = new Thickness(0, 0, 0, 8); return x; }
    static TextBlock Label(string t) { var x = T(t, 12.5, "#F9A8D4", FontWeights.SemiBold); x.Margin = new Thickness(0, 12, 0, 4); return x; }

    static Border Tip(string t)
    {
        var x = T(t, 12.5, "#E9E3FF");
        x.TextWrapping = TextWrapping.Wrap;
        var ico = Glyph(Ic.Spark, B(Cyan), 15);
        ico.Margin = new Thickness(0, 1, 10, 0);
        ico.VerticalAlignment = VerticalAlignment.Top;
        var row = new DockPanel();
        DockPanel.SetDock(ico, Dock.Left);
        row.Children.Add(ico);
        row.Children.Add(x);
        return new Border { Child = row, Padding = new Thickness(14, 10, 14, 10), Margin = new Thickness(0, 10, 0, 4), CornerRadius = new CornerRadius(12), Background = BA(Cyan, 0x18), BorderBrush = BA(Cyan, 0x55), BorderThickness = new Thickness(1) };
    }

    static FrameworkElement Numbered(int n, string t)
    {
        var dot = new Border { Width = 26, Height = 26, CornerRadius = new CornerRadius(13), Background = B(Pink), Child = T(n.ToString(), 13, "#FFFFFF", FontWeights.Bold), Margin = new Thickness(0, 0, 10, 0), VerticalAlignment = VerticalAlignment.Top };
        ((TextBlock)dot.Child).HorizontalAlignment = HorizontalAlignment.Center;
        ((TextBlock)dot.Child).VerticalAlignment = VerticalAlignment.Center;
        var x = T(t, 13.5, "#F3EFFF");
        x.TextWrapping = TextWrapping.Wrap;
        x.VerticalAlignment = VerticalAlignment.Center;
        var d = new DockPanel { Margin = new Thickness(0, 3, 0, 3) };
        DockPanel.SetDock(dot, Dock.Left);
        d.Children.Add(dot);
        d.Children.Add(x);
        return d;
    }

    static TextBox Box(string value, string hint)
    {
        var b = new TextBox { Text = value, FontSize = 14, Padding = new Thickness(12, 8, 12, 8), Foreground = Brushes.White, CaretBrush = Brushes.White, Background = BA("#FFFFFF", 0x10), BorderBrush = BA(Violet, 0x66), ToolTip = hint };
        b.Resources.Add(typeof(Border), new Style(typeof(Border)) { Setters = { new Setter(Border.CornerRadiusProperty, new CornerRadius(10)) } });
        var hintBrush = new VisualBrush(new TextBlock { Text = hint, Foreground = BA("#FFFFFF", 0x55), FontSize = 13, Margin = new Thickness(14, 0, 0, 0) }) { AlignmentX = AlignmentX.Left, Stretch = Stretch.None };
        void Paint() => b.Background = b.Text.Length == 0 ? hintBrush : BA("#FFFFFF", 0x10);
        b.TextChanged += (_, _) => Paint();
        Paint();
        return b;
    }

    static FrameworkElement KeyRow(int i, TextBox[] boxes, bool[] ok)
    {
        var box = Box("", i == 0 ? "Chave 1 (obrigatória) — AIza…" : $"Chave {i + 1} (recomendada)");
        boxes[i] = box;
        var result = T("", 12, "#A99BD6");
        result.VerticalAlignment = VerticalAlignment.Center;
        result.Margin = new Thickness(10, 0, 0, 0);
        result.Width = 170;
        result.TextWrapping = TextWrapping.Wrap;
        var test = Pill("Testar", Cyan, false, () => { });
        test.Margin = new Thickness(10, 0, 0, 0);
        test.VerticalAlignment = VerticalAlignment.Center;
        test.MouseLeftButtonUp += async (_, _) =>
        {
            var k = box.Text.Trim();
            if (k.Length == 0) { result.Text = "cole a chave antes"; return; }
            if (Preview) { ok[i] = k.StartsWith("AIza"); result.Text = ok[i] ? "✔ chave funcionando (prévia)" : "✖ chave inválida (prévia)"; result.Foreground = B(ok[i] ? Green : Red); return; }
            result.Text = "testando…";
            result.Foreground = B("#A99BD6");
            var r = await Api.Send("/api/keys/test", new { key = k });
            ok[i] = r.At("data", "ok").Bool();
            result.Text = (ok[i] ? "✔ " : "✖ ") + r.At("data", "message").Str(ok[i] ? "chave funcionando" : "chave inválida");
            result.Foreground = B(ok[i] ? Green : Red);
        };
        box.TextChanged += (_, _) => { ok[i] = false; result.Text = ""; };
        var row = new DockPanel { Margin = new Thickness(0, 4, 0, 4) };
        DockPanel.SetDock(result, Dock.Right);
        DockPanel.SetDock(test, Dock.Right);
        row.Children.Add(result);
        row.Children.Add(test);
        row.Children.Add(box);
        return row;
    }

    static Border Chip(string label, bool on, Action pick)
    {
        var c = new Border { Padding = new Thickness(14, 8, 14, 8), Margin = new Thickness(0, 0, 8, 8), CornerRadius = new CornerRadius(12), BorderThickness = new Thickness(1), Cursor = Cursors.Hand, Tag = on,
            Child = new TextBlock { Text = label, FontSize = 13, Foreground = Brushes.White, FontFamily = new FontFamily("Segoe UI Emoji, Segoe UI") } };
        c.MouseLeftButtonUp += (_, _) => { pick(); if (c.Parent is Panel p) { foreach (var o in p.Children.OfType<Border>()) o.Tag = false; c.Tag = true; Radio(p); } };
        return c;
    }

    static void Radio(Panel p)
    {
        foreach (var c in p.Children.OfType<Border>())
        {
            var on = c.Tag is true;
            c.Background = on ? BA(Pink, 0x55) : BA("#FFFFFF", 0x0C);
            c.BorderBrush = on ? B(Pink) : BA(Violet, 0x44);
        }
    }

    static readonly (string Label, string Key, string Icon, string Color)[] Estilos =
    {
        ("Brincalhona", "zoeira", Ic.Spark, "#F59E0B"), ("Carinhosa", "carinhosa", Ic.Heart, "#EC4899"), ("Séria e direta", "profissional", Ic.Target, "#22D3EE"),
        ("Sarcástica", "sarcástica", Ic.Bubble, "#A855F7"), ("Calma (padrão)", "padrao", Ic.Leaf, "#34D399"),
    };

    static readonly (string Key, string Label, string Color)[] Tracos =
    {
        ("humor", "Humor e piadas", "#FBBF24"), ("sarcasmo", "Sarcasmo", "#A855F7"), ("ironia", "Ironia", "#C084FC"), ("deboche", "Deboche", "#F472B6"),
        ("provocacoes", "Provocações", "#FB7185"), ("palavroes", "Palavrões", "#EF4444"), ("carinho", "Carinho", "#EC4899"), ("paciencia", "Paciência", "#34D399"),
        ("formalidade", "Formalidade", "#22D3EE"), ("proatividade", "Quanto eu puxo assunto sozinha", "#60A5FA"),
    };

    static Dictionary<string, double> V(double humor, double sarc, double iron, double deb, double prov, double pal, double car, double pac, double form, double proa) => new()
    {
        ["humor"] = humor, ["sarcasmo"] = sarc, ["ironia"] = iron, ["deboche"] = deb, ["provocacoes"] = prov, ["palavroes"] = pal,
        ["carinho"] = car, ["paciencia"] = pac, ["formalidade"] = form, ["proatividade"] = proa,
    };

    // mesmos valores dos estilos do servidor (services/kira_settings.py)
    static readonly Dictionary<string, Dictionary<string, double>> PresetValores = new()
    {
        ["padrao"] = V(.70, .50, .45, .40, .25, .25, .60, .70, .15, .50),
        ["zoeira"] = V(.95, .80, .75, .75, .70, .70, .50, .50, .00, .70),
        ["carinhosa"] = V(.60, .15, .10, .10, .10, .05, .95, .90, .15, .60),
        ["profissional"] = V(.25, .05, .05, .00, .00, .00, .40, .70, .75, .40),
        ["sarcástica"] = V(.70, .90, .85, .65, .50, .30, .40, .50, .15, .50),
    };

    /// <summary>Frase de exemplo montada a partir dos controles (muda enquanto arrasta).</summary>
    static string Exemplo(Dictionary<string, double> v)
    {
        double G(string k) => v.TryGetValue(k, out var x) ? x : 0.5;
        var parts = new List<string>();
        parts.Add(G("formalidade") > 0.6 ? "Olá! Coloquei a música que você pediu." : G("carinho") > 0.75 ? "Oii, que bom te ver! Já coloquei a sua música." : "E aí! Botei a música que você pediu.");
        if (G("sarcasmo") > 0.6) parts.Add("Porque apertar o play sozinho seria esforço demais, né?");
        else if (G("ironia") > 0.6) parts.Add("Nossa, que pedido difícil, quase não consegui.");
        if (G("deboche") > 0.6 || G("provocacoes") > 0.6) parts.Add("Da próxima vez quem escolhe sou eu.");
        if (G("palavroes") > 0.5) parts.Add("Porra, essa ficou boa demais!");
        else if (G("humor") > 0.75) parts.Add("Já pode dançar, hein!");
        if (G("carinho") > 0.75 && G("formalidade") <= 0.6) parts.Add("Qualquer coisa tô aqui, tá?");
        if (G("paciencia") < 0.3) parts.Add("E não demora pra pedir a próxima.");
        if (G("proatividade") > 0.65) parts.Add("Quer que eu monte uma playlist com outras parecidas?");
        return "\"" + string.Join(" ", parts) + "\"";
    }

    static Border StyleChip(string icon, string color, string label, bool on, Action pick)
    {
        var g = Glyph(icon, Brushes.White, 14, 2);
        g.HorizontalAlignment = HorizontalAlignment.Center;
        g.VerticalAlignment = VerticalAlignment.Center;
        var dot = new Border { Width = 26, Height = 26, CornerRadius = new CornerRadius(8), Child = g, Margin = new Thickness(0, 0, 9, 0), Background = new LinearGradientBrush(C(color), A(color, 0x88), 45) };
        var row = new StackPanel { Orientation = Orientation.Horizontal };
        row.Children.Add(dot);
        row.Children.Add(new TextBlock { Text = label, FontSize = 13, Foreground = Brushes.White, VerticalAlignment = VerticalAlignment.Center });
        var c = new Border { Padding = new Thickness(8, 6, 14, 6), Margin = new Thickness(0, 0, 8, 8), CornerRadius = new CornerRadius(12), BorderThickness = new Thickness(1), Cursor = Cursors.Hand, Tag = on, Child = row };
        c.MouseLeftButtonUp += (_, _) => pick();
        return c;
    }

    static object Inner(Border pill) => pill.Child is TextBlock t ? t : (pill.Child as Panel)?.Children.OfType<TextBlock>().First() ?? new TextBlock();

    static void OpenUrl(string url)
    {
        try { System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(url) { UseShellExecute = true }); } catch (Exception) { }
    }

    static void Flash(string text) => MessageBox.Show(text, "Kira", MessageBoxButton.OK, MessageBoxImage.Information);
}
