using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Configurações > Tela de bloqueio (2026-11-22): prévia da tela de verdade (com os dados reais) em que o usuário arrasta o
/// cartão e cada bloco para onde quiser; liga/desliga os blocos; escolhe o fundo do monitor principal e o dos outros
/// monitores (com o tamanho ideal de cada um); recado, cidade do clima e quanto escurecer o fundo. Salva na hora.
/// </summary>
public static partial class Views
{
    static FrameworkElement TelaBloqueio()
    {
        var cfg = LockConfig.Load();
        var col = new StackPanel();
        var w = SystemParameters.PrimaryScreenWidth;
        var h = SystemParameters.PrimaryScreenHeight;
        var preview = new Border { CornerRadius = new CornerRadius(14), BorderThickness = new Thickness(1), BorderBrush = BA("#C084FC", 0x55), ClipToBounds = true, HorizontalAlignment = HorizontalAlignment.Stretch };
        FrameworkElement Build(bool big)
        {
            var scale = Math.Clamp(h / 900.0, 0.75, 1.4);
            var clock = T(DateTime.Now.ToString("HH:mm"), 64, "#FFFFFF");
            var date = T(DateTime.Now.ToString("dddd, d 'de' MMMM"), 15, "#C4B5FD");
            var card = LockDesign.Card(clock, date, LockDesign.FakePass(scale), null, scale);
            var refs = new Dictionary<string, (TextBlock Value, TextBlock Sub)>();
            var screen = LockDesign.Compose(cfg, w, h, card, scale, refs, (kind, x, y) =>
            {
                cfg.Blocks[kind].X = x;
                cfg.Blocks[kind].Y = y;
                cfg.Save();
            });
            screen.Width = w;
            screen.Height = h;
            // 2026-11-22: reduzida, a tela com sombras ficava embaçada: na prévia sem sombras, texto nítido
            if (!big) StripEffects(screen);
            TextOptions.SetTextFormattingMode(screen, TextFormattingMode.Display);
            RenderOptions.SetBitmapScalingMode(screen, BitmapScalingMode.HighQuality);
            // botão direito num bloco: escolher o estilo dele
            foreach (var el in screen.Children.OfType<Canvas>().SelectMany(c => c.Children.OfType<FrameworkElement>()))
            {
                if (el.Tag is not string kind || kind == "card") continue;
                el.MouseRightButtonUp += (_, e) =>
                {
                    e.Handled = true;
                    var menu = new ContextMenu();
                    var names = MainWindow.LockDeskKind(kind) is { } dk ? MainWindow.StyleNamesForLock(dk) : LockConfig.StyleNames;
                    var first = MainWindow.LockDeskKind(kind) is null ? 0 : 1;
                    for (var i = first; i < names.Length + first; i++)
                    {
                        var st = i;
                        var item = new MenuItem { Header = (cfg.Blocks[kind].Style == st ? "✓ " : "   ") + names[st - first] };
                        item.Click += (_, _) => { cfg.Blocks[kind].Style = st; cfg.Save(); Redraw(); };
                        menu.Items.Add(item);
                    }
                    menu.IsOpen = true;
                };
            }
            _ = LockDesign.Fill(cfg, refs);
            return new Viewbox { Child = screen, Stretch = Stretch.Uniform };
        }
        void Redraw() => preview.Child = Build(false);
        Redraw();
        col.Children.Add(Label("Prévia (arraste o cartão e os blocos)"));
        col.Children.Add(preview);
        col.Children.Add(Note("Arraste o cartão e os blocos. Botão direito num bloco = estilo dele (Vidro, Tecnológico, Redondo, Quadrado, Transparente). Os outros monitores mostram o fundo deles com o rosto e \"Kira bloqueada\"."));
        col.Children.Add(Pill("Ver grande (do tamanho real)", "#22D3EE", false, () =>
        {
            var win = new Window { Title = "Prévia do bloqueio", WindowState = WindowState.Maximized, Background = Brushes.Black, Content = Build(true) };
            win.KeyDown += (_, e) => { if (e.Key == System.Windows.Input.Key.Escape) win.Close(); };
            win.Closed += (_, _) => Redraw();
            win.Show();
        }));

        col.Children.Add(Label("Blocos"));
        var chips = new WrapPanel();
        foreach (var (kind, label) in LockConfig.Kinds)
        {
            var k = kind;
            var on = cfg.Blocks[k].On;
            Border? pill = null;
            pill = Pill((on ? "✓ " : "+ ") + label, "#A855F7", on, () =>
            {
                cfg.Blocks[k].On = !cfg.Blocks[k].On;
                cfg.Save();
                ((TextBlock)pill!.Child).Text = (cfg.Blocks[k].On ? "✓ " : "+ ") + label;
                pill.Background = cfg.Blocks[k].On ? new LinearGradientBrush(C("#A855F7"), A("#A855F7", 0xB0), 0) : BA("#A855F7", 0x22);
                Redraw();
            });
            chips.Children.Add(pill);
        }
        col.Children.Add(chips);

        TextBox Field(string value, Action<string> save)
        {
            var box = new TextBox { Text = value, Height = 34, FontSize = 13, Padding = new Thickness(10, 6, 10, 6), Foreground = Brushes.White, Background = BA("#FFFFFF", 0x10), BorderBrush = BA("#C084FC", 0x55), CaretBrush = Brushes.White, MaxWidth = 420, HorizontalAlignment = HorizontalAlignment.Left, Width = 420 };
            box.LostFocus += (_, _) => { save(box.Text.Trim()); cfg.Save(); Redraw(); };
            box.KeyDown += (_, e) => { if (e.Key == System.Windows.Input.Key.Enter) { save(box.Text.Trim()); cfg.Save(); Redraw(); } };
            return box;
        }
        // 2026-11-24: senha e rosto (UniFace) para destravar; o rosto falhou -> a senha digitada sempre vale
        col.Children.Add(Label("Senha e rosto para destravar"));
        PasswordBox Pw() => new() { Height = 36, Width = 220, FontSize = 13, Padding = new Thickness(12, 0, 10, 0), VerticalContentAlignment = VerticalAlignment.Center, Foreground = Brushes.White, Background = BA("#FFFFFF", 0x10), BorderBrush = BA("#C084FC", 0x55), CaretBrush = Brushes.White };
        StackPanel Labeled(string label, UIElement box) => new() { Margin = new Thickness(0, 0, 14, 8), Children = { new TextBlock { Text = label, FontSize = 11.5, Foreground = B("#A99BD6"), Margin = new Thickness(2, 0, 0, 4) }, box } };
        var oldPw = Pw();
        var newPw = Pw();
        var faceMsg = Note("");
        var faceState = Note("");
        // 2026-11-29: sem senha ainda = só "Nova senha" + "Criar senha" (antes pedia "senha atual" e confundia quem nunca criou)
        var pwState = Note("");
        var oldBox = Labeled("Senha atual", oldPw);
        var hasPw = false;
        async void RefreshFace()
        {
            var st = await Api.Get("/api/lock/state");
            faceState.Text = st is not null && st.At("has_face").Bool() ? "✓ Rosto cadastrado" : "Nenhum rosto cadastrado";
            hasPw = st is not null && st.At("has_password").Bool();
            oldBox.Visibility = hasPw ? Visibility.Visible : Visibility.Collapsed;
            pwState.Text = hasPw ? "✓ Já existe uma senha. Para trocar, digite a atual e a nova. Esqueceu? Use \"Esqueci a senha\"." : "Nenhuma senha criada ainda. Digite uma nova senha e clique em Criar senha.";
        }
        RefreshFace();
        col.Children.Add(pwState);
        col.Children.Add(new WrapPanel { Children = { oldBox, Labeled("Nova senha (só letras, mín. 4)", newPw) } });
        var pwRow = new WrapPanel { Margin = new Thickness(0, 2, 0, 0) };
        pwRow.Children.Add(Pill("Salvar / criar senha", "#A855F7", true, async () =>
        {
            if (newPw.Password.Length == 0) { faceMsg.Text = "Digite a nova senha."; newPw.Focus(); return; }
            faceMsg.Text = "Salvando…";
            var r = await Api.Send("/api/lock/password", new { old = hasPw ? oldPw.Password : "", @new = newPw.Password });
            faceMsg.Text = r is null ? "A Kira não respondeu. Tente de novo." : r.At("ok").Bool() ? (hasPw ? "Senha trocada." : "Senha criada! Use ela para destravar a Kira.") : r.At("error").Str("Não consegui salvar.");
            oldPw.Clear(); newPw.Clear();
            RefreshFace();
        }));
        pwRow.Children.Add(Pill("Esqueci a senha: redefinir", "#F59E0B", false, async () =>
        {
            if (newPw.Password.Length == 0) { faceMsg.Text = "Digite a nova senha no campo \"Nova senha\" e clique de novo."; newPw.Focus(); return; }
            if (MessageBox.Show("Redefinir a senha da tela de bloqueio sem a senha atual?", "Kira", MessageBoxButton.YesNo, MessageBoxImage.Question) != MessageBoxResult.Yes) return;
            var r = await Api.Send("/api/lock/password_reset", new { @new = newPw.Password });
            faceMsg.Text = r.At("ok").Bool() ? "Senha redefinida." : r.At("error").Str("Não consegui redefinir.");
            newPw.Clear();
            RefreshFace();
        }));
        col.Children.Add(pwRow);
        col.Children.Add(faceState);
        var faceRow = new WrapPanel { Margin = new Thickness(0, 2, 0, 0) };
        faceRow.Children.Add(Pill("Cadastrar rosto", "#22D3EE", true, () => { FacePanel.Open(Window.GetWindow(col)); RefreshFace(); }));
        faceRow.Children.Add(Pill("Apagar rosto", "#F43F5E", false, async () =>
        {
            var r = await Api.Send("/api/lock/face_forget", new { password = oldPw.Password });
            faceMsg.Text = r.At("ok").Bool() ? "Rosto apagado. Só a senha destrava." : r.At("error").Str("Para apagar, digite a senha atual.");
            oldPw.Clear();
            RefreshFace();
        }));
        col.Children.Add(faceRow);
        col.Children.Add(faceMsg);

        col.Children.Add(Label("Recado"));
        col.Children.Add(Field(cfg.Note, v => cfg.Note = v));
        col.Children.Add(Label("Cidade do clima"));
        col.Children.Add(Field(cfg.City, v => cfg.City = v.Length > 0 ? v : "Fortaleza"));

        col.Children.Add(Label("Escurecer o fundo"));
        var dim = new Slider { Minimum = 0, Maximum = 1, Value = cfg.Dim, Width = 300, HorizontalAlignment = HorizontalAlignment.Left };
        dim.PreviewMouseLeftButtonUp += (_, _) => { cfg.Dim = Math.Round(dim.Value, 2); cfg.Save(); Redraw(); };
        col.Children.Add(dim);

        // fundos: monitor principal e os outros, com o tamanho ideal de cada um (o que está ligado agora)
        string Pick()
        {
            var dlg = new Microsoft.Win32.OpenFileDialog { Filter = "Imagens|*.png;*.jpg;*.jpeg;*.bmp;*.webp", Title = "Escolha a imagem de fundo" };
            return dlg.ShowDialog() == true ? dlg.FileName : "";
        }
        string Orient(double a, double b) => a >= b ? "deitado" : "em pé";
        col.Children.Add(Label("Fundo do monitor principal"));
        col.Children.Add(Note($"Tamanho ideal: {w * Dpi():0}×{h * Dpi():0} pixels ({Orient(w, h)}). Imagem maior também serve; ela é cortada para cobrir a tela. Sem imagem = a arte K.I.R.A."));
        var bg1Name = Note(cfg.Bg1.Length > 0 ? System.IO.Path.GetFileName(cfg.Bg1) : "usando a arte padrão");
        var row1 = new WrapPanel();
        row1.Children.Add(Pill("Escolher imagem…", "#60A5FA", true, () => { var f = Pick(); if (f.Length == 0) return; cfg.Bg1 = f; cfg.Save(); bg1Name.Text = System.IO.Path.GetFileName(f); Redraw(); }));
        row1.Children.Add(Pill("Usar a padrão", "#60A5FA", false, () => { cfg.Bg1 = ""; cfg.Save(); bg1Name.Text = "usando a arte padrão"; Redraw(); }));
        col.Children.Add(row1);
        col.Children.Add(bg1Name);

        col.Children.Add(Label("Fundo dos outros monitores"));
        var others = LockCovers.OtherMonitors();
        col.Children.Add(Note(others.Count == 0
            ? "Agora só tem o monitor principal ligado. Quando houver outro, ele usa esta imagem."
            : string.Join("   ·   ", others.Select((m, i) => $"Monitor {i + 2}: tamanho ideal {m.W}×{m.H} pixels ({Orient(m.W, m.H)})"))));
        var bg2Name = Note(cfg.Bg2.Length > 0 ? System.IO.Path.GetFileName(cfg.Bg2) : "igual ao do monitor principal");
        var row2 = new WrapPanel();
        row2.Children.Add(Pill("Escolher imagem…", "#22D3EE", true, () => { var f = Pick(); if (f.Length == 0) return; cfg.Bg2 = f; cfg.Save(); bg2Name.Text = System.IO.Path.GetFileName(f); }));
        row2.Children.Add(Pill("Igual ao principal", "#22D3EE", false, () => { cfg.Bg2 = ""; cfg.Save(); bg2Name.Text = "igual ao do monitor principal"; }));
        col.Children.Add(row2);
        col.Children.Add(bg2Name);
        col.Children.Add(Pill("Voltar ao padrão (tudo)", "#F43F5E", false, () =>
        {
            var fresh = new LockConfig();
            cfg.Bg1 = fresh.Bg1; cfg.Bg2 = fresh.Bg2; cfg.Note = fresh.Note; cfg.City = fresh.City; cfg.Dim = fresh.Dim; cfg.Blocks = fresh.Blocks;
            cfg.Save();
            Redraw();
        }).Also2(p => p.Margin = new Thickness(0, 18, 0, 0)));
        return col;
    }

    static void StripEffects(DependencyObject d)
    {
        if (d is UIElement u) u.Effect = null;
        foreach (var child in LogicalTreeHelper.GetChildren(d).OfType<DependencyObject>()) StripEffects(child);
    }

    /// <summary>Fator de escala do Windows (a WPF mede em "pixels de 96 dpi").</summary>
    static double Dpi()
    {
        try { return PresentationSource.FromVisual(Application.Current.MainWindow)?.CompositionTarget?.TransformToDevice.M11 ?? 1; }
        catch (Exception) { return 1; }
    }
}
