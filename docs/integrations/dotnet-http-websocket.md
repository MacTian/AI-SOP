# .NET 8 / C# 接入示例

该示例适合 WPF、WinForms 或 .NET 8 控制台服务，通过 REST 登录、短期媒体票据和
WebSocket 接收 SOP 事件。示例只演示应用集成，不是安全联锁协议。

## 前置条件

- AI-SOP 已使用 Python 3.10+ 或 Docker 启动。
- 管理员已经完成首次强制改密。
- 环境变量 `AI_SOP_PASSWORD` 使用改密后的真实密码，不要写入代码和日志。

## 最小控制台示例

创建 `AiSopClient.csproj`：

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net8.0</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
  </PropertyGroup>
</Project>
```

`Program.cs`：

```csharp
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Net.WebSockets;
using System.Text;
using System.Text.Json;

var baseUrl = (args.Length > 0 ? args[0] : "http://localhost:8000").TrimEnd('/');
var username = Environment.GetEnvironmentVariable("AI_SOP_USERNAME") ?? "admin";
var password = Environment.GetEnvironmentVariable("AI_SOP_PASSWORD")
    ?? throw new InvalidOperationException("Set AI_SOP_PASSWORD");

using var http = new HttpClient();

using var loginBody = new FormUrlEncodedContent(
    new Dictionary<string, string>
    {
        ["username"] = username,
        ["password"] = password,
    }
);
using var loginResponse = await http.PostAsync(
    $"{baseUrl}/api/auth/login",
    loginBody
);
loginResponse.EnsureSuccessStatusCode();
using var loginJson = JsonDocument.Parse(
    await loginResponse.Content.ReadAsStringAsync()
);
var token = loginJson.RootElement
    .GetProperty("access_token")
    .GetString()
    ?? throw new InvalidOperationException("Missing access token");
if (loginJson.RootElement.GetProperty("must_change_password").GetBoolean())
{
    throw new InvalidOperationException(
        "Complete the forced password change before starting the integration."
    );
}

http.DefaultRequestHeaders.Authorization =
    new AuthenticationHeaderValue("Bearer", token);

using var ticketResponse = await http.PostAsJsonAsync(
    $"{baseUrl}/api/auth/media-ticket",
    new { scope = "websocket", resource = "ws" }
);
ticketResponse.EnsureSuccessStatusCode();
using var ticketJson = JsonDocument.Parse(
    await ticketResponse.Content.ReadAsStringAsync()
);
var ticket = ticketJson.RootElement.GetProperty("ticket").GetString()
    ?? throw new InvalidOperationException("Missing websocket ticket");

var baseUri = new Uri(baseUrl, UriKind.Absolute);
if (
    baseUri.Scheme != Uri.UriSchemeHttp
    && baseUri.Scheme != Uri.UriSchemeHttps
)
{
    throw new InvalidOperationException(
        "Base URL must use http:// or https://."
    );
}

var websocketBuilder = new UriBuilder(baseUri)
{
    Scheme = baseUri.Scheme == Uri.UriSchemeHttps ? "wss" : "ws",
    Path = "",
    Query = "",
    Fragment = "",
};
if (baseUri.IsDefaultPort)
{
    websocketBuilder.Port = -1;
}
var websocketBase = websocketBuilder.Uri
    .GetLeftPart(UriPartial.Authority);
var websocketUri = new Uri(
    $"{websocketBase}/ws?ticket={Uri.EscapeDataString(ticket)}"
);

using var socket = new ClientWebSocket();
await socket.ConnectAsync(websocketUri, CancellationToken.None);

var buffer = new byte[16 * 1024];
using var messageBuffer = new MemoryStream();

while (socket.State == WebSocketState.Open)
{
    var received = await socket.ReceiveAsync(
        buffer,
        CancellationToken.None
    );
    if (received.MessageType == WebSocketMessageType.Close)
    {
        break;
    }

    messageBuffer.Write(buffer, 0, received.Count);
    if (!received.EndOfMessage)
    {
        continue;
    }

    var message = Encoding.UTF8.GetString(messageBuffer.ToArray());
    messageBuffer.SetLength(0);
    messageBuffer.Position = 0;
    using var eventJson = JsonDocument.Parse(message);
    var eventType = eventJson.RootElement
        .GetProperty("type")
        .GetString();

    if (eventType == "heartbeat")
    {
        Console.WriteLine("heartbeat");
        continue;
    }

    Console.WriteLine(message);
    if (
        eventJson.RootElement.TryGetProperty("payload", out var payload)
        && payload.TryGetProperty("event_id", out var eventId)
        && eventId.ValueKind == JsonValueKind.String
    )
    {
        using var ackResponse = await http.PostAsJsonAsync(
            $"{baseUrl}/api/integrations/acks",
            new
            {
                event_id = eventId.GetString(),
                sink = "dotnet-sample",
                status = "acked",
                detail = new { station = "OP-01" },
            }
        );
        Console.WriteLine(
            $"ACK {(int)ackResponse.StatusCode}: " +
            await ackResponse.Content.ReadAsStringAsync()
        );
    }
}
```

运行：

```bash
export AI_SOP_USERNAME=admin
export AI_SOP_PASSWORD='your-changed-password'
dotnet run -- http://localhost:8000
```

## 接口说明

- `POST /api/auth/login` 接收 `application/x-www-form-urlencoded`，字段为
  `username` 和 `password`。
- `POST /api/auth/media-ticket` 申请 `scope=websocket`、`resource=ws` 的短期
  一次性票据。票据放在 `/ws?ticket=` 查询参数中，不把长期 JWT 放进 URL。
- WebSocket 消息格式为
  `{"type":"...","payload":{},"timestamp":"..."}`。心跳类型为 `heartbeat`。
- `POST /api/integrations/acks` 使用 Bearer JWT，或使用
  `X-AI-SOP-Ack-Token` 设备 token。生产集成优先给设备单独 token，并按
  `event_id` 幂等处理重试。
- `POST /api/training/yolo/use` 等管理接口需要 admin/operator 权限，不要在
  现场终端保存管理员长期凭据。

## 安全边界

REST、WebSocket、Webhook 和 ACK 只反映软件识别结果，不构成安全联锁。机械动作
和人员保护必须由独立安全系统承担。
