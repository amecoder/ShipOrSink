/**
 * Masking fixture for the sos evidence step (sos_evidence.py run).
 *
 * 쓰는 법: 이 파일을 E2E 폴더에 복사하고, 증거를 찍는 테스트가
 * `import { test, expect } from "./evidence-fixture";` 로 불러 쓰게 한다.
 * .sos-evidence.json 의 mask 에 가릴 요소의 선택자를 적는다. 예: { "mask": [".user-email"] }
 *
 * 주의:
 *   - 가림 목록이 있는데 이 파일의 test 를 쓰지 않은 테스트의 화면은 PR 에 올라가지 않는다
 *   - 시험용 계정과 고정 데이터를 쓴다. 가림은 실수를 줄이는 장치이지 실제 고객 데이터를 다뤄도 된다는 뜻이 아니다
 *   - iframe 안의 요소는 확인하지 않는다. 가릴 것은 맨 위 문서에 둔다
 *   - 막는 것은 보통 E2E 시험에서 실수로 생기는 노출이다. 시험 코드가 일부러 가림을 걷어 내거나
 *     (예: 문서가 로드되기 전에 page.evaluate 로 인라인 스타일을 지우고 바로 다시 넣기),
 *     같은 테스트에서 다른 브라우저 컨텍스트를 열어 녹화하면서 이 컨텍스트의 녹화가 깨지는 경우는
 *     막지 못한다. 그런 시험은 증거 대상으로 쓰지 않는다
 *
 * Without SOS_EVIDENCE_MASK (an ordinary `playwright test`) `test` is
 * @playwright/test's own. With it, an automatic fixture per test:
 *   1. makes every match transparent in every new document of the context,
 *      before the page is painted (context.addInitScript; a MutationObserver
 *      puts an inline `opacity: 0 !important` on each match as it appears, from
 *      a microtask, and microtasks run before the first rendering step);
 *   2. checks every document of every page once it is parsed and when it has
 *      loaded: the init script ran there and every match is transparent.
 *      A document that fails, or is left before it has loaded and been
 *      checked, may have shown the secret: the recording is not trusted. The masking is then put
 *      in again so the final screenshot is still masked;
 *   3. when the test ends, checks the page again, takes a full-page screenshot
 *      with the matches and everything inside them masked, attaches it as
 *      `sos-evidence`;
 *   4. attaches the marker `sos-mask`: {"screenshot": bool, "video": bool,
 *      "sha256": <the screenshot's sha256>, "pages": <pages of the context>}.
 *      sos_evidence.py keeps only the `sos-evidence` file with that sha256 and,
 *      when `video` is true and the test folder holds exactly `pages`
 *      recordings, those recordings. Playwright's automatic screenshot is not masked
 *      and is never kept.
 */
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { test as base, expect } from "@playwright/test";
import type { BrowserContext, Page } from "@playwright/test";

const STYLE_ID = "sos-evidence-mask";

function readMask(raw: string | undefined): string[] {
  if (!raw) {
    return [];
  }
  const value: unknown = JSON.parse(raw);
  if (!Array.isArray(value) || !value.every((s) => typeof s === "string" && s.trim() !== "")) {
    throw new Error("SOS_EVIDENCE_MASK must be a JSON array of selectors");
  }
  return value as string[];
}

const mask = readMask(process.env.SOS_EVIDENCE_MASK);
const list = mask.join(", ");
// the style sheet hides the matches and what they hold the moment anything
// matches; the matches also get an inline `opacity: 0 !important`, which no
// author style sheet can override. Transitions and animations are turned off
// on them: a transition outranks even !important while it runs.
const still = "transition: none !important; animation: none !important;";
const css = `:is(${list}) { opacity: 0 !important; ${still} } :is(${list}) * { visibility: hidden !important; ${still} }`;

