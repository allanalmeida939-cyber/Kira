using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>Estudos com os dados reais (2026-11-21): Cursos, Plano, Aulas, Fontes, Simulados, Revisões e Desempenho.</summary>
public static partial class Views
{
    static string When(string iso) => DateTime.TryParse(iso, out var d) ? d.ToString("dd/MM HH:mm") : iso;

    static Border MasteryBar(double value, double target, string color)
    {
        var g = new Grid { Height = 8, Margin = new Thickness(0, 4, 0, 2) };
        g.Children.Add(new Border { CornerRadius = new CornerRadius(4), Background = BA("#FFFFFF", 0x14) });
        var fill = new Border { CornerRadius = new CornerRadius(4), HorizontalAlignment = HorizontalAlignment.Left, Background = new LinearGradientBrush(A(color, 0x90), C(color), 0) };
        var mark = new Border { Width = 2, Background = BA("#FFFFFF", 0x99), HorizontalAlignment = HorizontalAlignment.Left };
        g.Children.Add(fill);
        g.Children.Add(mark);
        g.SizeChanged += (_, _) =>
        {
            fill.Width = g.ActualWidth * Math.Clamp(value / 100.0, 0, 1);
            mark.Margin = new Thickness(g.ActualWidth * Math.Clamp(target / 100.0, 0, 1), 0, 0, 0);
        };
        return new Border { Child = g };
    }

    static FrameworkElement Section(string title, string sub, params UIElement[] items)
    {
        var s = new StackPanel();
        s.Children.Add(T(title, 22, "#FFFFFF", FontWeights.Bold));
        s.Children.Add(Note(sub));
        foreach (var i in items) s.Children.Add(i);
        return Scroll(s);
    }

    static FrameworkElement Empty(string title, string text, string ask) => Section(title, text, Note("Peça para a Kira: " + ask));

