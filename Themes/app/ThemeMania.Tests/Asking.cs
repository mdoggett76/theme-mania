using System.Collections.Concurrent;
using System.Text.Json;
using System.Text.Json.Nodes;
using Mania.Common.Ai;
using Mania.Common.Ai.Skills;
using Mania.Common.Suite;
using ThemeMania.Builder;
using ThemeMania.Builder.Asking;
using ThemeMania.Builder.Creator;
using ThemeMania.Builder.Library;
using static ThemeMania.Tests.FakeServer;

namespace ThemeMania.Tests;

/// <summary>The AI, with a server on this PC in the place of every service. No AI is asked, and no real key is used.</summary>
public sealed class Asking : IDisposable
{
    private const string Key = "test-key-not-real-0123456789";
    private static readonly JsonObject Schema = Node("""{"type":"object","properties":{"name":{"type":"string"}},"required":["name"],"additionalProperties":false}""");

    private readonly string _folder = Directory.CreateTempSubdirectory("tm_asking_").FullName;
    private readonly ConcurrentQueue<Reply> _replies = new();
    private readonly FakeServer _server;
    private readonly AiSetup _setup;
    private readonly AskAi _ai;

    public Asking()
    {
        _server = new(_ => _replies.TryDequeue(out var reply) ? reply : Json("""{"error":{"message":"the test queued no reply"}}""", 500));
        _setup = new(new SettingsFile(Path.Combine(_folder, "settings.json")));
        _ai = new(_setup) { StandIn = _server.Url };
    }

    public void Dispose()
    {
        _ai.Dispose();
        _server.Dispose();
        Directory.Delete(_folder, recursive: true);
    }

    private static JsonObject Node(string json) => JsonNode.Parse(json)!.AsObject();
    private void Answers(string body, int status = 200) => _replies.Enqueue(Json(body, status));
    private void Refuses(int status, string message, string more = "") => Answers("""{"error":{"message":""" + JsonValue.Create(message).ToJsonString() + more + "}}", status);
    private static string Chat(string content) => """{"choices":[{"message":{"role":"assistant","content":""" + JsonValue.Create(content).ToJsonString() + """}}],"usage":{"prompt_tokens":11,"completion_tokens":7}}""";

    private static AiConfig With(string service, string? key = null, string model = "test-model", string address = "") =>
        new(service, key ?? (Service.Find(service)!.NeedsKey ? Key : null), model, address, Service.Painters.GetValueOrDefault(service, ""));

    private JsonObject Ask(AiConfig config, double temperature = 0, JsonObject? schema = null) => _ai.Ask("You design palettes.", "A calm sea", schema ?? Schema, temperature, config);

    private static void Fails(AiFailure kind, string words, Action call)
    {
        var problem = Assert.Throws<AiChatException>(call);
        Assert.Contains(words, problem.Message);
        Assert.Equal(kind, problem.Kind);
        Assert.DoesNotContain(Key, problem.Message);
    }

    // ------------------------------------------------------------------ OpenAI and those like it
    [Fact]
    public void A_question_is_asked_with_its_schema_and_counted()
    {
        Answers(Chat("""{"name":"Sea"}"""));
        Assert.Equal("""{"name":"Sea"}""", Ask(With("openai")).ToJsonString());
        var sent = _server.Requests[0];
        Assert.Equal(("/v1/chat/completions", "Bearer " + Key), (sent.Path, sent.Headers["authorization"]));
        Assert.Equal(("test-model", "json_schema"), (sent.Body!["model"]!.GetValue<string>(), sent.Body["response_format"]!["type"]!.GetValue<string>()));
        Assert.True(JsonNode.DeepEquals(Schema, sent.Body["response_format"]!["json_schema"]!["schema"]));
        Assert.Null(sent.Body["temperature"]);
        Assert.Contains("matching this JSON schema", sent.Body["messages"]![0]!["content"]!.GetValue<string>());
        Assert.Equal(["OpenAI: 1 request, 11 tokens read, 7 written"], _setup.Usage());
    }

