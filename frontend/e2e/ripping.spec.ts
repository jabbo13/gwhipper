import type { Page } from "@playwright/test";
import type { Release } from "../src/api";
import { commonAlbum, releaseLine } from "../src/words";
import { expect, expectAccessible, Server, test } from "./fixtures";

const card = (page: Page, n = 1) => page.getByRole("article", { name: `Drive ${n}` });
const press = (page: Page, name: string, n = 1) =>
  card(page, n).getByRole("button", { name: `${name} for Drive ${n}` }).click();

async function pretend(page: Page, server: Server, n: number, action: string) {
  const reply = await page.request.post(`${server.url}/api/simulation/SIM000${n - 1}/${action}`);
  expect(reply.status()).toBe(204);
}

/** Two drives that are ready to use. */
async function setUp(page: Page, server: Server) {
  const drives = await (await page.request.get(`${server.url}/api/drives`)).json();
  for (const n of [1, 2]) {
    const data = { name: `Drive ${n}`, location: "", type: null, read_offset: 6 };
    await page.request.put(`${server.url}/api/drives/${drives[n - 1].id}`, { data });
  }
  await expect(card(page, 2)).toBeVisible();
}

const options = (changes: object) => ({
  options: { max_retries: 1, keep_going: false, eject: "never", cover_art: "complete", ...changes },
  cdr_without_asking: false,
});

const places = (page: Page) =>
  page.getByRole("article").evaluateAll((cards) =>
    cards.map((c) => {
      const { x, y, width, height } = c.getBoundingClientRect();
      return [x, Math.round(y + window.scrollY), width, height].join(" ");
    }),
  );

test("one press rips a disc, and nothing moves", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  const before = await places(page);
  await pretend(page, server, 1, "one_match");
  await expect(card(page).getByText("Paper Moons")).toBeVisible();
  await expectAccessible(page, "disc ready");
  expect(await places(page), "ready").toEqual(before);
  await press(page, "Rip");
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 15_000 });
  await expect(card(page).getByText(/^All \d+ tracks accurate$/)).toBeVisible();
  await expect(card(page)).toHaveClass(/finished/);
  await expect(card(page).locator(".badge")).toHaveCount(1);
  // What belongs to the status is together, and the album comes after it.
  await expect(card(page)).toHaveText(/Rip finished.*tracks accurate.*Paper Moons.*Ida Vance/);
  await expect(page.getByTestId("announcements")).toContainText("Drive 1: Rip finished.");
  expect(await places(page), "finished").toEqual(before);
  await expectAccessible(page, "finished");
  // Pressing Rip removed that button. Its card kept the focus.
  await expect(card(page)).toBeFocused();

  await press(page, "Show tracks");
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("What is AccurateRip?")).toBeVisible();
  await expect(dialog.getByRole("cell", { name: "Accurate", exact: true }).first()).toBeVisible();
  await expectAccessible(page, "tracks");
  await dialog.getByLabel("Don't show this again").check();
  await dialog.getByRole("button", { name: "Close this window" }).click();
  await press(page, "Show tracks");
  await expect(dialog.getByText("What is AccurateRip?")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await press(page, "Clear");
  await expect(card(page).getByText("Rip finished")).toHaveCount(0);
  await expect(card(page)).not.toHaveClass(/finished/);
});

test("whipper's output can be followed during a rip", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await pretend(page, server, 1, "one_match");
  await press(page, "Rip");
  await press(page, "See rip progress");
  const dialog = page.getByRole("dialog", { name: "Rip progress in Drive 1" });
  await dialog.getByText("whipper's output").focus();
  await page.keyboard.press("Enter");
  const output = dialog.getByRole("region", { name: "whipper's output" });
  await expect(output).toContainText("ripping track 1 of");
  await expectAccessible(page, "whipper's output");
  const left = () => output.evaluate((e) => e.scrollHeight - e.scrollTop - e.clientHeight);
  // It stays there once the rip has ended, at its newest line.
  await expect(dialog.getByText("whipper is done.")).toBeVisible({ timeout: 15_000 });
  await expect(dialog.getByText(/^Rip finished/)).toBeVisible();
  await expect.poll(left).toBeLessThan(8);
  await page.keyboard.press("Escape");
  await press(page, "Show tracks");
  await expect(page.getByRole("dialog", { name: "Tracks in Drive 1" })).toBeVisible();
});

test("a card shows the tray after a rip", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  for (const [disc, ending] of [
    ["one_match", "Rip finished"],
    ["scratched", "Rip failed"],
  ] as const) {
    await pretend(page, server, 1, disc);
    await press(page, "Rip");
    await expect(card(page).getByText(ending)).toBeVisible({ timeout: 20_000 });
    // Only a successful rip ejects its disc.
    if (disc === "scratched") {
      await expect(card(page).getByText("Disc still in")).toBeVisible();
      await pretend(page, server, 1, "open");
    }
    await expect(card(page).getByText(/^Tray open/)).toBeVisible();
    await expect(card(page).locator(".disc img")).toHaveCount(1);
    await expectAccessible(page, `${ending}, tray open`);
    await expect(card(page).getByText(ending)).toBeVisible();
    await pretend(page, server, 1, "close");
    await expect(card(page).getByText(/^No disc/)).toBeVisible();
  }
});

