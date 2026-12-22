import { type ChildProcess, spawn } from "node:child_process";
import { mkdtemp, rm } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { AxeBuilder } from "@axe-core/playwright";
import { test as base, expect, type Page } from "@playwright/test";

export const PASSWORD = "correct horse battery";
const backend = resolve(import.meta.dirname, "../../backend");
const python = join(
  backend,
  process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python",
);

function freePort(): Promise<number> {
  return new Promise((done) => {
    const probe = createServer().listen(0, "127.0.0.1", () => {
      const address = probe.address();
      probe.close(() => done(typeof address === "object" && address ? address.port : 0));
    });
  });
}

/** A real gwhipper with simulated drives and its own empty database. */
export class Server {
  url = "";
  private log = "";
  private child: ChildProcess | null = null;
  private folder = "";
  private port = 0;

  async start(settings: Record<string, string> = {}): Promise<void> {
    this.folder ||= await mkdtemp(join(tmpdir(), "gwhipper-test-"));
    this.port ||= await freePort();
    this.url = `http://127.0.0.1:${this.port}`;
    this.log = "";
    this.child = spawn(python, ["-m", "gwhipper"], {
      cwd: backend,
      env: {
        ...process.env,
        GWHIPPER_DATA_DIR: this.folder,
        GWHIPPER_WEB_DIR: resolve(backend, "../frontend/dist"),
        GWHIPPER_HOST: "127.0.0.1",
        GWHIPPER_PORT: String(this.port),
        GWHIPPER_OUTPUT_DIR: join(this.folder, "output"),
        GWHIPPER_SIMULATED_DRIVES: "3",
        GWHIPPER_SIMULATED_TRACK_MS: "30",
        ...settings,
      },
    });
    this.child.stderr?.on("data", (text) => (this.log += text));
    this.child.stdout?.on("data", (text) => (this.log += text));
    await expect
      .poll(() => fetch(`${this.url}/api/health`).then((r) => r.ok, () => false), {
        timeout: 15_000,
        message: "gwhipper starts",
      })
      .toBe(true);
  }

  get setupCode(): string {
    const code = /setup code: ([A-Z0-9-]+)/.exec(this.log)?.[1];
    if (!code) throw new Error(`No setup code in the log:\n${this.log}`);
    return code;
  }

  async stop(): Promise<void> {
    const child = this.child;
    if (!child || child.exitCode !== null || child.signalCode !== null) return;
    const ended = new Promise((done) => child.once("exit", done));
    child.kill();
    await ended;
  }

  async cleanUp(): Promise<void> {
    await this.stop();
    if (this.folder) await rm(this.folder, { recursive: true, force: true, maxRetries: 5 });
  }
}

export const test = base.extend<{ server: Server; signedIn: Page }>({
  // oxlint-disable-next-line no-empty-pattern -- Playwright needs the braces
  server: async ({}, use) => {
    const server = new Server();
    await server.start();
    await use(server);
    await server.cleanUp();
  },
  signedIn: async ({ page, server }, use) => {
    const reply = await page.request.post(`${server.url}/api/setup`, {
      data: { code: server.setupCode, password: PASSWORD },
    });
    expect(reply.status()).toBe(204);
    await page.goto(server.url);
    await expect(page.getByRole("listitem")).toHaveCount(3);
    await use(page);
  },
});

/** Fails if axe-core finds any accessibility problem, can't tell whether text is readable,
 * or the page scrolls sideways. */
export async function expectAccessible(page: Page, where: string): Promise<void> {
  const { violations, incomplete } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
    .analyze();
  const unsure = incomplete
    .filter((v) => v.id === "color-contrast")
    .map((v) => ({
      ...v,
      nodes: v.nodes.filter((n) =>
        n.any.some((check) => /^bg(Gradient|Image|Overlap)/.test(check.data?.messageKey ?? "")),
      ),
    }))
    .filter((v) => v.nodes.length > 0);
  const problems = [...violations, ...unsure].map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(" | ")}`);
  expect(problems, where).toEqual([]);
  const extra = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(extra, `${where}: sideways scrolling`).toBeLessThanOrEqual(0);
  const dialog = page.getByRole("dialog");
  if (await dialog.isVisible()) {
    const hidden = await dialog.evaluate((e) => e.scrollWidth - e.clientWidth);
    expect(hidden, `${where}: sideways scrolling in the window`).toBeLessThanOrEqual(0);
  }
}

export { expect };