    [Theory]
    [InlineData("""<think>{"name":"wrong"}</think> Here you go:\n```json\n{"name":"Right"}\n```""")]
    [InlineData("""{"name":"Wrong","name":"Right"}""")]
    public void The_answer_is_found_among_other_words(string content)
    {
        Answers(Chat(content.Replace("\\n", "\n")));
        Assert.Equal("Right", Ask(With("openrouter"))["name"]!.GetValue<string>());
    }

    [Fact]
    public void Looser_forms_follow_when_one_is_refused()
    {
        Refuses(400, "json_schema is not supported");
        Refuses(400, "temperature is not supported with this model");
        Answers("""{"choices":[{"message":{"content":[{"type":"text","text":"{\"name\":"},{"type":"text","text":"\"Parts\"}"}]}}]}""");
        Assert.Equal("Parts", Ask(With("gemini"), 0.4)["name"]!.GetValue<string>());
        Assert.Equal(["json_schema", "json_object", null], _server.Requests.Select(r => r.Body!["response_format"]?["type"]!.GetValue<string>()));
        Assert.Equal([0.4, 0.4, null], _server.Requests.Select(r => r.Body!["temperature"]?.GetValue<double>()));
        for (int i = 0; i < 3; i++) Refuses(422, "no thanks");
        Fails(AiFailure.ThisRequest, "refused the request: no thanks", () => Ask(With("openai")));
        Assert.Equal(6, _server.Requests.Length);
    }

    [Theory]
    [InlineData("openai", 401, "Incorrect API key provided: " + Key, AiFailure.Setup, "OpenAI refused the API key. Check it in Settings > AI Engine.")]
    [InlineData("gemini", 400, "API key not valid. Please pass a valid API key.", AiFailure.Setup, "Google Gemini refused the API key")]
    [InlineData("openai", 404, "The model does not exist", AiFailure.Setup, "doesn't know the model test-model")]
    [InlineData("openrouter", 402, "Insufficient credits", AiFailure.Setup, "Your OpenRouter account has no credit left")]
    [InlineData("openai", 429, "Rate limit reached for requests", AiFailure.Busy, "Try again in a minute")]
    [InlineData("openai", 429, "You exceeded your current quota, please check your plan and billing details.", AiFailure.Setup, "has reached its spending limit: You exceeded")]
    [InlineData("openai", 503, "The server is overloaded", AiFailure.ThisRequest, "couldn't answer (503): The server is overloaded")]
    [InlineData("openai", 500, "bad thing happened for key " + Key, AiFailure.ThisRequest, "for key (your key)")]
    [InlineData("claude", 401, "invalid x-api-key", AiFailure.Setup, "Claude refused the API key")]
    [InlineData("claude", 404, "model: nope", AiFailure.Setup, "Claude doesn't know the model test-model")]
    [InlineData("claude", 429, "slow down", AiFailure.Busy, "Claude is busy")]
    [InlineData("claude", 529, "Overloaded", AiFailure.Busy, "Claude is busy")]
    [InlineData("claude", 400, "Your credit balance is too low to access the API.", AiFailure.Setup, "no credits left")]
    [InlineData("claude", 400, "prompt is too long", AiFailure.Setup, "Claude couldn't answer: prompt is too long")]
    [InlineData("claude", 500, "internal", AiFailure.ThisRequest, "Claude couldn't answer (500)")]
    public void Problems_are_said_in_plain_words_and_not_asked_again(string service, int status, string said, AiFailure kind, string words)
    {
        Refuses(status, said);
        Fails(kind, words, () => Ask(With(service)));
        Assert.Single(_server.Requests);
    }

    [Theory]
    [InlineData("""{"unexpected":true}""", "answer wasn't understood")]
    [InlineData("""{"choices":[{"message":{"content":"I would rather write a poem."}}]}""", "answer wasn't understood")]
    [InlineData("""{"choices":[{"message":{"content":null,"refusal":"I can't help with that."}}]}""", "wouldn't answer that")]
    [InlineData("<html>", "answer wasn't understood")]
    public void An_answer_that_is_none_is_said_so(string body, string words)
    {
        Answers(body);
        Fails(AiFailure.ThisRequest, words, () => Ask(With("openai")));
    }