    static FrameworkElement? StudyLiveSection(string name, JsonElement? w)
    {
        var d = w.At("detail");
        switch (name)
        {
            case "Cursos":
            {
                var cards = w.At("courses").Items().Select(c =>
                {
                    var x = (JsonElement?)c;
                    var card = Card("#F87171", Ic.Target, x.At("name").Str(), x.At("kind").Str() + (x.At("organization").Str() is { Length: > 0 } o ? " · " + o : ""), out var b);
                    b.Children.Add(Cols(3, Stat(x.At("subjects").Str("0"), "matérias", "#F87171"), Stat(x.At("quizzes_completed").Str("0") + "/" + x.At("quizzes").Str("0"), "simulados", "#A78BFA"), Stat(x.At("accuracy").Num().ToString("0") + "%", "acerto", "#22D3EE")));
                    b.Children.Add(Note(x.At("exam_date").Str() is { Length: > 0 } ed ? "Prova: " + ed : "Data da prova não definida."));
                    return (UIElement)card;
                }).ToArray();
                return cards.Length == 0 ? Empty("Cursos", "Nenhum curso ainda.", "\"cria um curso para o concurso X\".") : Section("Cursos", "Cursos e concursos que a Kira acompanha.", Columns(2, cards));
            }
            case "Plano":
            {
                var card = Card("#60A5FA", Ic.Edu, "Matérias e domínio", "A barra branca é a meta.", out var b);
                foreach (var sj in d.At("subjects").Items())
                {
                    var x = (JsonElement?)sj;
                    var s = new StackPanel { Margin = new Thickness(0, 0, 0, 12) };
                    var head = new DockPanel();
                    var pct = T($"{x.At("mastery").Num():0}% / meta {x.At("target_mastery").Num():0}%", 11, "#A99BD6");
                    DockPanel.SetDock(pct, System.Windows.Controls.Dock.Right);
                    head.Children.Add(pct);
                    head.Children.Add(T(x.At("name").Str(), 13, "#F3EFFF", FontWeights.SemiBold));
                    s.Children.Add(head);
                    s.Children.Add(MasteryBar(x.At("mastery").Num(), x.At("target_mastery").Num(), "#60A5FA"));
                    s.Children.Add(Note($"{x.At("attempts").Num():0} tentativa(s) · peso {x.At("weight").Num():0.#}"));
                    b.Children.Add(s);
                }
                if (b.Children.Count == 0) b.Children.Add(Note("Nenhuma matéria cadastrada."));
                var tc = Card("#34D399", Ic.Clock, "Tarefas", null, out var tb);
                foreach (var t in d.At("tasks").Items())
                    tb.Children.Add(Row(((JsonElement?)t).At("title").Str(((JsonElement?)t).At("description").Str()), ((JsonElement?)t).At("due_at").Str(), new Border()));
                if (tb.Children.Count == 0) tb.Children.Add(Note("Sem tarefas pendentes. Peça: \"Kira, monta meu plano de estudo da semana\"."));
                return Section("Plano", d.At("course", "name").Str() + " · o que estudar e quanto você já domina.", Columns(2, card, tc));
            }
            case "Aulas":
            {
                var ls = d.At("lessons").Items().Select(l => (UIElement)Row(((JsonElement?)l).At("title").Str(((JsonElement?)l).At("topic").Str()), When(((JsonElement?)l).At("created_at").Str()), new Border())).ToArray();
                return ls.Length == 0 ? Empty("Aulas", "Nenhuma aula dada ainda.", "\"me dá uma aula de concordância verbal\".") : Section("Aulas", "Aulas que a Kira já deu.", ls);
            }
            case "Fontes":
            {
                var ms = d.At("materials").Items().Select(m =>
                {
                    var x = (JsonElement?)m;
                    var url = x.At("url").Str();
                    var open = Pill(x.At("official").Bool() ? "oficial · abrir" : "abrir", "#34D399", false, () => _ = Api.Send("/api/ui/open-external", new { url }));
                    return (UIElement)Row(x.At("title").Str(), x.At("source").Str() + " · " + x.At("status").Str(), open);
                }).ToArray();
                return ms.Length == 0 ? Empty("Fontes", "Nenhum material ainda.", "\"procura o edital e as provas antigas\".") : Section("Fontes", "Editais, provas e materiais encontrados.", ms);
            }
            case "Simulados":
            {
                var qs = d.At("quiz_history").Items().Select(q =>
                {
                    var x = (JsonElement?)q;
                    var sc = x.At("score").Str() is { Length: > 0 } v ? "nota " + v : "não terminado";
                    return (UIElement)Row(x.At("topic").Str(), When(x.At("created_at").Str()) + " · " + sc, new Border());
                }).ToArray();
                return qs.Length == 0 ? Empty("Simulados", "Nenhum simulado ainda.", "\"faz um simulado de português\".") : Section("Simulados", $"Média {d.At("average_score").Num():0.0} · acerto {d.At("accuracy").Num():0}%", qs);
            }
            case "Revisões":
            {
                var items = d.At("reviews").Items().Concat(d.At("errors").Items()).Select(r =>
                {
                    var x = (JsonElement?)r;
                    return (UIElement)Row(x.At("topic").Str(x.At("subject_name").Str()), "revisar em " + When(x.At("next_review_at").Str()) + (x.At("resolved_at").Str() is { Length: > 0 } ? " · resolvido" : ""), new Border());
                }).ToArray();
                return items.Length == 0 ? Empty("Revisões", "Nada para revisar.", "\"o que eu preciso revisar?\".") : Section("Revisões", "Erros dos simulados e revisões marcadas.", items);
            }
            case "Desempenho":
            {
                var sum = w.At("summary");
                var list = new List<UIElement>
                {
                    Cols(4, Stat(sum.At("study_hours").Num().ToString("0.0"), "horas", "#F472B6"), Stat(sum.At("quizzes_completed").Str("0"), "simulados", "#A78BFA"),
                        Stat(sum.At("accuracy").Num().ToString("0") + "%", "acerto", "#22D3EE"), Stat(sum.At("streak_days").Str("0"), "dias seguidos", "#FBBF24")),
                };
                foreach (var sj in d.At("subjects").Items())
                {
                    var x = (JsonElement?)sj;
                    var s = new StackPanel { Margin = new Thickness(0, 0, 0, 8) };
                    s.Children.Add(T(x.At("name").Str(), 12.5, "#F3EFFF"));
                    s.Children.Add(MasteryBar(x.At("mastery").Num(), x.At("target_mastery").Num(), "#F472B6"));
                    list.Add(s);
                }
                return Section("Desempenho", "Como você está indo.", list.ToArray());
            }
        }
        return null;
    }
}
