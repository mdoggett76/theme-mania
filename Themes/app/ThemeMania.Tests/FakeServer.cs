using System.Collections.Concurrent;
using System.Net;
using System.Text;
using System.Text.Json.Nodes;

namespace ThemeMania.Tests;

/// <summary>A web server on this PC that stands in for an AI service, SteelSeries GG or GitHub, and remembers what it was sent.</summary>
public sealed class FakeServer : IDisposable
{
    public sealed record Request(string Method, string Path, Dictionary<string, string> Headers, JsonNode? Body);
    public sealed record Reply(int Status, byte[] Body, string? Location = null, int Delay = 0);

    private readonly HttpListener _listener = new();
    private readonly Func<Request, Reply> _answer;

    public ConcurrentQueue<Request> Seen { get; } = new();
    public Request[] Requests => [.. Seen];
    public JsonNode Body(int index) => Requests[index].Body!;
    public string Url { get; }
    public int Port { get; }

    public FakeServer(Func<Request, Reply> answer)
    {
        _answer = answer;
        using (var free = new System.Net.Sockets.TcpListener(IPAddress.Loopback, 0))
        {
            free.Start();
            Port = ((IPEndPoint)free.LocalEndpoint).Port;
        }
        Url = $"http://127.0.0.1:{Port}";
        _listener.Prefixes.Add(Url + "/");
        _listener.Start();
        _ = Serve();
    }

    public static Reply Json(string body, int status = 200) => new(status, Encoding.UTF8.GetBytes(body));

    private async Task Serve()
    {
        while (_listener.IsListening)
        {
            HttpListenerContext context;
            try { context = await _listener.GetContextAsync(); }
            catch (Exception) { return; }                            // closed
            new Thread(() => Answer(context)) { IsBackground = true }.Start();
        }
    }

    private void Answer(HttpListenerContext context)
    {
        try
        {
            using var text = new MemoryStream();
            context.Request.InputStream.CopyTo(text);
            var headers = context.Request.Headers.AllKeys.ToDictionary(k => k!.ToLowerInvariant(), k => context.Request.Headers[k]!);
            var request = new Request(context.Request.HttpMethod, context.Request.Url!.AbsolutePath, headers, text.Length == 0 ? null : JsonNode.Parse(text.ToArray()));
            Seen.Enqueue(request);
            var reply = _answer(request);
            if (reply.Delay > 0) Thread.Sleep(reply.Delay);
            context.Response.StatusCode = reply.Status;
            if (reply.Location != null) context.Response.Headers["Location"] = reply.Location;
            context.Response.ContentLength64 = reply.Body.Length;
            context.Response.OutputStream.Write(reply.Body);
            context.Response.Close();
        }
        catch (Exception e) when (e is HttpListenerException or ObjectDisposedException or IOException or InvalidOperationException) { }      // the other side gave up waiting
    }

    public void Dispose() => _listener.Close();
}