test("a disc can be ejected instead of ripped", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  const eject = card(page).getByRole("button", { name: "Eject for Drive 1" });
  await expect(eject).toHaveCount(0);
  await pretend(page, server, 1, "several");
  await expect(card(page).getByText("Which release?")).toBeVisible();
  await expectAccessible(page, "eject on a highlighted card");
  await eject.focus();
  await page.keyboard.press("Enter");
  await expect(card(page).getByText("Tray open")).toBeVisible();
  await expect(eject).toHaveCount(0);
  await expect(card(page)).toBeFocused();

  await pretend(page, server, 1, "insert-data");
  await expect(card(page).getByText("Not an audio CD")).toBeVisible();
  await page.route("**/eject", (route) =>
    route.fulfill({ status: 409, json: { detail: "cant_eject" } }),
  );
  await eject.click();
  await expect(page.getByRole("dialog").getByText("The drive didn't open.")).toBeVisible();
});

test("listening to finished and failed rips", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await pretend(page, server, 1, "one_match");
  await press(page, "Rip");
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 15_000 });
  await press(page, "Show tracks");
  const dialog = page.getByRole("dialog");
  const state = () =>
    dialog.locator("audio").evaluate((a: HTMLAudioElement) => ({
      paused: a.paused,
      heard: a.currentTime > 0,
      seconds: Math.round(a.duration),
    }));
  await dialog.getByRole("button", { name: /^Play 1\./ }).focus();
  await page.keyboard.press("Enter");
  await expect(dialog.getByRole("button", { name: /^Pause 1\./ })).toBeFocused();
  await expect.poll(state).toEqual({ paused: false, heard: true, seconds: 4 });
  await expectAccessible(page, "playing a track");
  await dialog.getByRole("button", { name: /^Play 2\./ }).click();
  await expect(dialog.getByRole("button", { name: /^Play 1\./ })).toBeVisible();
  await dialog.getByRole("button", { name: /^Pause 2\./ }).click();
  expect((await state()).paused).toBe(true);
  await page.route("**/tracks/3", (route) => route.fulfill({ status: 404 }));
  await dialog.getByRole("button", { name: /^Play 3\./ }).click();
  await expect(dialog.getByText(/^This track can't be played/)).toBeVisible();
  await page.keyboard.press("Escape");

  await pretend(page, server, 1, "scratched");
  await press(page, "Rip");
  await expect(card(page).getByText("Rip failed")).toBeVisible({ timeout: 15_000 });
  await page.getByRole("link", { name: "Failed rips" }).click();
  await page.getByRole("button", { name: /^Show tracks/ }).click();
  // Only what was ripped.
  await expect(dialog.getByRole("button", { name: /^Play / })).toHaveCount(3);
  await dialog.getByRole("button", { name: /^Play 1\./ }).click();
  await expect.poll(state).toEqual({ paused: false, heard: true, seconds: 4 });
});

test("the track list always shows which track is being ripped", async ({
  signedIn: page,
  server,
}) => {
  await setUp(page, server);
  await pretend(page, server, 1, "one_match");
  await press(page, "Rip");
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 15_000 });
  const drives = await (await page.request.get(`${server.url}/api/drives`)).json();
  const { rip } = drives[0];
  const show = async (states: string[], current_track: number | null, attempt = 1) => {
    const tracks = rip.tracks.map((t: object, n: number) => ({ ...t, state: states[n] ?? "waiting" }));
    const now = { ...rip, state: "ripping", tracks, current_track, attempt, minutes_left: 5 };
    // A connection that stays open and says the same thing.
    await page.addInitScript(
      (update) => {
        window.EventSource = class extends EventTarget {
          constructor() {
            super();
            setTimeout(() => {
              this.dispatchEvent(new Event("open"));
              this.dispatchEvent(new MessageEvent("update", { data: update }));
            });
          }
          close() {}
        } as unknown as typeof EventSource;
      },
      JSON.stringify({ drives: [{ ...drives[0], rip: now }, drives[1]], failed_rips: [] }),
    );
    await page.reload();
    await press(page, "See rip progress");
  };
  // Every page shows that a rip is running.
  await show(["ripping"], 1);
  await page.keyboard.press("Escape");
  await page.getByRole("link", { name: "Settings" }).click();
  const menu = page.getByRole("navigation", { name: "Main" });
  await expect(menu.getByRole("link", { name: "Drives (ripping)" })).toBeVisible();
  const motion = () =>
    menu.locator(".icon-ripping .icon").evaluate((icon) => getComputedStyle(icon).animationName);
  await page.emulateMedia({ reducedMotion: "no-preference" });
  expect(await motion()).toBe("turn");
  await page.emulateMedia({ reducedMotion: "reduce" });
  expect(await motion()).toBe("none");
  await page.goto(`${server.url}/#/drives`);

  const row = (n: number) => page.getByRole("dialog").getByRole("row").nth(n);

  await show(["ripped", "failed", "ripping"], 3, 2);
  await expect(row(1)).toContainText("Ripped");
  await expect(row(2)).toContainText("Couldn't be read");
  await expect(row(3)).toContainText("Ripping, try 2");
  await expect(row(4)).toContainText("Waiting");
  await expectAccessible(page, "tracks during a rip");
  // Long names take the room, but never break up a status.
  rip.tracks[2].title = "A Very Long Name for One Song (From the Motion Picture With an Equally Long Name)";
  await show(["ripped", "failed", "ripping"], 3);
  const lines = await row(3)
    .getByText("Ripping", { exact: true })
    .evaluate((words) => words.getClientRects().length);
  expect(lines).toBe(1);
  await expectAccessible(page, "a long track name");
  // whipper pauses between two tracks.
  await show(["ripped", "ripped", "ripped"], null);
  await expect(row(3)).toContainText("Ripped");
  await expect(row(4)).toContainText("Ripping");
  await expect(row(5)).toContainText("Waiting");
  // Nothing has begun yet.
  await show([], null);
  await expect(row(1)).toContainText("Waiting");
});

