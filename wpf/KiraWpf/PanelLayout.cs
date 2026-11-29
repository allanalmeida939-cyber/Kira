using System.IO;
using System.Text.Json;

namespace KiraWpf;

/// <summary>
/// Onde o usuário deixou cada painel (posição e tamanho), guardado em %LOCALAPPDATA%\KiraWpf\layout.json (2026-11-24):
/// ao abrir de novo, o painel volta do jeito que ficou.
/// </summary>
public static class PanelLayout
{
    public sealed class Box { public double X { get; set; } = double.NaN; public double Y { get; set; } = double.NaN; public double W { get; set; } = double.NaN; public double H { get; set; } = double.NaN; }

    private static readonly string FilePath = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "layout.json");
    private static Dictionary<string, Box>? _all;
    private static readonly JsonSerializerOptions Opt = new() { NumberHandling = System.Text.Json.Serialization.JsonNumberHandling.AllowNamedFloatingPointLiterals };

    private static Dictionary<string, Box> All()
    {
        if (_all is not null) return _all;
        try { _all = JsonSerializer.Deserialize<Dictionary<string, Box>>(File.ReadAllText(FilePath), Opt); } catch { }
        return _all ??= new();
    }

    public static Box? Get(string? key) => key is not null && All().TryGetValue(key, out var b) ? b : null;

    public static void Pos(string? key, double x, double y) => Put(key, b => { b.X = Math.Round(x); b.Y = Math.Round(y); });

    public static void Size(string? key, double w, double h) => Put(key, b => { b.W = Math.Round(w); b.H = Math.Round(h); });

    private static void Put(string? key, Action<Box> set)
    {
        if (string.IsNullOrEmpty(key)) return;
        var all = All();
        if (!all.TryGetValue(key, out var b)) all[key] = b = new Box();
        set(b);
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(FilePath)!);
            File.WriteAllText(FilePath, JsonSerializer.Serialize(all, Opt));
        }
        catch { }
    }
}
