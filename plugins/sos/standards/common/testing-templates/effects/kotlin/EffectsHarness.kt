/*
 * Effects recorder harness for sos backend evidence (Kotlin/JVM + Testcontainers Postgres, Kafka, WireMock).
 *
 * effects.sh runs it through Gradle (task effectsRun from effects.gradle.kts) with SOS_FX_ARG set to
 *   --list         scenario names, one per line
 *   "<scenario>"   one effects JSON object on stdout
 *
 * Every scenario run starts its own containers (Testcontainers): Postgres, Kafka and a WireMock that
 * stands in for the services the app calls. The app is started in process by calling the main of
 * SOS_FX_MAIN_CLASS with appArgs() (Spring Boot style here). The effects are what it answered
 * (response), the rows of TABLES (db_rows), the messages a test consumer reads from TOPICS (events)
 * and the calls WireMock saw, read from its request journal GET /__admin/requests (outbound_http).
 * Spans: an in-memory exporter is registered as GlobalOpenTelemetry before the app starts; what the
 * app traced is written to $SOS_EFFECTS_SPANS in the plain list form.
 *
 * 시험용 데이터만 쓴다. 시나리오의 입력, WireMock 의 응답, DB 의 줄, Kafka 메시지는 모두 지어낸
 * 시험용 값이어야 한다. 효과 JSON 은 가림을 거쳐 PR 본문에 올라간다. 운영 DB·운영 Kafka·
 * 실제 외부 서비스·실제 계정과 토큰을 쓰지 않는다.
 */

import com.fasterxml.jackson.databind.JsonNode
import com.fasterxml.jackson.databind.ObjectMapper
import io.opentelemetry.api.GlobalOpenTelemetry
import io.opentelemetry.api.common.AttributeKey
import io.opentelemetry.sdk.OpenTelemetrySdk
import io.opentelemetry.sdk.resources.Resource
import io.opentelemetry.sdk.testing.exporter.InMemorySpanExporter
import io.opentelemetry.sdk.trace.SdkTracerProvider
import io.opentelemetry.sdk.trace.export.SimpleSpanProcessor
import org.apache.kafka.clients.consumer.KafkaConsumer
import org.apache.kafka.common.serialization.StringDeserializer
import org.testcontainers.containers.GenericContainer
import org.testcontainers.containers.wait.strategy.Wait
import org.testcontainers.kafka.KafkaContainer
import org.testcontainers.postgresql.PostgreSQLContainer
import org.testcontainers.utility.DockerImageName
import java.io.File
import java.io.PrintStream
import java.net.ServerSocket
import java.math.BigDecimal
import java.net.URI
import java.net.URLDecoder
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import java.sql.DriverManager
import java.sql.SQLException
import java.time.Duration
import java.time.temporal.TemporalAccessor
import java.util.Properties
import java.util.concurrent.atomic.AtomicReference
import kotlin.system.exitProcess

// --- 프로젝트에 맞게 바꾸는 곳 ---------------------------------------------------------------

const val SERVICE = "api"
val TABLES = listOf("orders")
val TOPICS = listOf("order.created")
val KEEP_HEADERS = setOf("content-type", "location", "idempotency-key") // all others never leave

/** Arguments for the app's main; change them to what your app reads. */
fun appArgs(port: Int, db: PostgreSQLContainer, kafka: String, mock: String): Array<String> = arrayOf(
    "--server.port=$port",
    "--spring.datasource.url=${db.jdbcUrl}",
    "--spring.datasource.username=${db.username}",
    "--spring.datasource.password=${db.password}",
    "--spring.kafka.bootstrap-servers=$kafka",
    "--payments.url=$mock",
)

data class Scenario(val stubs: List<Map<String, Any?>>, val call: (String) -> Reply)

data class Reply(val status: Int, val headers: Map<String, List<String>>, val body: String)

fun stub(method: String, path: String, status: Int, body: Map<String, Any?>): Map<String, Any?> = mapOf(
    "request" to mapOf("method" to method, "urlPath" to path),
    "response" to mapOf("status" to status, "jsonBody" to body, "headers" to mapOf("Content-Type" to "application/json")),
)

// Scenario names carry the AC IDs they prove (sos_effects.py reads AC-\d+ from them).
val SCENARIOS: Map<String, Scenario> = linkedMapOf(
    "AC-01 주문을 만들면 201 과 order.created" to Scenario(
        listOf(stub("POST", "/charges", 201, mapOf("charge_id" to "ch_test_1", "status" to "captured"))),
    ) { url -> post("$url/orders", mapOf("item" to "book", "qty" to 2, "email" to "buyer@example.test")) },
    "AC-02 결제가 거절되면 402 와 이벤트 없음" to Scenario(
        listOf(stub("POST", "/charges", 402, mapOf("error" to "card_declined"))),
    ) { url -> post("$url/orders", mapOf("item" to "lamp", "qty" to 1, "email" to "buyer@example.test")) },
)