test("choosing a release, by keyboard only", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await pretend(page, server, 1, "several");
  await expect(card(page).getByText("Which release?")).toBeVisible();
  await card(page).getByRole("button", { name: "Choose release" }).focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("radio")).toHaveCount(3);
  await expect(dialog.getByRole("radio", { checked: true })).toHaveCount(0);
  await expect(dialog.getByRole("button", { name: "Rip this release" })).toHaveCount(0);
  await expect(dialog.getByRole("button", { name: "Rip options" })).toBeDisabled();
  await expectAccessible(page, "releases");

  await dialog.getByRole("button", { name: "Choose a release first" }).focus();
  await page.keyboard.press("Enter");
  await expect(dialog.getByText("Choose a release first.")).toBeVisible();
  await expect(dialog.getByRole("radio").first()).toBeFocused();
  await expectAccessible(page, "no release chosen");
  await page.keyboard.press("ArrowDown");
  await expect(dialog.getByRole("radio").nth(1)).toBeChecked();
  await dialog.getByRole("button", { name: "Rip this release" }).focus();
  await page.keyboard.press("Enter");
  await expect(dialog).toBeHidden();
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 15_000 });
  await expect(card(page).getByText(/doesn't match$/)).toBeVisible();
});

test("a long window can be dismissed at the top, and nothing is lost", async ({ signedIn: page, server }) => {
  await page.setViewportSize({ width: 320, height: 480 });
  await setUp(page, server);
  await pretend(page, server, 1, "several");
  await press(page, "Choose release");
  const dialog = page.getByRole("dialog");
  const dismiss = dialog.getByRole("button", { name: "Close this window" });
  await expect(dismiss).toBeVisible();
  // The first thing in the window has the focus, not the way out.
  await expect(dialog.locator(":focus")).toHaveCount(1);
  await expect(dismiss).not.toBeFocused();
  // It is in the corner, and stays there at the end of the window.
  const corner = async () => {
    const window = await dialog.boundingBox();
    const icon = await dismiss.boundingBox();
    const title = await dialog.getByRole("heading", { level: 2 }).boundingBox();
    return {
      right: window!.x + window!.width - icon!.x - icon!.width,
      top: icon!.y - title!.y,
    };
  };
  await dialog.getByRole("button", { name: "Cancel" }).scrollIntoViewIfNeeded();
  await expect(dialog.getByRole("button", { name: "Cancel" })).toBeInViewport();
  await expect(dismiss).toBeInViewport({ ratio: 1 });
  const { right, top } = await corner();
  expect(right).toBeGreaterThanOrEqual(0);
  expect(right).toBeLessThan(24);
  // Level with the first line, also beside a title of several lines, as here.
  expect(Math.abs(top)).toBeLessThan(1);
  await dismiss.focus();
  await page.keyboard.press("Enter");
  await expect(dialog).toBeHidden();
  await expect(card(page).getByText("Which release?")).toBeVisible();
  await expect(card(page).getByRole("button", { name: "Choose release" })).toBeFocused();
});

test("a release with several discs says which one this is", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await pretend(page, server, 1, "several");
  await expect(card(page).getByText("Which release?")).toBeVisible();
  const drives = await page.evaluate(() => fetch("/api/drives").then((reply) => reply.json()));
  for (const drive of drives) {
    const release = drive.disc?.releases[1];
    if (release) Object.assign(release, { disc_number: 1, disc_total: 2 });
  }
  await page.route("**/api/events", (route) =>
    route.fulfill({
      contentType: "text/event-stream",
      body: `event: update\ndata: ${JSON.stringify({ drives, failed_rips: [], pending_rips: [] })}\n\n`,
    }),
  );
  await page.reload();
  await press(page, "Choose release");
  const releases = page.getByRole("dialog").getByRole("listitem");
  await expect(releases.nth(1)).toContainText("1 of 2");
  await expect(releases.nth(0)).not.toContainText(" of ");
});

test("changing your mind about the release keeps the rip options", async ({
  signedIn: page,
  server,
}) => {
  await setUp(page, server);
  await pretend(page, server, 1, "several");
  await press(page, "Choose release");
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("radio").nth(0).check();
  await dialog.getByRole("button", { name: "Rip options" }).click();
  await dialog.getByText("Never", { exact: true }).click();
  await expectAccessible(page, "options for a chosen release");
  await dialog.getByRole("button", { name: "Back to releases" }).click();
  await expect(dialog.getByRole("radio").nth(0)).toBeChecked();
  await expect(dialog.getByText("The rip options you changed are kept for this rip.")).toBeVisible();
  await dialog.getByRole("radio").nth(2).check();
  await dialog.getByRole("button", { name: "Rip options" }).click();
  await expect(dialog.getByRole("radio", { name: "Never" })).toBeChecked();
  await dialog.getByRole("button", { name: "Back to releases" }).click();
  await dialog.getByRole("button", { name: "Rip this release" }).click();
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 15_000 });
  const [drive] = await (await page.request.get(`${server.url}/api/drives`)).json();
  expect(drive.rip.options.eject).toBe("never");
  expect(drive.rip.release_id).toBe(drive.disc.releases[2].id);
});

