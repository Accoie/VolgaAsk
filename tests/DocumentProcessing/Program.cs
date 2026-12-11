using System.Net;
using System.Security.Cryptography;
using System.Text.Json;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging.Abstractions;
using Npgsql;
using RabbitMQ.Client;
using VolgaAsk;

const string Queue = "document_processing";
var database = new Uri(Required("TEST_KB_DATABASE_URL"));
var databaseCredentials = database.UserInfo.Split(':', 2);
var sql = new NpgsqlConnectionStringBuilder
{
    Host = database.Host,
    Port = database.Port >= 0 ? database.Port : 5432,
    Database = database.AbsolutePath.TrimStart('/'),
    Username = Uri.UnescapeDataString(databaseCredentials[0]),
    Password = Uri.UnescapeDataString(databaseCredentials[1]),
    SearchPath = Required("TEST_KB_SCHEMA") + ",public",
};
Require(sql.SearchPath?.StartsWith("processing_test_", StringComparison.Ordinal) == true, "Use a dedicated test schema.");
var broker = new Uri(Required("TEST_RABBITMQ_URL"));
var credentials = broker.UserInfo.Split(':', 2);
var root = Required("TEST_KB_FILES");
var config = new ConfigurationManager();
config["KB_ROOT"] = root;
config["RABBITMQ_HOST"] = broker.Host;
config["RABBITMQ_PORT"] = "1";
config["RABBITMQ_USER"] = Uri.UnescapeDataString(credentials[0]);
config["RABBITMQ_PASSWORD"] = Uri.UnescapeDataString(credentials[1]);
var services = new ServiceCollection();
var files = new KbFiles(config);
services.AddSingleton(files);
services.AddDbContext<KbStore>(options => options.UseNpgsql(sql.ConnectionString));
await using var provider = services.BuildServiceProvider();
var scopes = provider.GetRequiredService<IServiceScopeFactory>();
using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(60));
var ct = timeout.Token;

var failedId = Guid.NewGuid();
var id = Guid.NewGuid();
var expiredMessageId = Guid.NewGuid();
await using (var scope = scopes.CreateAsyncScope())
{
    var store = scope.ServiceProvider.GetRequiredService<KbStore>();
    await store.Database.ExecuteSqlRawAsync(
        "ALTER TABLE kb_outbox ADD CONSTRAINT test_reject_outbox CHECK (message_type <> 'index_document')", ct);
    try
    {
        await Upload(store, files, failedId, ct);
        throw new InvalidOperationException("The failing outbox insert should abort registration.");
    }
    catch (DbUpdateException)
    {
        Require(!await store.DocumentExists(failedId, ct), "Document registration survived the failed transaction.");
        Require(!await store.Outbox.AnyAsync(message => message.DocumentId == failedId, ct), "Failed message was saved.");
    }
    await store.Database.ExecuteSqlRawAsync("ALTER TABLE kb_outbox DROP CONSTRAINT test_reject_outbox", ct);
}
File.SetLastWriteTimeUtc(files.Original(failedId), DateTime.UtcNow.AddHours(-2));
await using (var scope = scopes.CreateAsyncScope())
{
    var store = scope.ServiceProvider.GetRequiredService<KbStore>();
    Require(await Upload(store, files, id, ct), "Upload failed.");
    Require(File.Exists(files.Original(id)), "Upload is missing from storage.");
    Require(await store.Outbox.CountAsync(message => message.DocumentId == id && message.PublishedAt == null, ct) == 1,
        "Upload did not save its pending outbox command.");
    await store.Database.ExecuteSqlInterpolatedAsync($"""
        INSERT INTO kb_outbox (message_id, message_type, document_id, published_at)
        VALUES ({expiredMessageId}, 'index_document', {id}, now() - interval '8 days')
        """, ct);
}