// --- output building (pure) ------------------------------------------------------------------

val JSON = ObjectMapper()
// a 3xx from WireMock admin stays an answer (and so a failure), never followed
val HTTP: HttpClient = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10))
    .followRedirects(HttpClient.Redirect.NEVER).build()
val TABLE_RE = Regex("[A-Za-z_][A-Za-z0-9_]{0,62}")

fun tableSql(name: String): String {
    require(TABLE_RE.matches(name)) { "not a plain table name: $name" }
    return "SELECT * FROM \"$name\" ORDER BY 1"
}

fun jsonable(v: Any?): Any? = when (v) {
    null, is String, is Boolean, is Int, is Long, is Double -> v
    is BigDecimal -> v.toPlainString()
    is Number -> v.toString()
    is ByteArray -> v.joinToString("") { "%02x".format(it) }
    is java.sql.Timestamp -> v.toInstant().toString()
    is java.util.Date, is TemporalAccessor, is java.util.UUID -> v.toString()
    is Map<*, *> -> v.entries.associate { (k, x) -> k.toString() to jsonable(x) }
    is Iterable<*> -> v.map(::jsonable)
    is JsonNode -> JSON.convertValue(v, Any::class.java)
    else -> v.toString()
}

fun body(raw: String?): Any? = when {
    raw.isNullOrEmpty() -> null
    else -> runCatching { JSON.readValue(raw, Any::class.java) }.getOrElse { raw }
}

fun keptHeaders(raw: Map<String, Any?>): Map<String, String> = raw
    .filterKeys { it.lowercase() in KEEP_HEADERS }
    .entries.associate { (k, v) -> k.lowercase() to if (v is Iterable<*>) v.joinToString(", ") else v.toString() }

fun query(raw: String?): Map<String, List<String>> = raw.orEmpty().split("&").filter { it.isNotEmpty() }
    .map { it.split("=", limit = 2) }
    .groupBy({ URLDecoder.decode(it[0], Charsets.UTF_8) }, { URLDecoder.decode(it.getOrElse(1) { "" }, Charsets.UTF_8) })

fun call(entry: JsonNode): Pair<Long?, Map<String, Any?>>? {
    val req = entry.get("request")?.takeIf { it.isObject } ?: return null
    val rawUrl = req.get("url")?.takeIf { it.isTextual }?.asText().orEmpty()
    val uri = runCatching { URI(rawUrl) }.getOrNull() // not a URL (e.g. "http://["): the part before ? and # only
    val resp = entry.get("response")?.takeIf { it.isObject } ?: entry.path("responseDefinition")
    val headers = req.path("headers").takeIf { it.isObject }
        ?.properties()?.associate { (k, v) -> k to (if (v.isArray) v.map { it.asText() } else v.asText()) }.orEmpty()
    return (req.get("loggedDate")?.takeIf { it.isNumber }?.asLong()) to mapOf(
        "method" to req.get("method")?.takeIf { it.isTextual }?.asText().orEmpty().ifEmpty { "?" },
        "path" to (uri?.rawPath ?: rawUrl.substringBefore('?').substringBefore('#')),
        "query" to query(uri?.rawQuery),
        "headers" to keptHeaders(headers),
        "body" to body(req.get("body")?.takeIf { it.isTextual }?.asText()),
        "status" to resp.get("status")?.takeIf { it.isInt }?.asInt(),
    )
}

/** outbound_http from a WireMock journal (GET /__admin/requests), oldest call first. */
fun outboundFromJournal(journal: JsonNode?): List<Map<String, Any?>> {
    val reqs = journal?.get("requests")?.takeIf { it.isArray } ?: return emptyList()
    val rows = reqs.mapNotNull(::call).reversed() // the journal lists the newest call first
    val sorted = if (rows.all { it.first != null }) rows.sortedBy { it.first } else rows
    return sorted.map { it.second }
}

const val APP_ORIGIN = "http://app" // the app's own origin in response headers (it carries a random port)

fun ownOrigin(headers: Map<String, String>, origin: String?): Map<String, String> {
    if (origin.isNullOrEmpty()) return headers
    val own = origin.trimEnd('/')
    val names = listOf(own, own.replace("://127.0.0.1:", "://localhost:")) // the app may name itself either way
    return headers.mapValues { (_, v) -> names.fold(v) { acc, o -> acc.replace(o, APP_ORIGIN) } }
}