test("Back leads through every window, and keeps what was typed", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await pretend(page, server, 1, "several");
  await press(page, "Choose release");
  const dialog = page.getByRole("dialog");
  const go = (name: string) => dialog.getByRole("button", { name }).click();
  const at = (name: RegExp) => expect(dialog.getByRole("heading", { level: 2, name })).toBeVisible();
  await go("Enter details myself");
  await dialog.getByLabel("Album").fill("Night Ferry");
  await expectAccessible(page, "details with a way back");
  await go("Back to releases");
  await at(/^Choose the release/);
  await go("Find release");
  await dialog.getByLabel("Artist").fill("Tomas Reyes");
  await go("Enter details myself");
  await expect(dialog.getByLabel("Album")).toHaveValue("Night Ferry");
  await go("Back to search");
  await expect(dialog.getByLabel("Artist")).toHaveValue("Tomas Reyes");
  await go("Back to releases");
  await at(/^Choose the release/);
});

test("the ring moves during a whole rip", async ({ page }) => {
  const slow = new Server();
  try {
    await slow.start({ GWHIPPER_SIMULATED_TRACK_MS: "3000", GWHIPPER_DISABLE_LOGIN: "true" });
    await page.goto(slow.url);
    await setUp(page, slow);
    await pretend(page, slow, 1, "one_match");
    await press(page, "Rip");
    await expect(card(page).getByText("Starting")).toBeVisible();
    await expect(card(page).locator(".wave")).toHaveCount(12);
    await expect(card(page).locator(".dots")).toBeVisible();
    await expect(card(page).getByText("Ripping track 2 of 6")).toBeVisible({ timeout: 20_000 });
    const moves = (part: string) =>
      card(page).locator(part).first().evaluate((e) => getComputedStyle(e).animationName);
    // One part for each track, all the same size, whatever the tracks' lengths.
    const sizes = await card(page)
      .locator(".segment")
      .evaluateAll((parts) => parts.map((part) => part.getAttribute("stroke-dasharray")));
    expect(sizes).toHaveLength(6);
    expect(new Set(sizes).size).toBe(1);
    expect(await moves(".segment.now")).toBe("pulse");
    expect(await moves(".segment.done")).toBe("pass");
    await page.emulateMedia({ reducedMotion: "reduce" });
    expect(await moves(".segment.now")).toBe("none");
  } finally {
    await slow.cleanUp();
  }
});

test("options for one rip leave the usual settings alone", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await pretend(page, server, 1, "one_match");
  await press(page, "Rip options");
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Max retries").fill("lots");
  await dialog.getByRole("button", { name: "Rip with these options" }).click();
  await expect(dialog.getByText("Enter a whole number from 0 to 100.")).toBeVisible();
  await expect(dialog.getByLabel("Max retries")).toBeFocused();
  await dialog.getByLabel("Max retries").fill("9");
  await dialog.getByText("Never", { exact: true }).click();
  await expect(dialog.getByText("Changed for this rip.")).toHaveCount(2);
  await expect(dialog.getByText("Usually Success.")).toBeVisible();
  await expectAccessible(page, "rip options");
  await dialog.getByRole("button", { name: "Rip with these options" }).click();
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 15_000 });
  const settings = await (await page.request.get(`${server.url}/api/settings`)).json();
  expect(settings.ripping.options).toMatchObject({ max_retries: 5, eject: "success" });
});

test("discs that need an answer say what to do", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  const before = await places(page);
  await pretend(page, server, 1, "unknown");
  await expect(card(page).getByText("No release matches")).toBeVisible();
  await expect(card(page).getByRole("button", { name: /^Find release/ })).toBeVisible();
  await pretend(page, server, 2, "offline");
  await expect(card(page, 2).getByText("Can't look up disc")).toBeVisible();
  expect(await places(page), "unknown and offline").toEqual(before);
  await expectAccessible(page, "unknown and offline");
  await press(page, "Look up again", 2);
  await expect(card(page, 2).getByText("Disc ready")).toBeVisible();

  await pretend(page, server, 2, "cdr");
  await expect(card(page, 2).getByText("Disc ready")).toBeVisible();
  await press(page, "Rip", 2);
  await expect(card(page, 2).getByText("This is a CD-R")).toBeVisible({ timeout: 10_000 });
  expect(await places(page), "CD-R").toEqual(before);
  await expectAccessible(page, "CD-R");
  await press(page, "Rip anyway", 2);
  await expect(card(page, 2).getByText("Rip finished")).toBeVisible({ timeout: 15_000 });
});

