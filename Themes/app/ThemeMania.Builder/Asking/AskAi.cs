using System.Text;
using System.Text.Json.Nodes;
using Mania.Common.Ai;

namespace ThemeMania.Builder.Asking;

/// <summary>
/// Asks the AI the user chose: a question answered in JSON (the theme creator's colours), and, from OpenAI or Google Gemini, a
/// picture. Problems are AiChatException, in plain English, whose kind says how far the failure reaches.
///
/// The settings, the keys' encryption, the list of services and the Ollama on this PC are Mania.Common.Ai's. The asking is Theme
/// Mania's own, because a palette needs what the common classes do not do: longer answers from Ollama, plainer requests to Claude
/// when it refuses one, wide pictures, and a picture that is refused told apart from a request that is misshapen.
/// </summary>
public sealed partial class AskAi(AiSetup setup) : IDisposable
{
    public const string Settings = "Settings > AI Engine";
    private const string ClaudeVersion = "2023-06-01";

    private const string OllamaNotRunning = $"Ollama isn't running. Start Ollama, or set it up in {Settings}.";

    /// <summary>Models that make pictures, sound or search indexes cannot write a palette, so they are left out of the list.</summary>
    private static readonly string[] NotChat = ["embedding", "embed-", "whisper", "tts", "dall-e", "image", "imagen", "moderation", "audio", "realtime", "transcribe", "veo", "sora", "rerank", "aqa"];

    private static readonly TimeSpan ListWait = TimeSpan.FromSeconds(20), OllamaWait = TimeSpan.FromSeconds(4);

    private readonly Lock _gate = new();
    private OllamaLocal? _ollama;
    private OllamaKeeper? _keeper;
    private bool _closed;

    /// <summary>For the tests: one server in the place of every service but the user's own.</summary>
    internal string? StandIn { get; init; }

    /// <summary>How long an answer or a picture may take.</summary>
    internal TimeSpan Wait { get; init; } = TimeSpan.FromMinutes(3);

    public AiSetup Setup => setup;

    /// <summary>Lets go of the Ollama the Mania programs share. It stops only when none of the others is using it.</summary>
    public void Dispose()
    {
        lock (_gate)
        {
            _closed = true;
            _keeper?.Dispose();
            _ollama?.Dispose();
        }
    }

    /// <summary>From now until this is disposed of, keeps the shared Ollama running whenever it is the chosen engine, whatever the other Mania programs do.</summary>
    public void KeepOllama()
    {
        lock (_gate)
            if (!_closed) _keeper ??= new(() => setup.Engine == Service.Ollama && setup.Address(Service.Ollama) == "" ? SharedOllama() : null);
    }

    // ------------------------------------------------------------------ problems, in words
    private static string Cap(string text) => char.ToUpperInvariant(text[0]) + text[1..];

    private static AiChatException Problem(string words, AiFailure kind = AiFailure.Setup) => new(Cap(words)) { Kind = kind };

    private static string Str(JsonNode? node) => node is null ? "" : node is JsonValue v && v.TryGetValue(out string? text) ? text : node.ToJsonString();

    private static string? Words(JsonNode? node) => node is JsonValue v && v.TryGetValue(out string? text) ? text : null;

    /// <summary>The "error" part of a failed reply, if it has one.</summary>
    private static JsonNode? ErrorIn(byte[] reply) => (Web.Json(reply) is JsonArray { Count: > 0 } list ? list[0] : Web.Json(reply)) is JsonObject root ? root["error"] : null;

    /// <summary>The service's own words for what went wrong, shortened, and without the key in case the service repeated it.</summary>
    private static string? Said(byte[] reply, string? key = null)
    {
        var error = ErrorIn(reply);
        string? said = (Words(error) ?? Words((error as JsonObject)?["message"]))?.Trim();
        if (string.IsNullOrEmpty(said)) return null;
        if (key is { Length: >= 4 }) said = said.Replace(key, "(your key)");
        return said.Length > 200 ? said[..200] + "…" : said;
    }

    private static string Because(string? said) => said == null ? "." : ": " + said;

    private static bool Mentions(string? text, params string[] words) => words.Any(w => text?.Contains(w, StringComparison.OrdinalIgnoreCase) == true);