/** The effects JSON: the four keys sos_effects.py checks. origin (the app's base URL) becomes APP_ORIGIN in headers. */
fun buildEffects(
    reply: Reply,
    dbRows: Map<String, List<Any?>>,
    events: List<Any?>,
    outbound: List<Map<String, Any?>>,
    origin: String? = null,
) =
    mapOf(
        "response" to mapOf("status" to reply.status, "headers" to ownOrigin(keptHeaders(reply.headers), origin), "body" to body(reply.body)),
        "db_rows" to jsonable(dbRows),
        "events" to jsonable(events),
        "outbound_http" to outbound,
    )

/** Spans in the plain list form; a client span with peer.service gets a child span in that service. */
fun spanRows(exporter: InMemorySpanExporter): List<Map<String, Any?>> = exporter.finishedSpanItems.flatMap { s ->
    val row = mapOf(
        "service" to (s.resource.getAttribute(AttributeKey.stringKey("service.name")) ?: SERVICE),
        "name" to s.name,
        "span_id" to s.spanId,
        "parent_id" to s.parentSpanId.takeIf { s.parentSpanContext.isValid },
        "start" to s.startEpochNanos,
    )
    val peer = s.attributes.get(AttributeKey.stringKey("peer.service"))
    if (peer.isNullOrEmpty()) listOf(row) else listOf(row, row + mapOf("service" to peer, "span_id" to "${s.spanId}-peer", "parent_id" to s.spanId))
}

/** GenericContainer needs its own type in Kotlin. */
class Mock(image: DockerImageName) : GenericContainer<Mock>(image)

// --- running one scenario --------------------------------------------------------------------

fun log(msg: String) = System.err.println("EffectsHarness: $msg")

fun post(url: String, payload: Any?): Reply {
    val req = HttpRequest.newBuilder(URI(url)).header("Content-Type", "application/json")
        .POST(HttpRequest.BodyPublishers.ofString(JSON.writeValueAsString(payload))).build()
    val r = HTTP.send(req, HttpResponse.BodyHandlers.ofString())
    return Reply(r.statusCode(), r.headers().map(), r.body())
}

fun get(url: String): String = HTTP.send(HttpRequest.newBuilder(URI(url)).build(), HttpResponse.BodyHandlers.ofString()).body()

fun admin(method: String, url: String, r: Reply): Reply {
    check(r.status in 200..299) { "WireMock $method $url answered ${r.status}: ${r.body.take(200)}" }
    return r
}

/** POST JSON to a WireMock admin URL; a non-2xx answer (a rejected stub) fails the scenario. */
fun adminPost(url: String, payload: Any?) { admin("POST", url, post(url, payload)) }

/** GET a WireMock admin URL as JSON; a non-2xx answer fails the scenario. */
fun adminGet(url: String): JsonNode {
    val r = HTTP.send(HttpRequest.newBuilder(URI(url)).build(), HttpResponse.BodyHandlers.ofString())
    return JSON.readTree(admin("GET", url, Reply(r.statusCode(), emptyMap(), r.body())).body)
}

/** "name:tag@sha256:…" as "name@sha256:…": the digest decides, the tag is for Renovate. */
fun image(env: String): DockerImageName {
    val ref = System.getenv(env) ?: error("$env is not set: run through effects.sh")
    val at = ref.indexOf('@')
    return DockerImageName.parse(if (at < 0) ref else ref.substring(0, at).substringBeforeLast(':') + ref.substring(at))
}

fun readTable(db: PostgreSQLContainer, table: String): List<Map<String, Any?>> =
    DriverManager.getConnection(db.jdbcUrl, db.username, db.password).use { conn ->
        try {
            conn.createStatement().executeQuery(tableSql(table)).use { rs ->
                val md = rs.metaData
                generateSequence { if (rs.next()) rs else null }.map {
                    (1..md.columnCount).associate { i ->
                        val v = rs.getObject(i)
                        md.getColumnLabel(i) to if (md.getColumnTypeName(i) in setOf("json", "jsonb")) body(v?.toString()) else jsonable(v)
                    }
                }.toList()
            }
        } catch (e: SQLException) {
            if (e.sqlState != "42P01") throw e // undefined table: not in this commit
            emptyList()
        }
    }