test("failed rips wait on their own page", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  const before = await places(page);
  await page.request.put(`${server.url}/api/settings/ripping`, { data: options({}) });
  await page.getByRole("link", { name: "Failed rips" }).click();
  await expect(page.getByText(/^None right now/)).toBeVisible();
  await expectAccessible(page, "no failed rips");
  await page.getByRole("link", { name: "Drives" }).click();

  for (const n of [1, 2]) {
    await pretend(page, server, n, "scratched");
    await press(page, "Rip", n);
    await expect(card(page, n).getByText("Rip failed")).toBeVisible({ timeout: 15_000 });
  }
  await expect(card(page).getByText("Track 4 couldn't be read")).toBeVisible();
  expect(await places(page), "failed").toEqual(before);
  await expectAccessible(page, "failed");
  // Another disc takes over the card, but the failed rip isn't forgotten.
  await pretend(page, server, 1, "one_match");
  await expect(card(page).getByText("Disc ready")).toBeVisible();
  await pretend(page, server, 2, "open");
  await expect(card(page, 2).getByText("To retry, put the CD back in.")).toBeVisible();
  expect(await places(page), "failed, without its disc").toEqual(before);

  await page.getByRole("link", { name: "Failed rips" }).click();
  await expect(page.getByRole("heading", { name: "Failed rips", level: 1 })).toBeFocused();
  await expect(page.getByRole("heading", { name: "Glasshouse" })).toHaveCount(2);
  await expectAccessible(page, "failed rips");
  await page.getByRole("button", { name: "Keep it anyway (Glasshouse)" }).first().click();
  await expect(page.getByRole("heading", { name: "Glasshouse" })).toHaveCount(1);
  await page.getByRole("button", { name: "Delete (Glasshouse)" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText(/This deletes every file/)).toBeVisible();
  await expectAccessible(page, "deleting");
  await dialog.getByRole("button", { name: "Don't delete" }).click();
  await expect(page.getByRole("heading", { name: "Glasshouse" })).toHaveCount(1);
  await page.getByRole("button", { name: "Delete (Glasshouse)" }).click();
  await dialog.getByRole("button", { name: "Delete files" }).click();
  await expect(page.getByText(/^None right now/)).toBeVisible();
});

