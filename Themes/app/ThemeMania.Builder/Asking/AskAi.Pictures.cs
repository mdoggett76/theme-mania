using System.Text.Json.Nodes;
using Mania.Common.Ai;

namespace ThemeMania.Builder.Asking;

/// <summary>Pictures painted by OpenAI or Google Gemini.</summary>
public sealed partial class AskAi
{
    // OpenAI's limits for a size of one's own, on the GPT Image 2.5 and 2.6 Sunburst and Flare models: edges in steps of 16, none
    // above 3840, a shape between 1:3 and 3:1, and this many pixels in all. Its other picture models take 1024x1024, 1536x1024 and
    // 1024x1536. https://developers.openai.com/api/docs/guides/image-generation
    private const int Step = 16, LongestEdge = 3840, FewestPixels = 655_360, MostPixels = 8_294_400;
    private const double LongestShape = 3;

    /// <summary>
    /// The shapes Gemini paints. Its usual model gives one size for each: 1344x768 for 16:9, 1536x672 for 21:9.
    /// https://ai.google.dev/gemini-api/docs/image-generation
    /// </summary>
    private static readonly (int Across, int Down)[] Shapes = [(1, 1), (5, 4), (4, 3), (3, 2), (16, 9), (21, 9), (4, 5), (3, 4), (2, 3), (9, 16)];

    private static readonly string[] RefusalCodes = ["moderation_blocked", "content_policy_violation", "image_generation_user_error"];
    private static readonly string[] RefusalWords = ["safety", "content policy", "content_policy", "moderation", "policy violation", "blocked", "prohibited", "violat", "harm", "sexual", "responsible ai"];
    private static readonly string[] ShapeWords = ["size", "quality", "response_format", "extra_body", "aspect", "param", "unknown name", "unknown field", "unrecognized", "unrecognised",
        "unsupported", "not supported", "invalid value", "invalid json", "invalid type", "unexpected", "extra inputs", "additional properties"];

    /// <summary>What a service is asked for, for a picture of this size: a size such as "2560x1440" for OpenAI, a shape such as "16:9" for Gemini.</summary>
    public static string PictureSize(string service, int width, int height) => service == Service.Gemini ? NearestShape(width, height) : NearestSize(width, height);

    private static string NearestSize(int width, int height)
    {
        double w = Math.Max(1, width), h = Math.Max(1, height);
        if (w / h > LongestShape) w = h * LongestShape;                  // the long side is trimmed
        else if (h / w > LongestShape) h = w * LongestShape;
        double scale = Math.Min(1, Math.Min(LongestEdge / Math.Max(w, h), Math.Sqrt(MostPixels / (w * h))));
        if (w * h * scale * scale < FewestPixels) scale = Math.Sqrt(FewestPixels / (w * h));
        int Edge(double length) => Math.Min(LongestEdge, Math.Max(Step, (int)Math.Round(length * scale / Step, MidpointRounding.ToEven) * Step));
        int across = Edge(w), down = Edge(h);
        for (int i = 0; i < 64; i++)                                     // rounding can tip it just over a limit
        {
            bool wide = across >= down;
            int change;
            if (across * down > MostPixels || Math.Max(across, down) / (double)Math.Min(across, down) > LongestShape) change = -Step;
            else if (across * down < FewestPixels) (change, wide) = (Step, !wide);
            else break;
            if (wide) across += change;
            else down += change;
        }
        return $"{across}x{down}";
    }

    private static string FixedSize(int width, int height) => width > height * 1.1 ? "1536x1024" : height > width * 1.1 ? "1024x1536" : "1024x1024";

    private static string NearestShape(int width, int height)
    {
        double wanted = Math.Log(Math.Max(1, width) / (double)Math.Max(1, height));
        var (across, down) = Shapes.MinBy(s => Math.Abs(Math.Log(s.Across / (double)s.Down) - wanted));
        return $"{across}:{down}";
    }

    /// <summary>The requests to try, the fullest first. A plainer one follows only when a setting was refused.</summary>
    private static IEnumerable<JsonObject> PictureRequests(AiConfig config, string model, string prompt, int width, int height)
    {
        JsonObject Asked(params (string Name, JsonNode Value)[] more)
        {
            var body = new JsonObject { ["model"] = model, ["prompt"] = prompt, ["n"] = 1 };
            foreach (var (name, value) in more) body[name] = value;
            return body;
        }
        if (config.Service == Service.Gemini)
        {
            yield return Asked(("response_format", "b64_json"), ("extra_body", new JsonObject { ["google"] = new JsonObject { ["aspect_ratio"] = NearestShape(width, height) } }));
            yield return Asked(("response_format", "b64_json"));
        }
        else
        {
            string quality = config.ImageQuality.Trim() is { Length: > 0 } chosen ? chosen : Service.UsualQuality, own = NearestSize(width, height), usual = FixedSize(width, height);
            yield return Asked(("size", own), ("quality", quality));
            if (usual != own) yield return Asked(("size", usual), ("quality", quality));
            yield return Asked(("size", usual));
        }
        yield return Asked();
    }

    /// <summary>A failed reply names a setting, other than the prompt, as the trouble.</summary>
    private static bool NamesASetting(JsonNode? error) => Words((error as JsonObject)?["param"]) is { } param && param is not ("" or "prompt");