fun readEvents(brokers: String): List<Map<String, Any?>> {
    val props = Properties().apply {
        put("bootstrap.servers", brokers); put("group.id", "sos-effects"); put("auto.offset.reset", "earliest")
        put("key.deserializer", StringDeserializer::class.java.name); put("value.deserializer", StringDeserializer::class.java.name)
    }
    val out = mutableListOf<Map<String, Any?>>()
    KafkaConsumer<String, String>(props).use { c ->
        c.subscribe(TOPICS)
        val assignBy = System.nanoTime() + Duration.ofSeconds(15).toNanos()
        val cap = System.nanoTime() + Duration.ofSeconds(30).toNanos()
        var quiet = 0
        while (quiet < 3) { // three empty polls (1.5 s) after the last message: done
            check(c.assignment().isNotEmpty() || System.nanoTime() < assignBy) {
                "the test consumer got no partition assignment in 15 s"
            }
            check(System.nanoTime() < cap) { "Kafka messages kept coming for 30 s" }
            val got = c.poll(Duration.ofMillis(500))
            got.forEach { out += mapOf("topic" to it.topic(), "key" to it.key(), "value" to body(it.value())) }
            quiet = if (got.isEmpty && c.assignment().isNotEmpty()) quiet + 1 else 0
        }
    }
    return out
}

/** A free ephemeral port, chosen by the OS. */
fun freePort(): Int = ServerSocket(0).use { it.localPort }

fun answers(port: Int): Boolean = runCatching { get("http://127.0.0.1:$port/") }.isSuccess

/** Start the app's main on port and wait until it answers; its failure fails the scenario. */
fun startApp(port: Int, args: Array<String>) {
    check(!answers(port)) { "the app did not start: another server already answers on port $port" }
    val main = Class.forName(System.getenv("SOS_FX_MAIN_CLASS") ?: "com.example.ApplicationKt")
        .getMethod("main", Array<String>::class.java)
    val failed = AtomicReference<Throwable?>(null)
    Thread { runCatching { main.invoke(null, args) }.onFailure { failed.set(it.cause ?: it) } }
        .apply { isDaemon = true; start() }
    val until = System.nanoTime() + Duration.ofSeconds(90).toNanos()
    while (!answers(port)) {
        failed.get()?.let { error("the app did not start: ${it.javaClass.simpleName}: ${it.message}") }
        check(System.nanoTime() < until) { "the app did not start: nothing answered on port $port in 90 s" }
        Thread.sleep(250)
    }
    failed.get()?.let { error("the app did not start: ${it.javaClass.simpleName}: ${it.message}") }
}

fun run(name: String): Map<String, Any?> {
    val sc = SCENARIOS.getValue(name)
    val exporter = InMemorySpanExporter.create()
    GlobalOpenTelemetry.set(OpenTelemetrySdk.builder().setTracerProvider(
        SdkTracerProvider.builder().setResource(Resource.getDefault().toBuilder().put("service.name", SERVICE).build())
            .addSpanProcessor(SimpleSpanProcessor.create(exporter)).build(),
    ).build())
    PostgreSQLContainer(image("SOS_FX_POSTGRES_IMAGE").asCompatibleSubstituteFor("postgres")).use { db ->
        KafkaContainer(image("SOS_FX_KAFKA_IMAGE").asCompatibleSubstituteFor("apache/kafka")).use { kafka ->
            Mock(image("SOS_FX_WIREMOCK_IMAGE")).withExposedPorts(8080)
                .waitingFor(Wait.forHttp("/__admin/health").forPort(8080)).use { wm ->
                    db.start(); kafka.start(); wm.start()
                    val mock = "http://${wm.host}:${wm.getMappedPort(8080)}"
                    sc.stubs.forEach { adminPost("$mock/__admin/mappings", it) }
                    val port = freePort()
                    startApp(port, appArgs(port, db, kafka.bootstrapServers, mock))
                    val reply = sc.call("http://127.0.0.1:$port")
                    val events = readEvents(kafka.bootstrapServers)
                    val outbound = outboundFromJournal(adminGet("$mock/__admin/requests"))
                    System.getenv("SOS_EFFECTS_SPANS")?.takeIf { it.isNotEmpty() }
                        ?.let { File(it).writeText(JSON.writeValueAsString(spanRows(exporter))) }
                    val rows = TABLES.associateWith { readTable(db, it) }
                    return buildEffects(reply, rows, events, outbound, origin = "http://127.0.0.1:$port")
                }
        }
    }
}

fun main(args: Array<String>) {
    val arg = args.singleOrNull() ?: System.getenv("SOS_FX_ARG")
    val out = System.out
    val code = when {
        arg.isNullOrEmpty() -> 2.also { log("usage: SOS_FX_ARG=--list | <scenario>") }
        arg == "--list" -> 0.also { out.println(SCENARIOS.keys.joinToString("\n")) }
        arg !in SCENARIOS -> 2.also { log("no scenario named \"$arg\"") }
        else -> try {
            System.setOut(PrintStream(System.err, true)) // only the effects JSON goes to stdout
            out.println(JSON.writeValueAsString(run(arg)))
            0
        } catch (e: Exception) {
            log("scenario failed: ${e.javaClass.simpleName}: ${e.message}")
            1
        }
    }
    out.flush()
    exitProcess(code)
}
