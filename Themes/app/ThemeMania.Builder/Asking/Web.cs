using System.Net;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace ThemeMania.Builder.Asking;

/// <summary>The service could not be reached at all.</summary>
internal sealed class UnreachableException() : Exception("nothing answered");

/// <summary>The service did not answer in time.</summary>
internal sealed class TooSlowException() : Exception("it took too long");

/// <summary>The calls to the AI services. A key is never sent over an open connection, nor on to another address.</summary>
internal static class Web
{
    private static HttpClient Client(bool follow, bool proxy) => new(new SocketsHttpHandler { AllowAutoRedirect = follow, UseProxy = proxy, PooledConnectionLifetime = TimeSpan.FromMinutes(1) })
        { Timeout = Timeout.InfiniteTimeSpan };

    /// <summary>For a program on this PC or the home network: reached directly, never through a proxy.</summary>
    public static HttpClient Near { get; } = Client(follow: false, proxy: false);

    private static readonly HttpClient Far = Client(follow: false, proxy: true), NearFollowing = Client(follow: true, proxy: false), FarFollowing = Client(follow: true, proxy: true);

    /// <summary>As a person would write it: the schema is also said in words.</summary>
    public static readonly JsonSerializerOptions Plain = new() { Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping };

    private static bool IsNear(Uri address)
    {
        if (address.Host.Equals("localhost", StringComparison.OrdinalIgnoreCase)) return true;
        if (!IPAddress.TryParse(address.Host.Trim('[', ']'), out var ip)) return false;
        if (IPAddress.IsLoopback(ip)) return true;
        return ip.GetAddressBytes() is { Length: 4 } b && (b[0] == 10 || b[0] == 172 && b[1] is >= 16 and <= 31 || b[0] == 192 && b[1] == 168);
    }

    /// <summary>The full address of a call; null when it must not be used: https goes anywhere, plain http only to this PC or the home network.</summary>
    public static Uri? Address(string start, string path = "") =>
        Uri.TryCreate(start.Trim().TrimEnd('/') + path, UriKind.Absolute, out var uri) && uri.Host != "" && (uri.Scheme == Uri.UriSchemeHttps || uri.Scheme == Uri.UriSchemeHttp && IsNear(uri)) ? uri : null;

    /// <summary>One call: the status and the body, whatever the status.</summary>
    /// <param name="silence">how long the service may stay silent, which for these calls is in practice the whole wait</param>
    /// <param name="follow">follow redirects: only for fetching a finished picture, a call that carries no key</param>
    public static (int Status, byte[] Body) Send(HttpMethod method, Uri address, TimeSpan silence, CancellationToken cancel, JsonObject? body = null, IEnumerable<(string Name, string Value)>? headers = null, bool follow = false)
    {
        using var limit = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        limit.CancelAfter(silence);
        try
        {
            using var request = new HttpRequestMessage(method, address);
            request.Headers.TryAddWithoutValidation("User-Agent", "ThemeMania/3");
            request.Headers.TryAddWithoutValidation("Accept", follow ? "*/*" : "application/json");
            foreach (var (name, value) in headers ?? []) request.Headers.TryAddWithoutValidation(name, value);
            if (body != null)
            {
                request.Content = new ByteArrayContent(Encoding.UTF8.GetBytes(body.ToJsonString(Plain)));
                request.Content.Headers.ContentType = new MediaTypeHeaderValue("application/json");
            }
            var client = (IsNear(address), follow) switch { (true, false) => Near, (false, false) => Far, (true, true) => NearFollowing, _ => FarFollowing };
            using var reply = client.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, limit.Token).GetAwaiter().GetResult();
            using var stream = reply.Content.ReadAsStreamAsync(limit.Token).GetAwaiter().GetResult();
            using var all = new MemoryStream();
            byte[] some = new byte[1 << 16];
            while (stream.ReadAsync(some, limit.Token).AsTask().GetAwaiter().GetResult() is > 0 and var read)
            {
                all.Write(some, 0, read);
                limit.CancelAfter(silence);
            }
            return ((int)reply.StatusCode, all.ToArray());
        }
        catch (OperationCanceledException) when (!cancel.IsCancellationRequested) { throw new TooSlowException(); }
        catch (Exception e) when (e is HttpRequestException or IOException or FormatException or InvalidOperationException) { throw new UnreachableException(); }
    }

    /// <summary>The JSON in a text; null when it is not JSON. An AI may say a name twice: the last one counts.</summary>
    public static JsonNode? Json(string text)
    {
        try
        {
            using var document = JsonDocument.Parse(text);
            return Node(document.RootElement);
        }
        catch (JsonException) { return null; }
    }

    public static JsonNode? Json(byte[] body) => Json(Encoding.UTF8.GetString(body));

    private static JsonNode? Node(JsonElement element)
    {
        switch (element.ValueKind)
        {
            case JsonValueKind.Null: return null;
            case JsonValueKind.Array: return new JsonArray([.. element.EnumerateArray().Select(Node)]);
            case JsonValueKind.Object:
                var result = new JsonObject();
                foreach (var property in element.EnumerateObject()) result[property.Name] = Node(property.Value);
                return result;
            default: return JsonValue.Create(element.Clone());
        }
    }
}