test.describe("slower rips", () => {
  test("canceling says what is lost", async ({ signedIn: page, server }) => {
    await server.stop();
    // Long enough that a slow computer can't finish the rip before it is canceled.
    await server.start({ GWHIPPER_SIMULATED_TRACK_MS: "5000" });
    await page.reload();
    await setUp(page, server);
    const before = await places(page);
    await pretend(page, server, 1, "one_match");
    await expect(card(page).getByText("Disc ready")).toBeVisible();
    await expect(card(page).getByRole("button", { name: /^Rip for/ })).toBeVisible();
    const idle = await card(page).evaluate((e) => getComputedStyle(e).backgroundColor);
    await press(page, "Rip");
    await expect(card(page).getByText(/^Ripping track 2 of/)).toBeVisible({ timeout: 20_000 });
    await expect(card(page)).not.toHaveCSS("background-color", idle);
    await expect(card(page).getByText(/min left$/)).toBeVisible();
    await expect(page.getByText(/^1 ripping, done in \d+ min$/)).toBeVisible();
    expect(await places(page), "ripping").toEqual(before);
    await expectAccessible(page, "ripping");
    await press(page, "Cancel rip");
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByText(/you'd have to rip the whole CD again/)).toBeVisible();
    await expectAccessible(page, "canceling");
    await dialog.getByRole("button", { name: "Keep ripping" }).click();
    await expect(card(page).getByRole("button", { name: "Cancel rip" })).toBeFocused();
    await press(page, "Cancel rip");
    await dialog.getByRole("button", { name: "Cancel rip and delete tracks" }).click();
    await expect(card(page).getByText("Disc ready")).toBeVisible();
    await expect(card(page)).toHaveCSS("background-color", idle);
    await expect(dialog).toBeHidden();
    await expect(card(page)).toBeFocused();
  });
});

test("quick changes to settings all show at once and are all saved", async ({
  signedIn: page,
  server,
}) => {
  await page.goto(`${server.url}/#/settings/ripping`);
  await expect(page.getByRole("heading", { name: "Ripping", exact: true })).toBeVisible();
  await page.route("**/api/settings/ripping", async (route) => {
    await new Promise((done) => setTimeout(done, 400));
    await route.continue();
  });
  const cdr = page.getByLabel("Rip CD-Rs without asking");
  await page.getByText("Keep going", { exact: true }).click();
  await cdr.click();
  await page.getByText("Never", { exact: true }).click();
  await expect(page.getByRole("radio", { name: "Keep going" })).toBeChecked({ timeout: 200 });
  await expect(cdr).toBeChecked({ timeout: 200 });
  await expect(page.getByRole("radio", { name: "Never" })).toBeChecked({ timeout: 200 });
  // Said once, when the last one is saved.
  await expect(page.getByText("Saved.", { exact: true })).toBeVisible();
  const read = async () => (await page.request.get(`${server.url}/api/settings`)).json();
  expect((await read()).ripping).toMatchObject({
    options: { keep_going: true, eject: "never" },
    cdr_without_asking: true,
  });

  // A change that can't be saved is undone, and says so.
  await page.unroute("**/api/settings/ripping");
  await page.route("**/api/settings/ripping", (route) => route.fulfill({ status: 500 }));
  await cdr.click();
  await expect(page.getByRole("alert").filter({ hasText: /./ })).toBeVisible();
  await expect(cdr).toBeChecked();
});

test("every settings page is accessible and saves", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await page.getByRole("link", { name: "Settings" }).click();
  const saved = page.getByText("Saved.", { exact: true });
  // Every choice says what it does, to screen readers too.
  for (const [name, help] of [
    ["Keep going", /^Skips that track/],
    ["Success", /^Only after a successful rip/],
    ["Embed", /inside every track/],
  ] as const) {
    await expect(page.getByRole("radio", { name, exact: true })).toHaveAccessibleDescription(help);
  }
  await page.getByLabel("Max retries").fill("12");
  await page.keyboard.press("Tab");
  await expect(saved).toBeVisible();
  await page.getByText("Keep going", { exact: true }).click();
  await page.getByLabel("Rip CD-Rs without asking").check();
  await expectAccessible(page, "ripping settings");
  await page.getByRole("link", { name: "Files" }).click();
  await expect(page.getByText(/^Ready, \d+(\.\d)? GB free$/).first()).toBeVisible();
  await page.getByLabel("Mark incomplete rips").check();
  await expect(saved).toBeVisible();
  await expectAccessible(page, "file settings");

  await page.getByRole("link", { name: "Alerts" }).click();
  await page.getByLabel("Service address").fill("nonsense");
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByText(/^That address isn't recognized/)).toBeVisible();
  await expect(page.getByLabel("Service address")).toBeFocused();
  // Port 9 on this computer: a valid address where nothing answers.
  await page.getByLabel("Service address").fill("json://127.0.0.1:9/secret-token");
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByText(/Its address is kept secret/)).toBeVisible();
  await page.getByLabel("A rip starts").uncheck();
  await page.getByLabel("A disc isn't an audio CD").uncheck();
  await expect(saved).toBeVisible();
  await expect(page.getByText("secret-token")).toHaveCount(0);
  await expectAccessible(page, "alert settings");
  await page.getByRole("button", { name: "Send a test" }).click();
  await expect(page.getByText(/^The service didn't accept/)).toBeVisible({ timeout: 15_000 });

  await page.getByRole("link", { name: "Dashboard" }).click();
  const down = page.getByRole("button", { name: "Move down (Drive 1)" });
  await down.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Drive 1 is now number 2 of 2.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Move down (Drive 1)" })).toBeFocused();
  await expectAccessible(page, "dashboard settings");
  await page.reload();
  await page.getByRole("link", { name: "Drives" }).click();
  await expect(page.getByRole("article").first()).toHaveAccessibleName("Drive 2");

  const kept = await (await page.request.get(`${server.url}/api/settings`)).json();
  expect(kept.ripping).toMatchObject({
    options: { max_retries: 12, keep_going: true },
    cdr_without_asking: true,
    mark_incomplete: true,
  });
  expect(kept.alerts).toMatchObject({ started: false, disc_problem: true, not_audio: false });
  expect(JSON.stringify(kept)).not.toContain("secret-token");
});

test("a disc that may already be in the library", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  const swap = async (action: string) => {
    await pretend(page, server, 1, "open");
    await expect(card(page).getByText("Tray open")).toBeVisible();
    if (await card(page).getByRole("button", { name: /^Clear/ }).isVisible()) await press(page, "Clear");
    await pretend(page, server, 1, action);
  };
  await pretend(page, server, 1, "one_match");
  await expect(card(page).getByText("Disc ready")).toBeVisible();
  const before = await places(page);
  await press(page, "Rip");
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 20_000 });
  await swap("insert-again");
  await expect(card(page).getByText("You may already have this")).toBeVisible();
  expect(await places(page)).toEqual(before);
  await expectAccessible(page, "already have");
  // The card has just said so. The options don't repeat it.
  await press(page, "Rip options");
  await expect(page.getByRole("button", { name: "Rip with these options" })).toBeVisible();
  await expect(page.getByRole("dialog").getByText("You may already have this.")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await press(page, "Show folder");
  const found = page.getByRole("dialog", { name: "You may already have this" });
  await expect(found.getByText("Ida Vance/Paper Moons (2004)")).toBeVisible();
  await expectAccessible(page, "the folder that was found");
  await found.getByRole("button", { name: "Rip anyway" }).click();
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 20_000 });

  // With several releases, choosing comes first.
  await swap("several");
  await press(page, "Choose release");
  await page.getByRole("radio").first().check();
  await page.getByRole("button", { name: "Rip this release" }).click();
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 20_000 });
  await swap("several");
  await expect(card(page).getByText("Which release?")).toBeVisible();
  await press(page, "Choose release");
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("You may already have this.")).toHaveCount(0);
  await dialog.getByRole("radio").nth(1).check();
  await expect(dialog.getByRole("status").getByText(/Tomas Reyes Quartet\/Night Ferry/)).toBeVisible();
  await expectAccessible(page, "already have, several releases");
  await dialog.getByRole("button", { name: "Rip anyway" }).click();
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 20_000 });
});

