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
 *
 * Without SOS_EVIDENCE_MASK (an ordinary `playwright test`) `test` is exactly
 * @playwright/test's. With it, an automatic fixture per test:
 *   1. hides every matching element (and what it holds) in every new document
 *      of the context, before the page is painted (context.addInitScript);
 *   2. after the first load, adds the same style again (page.addStyleTag) and
 *      checks in the page that every match is hidden;
 *   3. when the test ends, checks again, takes a full-page screenshot with the
 *      matches masked and attaches it as `sos-evidence`;
 *   4. attaches the marker `sos-mask`: {"screenshot": bool, "video": bool}.
 *      `video` is false when the style could not be put in or checked, so the
 *      recording is not trusted. sos_evidence.py keeps only `sos-evidence` and,
 *      when `video` is true, the recording; Playwright's own screenshot is not masked
 *      and is never kept.
 */
import { test as base, expect } from "@playwright/test";
import type { Page } from "@playwright/test";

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
const css = mask.length === 0 ? "" : `${list}, :is(${list}) * { visibility: hidden !important; }`;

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

// Runs in the page: true when every match is hidden.
function allHidden(selectors: string): boolean {
  return Array.from(document.querySelectorAll(selectors)).every(
    (el) => getComputedStyle(el).visibility === "hidden",
  );
}

async function styled(page: Page): Promise<boolean> {
  try {
    if ((await page.locator(`#${STYLE_ID}`).count()) === 0) {
      await page.addStyleTag({ content: css });
    }
    return await page.evaluate(allHidden, list);
  } catch {
    return false;
  }
}

export const test = base.extend<{ sosEvidenceMask: void }>({
  sosEvidenceMask: [
    async ({ context, page }, use, testInfo) => {
      if (mask.length === 0) {
        await use();
        return;
      }
      let videoOk = true;
      try {
        await context.addInitScript(keepStyle, { id: STYLE_ID, css });
      } catch {
        videoOk = false;
      }
      const checks: Promise<boolean>[] = [];
      page.once("load", () => {
        checks.push(styled(page));
      });
      await use();
      checks.push(styled(page));
      videoOk = (await Promise.all(checks)).every(Boolean) && videoOk;
      let shotOk = false;
      try {
        const file = testInfo.outputPath("sos-evidence.png");
        await page.screenshot({ path: file, fullPage: true, mask: mask.map((s) => page.locator(s)) });
        await testInfo.attach("sos-evidence", { path: file, contentType: "image/png" });
        shotOk = true;
      } catch {
        shotOk = false;
      }
      await testInfo.attach("sos-mask", {
        body: JSON.stringify({ screenshot: shotOk, video: videoOk }),
        contentType: "application/json",
      });
    },
    { auto: true },
  ],
});

export { expect };