using var publisher = new OutboxPublisher(scopes, config, files, NullLogger<OutboxPublisher>.Instance);
await publisher.StartAsync(ct);
try
{
    await WaitUntil(() => Task.FromResult(!File.Exists(files.Original(failedId))), ct);
    await using (var scope = scopes.CreateAsyncScope())
    {
        var store = scope.ServiceProvider.GetRequiredService<KbStore>();
        Require(!await store.Outbox.AnyAsync(message => message.MessageId == expiredMessageId, ct),
            "The expired published outbox record was not removed.");
    }
    Require(await Pending(OutboxMessage.IndexDocument), "Broker unavailability incorrectly marked the message published.");
    config["RABBITMQ_PORT"] = broker.Port.ToString();
    await WaitUntil(async () => !await Pending(OutboxMessage.IndexDocument), ct);

    await using var connection = await new ConnectionFactory { Uri = broker }.CreateConnectionAsync(ct);
    await using var channel = await connection.CreateChannelAsync(cancellationToken: ct);
    await VerifyDelivery(channel, OutboxMessage.IndexDocument, id, ct);

    await using (var scope = scopes.CreateAsyncScope())
    {
        var store = scope.ServiceProvider.GetRequiredService<KbStore>();
        await store.Database.ExecuteSqlRawAsync(
            "ALTER TABLE kb_outbox ADD CONSTRAINT test_reject_delete CHECK (message_type <> 'delete_document')", ct);
        try
        {
            await store.Delete(id, ct);
            throw new InvalidOperationException("The failing outbox insert should abort deletion.");
        }
        catch (DbUpdateException)
        {
            var document = (await store.Documents(ct)).Single(row => row.Id == id);
            Require(document.Status == "queued", "Document status changed after the transaction failed.");
        }
        await store.Database.ExecuteSqlRawAsync("ALTER TABLE kb_outbox DROP CONSTRAINT test_reject_delete", ct);
    }
    await using (var scope = scopes.CreateAsyncScope())
    {
        var store = scope.ServiceProvider.GetRequiredService<KbStore>();
        Require(await store.Delete(id, ct) == 1, "Deletion was not scheduled.");
        Require((await store.Documents(ct)).Single(row => row.Id == id).Status == "deleting", "Deletion status was not saved.");
    }
    await WaitUntil(async () => !await Pending(OutboxMessage.DeleteDocument), ct);
    await VerifyDelivery(channel, OutboxMessage.DeleteDocument, id, ct);
}
finally
{
    await publisher.StopAsync(CancellationToken.None);
}
await VerifyPortalImport();
Console.WriteLine("Backend: stored PDFs, catalog download and duplicates, rollback, cleanup and outbox recovery passed.");
return;

async Task VerifyPortalImport()
{
    await using var scope = scopes.CreateAsyncScope();
    var store = scope.ServiceProvider.GetRequiredService<KbStore>();
    var catalogId = Guid.NewGuid();
    const string portalUrl = "https://news.volgatech.net/test.pdf";
    await store.Database.ExecuteSqlInterpolatedAsync($"""
        INSERT INTO kb_catalog(id, url, title, filename, checksum)
        VALUES ({catalogId}, {portalUrl}, 'Catalog test', 'catalog.pdf', 'different-catalog-checksum')
        """, ct);
    var incoming = new PortalImport(catalogId, new DateOnly(2024, 5, 6));
    var pdf = "%PDF-1.7\nSynthetic portal PDF"u8.ToArray();
    var successClient = new PortalClient(() => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(pdf) });
    var controller = new KbController(store, files, successClient, NullLogger<KbController>.Instance);
    var before = (await store.Documents(ct)).Count;
    var filesBefore = Directory.GetFiles(Path.Combine(root, "raw")).Length;
    var redirectClient = new PortalClient(() => new HttpResponseMessage(HttpStatusCode.Redirect)
    {
        Headers = { Location = new Uri("https://example.com/other.pdf") },
    });
    var unavailable = new KbController(store, files, redirectClient, NullLogger<KbController>.Instance);
    Require(await unavailable.Import(incoming, ct) is ObjectResult { StatusCode: 502 }, "Portal download failure must return 502.");
    Require(redirectClient.Requests == 1, "Followed a redirect outside the university portal.");
    Require((await store.Documents(ct)).Count == before, "Failed download registered a document.");
    Require(Directory.GetFiles(Path.Combine(root, "raw")).Length == filesBefore, "Failed download left a file.");

    var interruptedClient = new PortalClient(() => new HttpResponseMessage(HttpStatusCode.OK)
    {
        Content = new StreamContent(new InterruptedPdf(pdf)),
    });
    var interrupted = new KbController(store, files, interruptedClient, NullLogger<KbController>.Instance);
    Require(await interrupted.Import(incoming, ct) is ObjectResult { StatusCode: 502 }, "Interrupted download must return 502.");
    Require((await store.Documents(ct)).Count == before, "Interrupted download registered a document.");
    Require(Directory.GetFiles(Path.Combine(root, "raw")).Length == filesBefore, "Interrupted download left a partial PDF.");

    await store.Database.ExecuteSqlRawAsync(
        "ALTER TABLE kb_outbox ADD CONSTRAINT test_reject_import CHECK (message_type <> 'index_document') NOT VALID", ct);
    try
    {
        await controller.Import(incoming, ct);
        throw new InvalidOperationException("The failing outbox insert should abort portal import.");
    }
    catch (DbUpdateException)
    {
        Require((await store.Documents(ct)).Count == before, "Failed import registered a document.");
        Require(Directory.GetFiles(Path.Combine(root, "raw")).Length == filesBefore, "Failed registration left a PDF.");
        store.ChangeTracker.Clear();
    }
    await store.Database.ExecuteSqlRawAsync("ALTER TABLE kb_outbox DROP CONSTRAINT test_reject_import", ct);

    Require(await controller.Import(incoming, ct) is AcceptedResult, "Different catalog checksum should not block import.");
    var document = (await store.Documents(ct)).Single(row => row.Title == "Catalog test");
    Require(document.Status == "queued", "The portal PDF was not registered as queued.");
    Require(File.ReadAllBytes(files.Original(document.Id)).SequenceEqual(pdf), "The downloaded PDF differs from the original.");
    var checksum = Convert.ToHexString(SHA256.HashData(pdf)).ToLowerInvariant();
    var actualChecksum = await store.Database.SqlQuery<string>($"""
        SELECT checksum AS "Value" FROM kb_documents WHERE id={document.Id}
        """).SingleAsync(ct);
    Require(actualChecksum == checksum, "Duplicate detection must use the downloaded PDF checksum.");
    Require(await controller.Import(incoming, ct) is ConflictObjectResult, "A second copy should be rejected.");
    Require(Directory.GetFiles(Path.Combine(root, "raw")).Length == filesBefore + 1, "Rejected duplicate left a PDF.");
    Require(await store.Outbox.CountAsync(row => row.DocumentId == document.Id, ct) == 1, "Import did not create exactly one job.");
}