    [Fact]
    public void Nothing_is_sent_without_a_key_a_model_or_a_safe_address()
    {
        Fails(AiFailure.Setup, "OpenAI needs your API key", () => Ask(With("openai", key: "  ")));
        Fails(AiFailure.Setup, "Claude needs your API key", () => Ask(new("claude")));
        Fails(AiFailure.Setup, "Choose a model for OpenAI", () => Ask(With("openai", model: "")));
        Fails(AiFailure.Setup, "Type the address", () => Ask(With("custom")));
        Fails(AiFailure.Setup, "must start with https://", () => Ask(With("custom", address: "http://example.com/v1")));
        Fails(AiFailure.Setup, "Choose an AI engine", () => Ask(new("nobody")));
        Assert.Empty(_server.Requests);
        foreach (string fine in new[] { "https://api.example.com/v1/", "http://localhost:1", "http://127.0.0.1:1", "http://[::1]:1", "http://10.1.2.3", "http://172.16.0.9", "http://192.168.1.5" }) Assert.NotNull(Web.Address(fine, "/x"));
        foreach (string bad in new[] { "http://api.example.com/v1", "http://8.8.8.8", "http://172.32.0.1", "ftp://localhost", "", "nonsense", "http://localhost.evil.com" }) Assert.Null(Web.Address(bad));
        Assert.DoesNotContain(Key, With("openai").ToString());
    }

    [Fact]
    public void A_service_of_ones_own_needs_no_key()
    {
        Answers(Chat("""{"name":"Local"}"""));
        Assert.Equal("Local", Ask(With("custom", address: _server.Url + "/v1/"))["name"]!.GetValue<string>());
        Assert.Equal(("/v1/chat/completions", false), (_server.Requests[0].Path, _server.Requests[0].Headers.ContainsKey("authorization")));
    }

    [Fact]
    public void A_key_is_not_sent_on_to_another_address_and_a_wait_ends()
    {
        _replies.Enqueue(new(302, [], _server.Url + "/elsewhere"));
        Fails(AiFailure.Setup, "couldn't answer (302)", () => Ask(With("openai")));
        Assert.Single(_server.Requests);
        Fails(AiFailure.Setup, "Couldn't reach the other service", () => Ask(With("custom", address: "http://127.0.0.1:9/v1")));
        using var hasty = new AskAi(_setup) { StandIn = _server.Url, Wait = TimeSpan.FromMilliseconds(200) };
        _replies.Enqueue(Json(Chat("{}")) with { Delay = 1000 });
        Fails(AiFailure.ThisRequest, "OpenAI took too long to answer", () => hasty.Ask("s", "u", Schema, typed: With("openai")));
        _replies.Enqueue(Json(Chat("{}")) with { Delay = 1000 });
        using var stop = new CancellationTokenSource(200);
        Assert.ThrowsAny<OperationCanceledException>(() => _ai.Ask("s", "u", Schema, typed: With("openai"), cancel: stop.Token));
    }

    // ------------------------------------------------------------------ Claude
    private const string Dusk = """{"content":[{"type":"text","text":"{\"name\":\"Dusk\"}"}],"stop_reason":"end_turn","usage":{"input_tokens":20,"output_tokens":9}}""";

    [Fact]
    public void Claude_is_held_to_the_schema_as_it_takes_it()
    {
        Answers(Dusk);
        var schema = Node("""{"type":"object","properties":{"sizes":{"type":"array","maxItems":5,"minItems":3,"items":{"type":"integer","minimum":1,"maximum":9}},"inner":{"type":"object","properties":{}}}}""");
        string before = schema.ToJsonString();
        Assert.Equal("Dusk", Ask(With("claude", model: ""), 0.7, schema)["name"]!.GetValue<string>());
        Assert.Equal(before, schema.ToJsonString());
        var sent = _server.Requests[0];
        Assert.Equal(("/v1/messages", Key, "2023-06-01", false), (sent.Path, sent.Headers["x-api-key"], sent.Headers["anthropic-version"], sent.Headers.ContainsKey("authorization")));
        Assert.True(JsonNode.DeepEquals(Node("""
            {"model":"claude-opus-5-6","max_tokens":16000,"system":"You design palettes.","messages":[{"role":"user","content":"A calm sea"}],"output_config":{"effort":"low","format":{"type":"json_schema","schema":
            {"type":"object","additionalProperties":false,"properties":{"sizes":{"type":"array","items":{"type":"integer"}},"inner":{"type":"object","properties":{},"additionalProperties":false}}}}}}
            """), sent.Body));
        Assert.Equal(["Claude: 1 request, 20 tokens read, 9 written"], _setup.Usage());
    }