    private static AiChatException Failure(string name, string model, int status, string? said) => status switch
    {
        401 or 403 => Problem($"{name} refused the API key. Check it in {Settings}."),
        404 => Problem($"{name} doesn't know the model {model}. Choose another in {Settings}."),
        402 => Problem($"Your {name} account has no credit left."),
        // the same code says "wait" and "out of credit", which waiting won't cure
        429 when Mentions(said, "quota", "billing", "credit") => Problem($"Your {name} account has no credit left, or has reached its spending limit: {said}"),
        429 => Problem($"{name} is busy, or your account has reached its limit. Try again in a minute.", AiFailure.Busy),
        529 => Problem($"{name} is busy. Try again in a minute.", AiFailure.Busy),
        _ => Problem($"{name} couldn't answer ({status})" + Because(said), status >= 500 ? AiFailure.ThisRequest : AiFailure.Setup),
    };

    private static AiChatException NotReached(string name) => Problem($"Couldn't reach {name}. Check the address and your connection.");
    private static AiChatException TooSlow(string name, string doing = "answer") => Problem($"{name} took too long to {doing}.", AiFailure.ThisRequest);
    private static AiChatException NotUnderstood(string name) => Problem($"{name}'s answer wasn't understood. Try again, or try another model.", AiFailure.ThisRequest);

    // ------------------------------------------------------------------ addresses and keys
    private string Base(Service service) => StandIn == null ? service.Address : service.Id == Service.Ollama ? StandIn : StandIn + "/v1";

    private Uri Url(AiConfig config, string path)
    {
        var service = config.Chosen;
        string start = Base(service);
        if (service.Id == Service.Custom) start = config.Address.Trim() is { Length: > 0 } typed ? typed : throw Problem($"Type the address of the AI service in {Settings}.");
        else if (service.Id == Service.Ollama && config.Address.Trim() is { Length: > 0 } other) start = other;
        return Web.Address(start, path) ?? throw Problem($"The address for {service.Name} isn't one Theme Mania can use. It must start with https://, or http:// for a program on this PC.");
    }

    private static string? KeyOf(AiConfig config)
    {
        string? key = config.Key?.Trim() is { Length: > 0 } typed ? typed : null;
        return key == null && config.Chosen.NeedsKey ? throw Problem($"{config.Chosen.Name} needs your API key. Add it in {Settings}.") : key;
    }

    private static (string, string)[] Bearer(string? key) => key == null ? [] : [("Authorization", "Bearer " + key)];

    /// <summary>Counts a request by the service's own reply: OpenAI's or Claude's "usage", or Ollama's counts.</summary>
    private void Count(string name, byte[] reply, int pictures = 0)
    {
        static long Number(JsonObject from, params string[] names) => names.Select(n => from[n] is JsonValue v && v.TryGetValue(out long number) ? number : (long?)null).FirstOrDefault(n => n != null) ?? 0;
        var root = Web.Json(reply) as JsonObject ?? [];
        var (read, written) = root["usage"] is JsonObject usage ? (Number(usage, "prompt_tokens", "input_tokens"), Number(usage, "completion_tokens", "output_tokens"))
            : (Number(root, "prompt_eval_count"), Number(root, "eval_count"));
        setup.Count(Cap(name), read, written, pictures);
    }

    // ------------------------------------------------------------------ asking
    /// <summary>The JSON object in an answer, whatever the model put around it: reasoning in &lt;think&gt; tags comes first, and is dropped.</summary>
    private static JsonObject? ObjectIn(string? text)
    {
        if (text == null) return null;
        int thought = text.LastIndexOf("</think>", StringComparison.OrdinalIgnoreCase);
        if (thought >= 0) text = text[(thought + "</think>".Length)..];
        int start = text.IndexOf('{'), end = text.LastIndexOf('}');
        return start >= 0 && end > start ? Web.Json(text[start..(end + 1)]) as JsonObject : null;
    }

    private static string InWords(string system, JsonObject schema) =>
        $"{system}\n\nAnswer with one JSON object only, with no other text, matching this JSON schema:\n{schema.ToJsonString(Web.Plain)}";

    /// <summary>Asks the chosen engine one question.</summary>
    /// <param name="schema">the JSON Schema the answer must match</param>
    /// <param name="temperature">0 for the steadiest answer; Claude is never sent one</param>
    /// <param name="typed">values to use in place of the saved ones</param>
    public JsonObject Ask(string system, string user, JsonObject schema, double temperature = 0, AiConfig? typed = null, CancellationToken cancel = default, string schemaName = "answer")
    {
        var config = typed ?? setup.Config();
        return config.Chosen.Id switch
        {
            Service.Ollama => AskOllama(config, system, user, schema, temperature, cancel),
            Service.Claude => AskClaude(config, system, user, schema, cancel),
            _ => AskChat(config, system, user, schema, schemaName, temperature, cancel),
        };
    }

