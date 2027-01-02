using System.Globalization;
using System.Text.Json.Nodes;
using Mania.Common.Ai;
using Mania.Common.Ai.Skills;
using Mania.Common.Suite;

namespace ThemeMania.Builder.Asking;

/// <summary>Everything needed to ask one service: what is saved, or what is typed in the settings window.</summary>
/// <param name="Address">the address of the user's own service, or another PC's Ollama (empty: this PC)</param>
public sealed record AiConfig(string Service, string? Key = null, string Model = "", string Address = "", string ImageModel = "", string ImageQuality = "")
{
    public Service Chosen => Asking.Service.Find(Service) ?? throw new AiChatException($"Choose an AI engine in {AskAi.Settings}.");

    public override string ToString() => Service;                   // never the key
}

/// <summary>
/// The AI's settings. The engine and each service's key, model and address are shared with the other Mania programs
/// (Mania.Common.Ai's AiSettings). Before 2.3.0 they were in Theme Mania's own file: they are brought in from there once, and while
/// the shared file cannot be used, its own is. The count of use stays in Theme Mania's own file:
///   {"version": 1, "engine": "openai", "image_quality": "low",
///    "services": {"openai": {"key": "dpapi:…", "model": "…", "image_model": "…"}, "custom": {"address": "…"}},
///    "usage": {"2026-12": {"OpenAI": {"requests": 3, "pictures": 1, "tokens_in": 900, "tokens_out": 300}}}}
/// With a settings file named for tests nothing is shared, unless a shared folder is given.
/// </summary>
public sealed class AiSetup
{
    /// <summary>This program, by its id in the suite.</summary>
    public const string Program = "theme-mania";

    private static readonly Secrets Own = new("ThemeMania secrets v1");

    private readonly SettingsFile _file;
    private readonly SharedFolder? _folder;
    private readonly AiSettings? _shared;

    public AiSetup(SettingsFile? file = null, SharedFolder? shared = null)
    {
        _file = file ?? new();
        _folder = shared ?? (_file.Named ? null : SharedFolder.Default);
        _shared = _folder == null ? null : new(_folder, Program);
    }

    /// <summary>A skill as it is now, with what the user added to it. With nothing shared, it is as it ships.</summary>
    public AiSkill Skill(string id) => _folder == null ? SkillLibrary.Get(Program, id) : SkillLibrary.Get(Program, id, _folder);

    // ------------------------------------------------------------------ Theme Mania's own file
    private static string? Text(JsonNode? node, string name) => (node as JsonObject)?[name] is JsonValue v && v.TryGetValue(out string? text) && text.Trim() is { Length: > 0 } words ? words : null;

    private JsonNode? OwnService(string service) => (_file.Read()["services"] as JsonObject)?[service];

    private void SetOwn(string service, string name, string? value) => _file.Change(root =>
    {
        if (root["services"] is not JsonObject services) root["services"] = services = [];
        if (services[service] is not JsonObject entry) services[service] = entry = [];
        if (value == null) entry.Remove(name);
        else entry[name] = value;
        if (entry.Count == 0) services.Remove(service);
    });

    private void SetOwn(string name, string? value) => _file.Change(root =>
    {
        if (value == null) root.Remove(name);
        else root[name] = value;
    });

    // ------------------------------------------------------------------ the shared one
    /// <summary>The shared settings, with Theme Mania's own brought in; null when they cannot be used.</summary>
    private AiSettings? Shared()
    {
        if (_shared == null || _shared.Ready) return _shared;
        var services = Service.All.ToDictionary(s => s.Id, s => OwnService(s.Id) is var o
            ? new AiServiceSetup(Own.Unprotect(Text(o, "key")), Text(o, "model"), Text(o, "address"), Text(o, "image_model")) : null!);
        var root = _file.Read();
        return _shared.Import(Service.Find(Text(root, "engine"))?.Id, services, Text(root, "image_quality")) ? _shared : null;
    }

    private static string? Blank(string? text) => string.IsNullOrWhiteSpace(text) ? null : text.Trim();

    private static void Known(string service) => _ = new AiConfig(service).Chosen;

    /// <summary>The chosen engine; Ollama until the user chooses.</summary>
    public string Engine
    {
        get => Service.Find(Shared() is { } shared ? shared.Engine : Text(_file.Read(), "engine"))?.Id ?? Service.Ollama;
        set
        {
            Known(value);
            if (Shared()?.SetEngine(value) != true) SetOwn("engine", value);
        }
    }

    public string? Key(string service) => Shared() is { } shared ? shared.Key(service) : Own.Unprotect(Text(OwnService(service), "key"));