    [Fact]
    public void Claude_is_asked_more_plainly_when_it_refuses_a_setting()
    {
        Refuses(400, "effort is not supported");
        Refuses(400, "output_config.format: bad schema");
        Answers(Dusk);
        Assert.Equal("Dusk", Ask(With("claude"))["name"]!.GetValue<string>());
        Assert.NotNull(_server.Body(0)["output_config"]!["effort"]);
        Assert.Null(_server.Body(1)["output_config"]!["effort"]);
        Assert.Null(_server.Body(2)["output_config"]);
        Assert.Contains("matching this JSON schema", _server.Body(2)["system"]!.GetValue<string>());
        Answers("""{"content":[],"stop_reason":"refusal"}""");
        Fails(AiFailure.ThisRequest, "Claude wouldn't answer that", () => Ask(With("claude")));
    }

    // ------------------------------------------------------------------ Ollama
    [Fact]
    public void Ollama_is_given_room_for_a_palette()
    {
        Answers("""{"message":{"content":"{\"name\":\"Forest\"}"},"prompt_eval_count":30,"eval_count":12}""");
        Assert.Equal("Forest", Ask(new("ollama"), 0.3)["name"]!.GetValue<string>());
        var body = _server.Body(0);
        Assert.Equal(("/api/chat", "qwen3:8b", false, false), (_server.Requests[0].Path, body["model"]!.GetValue<string>(), body["stream"]!.GetValue<bool>(), body["think"]!.GetValue<bool>()));
        Assert.True(JsonNode.DeepEquals(Node("""{"temperature":0.3,"num_predict":2000,"num_ctx":8192}"""), body["options"]));
        Assert.True(JsonNode.DeepEquals(Schema, body["format"]));
        Assert.Equal(["Ollama: 1 request, 30 tokens read, 12 written"], _setup.Usage());
        Answers("""{"error":"model 'qwen3:8b' not found"}""", 404);
        Fails(AiFailure.Setup, "Ollama doesn't have the model qwen3:8b yet", () => Ask(new("ollama")));
        Answers("""{"error":"boom"}""", 500);
        Fails(AiFailure.ThisRequest, "Ollama couldn't answer (500)", () => Ask(new("ollama")));
        Fails(AiFailure.Setup, "Ollama isn't running", () => Ask(new("ollama", Address: "http://127.0.0.1:9")));
        Answers("{}");
        Assert.True(_ai.OllamaRuns());
        Assert.Equal("/api/version", _server.Requests[^1].Path);
        _setup.SetAddress("ollama", "http://127.0.0.1:9");
        Assert.False(_ai.OllamaRuns());
    }

    // ------------------------------------------------------------------ models and the login details
    [Fact]
    public void Only_models_that_can_write_are_offered()
    {
        Answers("""{"data":[{"id":"gpt-b"},{"id":"gpt-a"},{"id":"text-embedding-3-small"},{"id":"whisper-1"},{"id":"gpt-image-2.6-flare"},{"id":"gpt-a"}]}""");
        Assert.Equal(["gpt-a", "gpt-b"], _ai.Models(With("openai")));
        Assert.Equal(("GET", "/v1/models"), (_server.Requests[0].Method, _server.Requests[0].Path));
        Answers("""{"models":[{"name":"models/gemini-pro-x"},{"name":"models/imagen-4"},{"name":"models/aqa"}]}""");
        Assert.Equal(["gemini-pro-x"], _ai.Models(With("gemini")));
        Answers("""{"models":[{"name":"qwen3:8b"},{"name":"gemma3:4b"}]}""");
        Assert.Equal(["qwen3:8b", "gemma3:4b"], _ai.Models(new("ollama")));
        Refuses(500, "oops");
        Fails(AiFailure.Setup, "couldn't list its models (500)", () => _ai.Models(With("openai")));
        Assert.Equal("claude-mine", _ai.Models(With("claude", model: "claude-mine"))[^1]);
        Assert.Equal(4, _server.Requests.Length);
    }