test("choosing how albums are named", async ({ signedIn: page }) => {
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByRole("link", { name: "Files" }).click();
  const preview = page.locator(".preview");
  await expect(preview.getByText("Ida Vance/Paper Moons (2014)/01. First Light.flac")).toBeVisible();
  // Every box ends at the same edges.
  await page.getByRole("radio", { name: "Custom" }).check();
  await expect(page.getByLabel("Album folder")).toBeVisible();
  const edges = await page
    .locator(".settings .panel, .settings .choices, .settings .field input")
    .evaluateAll((boxes) =>
      boxes.map((box) => {
        const { left, right } = box.getBoundingClientRect();
        return `${Math.round(left)} ${Math.round(right)}`;
      }),
    );
  expect(edges.length).toBeGreaterThan(5);
  expect(new Set(edges).size).toBe(1);

  await page.getByLabel("Album folder").fill("%A");
  await page.getByRole("button", { name: "Save pattern" }).click();
  await expect(page.getByLabel("Album folder")).toBeFocused();
  await expect(page.getByLabel("Album folder")).toHaveAccessibleDescription(/^Add %D/);
  await expectAccessible(page, "a pattern that can't be used");
  await page.getByLabel("Album folder").fill("%A/%y - %D");
  await expect(preview.getByText("Ida Vance/2014 - Paper Moons/01. First Light.flac")).toBeVisible();
  await page.getByText("whipper's codes", { exact: true }).click();
  await expectAccessible(page, "whipper's codes");
  const sent = page.waitForResponse("**/api/settings/naming");
  await page.getByRole("button", { name: "Save pattern" }).click();
  expect((await sent).status()).toBe(204);
  await expect(page.getByText("Saved.", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Album folder")).toHaveValue("%A/%y - %D");
});

/** gwhipper only trusts a single match of an album with other releases if it may choose. */
async function letPick(page: Page, server: Server) {
  const { ripping } = await (await page.request.get(`${server.url}/api/settings`)).json();
  const data = { ...ripping, pick_release: true };
  const reply = await page.request.put(`${server.url}/api/settings/ripping`, { data });
  expect(reply.status()).toBe(204);
}

const chooser = (page: Page) => page.getByRole("dialog", { name: /the release in Drive 1/ });

test("another release than the one that matches", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  const before = await places(page);
  await letPick(page, server);
  await pretend(page, server, 1, "other_releases");
  await expect(card(page).getByText("Disc ready")).toBeVisible();
  // Enough to notice that it's the wrong one, without opening anything.
  await expect(card(page).getByText("remastered. 2011, Europe")).toBeVisible();
  const link = card(page).getByRole("button", { name: "Choose another release for Drive 1" });
  await expect(link).toBeVisible();
  expect(await places(page), "ready").toEqual(before);
  await expectAccessible(page, "a card with a match");
  await link.focus();
  await page.keyboard.press("Enter");

  const dialog = chooser(page);
  await expect(dialog.getByRole("heading", { name: "Other releases of this album" })).toBeVisible();
  // Said to people who can't see that the list has grown.
  await expect(
    dialog.getByRole("status").filter({ hasText: "2 other releases of this album are listed." }),
  ).toHaveCount(1);
  await expect(dialog.getByRole("radio")).toHaveCount(3);
  await expect(dialog.getByRole("radio").first()).toBeChecked();
  await expect(dialog.getByText("Matches your disc ID")).toHaveCount(1);
  await expect(dialog.getByRole("listitem").first()).toContainText("Matches your disc ID");
  await expect(dialog.getByRole("button", { name: "Find release" })).toBeVisible();
  await expectAccessible(page, "other releases");

  // The choice survives a look at the rip options.
  const american = dialog.getByRole("radio", { name: /LR 0417-2/ });
  await american.focus();
  await page.keyboard.press("Space");
  await expect(american).toBeChecked();
  await dialog.getByRole("button", { name: "Rip options" }).click();
  await page.getByRole("button", { name: "Back to releases" }).click();
  await expect(american).toBeChecked();
  const asked = page.waitForRequest((request) => request.url().endsWith("/rip"));
  await dialog.getByRole("button", { name: "Rip this release" }).click();
  expect((await asked).postDataJSON()).toMatchObject({ disc_number: 1 });
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 20_000 });
  const [drive] = await (await page.request.get(`${server.url}/api/drives`)).json();
  expect(drive.rip.release_id).toBe((await asked).postDataJSON().release_id);
});

test("another release with other rip options", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await letPick(page, server);
  await pretend(page, server, 1, "other_releases");
  // From the options of the match, too.
  await press(page, "Rip options");
  await page.getByRole("button", { name: "Choose another release" }).last().click();
  const dialog = chooser(page);
  await dialog.getByRole("radio", { name: /LR 0417-2/ }).check();
  await dialog.getByRole("button", { name: "Rip options" }).click();
  const asked = page.waitForRequest((request) => request.url().endsWith("/rip"));
  await page.getByRole("button", { name: "Rip with these options" }).click();
  expect((await asked).postDataJSON()).toMatchObject({ disc_number: 1 });
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 20_000 });
});

test("an album without other releases", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await pretend(page, server, 1, "one_match");
  await press(page, "Choose another release");
  const dialog = chooser(page);
  await expect(
    dialog.getByText("MusicBrainz lists no other release of this album that fits this disc."),
  ).toBeVisible();
  await expect(dialog.getByRole("radio")).toBeChecked();
  await expect(dialog.getByText("Matches your disc ID")).toHaveCount(0);
  await expectAccessible(page, "no other releases");
});

test("the other releases can't be listed", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await page.route("**/other-releases", (route) =>
    route.fulfill({ status: 409, json: { detail: "musicbrainz_unreachable" } }),
  );
  await letPick(page, server);
  await pretend(page, server, 1, "other_releases");
  await press(page, "Choose another release");
  const dialog = chooser(page);
  await expect(
    dialog.getByText("Can't list the album's other releases. You can still search."),
  ).toBeVisible();
  await expectAccessible(page, "other releases can't be listed");
  await dialog.getByRole("button", { name: "Rip this release" }).click();
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 20_000 });
});

