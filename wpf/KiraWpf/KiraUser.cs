using System.IO;
using System.Text.Json;

namespace KiraWpf;

/// <summary>Instalador (passo 5): o nome que o usuário escolheu (agent/data/user_profile.json, "nome_preferido").</summary>
public static class KiraUser
{
    static (DateTime At, string Value) _cache;

    public static string Name
    {
        get
        {
            if (_cache.Value is { Length: > 0 } && DateTime.Now - _cache.At < TimeSpan.FromSeconds(5)) return _cache.Value;
            var name = "";
            try
            {
                for (var d = new DirectoryInfo(AppContext.BaseDirectory); d is not null; d = d.Parent)
                {
                    var f = Path.Combine(d.FullName, "agent", "data", "user_profile.json");
                    if (!File.Exists(f)) continue;
                    using var doc = JsonDocument.Parse(File.ReadAllText(f));
                    foreach (var key in new[] { "nome_preferido", "nome_completo" })
                        if (doc.RootElement.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.String && v.GetString()!.Trim().Length > 0) { name = v.GetString()!.Trim(); break; }
                    break;
                }
            }
            catch (Exception) { }
            _cache = (DateTime.Now, name.Length > 0 ? name : "Usuário");
            return _cache.Value;
        }
    }
}