    /// <summary>Keeps the key encrypted for this Windows account; nothing forgets it.</summary>
    public void SetKey(string service, string? key)
    {
        Known(service);
        if (Shared()?.SetKey(service, Blank(key)) != true) SetOwn(service, "key", Own.Protect(Blank(key)));
        else if (Text(OwnService(service), "key") != null) SetOwn(service, "key", null);         // the older copy: a key taken out is gone
    }

    /// <summary>The model chosen, or the usual one (empty where there is none).</summary>
    public string Model(string service) => (Shared() is { } shared ? shared.Model(service) : Text(OwnService(service), "model"))
        ?? service switch { Service.Ollama => ModelGuide.DefaultOllama, Service.Claude => ModelGuide.DefaultClaude, _ => "" };

    public void SetModel(string service, string? model)
    {
        Known(service);
        if (Shared()?.SetModel(service, Blank(model)) != true) SetOwn(service, "model", Blank(model));
    }

    public string Address(string service) => (Shared() is { } shared ? shared.Address(service) : Text(OwnService(service), "address")) ?? "";

    public void SetAddress(string service, string? address)
    {
        Known(service);
        if (Shared()?.SetAddress(service, Blank(address)) != true) SetOwn(service, "address", Blank(address));
    }

    public string ImageModel(string service) => (Shared() is { } shared ? shared.ImageModel(service) : Text(OwnService(service), "image_model")) ?? Service.Painters.GetValueOrDefault(service, "");

    /// <summary>Keeps the picture model only when it is not the usual one.</summary>
    public void SetImageModel(string service, string? model)
    {
        Known(service);
        string? changed = Blank(model) == Service.Painters.GetValueOrDefault(service) ? null : Blank(model);
        if (Shared()?.SetImageModel(service, changed) != true) SetOwn(service, "image_model", changed);
    }

    public string ImageQuality
    {
        get => (Shared() is { } shared ? shared.ImageQuality : Text(_file.Read(), "image_quality")) ?? Service.UsualQuality;
        set
        {
            string? changed = Blank(value) == Service.UsualQuality ? null : Blank(value);
            if (Shared()?.SetImageQuality(changed) != true) SetOwn("image_quality", changed);
        }
    }

    /// <summary>The saved details of the chosen engine.</summary>
    public AiConfig Config()
    {
        string service = Engine;
        return new(service, Key(service), Model(service), Address(service), ImageModel(service), ImageQuality);
    }

    /// <summary>The folder of the Ollama the Mania programs share; null when none of them has installed one.</summary>
    public string? OllamaFolder => _folder == null ? null : new[] { _shared!.OllamaFolder, _folder.OllamaFolder }.FirstOrDefault(f => f is { Length: > 0 } && OllamaHome.IsThere(f));

    // ------------------------------------------------------------------ the count of use
    private static string Month => DateTime.Now.ToString("yyyy-MM", CultureInfo.InvariantCulture);

    private static long Number(JsonNode? node, string name) => (node as JsonObject)?[name] is JsonValue v && v.TryGetValue(out long n) ? n : 0;

    /// <summary>Adds one request to this month's counts. Counting never stops the work it counts.</summary>
    public void Count(string engine, long read, long written, int pictures = 0)
    {
        try
        {
            _file.Change(root =>
            {
                if (root["usage"] is not JsonObject usage) root["usage"] = usage = [];
                if (usage[Month] is not JsonObject month) usage[Month] = month = [];
                if (month[engine] is not JsonObject line) month[engine] = line = [];
                foreach (var (name, more) in new[] { ("requests", 1L), ("pictures", pictures), ("tokens_in", read), ("tokens_out", written) })
                    line[name] = Number(line, name) + Math.Max(0, more);
            });
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>This month's use in words, a line for each engine, the busiest first.</summary>
    public IReadOnlyList<string> Usage()
    {
        static string Many(long n, string one) => n == 1 ? $"1 {one}" : string.Create(CultureInfo.InvariantCulture, $"{n:N0} {one}s");
        var month = (_file.Read()["usage"] as JsonObject)?[Month] as JsonObject ?? [];
        return [.. month.Where(e => e.Value is JsonObject).OrderByDescending(e => Number(e.Value, "requests")).Select(e =>
        {
            var (pictures, read, written) = (Number(e.Value, "pictures"), Number(e.Value, "tokens_in"), Number(e.Value, "tokens_out"));
            return $"{e.Key}: {Many(Number(e.Value, "requests"), "request")}" + (pictures > 0 ? ", " + Many(pictures, "picture") : "")
                + (read + written > 0 ? string.Create(CultureInfo.InvariantCulture, $", {read:N0} tokens read, {written:N0} written") : "");
        })];
    }
}