    [Fact]
    public void Typed_login_details_are_tried_and_not_saved()
    {
        Answers(Chat("""{"reply":"ok"}"""));
        Assert.Equal("The login details are valid. OpenAI answered.", _ai.Check(With("openai")));
        Assert.Null(_setup.Key("openai"));
        Answers("""{"models":[{"name":"phi4-mini:latest"}]}""");
        Answers("""{"message":{"content":"{\"reply\":\"ok\"}"}}""");
        Assert.Equal("Ollama is running and phi4-mini answered.", _ai.Check(new("ollama", Model: "phi4-mini")));
        Answers("""{"models":[]}""");
        Fails(AiFailure.Setup, "doesn't have qwen3:8b yet", () => _ai.Check(new("ollama")));
    }

    // ------------------------------------------------------------------ pictures
    private byte[] Paint(string service = "openai") => _ai.Paint("A misty forest", 2560, 1440, With(service));
    private static readonly byte[] Png = Convert.FromBase64String("iVBORw0KGgpmYWtl");
    private const string Painted = """{"data":[{"b64_json":"iVBORw0KGgpmYWtl"}],"usage":{"input_tokens":40,"output_tokens":4000}}""";

    [Theory]
    [InlineData("openai", 2560, 1440, "2560x1440"), InlineData("openai", 1920, 1080, "1920x1088"), InlineData("openai", 7680, 4320, "3840x2160")]
    [InlineData("gemini", 2560, 1440, "16:9"), InlineData("gemini", 3440, 1440, "21:9"), InlineData("gemini", 1920, 1200, "3:2"), InlineData("gemini", 1080, 1920, "9:16")]
    public void The_nearest_size_is_asked_for(string service, int width, int height, string size) => Assert.Equal(size, AskAi.PictureSize(service, width, height));

    [Fact]
    public void A_picture_is_painted_and_counted()
    {
        Answers(Painted);
        Assert.Equal(Png, Paint());
        Assert.True(JsonNode.DeepEquals(Node("""{"model":"gpt-image-2.6-flare","prompt":"A misty forest","n":1,"size":"2560x1440","quality":"high"}"""), _server.Body(0)));
        Assert.Equal(["OpenAI: 1 request, 1 picture, 40 tokens read, 4,000 written"], _setup.Usage());
        Answers(Painted);
        Assert.Equal(Png, Paint("gemini"));
        Assert.True(JsonNode.DeepEquals(Node("""{"model":"gemini-2.5-flash-image","prompt":"A misty forest","n":1,"response_format":"b64_json","extra_body":{"google":{"aspect_ratio":"16:9"}}}"""), _server.Body(1)));
        Answers($$"""{"data":[{"url":"{{_server.Url}}/files/picture.png"}]}""");
        _replies.Enqueue(new(200, Png));
        Assert.Equal(Png, Paint());
        Assert.Equal(("GET", "/files/picture.png", false), (_server.Requests[^1].Method, _server.Requests[^1].Path, _server.Requests[^1].Headers.ContainsKey("authorization")));
    }

    [Theory]
    [InlineData("""{"data":[]}""", "answered without a picture"), InlineData("""{"data":[{"b64_json":""}]}""", "answered without a picture")]
    [InlineData("""{"data":[{"url":"http://example.com/insecure.png"}]}""", "answered without a picture")]
    [InlineData("""{"data":[],"error":{"message":"No image was generated"}}""", "without a picture: No image was generated"), InlineData("""{"data":[{"b64_json":"dGhpcyBpcyB0ZXh0"}]}""", "isn't a picture")]
    public void No_picture_is_no_picture(string body, string words)
    {
        Answers(body);
        Fails(AiFailure.ThisRequest, words, () => Paint());
        Assert.DoesNotContain("picture", _setup.Usage().Single());
    }

