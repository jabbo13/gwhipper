import type { Page } from "@playwright/test";
import { expect, expectAccessible, PASSWORD, Server, test } from "./fixtures";

const card = (page: Page, name: string) => page.getByRole("article", { name });
const pretend = async (page: Page, serial: string, action: string) => {
  const { origin } = new URL(page.url());
  const reply = await page.request.post(`${origin}/api/simulation/${serial}/${action}`);
  expect(reply.status()).toBe(204);
};

test("first-time setup, signing out and signing in, by keyboard only", async ({
  page,
  server,
}) => {
  await page.goto(server.url);
  await expect(page.getByRole("heading", { name: "Set up gwhipper" })).toBeFocused();
  await expectAccessible(page, "setup");

  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Setup code")).toBeFocused();
  await page.keyboard.type("WRONG");
  await page.keyboard.press("Tab");
  await page.keyboard.type("short");
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("New password")).toBeFocused();
  await expect(page.getByText("Use at least 8 characters.")).toBeVisible();
  await expectAccessible(page, "setup with an error");

  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type(PASSWORD);
  await page.keyboard.press("Tab");
  await page.keyboard.type(PASSWORD);
  await page.keyboard.press("Enter");
  await expect(page.getByText("That code isn't right.")).toBeVisible();
  await expect(page.getByLabel("Setup code")).toBeFocused();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type(server.setupCode.toLowerCase());
  await page.keyboard.press("Enter");

  await expect(page.getByRole("heading", { name: "Drives", level: 1 })).toBeFocused();
  await expect(page).toHaveTitle("Drives - gwhipper");
  await page.getByRole("button", { name: "Sign out" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeFocused();
  await expectAccessible(page, "sign-in");

  await page.keyboard.press("Tab");
  await page.keyboard.type("not my password");
  await page.keyboard.press("Enter");
  await expect(page.getByText("That password isn't right.")).toBeVisible();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type(PASSWORD);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Drives", level: 1 })).toBeVisible();
});

test("every drive status is shown in words, live, and announced", async ({ signedIn: page }) => {
  const drive = card(page, "SIMULAT DVD-RW TOWER 24");
  await expect(drive.getByText("No disc")).toBeVisible();
  await expect(drive.getByText("Needs setup")).toBeVisible();
  await expect(page.getByText("Set up a drive to start ripping")).toBeVisible();
  await expect(page.locator(".needs-you")).toHaveCount(0);
  for (const [action, words] of [
    ["one_match", "Disc ready"],
    ["insert-data", "Not an audio CD"],
    ["open", "Tray open"],
    ["close", "No disc"],
  ] as const) {
    await pretend(page, "SIM0002", action);
    await expect(drive.getByText(words, { exact: true })).toBeVisible();
    await expect(page.getByTestId("announcements")).toHaveText(
      `SIMULAT DVD-RW TOWER 24: ${words}.`,
    );
    await expectAccessible(page, words);
  }
});

test("setting up one of two identical drives, then unplugging it", async ({ signedIn: page }) => {
  await expect(card(page, "SIMULAT BD-RE SLIM 10")).toHaveCount(2);
  const opener = page.getByRole("button", { name: "Set up for SIMULAT BD-RE SLIM 10" }).first();
  await opener.click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByLabel("Read offset")).toBeVisible();
  await expect(dialog.getByRole("link", { name: /AccurateRip/ })).toHaveAttribute(
    "href",
    "http://www.accuraterip.com/driveoffsets.htm",
  );
  await expectAccessible(page, "drive settings");

  await dialog.getByLabel("Read offset").fill("six");
  await dialog.getByRole("button", { name: "Save" }).click();
  await expect(dialog.getByLabel("Read offset")).toBeFocused();
  await expect(dialog.getByText("Enter a whole number with its plus or minus sign")).toBeVisible();

  await dialog.getByLabel("Read offset").fill("+6");
  await dialog.getByLabel("Name (optional)").fill("Top drive");
  await dialog.getByLabel("Location (optional)").fill("Rack 2, top left");
  await dialog.getByLabel("Type (optional)").selectOption({ label: "External, slim" });
  await dialog.getByRole("button", { name: "Save and continue" }).click();
  await dialog.getByRole("button", { name: "Do this later" }).click();
  await expect(dialog).toBeHidden();

  const top = card(page, "Top drive");
  await expect(top.getByText("Rack 2, top left")).toBeVisible();
  await expect(top.getByText("Needs setup")).toBeHidden();
  // Its identical twin is untouched.
  await expect(card(page, "SIMULAT BD-RE SLIM 10")).toHaveCount(1);

  await pretend(page, "SIM0000", "unplug");
  await expect(top.getByText("Not connected")).toBeVisible();
  await expectAccessible(page, "not connected");
  await pretend(page, "SIM0001", "unplug");
  await expect(card(page, "SIMULAT BD-RE SLIM 10")).toHaveCount(0); // never saved
  await pretend(page, "SIM0000", "plug");
  await expect(top.getByText("No disc")).toBeVisible();

  await page.getByRole("button", { name: "Drive settings for Top drive" }).click();
  await expect(dialog.getByLabel("Read offset")).toHaveValue("+6");
  // The sign is kept, and a number without one counts as plus.
  for (const [typed, shown] of [["-102", "-102"], ["48", "+48"]] as const) {
    await dialog.getByLabel("Read offset").fill(typed);
    await dialog.getByRole("button", { name: "Save", exact: true }).click();
    await expect(dialog).toBeHidden();
    await page.getByRole("button", { name: "Drive settings for Top drive" }).click();
    await expect(dialog.getByLabel("Read offset")).toHaveValue(shown);
  }
  await dialog.getByRole("button", { name: "Remove drive…" }).click();
  await expectAccessible(page, "confirming removal");
  await dialog.getByRole("button", { name: "Remove drive", exact: true }).click();
  await expect(dialog).toBeHidden();
  await expect(top).toHaveCount(0);
  await expect(card(page, "SIMULAT BD-RE SLIM 10")).toHaveCount(1);
});

