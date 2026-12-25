using System.Net.Http;
using System.Net.Http.Json;
using System.Text.Json;

namespace KiraWpf;

/// <summary>Leituras e comandos das abas na Kira de verdade (2026-11-21). Sem a Kira ligada, tudo devolve null.</summary>
public static class Api
{
    private static readonly HttpClient Http = new() { BaseAddress = new Uri(KiraLink.BaseUrl), Timeout = TimeSpan.FromSeconds(10) };

    /// <summary>A Kira está ligada (Kira WPF.bat)? Sem ela as abas mostram exemplos.</summary>
    public static bool Live { get; set; }

    public static async Task<JsonElement?> Get(string path)
    {
        if (!Live) return null;
        try
        {
            using var doc = JsonDocument.Parse(await Http.GetStringAsync(path));
            return doc.RootElement.Clone();
        }
        catch (Exception)
        {
            return null;
        }
    }

    public static async Task<string?> GetText(string path)
    {
        if (!Live) return null;
        try { return await Http.GetStringAsync(path); }
        catch (Exception) { return null; }
    }

    public static async Task<JsonElement?> Send(string path, object body, string method = "POST")
    {
        if (!Live) return null;
        try
        {
            var req = new HttpRequestMessage(new HttpMethod(method), path) { Content = JsonContent.Create(body) };
            var resp = await Http.SendAsync(req);
            using var doc = JsonDocument.Parse(await resp.Content.ReadAsStringAsync());
            return doc.RootElement.Clone();
        }
        catch (Exception)
        {
            return null;
        }
    }

    // ---------- leitura tolerante (o JSON da Kira varia um pouco entre rotas) ----------

    public static JsonElement? At(this JsonElement? e, params string[] path)
    {
        if (e is not JsonElement cur) return null;
        foreach (var key in path)
        {
            if (cur.ValueKind != JsonValueKind.Object || !cur.TryGetProperty(key, out var next)) return null;
            cur = next;
        }
        return cur;
    }

    public static string Str(this JsonElement? e, string fallback = "") => e is JsonElement v
        ? v.ValueKind switch { JsonValueKind.String => v.GetString() ?? fallback, JsonValueKind.Number => v.GetRawText(), JsonValueKind.True => "sim", JsonValueKind.False => "não", _ => fallback }
        : fallback;

    public static double Num(this JsonElement? e, double fallback = 0) => e is JsonElement v && v.ValueKind == JsonValueKind.Number ? v.GetDouble() : fallback;

    public static bool Bool(this JsonElement? e, bool fallback = false) => e is JsonElement v ? v.ValueKind == JsonValueKind.True || (v.ValueKind != JsonValueKind.False && fallback) : fallback;

    public static IEnumerable<JsonElement> Items(this JsonElement? e) => e is JsonElement v && v.ValueKind == JsonValueKind.Array ? v.EnumerateArray() : Enumerable.Empty<JsonElement>();
}