    [Fact]
    public void A_refused_setting_is_left_out_but_refused_content_is_not_asked_for_again()
    {
        Refuses(400, "Invalid value: '2560x1440'.", ",\"param\":\"size\",\"code\":\"invalid_value\"");
        Refuses(400, "Additional properties are not allowed ('quality' was unexpected)", ",\"param\":\"quality\"");
        Answers(Painted);
        Assert.Equal(Png, Paint());
        Assert.Equal([("2560x1440", "high"), ("1536x1024", "high"), ("1536x1024", null)], _server.Requests.Select(r => (r.Body!["size"]!.GetValue<string>(), r.Body["quality"]?.GetValue<string>())));
        Refuses(400, "Your request was rejected by the safety system.", ",\"code\":\"moderation_blocked\"");
        Fails(AiFailure.ThisRequest, "OpenAI refused to make the picture", () => Paint());
        Refuses(400, "Something about this request is wrong.");
        Fails(AiFailure.ThisRequest, "couldn't make the picture (400)", () => Paint());
        Refuses(404, "no such model");
        Fails(AiFailure.Setup, "doesn't know the picture model gpt-image-2.6-flare", () => Paint());
        Assert.Equal(6, _server.Requests.Length);
        foreach (string service in new[] { "ollama", "claude", "openrouter" }) Fails(AiFailure.Setup, "can't make pictures", () => Paint(service));
        Assert.Equal(6, _server.Requests.Length);
    }

    // ------------------------------------------------------------------ the settings
    private SharedFolder Suite => new(Path.Combine(_folder, "Mania"));
    private string OwnPath => Path.Combine(_folder, "settings.json");
    private AiSetup Sharing() => new(new SettingsFile(OwnPath), Suite);
    private static JsonObject Saved(string path) => Node(File.ReadAllText(path));

    [Fact]
    public void Nothing_chosen_is_ollama_and_writes_nothing()
    {
        Assert.Equal(("ollama", "qwen3:8b", "claude-opus-5-6", "", "gpt-image-2.6-flare", "high"),
            (_setup.Engine, _setup.Model("ollama"), _setup.Model("claude"), _setup.Model("openai"), _setup.ImageModel("openai"), _setup.ImageQuality));
        Assert.Null(_setup.Key("openai"));
        Assert.False(File.Exists(OwnPath));
    }

    [Fact]
    public void The_programs_own_settings_are_brought_into_the_shared_file_once()
    {
        File.WriteAllText(OwnPath, """
            {"engine":"openai","image_quality":"low","app":{"keep_in_tray":true},"services":{"openai":{"key":KEY,"model":"gpt-x","image_model":"paints"},"custom":{"address":"http://localhost:1234/v1"}}}
            """.Replace("KEY", JsonValue.Create(new Secrets("ThemeMania secrets v1").Protect(Key))!.ToJsonString()));
        var setup = Sharing();
        Assert.Equal(new AiConfig("openai", Key, "gpt-x", "", "paints", "low"), setup.Config());
        Assert.Equal("http://localhost:1234/v1", setup.Address("custom"));
        var shared = Saved(Suite.AiFile);
        Assert.Equal(("openai", "paints", "low"), (shared["engine"]!.GetValue<string>(), shared["services"]!["openai"]!["imageModel"]!.GetValue<string>(), shared["imageQuality"]!.GetValue<string>()));
        if (OperatingSystem.IsWindows()) Assert.DoesNotContain(Key, File.ReadAllText(Suite.AiFile));
        setup.SetKey("openai", null);                                // gone from both files, and it does not come back
        Assert.Null(Sharing().Key("openai"));
        Assert.Null(Saved(OwnPath)["services"]!["openai"]!["key"]);
        Assert.Equal("""{"keep_in_tray":true}""", Saved(OwnPath)["app"]!.ToJsonString());
    }

    [Theory, InlineData("{ damaged"), InlineData("""{"format":2,"engine":"claude","imported":{"theme-mania":"x"}}""")]
    public void A_shared_file_that_cannot_be_used_is_left_alone(string text)
    {
        Directory.CreateDirectory(Suite.Path);
        File.WriteAllText(Suite.AiFile, text);
        File.WriteAllText(OwnPath, """{"engine":"gemini"}""");
        var setup = Sharing();
        Assert.Equal("gemini", setup.Engine);
        setup.Engine = "openai";
        setup.SetKey("openai", Key);
        setup.SetModel("openai", "m");
        setup.SetImageModel("openai", "gpt-image-2.6-flare");        // the usual one is not kept
        setup.ImageQuality = "low";
        Assert.Equal(new AiConfig("openai", Key, "m", "", "gpt-image-2.6-flare", "low"), Sharing().Config());
        Assert.Null(Saved(OwnPath)["services"]!["openai"]!["image_model"]);
        Assert.Equal(text, File.ReadAllText(Suite.AiFile));
    }