test("Escape closes the settings, keeps the focus and saves nothing", async ({
  signedIn: page,
}) => {
  const opener = page.getByRole("button", { name: "Set up for SIMULAT DVD-RW TOWER 24" });
  await opener.focus();
  await page.keyboard.press("Enter");
  await page.getByLabel("Name (optional)").fill("Oops");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(opener).toBeFocused();
  await expect(page.getByText("Oops")).toHaveCount(0);
});

test("settings and sign-in survive a restart, and the page reconnects", async ({
  signedIn: page,
  server,
}) => {
  await page.getByRole("button", { name: "Set up for SIMULAT DVD-RW TOWER 24" }).click();
  await page.getByLabel("Name (optional)").fill("Tower");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(card(page, "Tower")).toBeVisible();
  await server.stop();
  await expect(page.getByText("Connection lost. Reconnecting…")).toBeVisible();
  await expectAccessible(page, "connection lost");
  await server.start();
  await expect(page.getByText("Connection lost. Reconnecting…")).toBeHidden({ timeout: 15_000 });
  await expect(card(page, "Tower")).toBeVisible();
});

test("an open page loads the new version after an update", async ({ signedIn: page, server }) => {
  const mark = () => page.evaluate(() => Object.assign(window, { old: true }));
  const isOld = () => page.evaluate(() => "old" in window);
  const restart = async () => {
    await server.stop();
    await expect(page.getByText("Connection lost. Reconnecting…")).toBeVisible();
    await server.start();
    await expect(page.getByText("Connection lost. Reconnecting…")).toBeHidden({ timeout: 15_000 });
  };
  await mark();
  // The same version: nothing happens.
  const asked = page.waitForResponse((reply) => reply.url() === `${server.url}/`);
  await restart();
  await asked;
  expect(await isOld()).toBe(true);

  // Another version, while a window is open: it waits.
  await page.evaluate(() => {
    document.querySelector('script[type="module"]')!.setAttribute("src", "/assets/earlier.js");
  });
  await page.getByRole("button", { name: /^Set up/ }).first().click();
  await restart();
  await page.waitForTimeout(1500);
  expect(await isOld()).toBe(true);
  await page.keyboard.press("Escape");
  // Unlike evaluate, this keeps going when the page loads again in the middle of it.
  await page.waitForFunction(() => !("old" in window), undefined, { timeout: 10_000 });
  await expect(page.getByRole("button", { name: /^Set up/ }).first()).toBeVisible();
});

