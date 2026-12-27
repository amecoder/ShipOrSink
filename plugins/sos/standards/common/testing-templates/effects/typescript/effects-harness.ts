/**
 * Effects recorder harness for sos backend evidence (Node + Testcontainers Postgres, Kafka, WireMock).
 *
 * effects.sh calls it with node (Node 22.18+ runs TypeScript by stripping types,
 * so this file uses erasable syntax only):
 *   node effects-harness.ts --list         scenario names, one per line
 *   node effects-harness.ts "<scenario>"   one effects JSON object on stdout
 *
 * Every scenario run starts its own containers (Testcontainers): Postgres, Kafka
 * and a WireMock that stands in for the services the app calls. The app is
 * started in process from APP_MODULE, which exports
 *   start(env: Record<string, string>): Promise<{ url: string; close(): Promise<void> }>
 * The effects are what it answered (response), the rows of TABLES (db_rows), the
 * messages a test consumer read from TOPICS (events) and the calls WireMock saw,
 * read from its request journal GET /__admin/requests (outbound_http).
 * Spans: the harness listens for OTLP/HTTP JSON (OTEL_EXPORTER_OTLP_ENDPOINT,
 * protocol http/json) and writes what the app exported to $SOS_EFFECTS_SPANS,
 * one OTLP JSON document per line. close() must flush the app's tracer provider.
 *
 * 시험용 데이터만 쓴다. 시나리오의 입력, WireMock 의 응답, DB 의 줄, Kafka 메시지는
 * 모두 지어낸 시험용 값이어야 한다. 효과 JSON 은 가림을 거쳐 PR 본문에 올라간다.
 * 운영 DB·운영 Kafka·실제 외부 서비스·실제 계정과 토큰을 쓰지 않는다.
 *
 * The test dependencies are imported only inside run(), so --list and the
 * output building functions work without them (effects.sh installs them).
 */
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

// --- 프로젝트에 맞게 바꾸는 곳 ---------------------------------------------------------------

const APP_MODULE = process.env.SOS_FX_APP_MODULE ?? "./src/app.ts";
const SERVICE = "api";
const TABLES = ["orders"];
const TOPICS = ["order.created"];
const MOCK_ENV = ["PAYMENTS_URL"];
// request and response headers kept; all others (Authorization, Cookie, …) never leave
const KEEP_HEADERS = new Set(["content-type", "location", "idempotency-key"]);

type Json = null | boolean | number | string | Json[] | { [k: string]: Json };
type Reply = { status: number; headers: Record<string, string>; body: string };
type Scenario = { stubs: object[]; call: (url: string) => Promise<Reply> };

const stub = (method: string, urlPath: string, status: number, jsonBody: object): object => ({
  request: { method, urlPath },
  response: { status, jsonBody, headers: { "Content-Type": "application/json" } },
});

async function post(url: string, body: unknown): Promise<Reply> {
  const r = await fetch(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  return { status: r.status, headers: Object.fromEntries(r.headers), body: await r.text() };
}

// Scenario names carry the AC IDs they prove (sos_effects.py reads AC-\d+ from them).
export const SCENARIOS: Record<string, Scenario> = {
  "AC-01 주문을 만들면 201 과 order.created": {
    stubs: [stub("POST", "/charges", 201, { charge_id: "ch_test_1", status: "captured" })],
    call: (url) => post(`${url}/orders`, { item: "book", qty: 2, email: "buyer@example.test" }),
  },
  "AC-02 결제가 거절되면 402 와 이벤트 없음": {
    stubs: [stub("POST", "/charges", 402, { error: "card_declined" })],
    call: (url) => post(`${url}/orders`, { item: "lamp", qty: 1, email: "buyer@example.test" }),
  },
};

// --- output building (pure, no dependencies) -------------------------------------------------

export function jsonable(v: unknown): Json {
  if (v === null || v === undefined) return null;
  if (v instanceof Date) return v.toISOString();
  if (typeof v === "bigint") return v.toString();
  if (v instanceof Uint8Array) return Buffer.from(v).toString("hex");
  if (Array.isArray(v)) return v.map(jsonable);
  if (typeof v === "object") return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, jsonable(x)]));
  if (typeof v === "number" && !Number.isFinite(v)) return String(v);
  if (typeof v === "string" || typeof v === "number" || typeof v === "boolean") return v;
  return String(v);
}