    [Fact]
    public void A_damaged_file_is_set_aside_and_counts_from_many_threads_are_all_kept()
    {
        File.WriteAllText(OwnPath, "{ this is not json");
        Assert.Equal("ollama", _setup.Engine);
        Parallel.For(0, 20, i => _setup.Count("OpenAI", 10, 5, i % 2));
        Assert.Equal(["OpenAI: 20 requests, 10 pictures, 200 tokens read, 100 written"], _setup.Usage());
    }

    [Fact]
    public void Ollama_is_started_when_nothing_answers_and_stopped_again()
    {
        if (OperatingSystem.IsWindows()) return;                     // the stand-in is a script
        Directory.CreateDirectory(Suite.OllamaFolder);
        string exe = Path.Combine(Suite.OllamaFolder, "ollama.exe"), ran = Path.Combine(Suite.OllamaFolder, "ran");
        File.WriteAllText(exe, $"#!/bin/sh\necho \"$1 $$\" > \"{ran}\"\nexit 1\n");
        File.SetUnixFileMode(exe, UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute);
        Assert.Equal(Suite.OllamaFolder, Sharing().OllamaFolder);
        using var ai = new AskAi(Sharing()) { StandIn = "http://127.0.0.1:9" };
        Fails(AiFailure.Setup, "Ollama isn't running", () => ai.Ask("s", "u", Schema, typed: new("ollama")));
        Assert.StartsWith("serve", File.ReadAllText(ran));
        File.Delete(ran);
        Fails(AiFailure.Setup, "Ollama isn't running", () => ai.Ask("s", "u", Schema, typed: new("ollama", Address: "http://127.0.0.1:9")));
        Assert.False(File.Exists(ran));                              // another PC's Ollama is not ours to start
        Assert.False(ai.OllamaRuns());                               // what the theme creator asks before it offers the AI: it starts it too
        Assert.StartsWith("serve", File.ReadAllText(ran));
    }

    [Fact]
    public void Ollama_is_kept_running_only_while_it_is_the_chosen_engine()
    {
        if (OperatingSystem.IsWindows()) return;                     // the stand-in is a script
        Directory.CreateDirectory(Suite.OllamaFolder);
        string exe = Path.Combine(Suite.OllamaFolder, "ollama.exe"), ran = Path.Combine(Suite.OllamaFolder, "ran");
        File.WriteAllText(exe, $"#!/bin/sh\necho \"$1\" > \"{ran}\"\nexit 1\n");
        File.SetUnixFileMode(exe, UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute);
        var setup = Sharing();
        setup.Engine = "openai";
        using (var ai = new AskAi(setup) { StandIn = "http://127.0.0.1:9" })
        {
            ai.KeepOllama();
            Thread.Sleep(500);
            Assert.False(File.Exists(ran));
        }
        setup.Engine = "ollama";
        using (var ai = new AskAi(setup) { StandIn = "http://127.0.0.1:9" })
        {
            ai.KeepOllama();
            Assert.True(SpinWait.SpinUntil(() => File.Exists(ran), TimeSpan.FromSeconds(10)));
        }
    }

    // ------------------------------------------------------------------ as the app asks
    private Calls App() => new(new(Paths.FindLibrary()!), new("no-such-python"), _ => { }, ai: _ai, lights: new(_ => { }));
    private static JsonNode? Call(Calls calls, string name, string args = "{}") => calls.Answer(name, Node(args), (_, _) => { }, default);