// Runs in the page, before its own scripts, in every document: keeps the style
// sheet in, and keeps every match transparent with a box of its own
// (`display: contents` leaves no box for opacity to act on, so it becomes block).
function keepMasked(args: { id: string; css: string; selectors: string }): void {
  const put = () => {
    const root = document.head || document.documentElement;
    if (root && !document.getElementById(args.id)) {
      const style = document.createElement("style");
      style.id = args.id;
      style.textContent = args.css;
      root.appendChild(style);
    }
    for (const el of Array.from(document.querySelectorAll(args.selectors))) {
      const s = (el as HTMLElement).style;
      if (!s) {
        continue;
      }
      if (s.getPropertyValue("opacity") !== "0" || s.getPropertyPriority("opacity") !== "important") {
        s.setProperty("transition", "none", "important");
        s.setProperty("animation", "none", "important");
        s.setProperty("opacity", "0", "important");
      }
      if (getComputedStyle(el).display === "contents") {
        s.setProperty("display", "block", "important");
      }
    }
  };
  put();
  // any attribute may make an element match a selector
  new MutationObserver(put).observe(document, { childList: true, subtree: true, attributes: true });
}

// Runs in the page: the init script ran here and every match is transparent.
function masked(args: { id: string; selectors: string }): boolean {
  return (
    document.getElementById(args.id) !== null &&
    Array.from(document.querySelectorAll(args.selectors)).every((el) => {
      const c = getComputedStyle(el);
      return c.opacity === "0" && c.display !== "contents";
    })
  );
}

async function check(page: Page): Promise<boolean> {
  let ok = false;
  try {
    ok = await page.evaluate(masked, { id: STYLE_ID, selectors: list });
  } catch {
    // the document went away before it could be checked: not verified
    ok = false;
  }
  if (!ok) {
    // too late for the frames already recorded; keeps the final screenshot masked
    await page
      .evaluate(keepMasked, { id: STYLE_ID, css, selectors: list })
      .catch(() => undefined);
  }
  return ok;
}

// Every document of every page gets checked once it is parsed, and again when
// it has loaded (its own style sheets in). A check that ends on a later
// document than the one it was for does not count for it: that document was
// left unverified.
function watch(context: BrowserContext, checks: Promise<boolean>[], pages: Page[]): void {
  const follow = (p: Page) => {
    pages.push(p);
    let doc = 0;
    let loaded = true;
    const checkDoc = async (mine: number, state: "domcontentloaded" | "load") => {
      try {
        await p.waitForLoadState(state);
      } catch {
        return false;
      }
      const ok = await check(p);
      return ok && doc === mine;
    };
    p.on("framenavigated", (frame) => {
      if (frame !== p.mainFrame()) {
        return;
      }
      if (!loaded) {
        // the document before this one was left before it loaded and was checked
        checks.push(Promise.resolve(false));
      }
      doc += 1;
      loaded = false;
      checks.push(checkDoc(doc, "domcontentloaded"));
    });
    p.on("load", () => {
      loaded = true;
      checks.push(checkDoc(doc, "load"));
    });
  };
  context.pages().forEach(follow);
  context.on("page", follow);
}

async function screenshot(page: Page, file: string): Promise<string | null> {
  try {
    const hide = [page.locator(list), page.locator(`:is(${list}) *`)];
    await page.screenshot({ path: file, fullPage: true, mask: hide });
    return createHash("sha256").update(readFileSync(file)).digest("hex");
  } catch {
    return null;
  }
}

const masking = base.extend<{ sosEvidenceMask: void }>({
  sosEvidenceMask: [
    async ({ context, page }, use, testInfo) => {
      let videoOk = true;
      try {
        await context.addInitScript(keepMasked, { id: STYLE_ID, css, selectors: list });
      } catch {
        videoOk = false;
      }
      const checks: Promise<boolean>[] = [];
      const pages: Page[] = [];
      watch(context, checks, pages);
      await use();
      for (const p of pages.filter((q) => !q.isClosed())) {
        checks.push(check(p));
      }
      videoOk = (await Promise.all(checks)).every(Boolean) && videoOk;
      const file = testInfo.outputPath("sos-evidence.png");
      const sha256 = await screenshot(page, file);
      if (sha256 !== null) {
        await testInfo.attach("sos-evidence", { path: file, contentType: "image/png" });
      }
      // `pages`: how many recordings this context makes; any other recording
      // in the test folder (another context) is not vouched for
      await testInfo.attach("sos-mask", {
        body: JSON.stringify({ screenshot: sha256 !== null, video: videoOk, sha256, pages: pages.length }),
        contentType: "application/json",
      });
    },
    { auto: true },
  ],
});

// with no mask list the fixture is not there at all: plain @playwright/test
export const test = (mask.length === 0 ? base : masking) as typeof masking;

export { expect };