test("changing the password signs out other browsers", async ({
  signedIn: page,
  server,
  browser,
}) => {
  const other = await browser.newPage();
  await other.goto(server.url);
  await other.getByLabel("Password").fill(PASSWORD);
  await other.getByRole("button", { name: "Sign in" }).click();
  await expect(other.getByRole("heading", { name: "Drives", level: 1 })).toBeVisible();

  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByRole("link", { name: "Sign-in" }).click();
  await page.getByRole("button", { name: "Change password" }).click();
  const dialog = page.getByRole("dialog");
  await expectAccessible(page, "change password");
  await dialog.getByLabel("Current password").fill(PASSWORD);
  await dialog.getByLabel("New password", { exact: true }).fill("a different password");
  await dialog.getByLabel("Repeat the new password").fill("a different password");
  await dialog.getByRole("button", { name: "Change password" }).click();
  await expect(dialog).toBeHidden();

  await expect(other.getByRole("heading", { name: "Sign in" })).toBeVisible({ timeout: 12_000 });
  await expect(page.getByRole("heading", { name: "Settings", level: 1 })).toBeVisible();
  await other.close();
});

test("sign-in turned off shows a lasting warning, in Settings only", async ({ page }) => {
  const server = new Server();
  try {
    await server.start({ GWHIPPER_DISABLE_LOGIN: "true" });
    await page.goto(server.url);
    await expect(page.getByRole("article")).toHaveCount(3);
    await expect(page.getByText("Sign-in is turned off.")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Sign out" })).toHaveCount(0);
    await page.getByRole("link", { name: "Settings" }).click();
    await expect(page.getByText("Sign-in is turned off.")).toBeVisible();
    await expectAccessible(page, "sign-in turned off");
  } finally {
    await server.cleanUp();
  }
});

test("the read offset help uses AccurateRip's name for the maker", async ({ signedIn: page }) => {
  const [drive] = await page.evaluate(() => fetch("/api/drives").then((reply) => reply.json()));
  const models = [
    ["HL-DT-ST", "BD-RE BP60NB10", "LG Electronics"],
    ["MATSHITA", "BD-RE UJ240AF", "Panasonic"],
    ["JLMS", "DVD-ROM LTD-165H", "Lite-ON"],
    ["ASUS", "DRW-24B1ST", null],
  ] as const;
  const drives = models.map(([vendor, model], i) => ({ ...drive, id: `made-up-${i}`, vendor, model }));
  await page.route("**/api/events", (route) =>
    route.fulfill({
      contentType: "text/event-stream",
      body: `event: update\ndata: ${JSON.stringify({ drives, failed_rips: [], pending_rips: [] })}\n\n`,
    }),
  );
  await page.reload();
  for (const [vendor, model, maker] of models) {
    await page.getByRole("button", { name: `Set up for ${vendor} ${model}` }).click();
    const dialog = page.getByRole("dialog");
    const listed = dialog.getByText(`Find your drive, listed under ${maker}, on AccurateRip's list`);
    await expect(listed).toHaveCount(maker ? 1 : 0);
    if (!maker) await expect(dialog.getByText("Find your drive on")).toBeVisible();
    // The rest is only a press away.
    const more = dialog.getByText(`Search the list for ${model}`);
    await expect(more).toBeHidden();
    await dialog.getByRole("button", { name: "About read offset" }).press("Enter");
    await expect(more).toBeVisible();
    await expectAccessible(page, "about the read offset");
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
  }
});

test("setting up a drive leads to analyzing it with a CD", async ({ signedIn: page, server }) => {
  // Even with automatic ripping, this CD is for the analysis.
  await page.request.put(`${server.url}/api/settings/ripping`, { data: { automatic: true } });
  await page.getByRole("button", { name: "Set up for SIMULAT BD-RE SLIM 10" }).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Read offset").fill("+6");
  await dialog.getByLabel("Name (optional)").fill("Top drive");
  await dialog.getByRole("button", { name: "Save and continue" }).click();
  await expect(dialog.getByRole("heading", { name: "Analyze Top drive" })).toBeVisible();
  await expect(dialog.getByText("a relatively popular CD that has a good chance")).toBeVisible();
  await expect(dialog.getByText("Waiting for a CD.")).toBeVisible();
  await dialog.getByRole("button", { name: "Analyze drive" }).click({ force: true });
  await expect(dialog.getByText("Insert an audio CD first.")).toBeVisible();
  await expectAccessible(page, "waiting for a CD");

  await page.request.post(`${server.url}/api/simulation/SIM0000/one_match`);
  await expect(dialog.getByText("A CD is in.")).toBeVisible();
  await dialog.getByRole("button", { name: "Analyze drive" }).click();
  await expect(dialog.getByText("whipper can defeat this drive's audio cache.")).toBeVisible();
  await expectAccessible(page, "analyzed");
  await dialog.getByRole("button", { name: "Done" }).click();
  await expect(card(page, "Top drive").getByText("Disc ready")).toBeVisible();

  // Its settings keep the answer, and can ask again.
  await page.getByRole("button", { name: "Drive settings for Top drive" }).click();
  await expect(dialog.getByText("whipper can defeat it")).toBeVisible();
  await expectAccessible(page, "settings of an analyzed drive");
  await page.request.post(`${server.url}/api/simulation/SIM0000/scratched`);
  await dialog.getByRole("button", { name: "Save and analyze drive" }).click();
  await expect(dialog.getByText("A CD is in.")).toBeVisible();
  await dialog.getByRole("button", { name: "Analyze drive" }).click();
  await expect(dialog.getByText("The analysis didn't finish.")).toBeVisible();
});

test.describe("a long analysis", () => {
  test("goes on without its window, and can be canceled", async ({ page }) => {
    const slow = new Server();
    try {
      await slow.start({ GWHIPPER_SIMULATED_TRACK_MS: "8000", GWHIPPER_DISABLE_LOGIN: "true" });
      const drives = await (await page.request.get(`${slow.url}/api/drives`)).json();
      const saved = { name: "Top drive", location: "", type: null, read_offset: 6 };
      await page.request.put(`${slow.url}/api/drives/${drives[0].id}`, { data: saved });
      await page.request.post(`${slow.url}/api/simulation/SIM0000/one_match`);
      await page.goto(slow.url);
      await page.getByRole("button", { name: "Drive settings for Top drive" }).click();
      const dialog = page.getByRole("dialog");
      await dialog.getByRole("button", { name: "Save and analyze drive" }).click();
      await dialog.getByRole("button", { name: "Analyze drive" }).click();
      await expect(dialog.getByRole("heading", { name: "Analyzing Top drive" })).toBeVisible();
      await expectAccessible(page, "analyzing");
      await dialog.getByRole("button", { name: "Close this window" }).click();
      const top = card(page, "Top drive");
      await expect(top.getByText("Analyzing drive")).toBeVisible();
      await expect(top.getByRole("button", { name: /^(Rip|Eject)/ })).toHaveCount(0);
      await expectAccessible(page, "a card during an analysis");
      await top.getByRole("button", { name: "Analyzing drive for Top drive" }).click();
      await dialog.getByRole("button", { name: "Cancel analysis" }).click();
      await expect(dialog.getByText("The analysis didn't finish.")).toBeVisible();
      await dialog.getByRole("button", { name: "Do this later" }).click();
      await expect(top.getByRole("button", { name: "Rip for Top drive" })).toBeVisible();
    } finally {
      await slow.cleanUp();
    }
  });
});
