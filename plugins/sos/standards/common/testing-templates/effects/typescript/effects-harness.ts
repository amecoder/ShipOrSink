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

async function post(url: string, body: unknown, redirect: "follow" | "manual" = "follow"): Promise<Reply> {
  const init = { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body), redirect };
  const r = await fetch(url, init);
  return { status: r.status, headers: Object.fromEntries(r.headers), body: await r.text() };
}

function admin(method: string, url: string, r: Reply): Reply {
  if (r.status < 200 || r.status > 299) throw new Error(`WireMock ${method} ${url} answered ${r.status}: ${r.body.slice(0, 200)}`);
  return r;
}

/** POST JSON to a WireMock admin URL; a non-2xx answer (a rejected stub) rejects. */
export async function adminPost(url: string, payload: unknown): Promise<void> {
  admin("POST", url, await post(url, payload, "manual")); // a 3xx is a failure, never followed
}

/** GET a WireMock admin URL as JSON; a non-2xx answer rejects. */
export async function adminGet(url: string): Promise<unknown> {
  const r = await fetch(url, { redirect: "manual" });
  return JSON.parse(admin("GET", url, { status: r.status, headers: {}, body: await r.text() }).body);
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
  const url = typeof req.url === "string" ? req.url : "";
  // null prototype: query keys such as constructor or __proto__ are plain keys
  const query: Record<string, string[]> = Object.create(null);
  let path = url.split(/[?#]/, 1)[0]; // a URL that does not parse keeps no query or fragment text
  try {
    const u = new URL(url, "http://mock.invalid");
    path = u.pathname;
    for (const [k, v] of u.searchParams) (query[k] ??= []).push(v);
  } catch {
    // not a URL (e.g. "http://["): the part before ? and # only
  }
  const resp = record(record(entry)?.response) ?? record(record(entry)?.responseDefinition);
  const status = typeof resp?.status === "number" ? resp.status : null;
  return {
    logged: req.loggedDate,
    out: {
      method: typeof req.method === "string" ? req.method : "?",
      path,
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

const APP_ORIGIN = "http://app"; // the app's own origin in response headers (it carries a random port)

function ownOrigin(h: Record<string, string>, origin?: string): Record<string, string> {
  if (!origin) return h;
  const o = origin.replace(/\/+$/, "");
  return Object.fromEntries(Object.entries(h).map(([k, v]) => [k, v.split(o).join(APP_ORIGIN)]));
}

/** The effects JSON: the four keys sos_effects.py checks. origin (the app's base URL) becomes APP_ORIGIN in headers. */
export function buildEffects(
  response: { status: number; headers?: unknown; body: unknown },
  dbRows: Record<string, unknown[]>,
  events: unknown[],
  outbound: Record<string, Json>[],
  origin?: string,
): Record<string, Json> {
  return {
    response: { status: response.status, headers: ownOrigin(headers(response.headers), origin), body: body(response.body) },
    db_rows: jsonable(dbRows),
    events: jsonable(events),
    outbound_http: outbound,
  };
}

// --- running one scenario (needs the test dependencies) --------------------------------------

const log = (msg: string): void => void process.stderr.write(`effects-harness: ${msg}\n`);
const sleep = (ms: number): Promise<void> => new Promise((r) => setTimeout(r, ms));

/** Wait until nothing arrived for quietMs (lastSeen: time of the last message), at most capMs. */
export async function waitQuiet(lastSeen: () => number, quietMs: number, capMs: number): Promise<void> {
  const start = Date.now();
  while (Date.now() - start < capMs && Date.now() - Math.max(lastSeen(), start) < quietMs) await sleep(20);
}

/** p, or a rejection with why after ms. */
function within<T>(p: Promise<T>, ms: number, why: string): Promise<T> {
  let timer: NodeJS.Timeout | undefined;
  const late = new Promise<never>((_, no) => (timer = setTimeout(() => no(new Error(why)), ms)));
  return Promise.race([p, late]).finally(() => clearTimeout(timer));
}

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

/** Start the consumer and wait for its group join; both inside one limit of ms. */
export function startConsumer(start: () => Promise<unknown>, joined: Promise<void>, ms: number): Promise<unknown> {
  return within(Promise.all([start(), joined]), ms, `the test consumer got no partition assignment in ${ms / 1000} s`);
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
  let last = 0;
  await consumer.connect();
  const joined = new Promise<void>((r) => consumer.on(consumer.events.GROUP_JOIN, () => r()));
  await consumer.subscribe({ topics: TOPICS, fromBeginning: true });
  const start = () => consumer.run({
    eachMessage: async ({ topic, message }) => {
      events.push({ topic, key: message.key?.toString() ?? null, value: body(message.value?.toString() ?? "") });
      last = Date.now();
    },
  });
  try {
    await startConsumer(start, joined, 15_000);
  } catch (e) {
    await consumer.disconnect();
    throw e;
  }
  // quiet for 1 s after the last message (or after settle starts), at most 10 s
  const settle = (): Promise<void> => waitQuiet(() => last, 1000, 10_000);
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
    for (const s of sc.stubs) await adminPost(`${mock}/__admin/mappings`, s);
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
    const journal = await adminGet(`${mock}/__admin/requests`);
    const spans = process.env.SOS_EFFECTS_SPANS;
    if (spans && otlp.docs.length) writeFileSync(spans, otlp.docs.join("\n") + "\n");
    const rows = await readDb(db.getConnectionUri());
    return buildEffects(reply, rows, sub.events, outboundFromJournal(journal), started.url);
  } finally {
    for (const stop of stops.reverse()) await stop().catch((e) => log(`cleanup: ${String(e)}`));
  }
}

/** Write to stdout and wait until the data is handed to the OS (a pipe may be read slowly). */
function emit(text: string): Promise<void> {
  return new Promise((ok, no) => process.stdout.write(text, (e) => (e ? no(e) : ok())));
}

export async function main(argv: string[], runScenario: (name: string) => Promise<Record<string, Json>> = run): Promise<number> {
  if (argv.length !== 1) return (log("usage: effects-harness.ts --list | <scenario>"), 2);
  if (argv[0] === "--list") return (await emit(Object.keys(SCENARIOS).join("\n") + "\n"), 0);
  if (!Object.hasOwn(SCENARIOS, argv[0])) return (log(`no scenario named ${JSON.stringify(argv[0])}`), 2);
  console.log = console.error; // only the effects JSON goes to stdout
  try {
    const effects = await runScenario(argv[0]);
    await emit(JSON.stringify(effects) + "\n");
    return 0;
  } catch (e) {
    log(`scenario failed: ${e instanceof Error ? e.message : String(e)}`);
    return 1;
  }
}

// import.meta.main (Node 24.2+) is false when another module imports this one; older Node compares paths
const entry = (import.meta as { main?: boolean }).main;
if (entry ?? (!!process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href)) {
  // exitCode, not exit(): node exits once stdout is flushed. A handle a library leaves open
  // (a socket, a timer) would keep node alive, so an unref'd timer ends it 2 s after the write.
  main(process.argv.slice(2)).then((code) => {
    process.exitCode = code;
    setTimeout(() => process.exit(code), 2000).unref();
  });
}