    /// <summary>
    /// OpenAI, Gemini, OpenRouter or the user's own service. They differ in how strictly they can promise JSON, so the strictest
    /// form is tried first, and looser ones when a service refuses it.
    /// </summary>
    private JsonObject AskChat(AiConfig config, string system, string user, JsonObject schema, string schemaName, double temperature, CancellationToken cancel)
    {
        string name = config.Chosen.Name, model = config.Model.Trim();
        string? key = KeyOf(config), refusal = null;
        if (model == "") throw Problem($"Choose a model for {name} in {Settings}.");
        var url = Url(config, "/chat/completions");
        foreach (var format in new[]
        {
            new JsonObject { ["type"] = "json_schema", ["json_schema"] = new JsonObject { ["name"] = schemaName, ["schema"] = schema.DeepClone() } },
            new JsonObject { ["type"] = "json_object" },
            null,
        })
        {
            var body = new JsonObject
            {
                ["model"] = model,
                ["messages"] = new JsonArray(new JsonObject { ["role"] = "system", ["content"] = InWords(system, schema) }, new JsonObject { ["role"] = "user", ["content"] = user }),
            };
            if (format != null) body["response_format"] = format;
            if (temperature > 0) body["temperature"] = temperature;             // some newer models take none at all
            int status;
            byte[] reply;
            try { (status, reply) = Web.Send(HttpMethod.Post, url, Wait, cancel, body, Bearer(key)); }
            catch (UnreachableException) { throw NotReached(name); }
            catch (TooSlowException) { throw TooSlow(name); }
            if (status is >= 200 and < 300)
            {
                Count(name, reply);
                return ChatAnswer(reply, name) ?? throw NotUnderstood(name);
            }
            string? said = Said(reply, key);
            if (status is not (400 or 422)) throw Failure(name, model, status, said);
            if (Mentions(said, "api key", "api_key")) throw Failure(name, model, 401, said);         // Google answers a bad key with 400, which no looser form will cure
            refusal = said;
            if (Mentions(said, "temperature")) temperature = 0;
        }
        throw Problem($"{name} refused the request" + Because(refusal), AiFailure.ThisRequest);
    }

    private static JsonObject? ChatAnswer(byte[] reply, string name)
    {
        if (((Web.Json(reply) as JsonObject)?["choices"] as JsonArray)?.FirstOrDefault() is not JsonObject choice || choice["message"] is not JsonObject message) return null;
        string? text = message["content"] is JsonArray parts ? string.Concat(parts.OfType<JsonObject>().Select(p => Words(p["text"]))) : Words(message["content"]);
        if (string.IsNullOrEmpty(text) && !string.IsNullOrWhiteSpace(Words(message["refusal"])))
            throw Problem($"{name} wouldn't answer that. Try wording it another way.", AiFailure.ThisRequest);
        return ObjectIn(text);
    }

