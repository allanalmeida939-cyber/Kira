using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Painel "Janelas" (2026-11-21), como o menu Janela da web: janelas abertas, janelas fixas (perfis que a Kira lembra)
/// e criar uma nova. A Kira enxerga as mesmas janelas ("mostra isso na janela 2").
/// </summary>
public static partial class Views
{
    public static async Task<Border> JanelasLive(Action close)
    {
        var body = new StackPanel { Margin = new Thickness(18, 8, 18, 14) };
        var panel = Chrome(Ic.Windows, "#60A5FA", "#7C3AED", "Janelas", "Janelas extras da Kira", close, Scroll(body), 430, 540);
        await FillJanelas(body);
        return panel;
    }

    static async Task FillJanelas(StackPanel body)
    {
        body.Children.Clear();
        var r = await Api.Get("/api/ui/windows");
        if (r is null)
        {
            body.Children.Add(Note("Não consegui ler as janelas agora."));
            return;
        }
        async void Do(Task<JsonElement?> act) { await act; await Task.Delay(900); await FillJanelas(body); }

        var actions = new WrapPanel { Margin = new Thickness(0, 0, 0, 6) };
        actions.Add(Pill("+ Nova janela", "#60A5FA", true, () => Do(Api.Send("/api/ui/windows", new { }))),
                    Pill("+ Nova janela fixa", "#A78BFA", false, () => Do(Api.Send("/api/ui/profiles", new { }))));
        body.Children.Add(actions);
        body.Children.Add(Note("Fale com a Kira: \"abre a janela 2\", \"fecha a janela 2\", \"muda o nome da janela 2 para Painel TV\", \"põe o clima na janela 2\"."));

        body.Children.Add(Label("Abertas agora"));
        var wins = r.At("windows").Items().ToList();
        if (wins.Count == 0) body.Children.Add(Note("Nenhuma janela extra aberta."));
        foreach (var w in wins)
        {
            var x = (JsonElement?)w;
            var id = x.At("windowId").Str(x.At("id").Str());
            var btns = new StackPanel { Orientation = Orientation.Horizontal };
            btns.Add(Pill("Fechar", "#F43F5E", false, () => Do(Api.Send("/api/ui/windows/" + id, new { }, "DELETE"))));
            var widgets = x.At("widgets").Items().Count();
            body.Children.Add(Row(x.At("title").Str(x.At("name").Str(id)), $"{x.At("state").Str("aberta")} · {widgets} widget(s)", btns));
        }

        body.Children.Add(Label("Janelas fixas"));
        var profs = r.At("profiles").Items().ToList();
        if (profs.Count == 0) body.Children.Add(Note("Nenhuma janela fixa. Fixa = a Kira lembra o lugar e os widgets."));
        foreach (var p in profs)
        {
            var x = (JsonElement?)p;
            var pid = x.At("id").Str();
            var btns = new StackPanel { Orientation = Orientation.Horizontal };
            var isOpen = x.At("open").Bool();
            var name = x.At("name").Str(pid);
            var nameBox = new TextBox { Text = name, Width = 150, Height = 30, Visibility = Visibility.Collapsed, Margin = new Thickness(0, 0, 6, 0) };
            void SaveName() { var n = nameBox.Text.Trim(); if (n.Length > 0 && n != name) Do(Api.Send("/api/ui/profiles/" + pid, new { name = n }, "PATCH")); else nameBox.Visibility = Visibility.Collapsed; }
            nameBox.KeyDown += (_, e) => { if (e.Key == System.Windows.Input.Key.Enter) SaveName(); };
            btns.Add(nameBox,
                     Pill("Renomear", "#60A5FA", false, () => { if (nameBox.Visibility == Visibility.Visible) SaveName(); else { nameBox.Visibility = Visibility.Visible; nameBox.Focus(); nameBox.SelectAll(); } }),
                     isOpen ? Pill("Fechar", "#F43F5E", false, () => Do(Api.Send("/api/ui/windows/" + x.At("windowId").Str(), new { }, "DELETE")))
                            : Pill("Abrir", "#A78BFA", false, () => Do(Api.Send("/api/ui/windows", new { profileId = pid }))),
                     Pill("Apagar", "#F43F5E", false, () => Do(Api.Send("/api/ui/profiles/" + pid, new { }, "DELETE"))));
            ((FrameworkElement)btns.Children[2]).Margin = new Thickness(6, 0, 0, 0);
            ((FrameworkElement)btns.Children[3]).Margin = new Thickness(6, 0, 0, 0);
            var sub = isOpen ? "aberta agora" : "fechada";
            if (x.At("openOnStart").Bool()) sub += " · abre junto com a Kira";
            body.Children.Add(Row(name, sub, btns));
        }
        var summary = r.At("summary").Str();
        if (summary.Length > 0) body.Children.Add(Note("A Kira vê assim: " + summary));
    }
}