    /// <summary>A failed reply says that the content was refused, not that the request was misshapen.</summary>
    private static bool IsRefusal(byte[] reply)
    {
        var error = ErrorIn(reply);
        if (error is not JsonObject o) return Mentions(Words(error), RefusalWords);
        if (RefusalCodes.Contains(Str(o["code"]).ToLowerInvariant()) || RefusalCodes.Contains(Str(o["type"]).ToLowerInvariant())) return true;
        return !NamesASetting(error) && Mentions(Str(o["message"]), RefusalWords);
    }

    /// <summary>A failed reply blames a setting, so a plainer request may work.</summary>
    private static bool IsMisshapen(byte[] reply)
    {
        var error = ErrorIn(reply);
        if (error is not JsonObject o) return Mentions(Words(error), ShapeWords);
        return NamesASetting(error) || Mentions(Str(o["code"]), "param", "invalid_value", "invalid_size", "unknown") || Mentions(Str(o["message"]), ShapeWords);
    }

    private static bool IsPicture(ReadOnlySpan<byte> data) => data.StartsWith((ReadOnlySpan<byte>)[0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]) || data.StartsWith((ReadOnlySpan<byte>)[0xFF, 0xD8, 0xFF])
        || data.StartsWith("RIFF"u8) && data.Length >= 12 && data[8..12].SequenceEqual("WEBP"u8) || data.StartsWith("GIF87a"u8) || data.StartsWith("GIF89a"u8);

    /// <summary>The bytes of a base64 picture, bare or as a data address.</summary>
    private static byte[]? FromBase64(string text)
    {
        if (text.StartsWith("data:")) text = text[(text.IndexOf(',') + 1)..];
        try { return Convert.FromBase64String(text) is { Length: > 0 } data ? data : null; }
        catch (FormatException) { return null; }
    }

    private byte[] PictureIn(byte[] reply, string name, CancellationToken cancel)
    {
        var first = ((Web.Json(reply) as JsonObject)?["data"] as JsonArray)?.FirstOrDefault() as JsonObject;
        byte[]? data = null;
        if (Words(first?["b64_json"]) is { Length: > 0 } text) data = FromBase64(text);
        else if (Words(first?["url"]) is { Length: > 0 } address) data = address.StartsWith("data:") ? FromBase64(address) : Download(address, name, cancel);
        if (data == null) throw Problem($"{name} answered without a picture{Because(Said(reply))} Try again, or word the description another way.", AiFailure.ThisRequest);
        return IsPicture(data) ? data : throw Problem($"{name} sent something that isn't a picture. Try again.", AiFailure.ThisRequest);
    }

    /// <summary>Fetches a finished picture from the address the service gave. The key is never sent there.</summary>
    private byte[]? Download(string address, string name, CancellationToken cancel)
    {
        if (Web.Address(address) is not { } url) return null;
        try { return Web.Send(HttpMethod.Get, url, Wait, cancel, follow: true) is (>= 200 and < 300, { Length: > 0 } data) ? data : null; }
        catch (UnreachableException) { throw Problem($"Couldn't fetch the picture {name} made. Check your connection and try again.", AiFailure.ThisRequest); }
        catch (TooSlowException) { throw TooSlow(name, "send the picture"); }
    }

    /// <summary>
    /// Asks for one picture and returns its bytes as they came, at the nearest size the service offers. Each is paid for from the
    /// user's account, so content that was refused is never asked for again; only a refused setting is followed by a plainer request.
    /// </summary>
    public byte[] Paint(string prompt, int width, int height, AiConfig? typed = null, CancellationToken cancel = default)
    {
        var config = typed ?? setup.Config();
        string name = config.Chosen.Name;
        if (!Service.Painters.TryGetValue(config.Service, out string? usual)) throw Problem($"{name} can't make pictures. Choose OpenAI or Google Gemini in {Settings} to have the AI paint a wallpaper.");
        string? key = KeyOf(config), refusal = null;
        string model = config.ImageModel.Trim() is { Length: > 0 } chosen ? chosen : usual;
        var url = Url(config, "/images/generations");
        foreach (var body in PictureRequests(config, model, prompt, width, height))
        {
            int status;
            byte[] reply;
            try { (status, reply) = Web.Send(HttpMethod.Post, url, Wait, cancel, body, Bearer(key)); }
            catch (UnreachableException) { throw NotReached(name); }
            catch (TooSlowException) { throw TooSlow(name, "make a picture"); }
            if (status is >= 200 and < 300)
            {
                int painted = 0;
                try
                {
                    byte[] picture = PictureIn(reply, name, cancel);
                    painted = 1;
                    return picture;
                }
                finally { Count(name, reply, painted); }
            }
            string? said = Said(reply, key);
            if (status == 404) throw Problem($"{name} doesn't know the picture model {model}. Type another in {Settings}.");
            if (status is not (400 or 422)) throw Failure(name, model, status, said);
            if (Mentions(said, "api key", "api_key")) throw Failure(name, model, 401, said);
            if (IsRefusal(reply)) throw Problem($"{name} refused to make the picture{Because(said)} Try wording the description another way.", AiFailure.ThisRequest);
            if (!IsMisshapen(reply)) throw Problem($"{name} couldn't make the picture ({status}){Because(said)}", AiFailure.ThisRequest);
            refusal = said;
        }
        throw Problem($"{name} refused to make the picture" + Because(refusal), AiFailure.ThisRequest);
    }
}