    /// <summary>
    /// The schema as Claude takes it: without limits on numbers, and on lists only "at least 0 or 1"; every object says that it has
    /// no other properties. https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules
    /// </summary>
    private static JsonNode ClaudeSchema(JsonNode schema)
    {
        static void Fix(JsonNode? node)
        {
            if (node is JsonObject o)
            {
                foreach (string limit in new[] { "maxItems", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf" }) o.Remove(limit);
                if (o["minItems"] is { } least && !(least is JsonValue v && v.TryGetValue(out int n) && n is 0 or 1)) o.Remove("minItems");
                if (Words(o["type"]) == "object" || o.ContainsKey("properties")) o["additionalProperties"] = false;
                foreach (var child in o.Select(p => p.Value).ToArray()) Fix(child);
            }
            else if (node is JsonArray a)
                foreach (var child in a) Fix(child);
        }
        var result = schema.DeepClone();
        Fix(result);
        return result;
    }

    /// <summary>
    /// Claude's Messages API, held to the schema with structured outputs. Current models refuse any temperature but their own, so none
    /// is sent. When Claude refuses the effort setting or the schema, a plainer request follows, with the schema said in words.
    /// </summary>
    private JsonObject AskClaude(AiConfig config, string system, string user, JsonObject schema, CancellationToken cancel)
    {
        const string Name = "Claude";
        string key = KeyOf(config)!, model = config.Model.Trim() is { Length: > 0 } chosen ? chosen : ModelGuide.DefaultClaude;
        var url = Web.Address(Base(config.Chosen), "/messages")!;
        bool effort = true, structured = true;
        string? said = null;
        for (int tries = 0; tries < 3; tries++)
        {
            var body = new JsonObject
            {
                ["model"] = model, ["max_tokens"] = 16000, ["system"] = structured ? system : InWords(system, schema),
                ["messages"] = new JsonArray(new JsonObject { ["role"] = "user", ["content"] = user }),
            };
            if (structured)
            {
                var output = new JsonObject { ["format"] = new JsonObject { ["type"] = "json_schema", ["schema"] = ClaudeSchema(schema) } };
                if (effort) output["effort"] = "low";
                body["output_config"] = output;
            }
            int status;
            byte[] reply;
            try { (status, reply) = Web.Send(HttpMethod.Post, url, Wait, cancel, body, [("x-api-key", key), ("anthropic-version", ClaudeVersion)]); }
            catch (UnreachableException) { throw Problem("Couldn't reach Claude. Check your connection."); }
            catch (TooSlowException) { throw TooSlow(Name); }
            if (status is >= 200 and < 300)
            {
                Count(Name, reply);
                if (Web.Json(reply) is not JsonObject root) throw NotUnderstood(Name);
                if (Words(root["stop_reason"]) == "refusal") throw Problem("Claude wouldn't answer that. Try wording it another way.", AiFailure.ThisRequest);
                return ObjectIn(string.Concat((root["content"] as JsonArray ?? []).OfType<JsonObject>().Where(b => Words(b["type"]) == "text").Select(b => Words(b["text"])))) ?? throw NotUnderstood(Name);
            }
            said = Said(reply, key);
            if (Mentions(said, "credit balance")) throw Problem("Your Claude Console account has no credits left. Add some under Billing in the Console.");
            if (status == 429) throw Problem("Claude is busy. Try again in a minute.", AiFailure.Busy);
            if (status != 400) throw Failure(Name, model, status, said);
            if (effort && Mentions(said, "effort")) effort = false;
            else if (structured && Mentions(said, "output_config", "schema", "format", "structured")) effort = structured = false;
            else throw Problem("Claude couldn't answer" + Because(said));
        }
        throw Problem("Claude refused the request" + Because(said), AiFailure.ThisRequest);
    }

    // ------------------------------------------------------------------ Ollama
    /// <summary>Asks Ollama; when nothing answers on this PC, starts the one the Mania programs share and asks again.</summary>
    private (int Status, byte[] Reply) SendOllama(AiConfig config, HttpMethod method, string path, TimeSpan wait, CancellationToken cancel, JsonObject? body = null)
    {
        var url = Url(config, path);
        try { return Web.Send(method, url, wait, cancel, body); }
        catch (UnreachableException) when (config.Address.Trim() == "" && StartOllama(cancel)) { }
        return Web.Send(method, url, wait, cancel, body);
    }

    private bool StartOllama(CancellationToken cancel)
    {
        if (SharedOllama() is not { } ollama) return false;
        try { return ollama.EnsureRunningAsync(cancel).GetAwaiter().GetResult(); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    /// <summary>The Ollama the Mania programs share; null when none of them has installed one.</summary>
    private OllamaLocal? SharedOllama()
    {
        if (setup.OllamaFolder is not { } folder) return null;
        lock (_gate)
        {
            if (_closed) return null;
            if (_ollama?.Folder != folder)
            {
                _ollama?.Dispose();
                _ollama = new(Web.Near, folder, "", Base(Service.Find(Service.Ollama)!));
            }
            return _ollama;
        }
    }

    private JsonObject AskOllama(AiConfig config, string system, string user, JsonObject schema, double temperature, CancellationToken cancel)
    {
        string model = config.Model.Trim() is { Length: > 0 } chosen ? chosen : ModelGuide.DefaultOllama;
        var body = new JsonObject
        {
            ["model"] = model, ["stream"] = false, ["think"] = false, ["format"] = schema.DeepClone(),
            ["options"] = new JsonObject { ["temperature"] = Math.Max(0, temperature), ["num_predict"] = 2000, ["num_ctx"] = 8192 },          // room for a whole palette
            ["messages"] = new JsonArray(new JsonObject { ["role"] = "system", ["content"] = system }, new JsonObject { ["role"] = "user", ["content"] = user }),
        };
        int status;
        byte[] reply;
        try { (status, reply) = SendOllama(config, HttpMethod.Post, "/api/chat", Wait, cancel, body); }
        catch (UnreachableException) { throw Problem(OllamaNotRunning); }
        catch (TooSlowException) { throw Problem(OllamaLocal.TooSlow, AiFailure.ThisRequest); }
        if (status is < 200 or >= 300)
            throw Encoding.UTF8.GetString(reply).Contains("not found", StringComparison.OrdinalIgnoreCase)
                ? Problem($"Ollama doesn't have the model {model} yet. Download it with \"ollama pull {model}\", or choose another in {Settings}.")
                : Problem($"Ollama couldn't answer ({status}).", status >= 500 ? AiFailure.ThisRequest : AiFailure.Setup);
        Count("Ollama", reply);
        return ObjectIn(Words(((Web.Json(reply) as JsonObject)?["message"] as JsonObject)?["content"])) ?? throw NotUnderstood("Ollama");
    }

    /// <summary>Whether Ollama answers, on this PC or at the address saved. When nothing answers on this PC, the one the Mania programs share is started first.</summary>
    public bool OllamaRuns(CancellationToken cancel = default)
    {
        try { return SendOllama(new(Service.Ollama, Address: setup.Address(Service.Ollama)), HttpMethod.Get, "/api/version", OllamaWait, cancel).Status is >= 200 and < 300; }
        catch (Exception e) when (e is UnreachableException or TooSlowException or AiChatException) { return false; }
    }

    // ------------------------------------------------------------------ models, and checking the login details
    /// <summary>The models the service offers for the user to pick from: those Ollama has downloaded, or those that can write text. Claude's are fixed.</summary>
    public IReadOnlyList<string> Models(AiConfig config, CancellationToken cancel = default)
    {
        string name = config.Chosen.Name;
        int status;
        byte[] reply;
        if (config.Service == Service.Claude)
            return [.. Service.ClaudeModels.Select(m => m.Id).Append(config.Model.Trim()).Where(m => m != "").Distinct()];
        if (config.Service == Service.Ollama)
        {
            try { (status, reply) = SendOllama(config, HttpMethod.Get, "/api/tags", OllamaWait, cancel); }
            catch (Exception e) when (e is UnreachableException or TooSlowException) { throw Problem(OllamaNotRunning); }
            return status is >= 200 and < 300 && (Web.Json(reply) as JsonObject)?["models"] is JsonArray have ? [.. have.Select(m => Words((m as JsonObject)?["name"])).OfType<string>()]
                : throw Problem($"Ollama couldn't list its models ({status}).");
        }
        string? key = KeyOf(config);
        try { (status, reply) = Web.Send(HttpMethod.Get, Url(config, "/models"), ListWait, cancel, headers: Bearer(key)); }
        catch (Exception e) when (e is UnreachableException or TooSlowException) { throw NotReached(name); }
        if (status is < 200 or >= 300)
            throw status is 401 or 403 || status == 400 && Mentions(Said(reply, key), "api key", "api_key") ? Problem($"{name} refused the API key.")
                : Problem($"{name} couldn't list its models ({status}). You can still type a model's name.");
        var root = Web.Json(reply);
        var list = root as JsonArray ?? (root is JsonObject o ? (o.ContainsKey("data") ? o["data"] : o["models"]) as JsonArray : null) ?? [];
        return [.. list.OfType<JsonObject>().Select(m => Words(m.ContainsKey("id") ? m["id"] : m["name"])).OfType<string>()
            .Select(id => id.StartsWith("models/", StringComparison.Ordinal) ? id["models/".Length..] : id)               // Gemini: the chat call takes the bare name
            .Where(id => id != "" && !Mentions(id, NotChat)).Distinct().Order(StringComparer.OrdinalIgnoreCase)];
    }

    /// <summary>
    /// Proves that the key, the address and the model work, by asking one tiny real question (a paid service charges a fraction of a
    /// penny). Returns the line to show.
    /// </summary>
    public string Check(AiConfig config, CancellationToken cancel = default)
    {
        bool local = config.Service == Service.Ollama;
        string model = config.Model.Trim() is { Length: > 0 } chosen ? chosen : ModelGuide.DefaultOllama;
        if (local && Models(config, cancel) is var have && !have.Contains(model) && !have.Contains(model + ":latest"))
            throw Problem($"Ollama is running but doesn't have {model} yet. Download it with \"ollama pull {model}\".");
        var form = new JsonObject
        {
            ["type"] = "object", ["properties"] = new JsonObject { ["reply"] = new JsonObject { ["type"] = "string" } }, ["required"] = new JsonArray("reply"), ["additionalProperties"] = false,
        };
        Ask("You are checking that a connection works.", "Reply with the single word ok.", form, typed: config, cancel: cancel, schemaName: "login_check");
        return local ? $"Ollama is running and {model} answered." : $"The login details are valid. {Cap(config.Chosen.Name)} answered.";
    }
}
