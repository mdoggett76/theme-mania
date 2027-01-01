using Mania.Common.Ai;

namespace ThemeMania.Builder.Asking;

/// <summary>One AI service the user can choose.</summary>
/// <param name="Name">what the user sees</param>
/// <param name="Address">where its API lives, up to but not including "/chat/completions"; empty for "custom", whose address the user types</param>
/// <param name="KeyPage">the web page where the user makes a key</param>
/// <param name="Choice">the wording in the list of engines</param>
/// <param name="Hint">a line of help for the service's card in the settings</param>
public sealed record Service(string Id, string Name, string Address, string? KeyPage, bool NeedsKey, string Choice, string Hint)
{
    public const string Ollama = "ollama", Claude = "claude", OpenAi = "openai", Gemini = "gemini", Custom = "custom";

    /// <summary>The picture models asked for unless the user names another. Only these services can paint.</summary>
    public static IReadOnlyDictionary<string, string> Painters { get; } = new Dictionary<string, string> { [OpenAi] = "gpt-image-2.6-flare", [Gemini] = "gemini-2.5-flash-image" };

    /// <summary>OpenAI's picture quality unless the user chose another: low, medium, high, xhigh, max or auto. Gemini has none.</summary>
    public const string UsualQuality = "high";

    public static IReadOnlyList<Service> All { get; } =
    [
        new(Ollama, "Ollama", "http://localhost:11434", null, false, "Ollama on this PC: free, private and works offline",
            "The model runs on your PC, so nothing you type leaves it. A model of about 5 GB needs around 8 GB of memory."),
        new(Claude, "Claude", "https://api.anthropic.com/v1", "https://platform.claude.com/settings/keys", true, "Claude, with your own API key: better with tricky requests",
            "Claude for apps uses a Claude Console account, which is separate from a claude.ai chat account. Make a key in the Claude Console; use is billed to that account."),
        Shared(OpenAi, "OpenAI, with your own API key",
            "Uses an OpenAI API account, which is separate from a ChatGPT subscription and is billed by use. Make a key, paste it here, then press Find models and pick one."),
        Shared(Gemini, "Google Gemini, with your own API key",
            "Uses a Gemini API key from Google AI Studio. Make a key, paste it here, then press Find models and pick one."),
        Shared("openrouter", "OpenRouter, with your own API key: one account for models from many makers",
            "One OpenRouter account and key reaches models from many makers, some of them free. Make a key, paste it here, then press Find models and pick one."),
        new(Custom, "the other service", "", null, false, "Another service or program: Mistral, Groq, DeepSeek, xAI, LM Studio and others",
            "For any service or program with an OpenAI-compatible API: Mistral, Groq, DeepSeek, xAI, or a program on this PC such as LM Studio (http://localhost:1234/v1). Type its address, which usually ends in /v1, and its key if it needs one, then press Find models."),
    ];

    /// <summary>A service whose name, address and key page every Mania program shares.</summary>
    private static Service Shared(string id, string choice, string hint) => AiService.Find(id)! is var s ? new(id, s.Name, s.BaseUrl, s.KeyPage, true, choice, hint) : null!;

    public static Service? Find(string? id) => All.FirstOrDefault(s => s.Id == id);

    /// <summary>Claude's current models, best first, each with a line on its pros and cons for a palette.</summary>
    public static IReadOnlyList<ModelChoice> ClaudeModels { get; } =
    [
        new("claude-opus-5-6", "Recommended. The newest and most capable Opus, best with tricky or vague requests. The dearest, though a palette still costs well under a penny."),
        new("claude-sonnet-5-6", "The newest Sonnet. Quicker, and about half the cost of Opus. Very good for palettes; only the trickiest requests show a difference."),
        new("claude-opus-5-5", "The Opus before 5.6, at the same price. Kept for anyone who prefers how it answers."),
        new("claude-sonnet-5-5", "The Sonnet before 5.6. Kept for anyone who prefers how it answers."),
        new("claude-haiku-5-5", "The fastest and by far the cheapest. Fine for simple requests, weaker when a request is tricky or vague."),
    ];

    /// <summary>Models that run on this PC in Ollama, the recommended one first.</summary>
    public static IReadOnlyList<ModelChoice> OllamaModels { get; } =
    [
        new("qwen3:8b", "Recommended. A 5.2 GB download. Follows the rules for a palette well. Wants about 8 GB of memory and is much quicker with a graphics card."),
        new("llama3.2:3b", "A 2.0 GB download, the smallest here. Fastest, and runs on almost any PC, but the most likely to misread a request."),
        new("qwen3:4b", "A 2.5 GB download. Quick and light, good for PCs with 8 GB of memory. Fine with simple requests, makes more mistakes with tricky ones."),
        new("phi4-mini", "A 2.5 GB download. Microsoft's small model: light and quick, but weaker with long requests."),
        new("gemma3:4b", "A 3.4 GB download. Google's small model: quick, writes good names, a little looser with the rules."),
        new("gemma3:12b", "An 8.2 GB download. Google's mid-size model: better answers, but slow without a graphics card with 10 GB or more."),
        new("qwen3:14b", "A 9.3 GB download. The most careful here with tricky requests. Slow without a graphics card with 12 GB or more."),
    ];
}