    [Fact]
    public void The_settings_window_saves_what_changed()
    {
        var calls = App();
        Assert.Equal(["ollama", "claude", "openai", "gemini", "openrouter", "custom"], Call(calls, "hello")!["providers"]!.AsArray().Select(p => p!["id"]!.GetValue<string>()));
        Call(calls, "save_ai_settings", """{"services":{"openai":{"model":"gpt-x"}},"engine":"openai","image_quality":"low"}""");
        var settings = Call(calls, "ai_settings")!;
        Assert.Equal(("openai", "low", "gpt-x"), (settings["engine"]!.GetValue<string>(), settings["image_quality"]!.GetValue<string>(), settings["services"]!["openai"]!["model"]!.GetValue<string>()));
        var problem = Assert.Throws<ThemeException>(() => Call(calls, "seeds_from_ai", """{"request":"a calm sea"}"""));
        Assert.Contains("OpenAI needs your API key", problem.Message);
        problem = Assert.Throws<ThemeException>(() => Call(calls, "paint", """{"prompt":"a sea","name":"Zz"}"""));
        Assert.Contains("OpenAI needs your API key", problem.Message);
        Assert.Throws<AiChatException>(() => Call(calls, "ai_check", """{"service":"openai","fields":{}}"""));
        Assert.Throws<ArgumentException>(() => Call(calls, "save_ai_settings", """{"services":{"openai":{"colour":"red"}}}"""));
        Assert.Empty(_server.Requests);
    }

    [Fact]
    public void The_users_additions_to_the_skill_reach_the_ai()
    {
        static SkillAddition Mine(string text) => new(SkillLibrary.ThemeDesigner, SkillPartKind.Instruction, "", text);
        Assert.Empty(_setup.Skill(SkillLibrary.ThemeDesigner).Additions);
        new SkillAdditions(Suite).Save(Mine("Always use teal."));
        Assert.Contains("Always use teal.", Sharing().Skill(SkillLibrary.ThemeDesigner).Prompt(new Dictionary<string, string> { ["now"] = "" }));

        // The page tries a skill with additions that are not saved, which go to the engine as JSON.
        var given = JsonSerializer.SerializeToNode(new[] { Mine("Never use teal.") with { Corrects = "scope", Seen = ["a"] } })!;
        var back = given.Deserialize<SkillAddition[]>()!.Single();
        Assert.Equal(("Never use teal.", "scope", "a"), (back.Text, back.Corrects, back.Seen.Single()));
        string asked = "";
        try { Ai.Seeds("a sea", null, q => { asked = q["system"]!.GetValue<string>(); return null; }, _setup.Skill(SkillLibrary.ThemeDesigner) with { Additions = [Mine("Never use teal.")] }); }
        catch (Exception e) when (e is not Xunit.Sdk.XunitException) { }            // the stand-in gives no answer
        Assert.Contains("Never use teal.", asked);
        _setup.Engine = "openai";
        var problem = Assert.Throws<ThemeException>(() => Call(App(), "try_skill", new JsonObject { ["skill"] = SkillLibrary.ThemeDesigner, ["request"] = "a sea", ["additions"] = given }.ToJsonString()));
        Assert.Contains("OpenAI needs your API key", problem.Message);
    }

    [Theory]
    [InlineData("ollama", null, "", "", true, ""), InlineData("openai", null, "", "", false, "OpenAI has no API key yet."), InlineData("openai", Key, "", "", false, "No model has been chosen for OpenAI yet.")]
    [InlineData("openai", Key, "gpt-5.5", "", true, ""), InlineData("claude", Key, "", "", true, ""), InlineData("custom", null, "m", "", false, "The other service has no address yet.")]
    public void The_creator_knows_whether_the_ai_can_be_asked(string engine, string? key, string model, string address, bool ready, string why)
    {
        _setup.Engine = engine;
        _setup.SetKey(engine, key);
        _setup.SetModel(engine, model);
        _setup.SetAddress(engine, address);
        var state = Call(App(), "ai_state")!;
        Assert.Equal((ready, why, engine == "openai"), (state["ready"]!.GetValue<bool>(), state["why"]!.GetValue<string>(), state["can_paint"]!.GetValue<bool>()));
    }

    [Fact]
    public void Problems_say_what_to_do_next()
    {
        static string Say(string words, AiFailure kind) => Calls.Advice(new AiChatException(words) { Kind = kind });
        Assert.Equal("OpenAI is busy. Try again in a minute.", Say("OpenAI is busy. Try again in a minute.", AiFailure.Busy));
        Assert.EndsWith("Wait a minute, then ask again.", Say("Too many requests.", AiFailure.Busy));
        Assert.EndsWith("word it another way.", Say("OpenAI had a fault (500).", AiFailure.ThisRequest));
        Assert.EndsWith("Put it right in Settings > AI Engine.", Say("Your OpenAI account has no credit left.", AiFailure.Setup));
    }
}