export function tableSql(name: string): string {
  if (typeof name !== "string" || !/^[A-Za-z_][A-Za-z0-9_]{0,62}$/.test(name)) {
    throw new Error(`not a plain table name: ${JSON.stringify(name)}`);
  }
  return `SELECT * FROM "${name}" ORDER BY 1`;
}

function body(raw: unknown): Json {
  if (typeof raw !== "string") return jsonable(raw);
  if (raw === "") return null;
  try {
    return JSON.parse(raw) as Json;
  } catch {
    return raw;
  }
}

function headers(raw: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return out;
  for (const [k, v] of Object.entries(raw)) {
    if (KEEP_HEADERS.has(k.toLowerCase())) out[k.toLowerCase()] = Array.isArray(v) ? v.join(", ") : String(v);
  }
  return out;
}

const record = (v: unknown): Record<string, unknown> | null =>
  v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : null;

function call(entry: unknown): { logged: unknown; out: Record<string, Json> } | null {
  const req = record(record(entry)?.request);
  if (!req) return null;
  const u = new URL(typeof req.url === "string" ? req.url : "", "http://mock.invalid");
  const query: Record<string, string[]> = {};
  for (const [k, v] of u.searchParams) (query[k] ??= []).push(v);
  const resp = record(record(entry)?.response) ?? record(record(entry)?.responseDefinition);
  const status = typeof resp?.status === "number" ? resp.status : null;
  return {
    logged: req.loggedDate,
    out: {
      method: typeof req.method === "string" ? req.method : "?",
      path: u.pathname,
      query,
      headers: headers(req.headers),
      body: body(req.body),
      status,
    },
  };
}

/** outbound_http from a WireMock journal (GET /__admin/requests), oldest call first. */
export function outboundFromJournal(journal: unknown): Record<string, Json>[] {
  const reqs = record(journal)?.requests;
  if (!Array.isArray(reqs)) return [];
  const rows = reqs.map(call).filter((r) => r !== null).reverse(); // the journal lists the newest first
  if (rows.every((r) => typeof r.logged === "number")) rows.sort((a, b) => (a.logged as number) - (b.logged as number));
  return rows.map((r) => r.out);
}

/** The effects JSON: the four keys sos_effects.py checks. */
export function buildEffects(
  response: { status: number; headers?: unknown; body: unknown },
  dbRows: Record<string, unknown[]>,
  events: unknown[],
  outbound: Record<string, Json>[],
): Record<string, Json> {
  return {
    response: { status: response.status, headers: headers(response.headers), body: body(response.body) },
    db_rows: jsonable(dbRows),
    events: jsonable(events),
    outbound_http: outbound,
  };
}

// --- running one scenario (needs the test dependencies) --------------------------------------

const log = (msg: string): void => void process.stderr.write(`effects-harness: ${msg}\n`);
const sleep = (ms: number): Promise<void> => new Promise((r) => setTimeout(r, ms));

/** A local OTLP/HTTP JSON receiver; the documents it got, in order. */
async function otlpReceiver(): Promise<{ endpoint: string; docs: string[]; close: () => void }> {
  const docs: string[] = [];
  const server = createServer((req, res) => {
    let data = "";
    req.on("data", (c) => (data += c));
    req.on("end", () => {
      if (req.url === "/v1/traces") docs.push(data.replace(/\n/g, " "));
      res.writeHead(200, { "content-type": "application/json" }).end("{}");
    });
  });
  await new Promise<void>((r) => server.listen(0, "127.0.0.1", r));
  const { port } = server.address() as AddressInfo;
  return { endpoint: `http://127.0.0.1:${port}`, docs, close: () => void server.close() };
}

async function readDb(url: string): Promise<Record<string, unknown[]>> {
  const { default: pg } = await import("pg");
  const client = new pg.Client({ connectionString: url });
  await client.connect();
  try {
    const out: Record<string, unknown[]> = {};
    for (const t of TABLES) {
      try {
        out[t] = (await client.query(tableSql(t))).rows;
      } catch (e) {
        if ((e as { code?: string }).code !== "42P01") throw e; // undefined table: not in this commit
        out[t] = [];
      }
    }
    return out;
  } finally {
    await client.end();
  }
}

