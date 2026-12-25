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
 *
 * Without SOS_EVIDENCE_MASK (an ordinary `playwright test`) `test` is
 * @playwright/test's own. With it, an automatic fixture per test:
 *   1. makes every match transparent in every new document of the context,
 *      before the page is painted (context.addInitScript; the style goes in
 *      from a microtask as soon as the root element exists, and microtasks run
 *      before the first rendering step);
 *   2. after every load of every page, checks that this style was there and
 *      that every match is transparent. A document where it was not is a
 *      document whose frames may show the secret: the recording is not trusted.
 *      The style is then put in again so the final screenshot is still masked;
 *   3. when the test ends, checks the page again, takes a full-page screenshot
 *      with the matches and everything inside them masked, attaches it as
 *      `sos-evidence`;
 *   4. attaches the marker `sos-mask`: {"screenshot": bool, "video": bool,
 *      "sha256": <the screenshot's sha256>}. sos_evidence.py keeps only the
 *      `sos-evidence` file with that sha256 and, when `video` is true, the
 *      test's own recording. Playwright's automatic screenshot is not masked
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
// opacity on the match hides its whole subtree: a descendant cannot override it
const css = `:is(${list}) { opacity: 0 !important; } :is(${list}) * { visibility: hidden !important; }`;

// Runs in the page, before its own scripts: keeps the style in the document.
function keepStyle(args: { id: string; css: string }): void {
  const put = () => {
    const root = document.head || document.documentElement;
    if (!root || document.getElementById(args.id)) {
      return;
    }
    const style = document.createElement("style");
    style.id = args.id;
    style.textContent = args.css;
    root.appendChild(style);
  };
  put();
  new MutationObserver(put).observe(document, { childList: true, subtree: true });
}

// Runs in the page: the init style is there and every match is transparent.
function masked(args: { id: string; selectors: string }): boolean {
  return (
    document.getElementById(args.id) !== null &&
    Array.from(document.querySelectorAll(args.selectors)).every(
      (el) => getComputedStyle(el).opacity === "0",
    )
  );
}

async function check(page: Page): Promise<boolean> {
  let ok = false;
  try {
    ok = await page.evaluate(masked, { id: STYLE_ID, selectors: list });
  } catch {
    ok = false;
  }
  if (!ok) {
    // too late for the frames already recorded; keeps the final screenshot masked
    await page.addStyleTag({ content: css }).catch(() => undefined);
  }
  return ok;
}

function watch(context: BrowserContext, checks: Promise<boolean>[]): void {
  const follow = (p: Page) => {
    p.on("load", () => {
      checks.push(check(p));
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
        await context.addInitScript(keepStyle, { id: STYLE_ID, css });
      } catch {
        videoOk = false;
      }
      const checks: Promise<boolean>[] = [];
      watch(context, checks);
      await use();
      checks.push(check(page));
      videoOk = (await Promise.all(checks)).every(Boolean) && videoOk;
      const file = testInfo.outputPath("sos-evidence.png");
      const sha256 = await screenshot(page, file);
      if (sha256 !== null) {
        await testInfo.attach("sos-evidence", { path: file, contentType: "image/png" });
      }
      await testInfo.attach("sos-mask", {
        body: JSON.stringify({ screenshot: sha256 !== null, video: videoOk, sha256 }),
        contentType: "application/json",
      });
    },
    { auto: true },
  ],
});

// with no mask list the fixture is not there at all: plain @playwright/test
export const test = (mask.length === 0 ? base : masking) as typeof masking;

export { expect };
