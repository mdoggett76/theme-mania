using System.Text.Json.Nodes;
using Mania.Common.Ai;
using ThemeMania.Builder.Asking;
using ThemeMania.Builder.Library;
using ThemeMania.Builder.Moving;

namespace ThemeMania.Builder.Creator;

/// <summary>The calls about the AI, its settings and the device lights.</summary>
public sealed partial class Calls
{
    private AiSetup Setup => _ai.Setup;

    private Dictionary<string, Func<Call, JsonNode?>> ServiceCalls() => new()
    {
        ["hello"] = _ => Hello(),
        ["ai_state"] = _ => AiState(),
        ["ollama_running"] = c => _ai.OllamaRuns(c.Cancel),
        ["ai_settings"] = _ => AiSettings(),
        ["save_ai_settings"] = SaveAiSettings,
        ["ai_usage"] = _ => Json(Setup.Usage()),
        ["ai_models"] = c => Json(_ai.Models(Typed(c), c.Cancel)),
        ["ai_check"] = c => _ai.Check(Typed(c), c.Cancel),
        ["lights_there"] = _ => _lights.There(),
        ["lights_apply"] = c => Reported(() => _lights.Apply(LightColours(c.Words("slug")))),
        ["lights_stop"] = c => Reported(() => _lights.Stop(c.Flag("remove"))),
        ["lights_state"] = _ => _lights.Report(),
    };

    private JsonObject Reported(Action action)
    {
        action();
        return _lights.Report();
    }

    private Lighting.LightColours LightColours(string slug) => _library.Palette(slug) is var p ? new(p.Green, p.GradEnd, p.Colour("BG_2")) : default;

    /// <summary>What the settings window needs to know once: the AI services, and the models they have.</summary>
    private static JsonObject Hello()
    {
        static JsonArray Models(IEnumerable<ModelChoice> models) => [.. models.Select(m => new JsonArray(m.Id, m.Note))];
        return new()
        {
            ["providers"] = new JsonArray([.. Service.All.Select(s => new JsonObject
                { ["id"] = s.Id, ["name"] = s.Name, ["key_page"] = s.KeyPage, ["needs_key"] = s.NeedsKey, ["choice"] = s.Choice, ["hint"] = s.Hint })]),
            ["image_services"] = Json(Service.Painters.Keys), ["default_ollama_model"] = ModelGuide.DefaultOllama,
            ["ollama_models"] = Models(Service.OllamaModels), ["claude_models"] = Models(Service.ClaudeModels),
        };
    }

    /// <summary>Who will answer the theme creator, whether it can be asked and if not why, and whether it can paint.</summary>
    private JsonObject AiState()
    {
        var config = Setup.Config();
        var service = config.Chosen;
        string name = service.Id == Service.Custom ? "the service you set up" : service.Name;
        string why = service.Id == Service.Custom && config.Address == "" ? "The other service has no address yet."
            : service.NeedsKey && string.IsNullOrEmpty(config.Key) ? $"{name} has no API key yet."
            : config.Model == "" ? $"No model has been chosen for {name} yet." : "";
        bool paints = Service.Painters.ContainsKey(service.Id);
        var state = new JsonObject { ["engine"] = service.Id, ["ready"] = why == "", ["name"] = name, ["why"] = why, ["can_paint"] = paints };
        return !paints ? state : With(state, ("painter", service.Name), ("image_model", config.ImageModel), ("image_size", AskAi.PictureSize(service.Id, UserBackdrop.Width, UserBackdrop.Height)));
    }

    /// <summary>Everything the settings window shows, the keys too: they go no further than this program.</summary>
    private JsonObject AiSettings() => new()
    {
        ["engine"] = Setup.Engine, ["image_quality"] = Setup.ImageQuality,
        ["services"] = new JsonObject(Service.All.Select(s => KeyValuePair.Create(s.Id, (JsonNode?)new JsonObject
            { ["key"] = Setup.Key(s.Id) ?? "", ["model"] = Setup.Model(s.Id), ["address"] = Setup.Address(s.Id), ["image_model"] = Setup.ImageModel(s.Id) }))),
    };

    /// <summary>"services": {service: {name: value}}, holding only what changed.</summary>
    private JsonNode? SaveAiSettings(Call c)
    {
        foreach (var (service, values) in c.Args["services"] as JsonObject ?? [])
            foreach (var (name, value) in values as JsonObject ?? [])
                (name switch
                {
                    "key" => Setup.SetKey, "model" => Setup.SetModel, "address" => Setup.SetAddress, "image_model" => (Action<string, string?>)Setup.SetImageModel,
                    _ => throw new ArgumentException($"{name} is not a setting of an AI service"),
                })(service, UserThemes.Words(value));
        if (c.Args["image_quality"] is { } quality) Setup.ImageQuality = UserThemes.Words(quality);
        if (c.Args["engine"] is { } engine) Setup.Engine = UserThemes.Words(engine);
        return null;
    }

    private static AiConfig Typed(Call c)
    {
        string Field(string name) => UserThemes.Words((c.Args["fields"] as JsonObject)?[name]);
        return new(c.Words("service"), Field("key"), Field("model"), Field("address"), Field("image_model"));
    }

    /// <summary>Asks the AI for the theme creator: a problem is said with what to do next.</summary>
    private static T Asked<T>(Func<T> ask)
    {
        try { return ask(); }
        catch (AiChatException e) { throw new ThemeException(Advice(e)); }
    }

    public static string Advice(AiChatException problem)
    {
        bool Says(string word) => problem.Message.Contains(word, StringComparison.OrdinalIgnoreCase);
        return problem.Message + problem.Kind switch
        {
            AiFailure.Busy when !Says("minute") && !Says("wait") => " Wait a minute, then ask again.",
            AiFailure.ThisRequest when !Says("try") => " Try again, or word it another way.",
            AiFailure.Setup when !Says("settings") => $" Put it right in {AskAi.Settings}.",
            _ => "",
        };
    }
}