async function subscriber(brokers: string): Promise<{ events: unknown[]; settle: () => Promise<void>; stop: () => Promise<void> }> {
  const { Kafka, logLevel } = await import("kafkajs");
  const kafka = new Kafka({ clientId: "sos-effects", brokers: [brokers], logLevel: logLevel.NOTHING });
  const admin = kafka.admin();
  await admin.connect();
  await admin.createTopics({ topics: TOPICS.map((topic) => ({ topic })) });
  await admin.disconnect();
  const consumer = kafka.consumer({ groupId: "sos-effects" });
  const events: unknown[] = [];
  let last = Date.now();
  await consumer.connect();
  const joined = new Promise<void>((r) => consumer.on(consumer.events.GROUP_JOIN, () => r()));
  await consumer.subscribe({ topics: TOPICS, fromBeginning: true });
  await consumer.run({
    eachMessage: async ({ topic, message }) => {
      events.push({ topic, key: message.key?.toString() ?? null, value: body(message.value?.toString() ?? "") });
      last = Date.now();
    },
  });
  await joined;
  const settle = async (): Promise<void> => {
    const until = Date.now() + 10_000; // quiet for 1 s, at most 10 s
    while (Date.now() < until && Date.now() - last < 1000) await sleep(100);
    if (Date.now() - last >= 1000) await sleep(1000);
  };
  return { events, settle, stop: () => consumer.disconnect() };
}

async function run(name: string): Promise<Record<string, Json>> {
  const sc = SCENARIOS[name];
  const { GenericContainer, Wait } = await import("testcontainers");
  const { PostgreSqlContainer } = await import("@testcontainers/postgresql");
  const { KafkaContainer } = await import("@testcontainers/kafka");
  const stops: (() => Promise<unknown>)[] = [];
  try {
    const db = await new PostgreSqlContainer(process.env.SOS_FX_POSTGRES_IMAGE as string).start();
    stops.push(() => db.stop());
    const kafka = await new KafkaContainer(process.env.SOS_FX_KAFKA_IMAGE as string).withExposedPorts(9093).start();
    stops.push(() => kafka.stop());
    const wm = await new GenericContainer(process.env.SOS_FX_WIREMOCK_IMAGE as string)
      .withExposedPorts(8080).withWaitStrategy(Wait.forHttp("/__admin/health", 8080)).start();
    stops.push(() => wm.stop());
    const mock = `http://${wm.getHost()}:${wm.getMappedPort(8080)}`;
    for (const s of sc.stubs) await post(`${mock}/__admin/mappings`, s);
    const brokers = `${kafka.getHost()}:${kafka.getMappedPort(9093)}`;
    const sub = await subscriber(brokers);
    stops.push(sub.stop);
    const otlp = await otlpReceiver();
    stops.push(async () => otlp.close());
    const env: Record<string, string> = {
      DATABASE_URL: db.getConnectionUri(), KAFKA_BROKERS: brokers, OTEL_SERVICE_NAME: SERVICE,
      OTEL_EXPORTER_OTLP_ENDPOINT: otlp.endpoint, OTEL_EXPORTER_OTLP_PROTOCOL: "http/json",
    };
    for (const k of MOCK_ENV) env[k] = mock;
    const app = await import(pathToFileURL(resolve(APP_MODULE)).href);
    const started = await app.start(env);
    const reply = await sc.call(started.url);
    await sub.settle();
    await started.close();
    const journal = await (await fetch(`${mock}/__admin/requests`)).json();
    const spans = process.env.SOS_EFFECTS_SPANS;
    if (spans && otlp.docs.length) writeFileSync(spans, otlp.docs.join("\n") + "\n");
    return buildEffects(reply, await readDb(db.getConnectionUri()), sub.events, outboundFromJournal(journal));
  } finally {
    for (const stop of stops.reverse()) await stop().catch((e) => log(`cleanup: ${String(e)}`));
  }
}

async function main(argv: string[]): Promise<number> {
  if (argv.length !== 1) return (log("usage: effects-harness.ts --list | <scenario>"), 2);
  if (argv[0] === "--list") return (process.stdout.write(Object.keys(SCENARIOS).join("\n") + "\n"), 0);
  if (!Object.hasOwn(SCENARIOS, argv[0])) return (log(`no scenario named ${JSON.stringify(argv[0])}`), 2);
  console.log = console.error; // only the effects JSON goes to stdout
  try {
    const effects = await run(argv[0]);
    process.stdout.write(JSON.stringify(effects) + "\n");
    return 0;
  } catch (e) {
    log(`scenario failed: ${e instanceof Error ? e.message : String(e)}`);
    return 1;
  }
}

// import.meta.main (Node 24.2+) is false when another module imports this one; older Node compares paths
const entry = (import.meta as { main?: boolean }).main;
if (entry ?? (!!process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href)) {
  main(process.argv.slice(2)).then((code) => process.exit(code));
}