async Task<bool> Pending(string command)
{
    await using var scope = scopes.CreateAsyncScope();
    var store = scope.ServiceProvider.GetRequiredService<KbStore>();
    return await store.Outbox.AnyAsync(row => row.DocumentId == id && row.MessageType == command && row.PublishedAt == null, ct);
}

static async Task<bool> Upload(KbStore store, KbFiles files, Guid id, CancellationToken ct)
{
    var pdf = System.Text.Encoding.UTF8.GetBytes($"%PDF-1.7\nSynthetic test {id:D}");
    using var stream = new MemoryStream(pdf);
    var checksum = await files.Save(id, stream, ct);
    return await store.Register(id, "Test", "test.pdf", checksum, new DateOnly(2024, 5, 6), null, [], null, ct);
}

static async Task VerifyDelivery(IChannel channel, string command, Guid documentId, CancellationToken ct)
{
    var delivery = await channel.BasicGetAsync(Queue, autoAck: false, ct);
    if (delivery is null) throw new InvalidOperationException($"Missing {command} delivery.");
    Require(delivery.BasicProperties.Persistent, "Command is not persistent.");
    using var body = JsonDocument.Parse(delivery.Body);
    var message = body.RootElement;
    Require(message.GetProperty("message_type").GetString() == command, "Wrong command type.");
    Require(message.GetProperty("document_id").GetGuid() == documentId, "Wrong document id.");
    Require(message.GetProperty("message_id").GetString() == delivery.BasicProperties.MessageId, "Wrong message id.");
    var filePath = command == OutboxMessage.IndexDocument ? KbFiles.RelativePath(documentId) : null;
    Require(message.GetProperty("file_path").GetString() == filePath, "Wrong relative PDF path.");
    await channel.BasicAckAsync(delivery.DeliveryTag, multiple: false, ct);
}

static async Task WaitUntil(Func<Task<bool>> condition, CancellationToken ct)
{
    while (!await condition()) await Task.Delay(TimeSpan.FromMilliseconds(100), ct);
}

static void Require(bool condition, string message)
{
    if (!condition) throw new InvalidOperationException(message);
}

static string Required(string name) =>
    Environment.GetEnvironmentVariable(name) ?? throw new InvalidOperationException($"Set {name}.");

sealed class PortalClient(Func<HttpResponseMessage> respond) : HttpMessageHandler, IHttpClientFactory
{
    public int Requests { get; private set; }

    public HttpClient CreateClient(string name) => new(this, disposeHandler: false);

    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
    {
        Requests++;
        return Task.FromResult(respond());
    }
}

sealed class InterruptedPdf(byte[] bytes) : MemoryStream(bytes)
{
    public override ValueTask<int> ReadAsync(Memory<byte> buffer, CancellationToken ct = default) =>
        Position == 0 ? base.ReadAsync(buffer, ct) : ValueTask.FromException<int>(new IOException("Interrupted portal response."));
}
