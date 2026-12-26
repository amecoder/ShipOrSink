/**
 * Playwright configuration for the sos evidence step (sos_evidence.py run).
 *
 * 쓰는 법: 이 파일을 프로젝트에 복사하지 않는다. sos_evidence.py 가 실행할 때마다
 * 작업 트리 밖에 실행마다 새로 만드는 폴더에 복사하고 환경 변수로 프로젝트 경로를 넘긴다.
 *
 * 주의:
 *   - 시험용 계정과 고정 데이터를 쓴다. 찍힌 화면은 PR 에 그대로 올라간다
 *   - 실제 고객 데이터가 보이는 환경(운영 DB, 운영 계정)에 붙이지 않는다
 *   - 가려야 할 요소가 있으면 .sos-evidence.json 의 mask 에 적고 E2E 는 evidence-fixture.ts 의 test 를 쓴다
 *
 * It does not import @playwright/test: the scratch folder it runs from has no
 * node_modules. The project's own Playwright config, when there is one, is
 * loaded for webServer, baseURL and storageState; everything that decides what
 * evidence is kept is set here. A server already listening on the port is never
 * reused (it may run another commit), and test.only fails the run instead of
 * silently dropping the other scenarios.
 *
 * Environment (set by sos_evidence.py):
 *   SOS_EVIDENCE_PROJECT      folder holding the E2E package.json (required)
 *   SOS_EVIDENCE_TEST_DIR     E2E folder, absolute (required)
 *   SOS_EVIDENCE_OUT          output folder outside the work tree (required)
 *   SOS_EVIDENCE_BASE_CONFIG  the project's Playwright config, when it has one
 *   SOS_EVIDENCE_MASK         JSON array of selectors to hide (read by evidence-fixture.ts)
 *   SOS_EVIDENCE_VIEWPORT_WIDTH  width of the as-is shot, when the design preview has one:
 *                             the to-be shots are taken at the same width
 */
import { createRequire } from "node:module";
import * as path from "node:path";

function need(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`${name} is not set: run this config through sos_evidence.py`);
  }
  return value;
}

const project = need("SOS_EVIDENCE_PROJECT");
const testDir = need("SOS_EVIDENCE_TEST_DIR");
const out = need("SOS_EVIDENCE_OUT");

// Paths in the project config are relative to the project, not to this scratch folder.
function fromProject(p: string | undefined): string | undefined {
  return p === undefined ? undefined : path.resolve(project, p);
}

function loadBase(): Record<string, any> {
  const file = process.env.SOS_EVIDENCE_BASE_CONFIG;
  if (!file) {
    return {};
  }
  // a synchronous load anchored at the project, whether this file runs as CommonJS or ESM
  const mod = createRequire(path.join(project, "package.json"))(file);
  return (mod && mod.default) || mod || {};
}

function webServers(server: any): any {
  if (!server) {
    return undefined;
  }
  // the evidence must show this commit's app, so the run always starts its own server
  const fix = (s: any) => ({ ...s, cwd: fromProject(s.cwd ?? "."), reuseExistingServer: false });
  return Array.isArray(server) ? server.map(fix) : fix(server);
}

const base = loadBase();
const baseUse = base.use ?? {};
const storageState =
  typeof baseUse.storageState === "string" ? fromProject(baseUse.storageState) : baseUse.storageState;

// to-be at the as-is width (full-page shots, so the height only sets the first screen)
const width = Number(process.env.SOS_EVIDENCE_VIEWPORT_WIDTH ?? "");
const viewport = Number.isInteger(width) && width > 0 ? { width, height: 800 } : baseUse.viewport;

const use = {
  baseURL: baseUse.baseURL,
  storageState,
  ...(viewport ? { viewport } : {}),
  // every test leaves a full-page screenshot, passed or not
  screenshot: { mode: "on", fullPage: true },
  trace: "off",
};

export default {
  testDir,
  testMatch: base.testMatch,
  testIgnore: base.testIgnore,
  timeout: base.timeout,
  expect: base.expect,
  webServer: webServers(base.webServer),
  outputDir: path.join(out, "results"),
  reporter: [["json", { outputFile: path.join(out, "report.json") }]],
  forbidOnly: true,
  fullyParallel: false,
  retries: 0,
  workers: 1,
  use,
  projects: [
    // scenarios without @video: screenshots only
    { name: "evidence", grepInvert: /@video/, use: { ...use, browserName: "chromium", video: "off" } },
    // scenarios tagged @video: screenshots and a recording
    { name: "evidence-video", grep: /@video/, use: { ...use, browserName: "chromium", video: "on" } },
  ],
};