test("another release turns out to be in the library", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await letPick(page, server);
  await pretend(page, server, 1, "other_releases");
  await press(page, "Choose another release");
  const dialog = chooser(page);
  await dialog.getByRole("radio", { name: /LR 0417-2/ }).check();
  await page.route(
    "**/rip",
    (route) =>
      route.fulfill({
        status: 409,
        json: { detail: "already_have", folder: "Oren Vale/Cellar Door" },
      }),
    { times: 1 },
  );
  await dialog.getByRole("button", { name: "Rip this release" }).click();
  await expect(dialog.getByText("You may already have this.")).toBeVisible();
  await expect(dialog.getByText("Oren Vale/Cellar Door")).toBeVisible();
  const asked = page.waitForRequest((request) => request.url().endsWith("/rip"));
  await dialog.getByRole("button", { name: "Rip anyway" }).click();
  expect((await asked).postDataJSON()).toMatchObject({ already_have: true });
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 20_000 });
});

test("a card says which disc of which release it found", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await pretend(page, server, 1, "one_match");
  await expect(card(page).getByText("2004-03-08, Germany")).toBeVisible();
  await expect(card(page).getByText(/^Disc \d/)).toHaveCount(0);

  const release: Release = {
    id: "", group: "", title: "", artist: "", labels: [], catalog_numbers: [], barcode: "", packaging: "Box",
    date: "2018-11-02", countries: ["United States"], comment: "deluxe edition",
    disc_number: 7, disc_total: 21,
  };
  expect(releaseLine(release)).toBe("Disc 7 of 21, deluxe edition. 2018-11-02, United States");
  const plain = { ...release, comment: "", disc_total: 1, date: "", countries: ["A", "B", "C"] };
  expect(releaseLine(plain)).toBe("3 countries");

  // Several match: what most of them are called.
  const named = (title: string) => ({ ...release, title, artist: "Someone" });
  expect(commonAlbum([named("A (deluxe)"), named("A"), named("A")])).toEqual({
    album: "A", artist: "Someone", differ: true,
  });
  expect(commonAlbum([named("A"), named("A")])).toMatchObject({ album: "A", differ: false });
});

test("a release without an image shows the one of its release group", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await pretend(page, server, 1, "several");
  await press(page, "Choose release");
  const dialog = chooser(page);
  const note = "No release image. Image taken from release group.";
  await expect(dialog.getByRole("radio")).toHaveCount(3);
  await expect(dialog.getByText(note)).toHaveCount(1);
  const american = dialog.getByRole("listitem").filter({ hasText: "LR 0417-2" });
  await expect(american.getByText(note)).toBeVisible();
  // Screen readers hear it with the release.
  await expect(dialog.getByRole("radio", { name: note })).toHaveCount(1);
  await expect(american.locator("img")).toHaveJSProperty("complete", true);
  await expectAccessible(page, "a borrowed image");

  await american.getByRole("radio").check();
  await dialog.getByRole("button", { name: "Rip this release" }).click();
  await expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 20_000 });
  await expect(card(page).locator("img.cover")).toBeVisible();
  await expect(card(page).getByText(note)).toHaveCount(0);
  await page.getByRole("link", { name: "History" }).click();
  await page.getByRole("button", { name: /^Details/ }).click();
  await expect(page.getByRole("dialog").getByText(note)).toBeVisible();
  await expectAccessible(page, "a borrowed image in the history");
});

test("a card says which CD it is before a release is chosen", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  const before = await places(page);
  await pretend(page, server, 1, "several");
  await expect(card(page).getByText("Which release?")).toBeVisible();
  await expect(card(page).getByText("3 releases match")).toBeVisible();
  await expect(card(page).getByText("Night Ferry", { exact: true })).toBeVisible();
  await expect(card(page).getByText("Tomas Reyes Quartet")).toBeVisible();
  await expect(card(page).getByText(/^8 tracks, \d+ min$/)).toBeVisible();
  expect(await places(page)).toEqual(before);
  await expectAccessible(page, "a card that asks for the release");
});

test("album art that takes a while says that it's loading", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await pretend(page, server, 1, "several");
  // The release's own image and its release group's image each wait for their turn.
  const turn = () => {
    let come = () => {};
    const waiting = new Promise<void>((resolve) => (come = resolve));
    return { waiting, come: () => come() };
  };
  const [own, borrowed] = [turn(), turn()];
  await page.route("**/api/covers/**", async (route) => {
    await (route.request().url().includes("/group/") ? borrowed : own).waiting;
    await route.continue();
  });
  await press(page, "Choose release");
  const dialog = chooser(page);
  const loading = dialog.getByText("Loading");
  await expect(loading).toHaveCount(3);
  await expect(loading.first()).toBeVisible();
  await expectAccessible(page, "loading album art");

  // One has no image of its own, so gwhipper is still busy with that one.
  own.come();
  await expect(loading).toHaveCount(1);
  const american = dialog.getByRole("listitem").filter({ hasText: "LR 0417-2" });
  await expect(american.getByText("Loading")).toBeVisible();
  await expect(american.getByText("No release image.")).toHaveCount(0);
  borrowed.come();
  await expect(american.getByText("No release image.")).toBeVisible();
  await expect(loading).toHaveCount(0);
});

test("a release without any album art doesn't load forever", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await pretend(page, server, 1, "several");
  await page.route("**/api/covers/**", (route) => route.fulfill({ status: 404 }));
  await press(page, "Choose release");
  await expect(chooser(page).getByRole("radio")).toHaveCount(3);
  await expect(chooser(page).locator("img")).toHaveCount(0);
  await expect(chooser(page).getByText("Loading")).toHaveCount(0);
  await expect(chooser(page).getByText("No release image.")).toHaveCount(0);
});
