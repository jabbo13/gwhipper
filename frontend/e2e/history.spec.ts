import type { Page } from "@playwright/test";
import { expect, expectAccessible, type Server, test } from "./fixtures";

type Told = { id: string; rip: { state: string } | null; disc: { lookup: string } | null };

/** Rips one simulated disc through the server, and waits for its end. */
async function rip(page: Page, server: Server, kind: string, state = "finished", body = {}) {
  const get = async () =>
    (await (await page.request.get(`${server.url}/api/drives`)).json())[0] as Told;
  const { id } = await get();
  await page.request.put(`${server.url}/api/drives/${id}`, {
    data: { name: "Drive 1", location: "", type: null, read_offset: 6 },
  });
  await page.request.post(`${server.url}/api/simulation/SIM0000/${kind}`);
  const lookup = async () => (await get()).disc?.lookup ?? "looking";
  await expect.poll(lookup).not.toBe("looking");
  const data = { already_have: true, ...body };
  const started = await page.request.post(`${server.url}/api/drives/${id}/rip`, { data });
  expect(started.status()).toBe(204);
  await expect.poll(async () => (await get()).rip?.state, { timeout: 20_000 }).toBe(state);
}
const open = (page: Page) => page.getByRole("link", { name: "History" }).click();
const rows = (page: Page) => page.locator(".history > li");

test("looking up what was ripped", async ({ signedIn: page, server }) => {
  await open(page);
  await expect(page.getByText("None yet. Rips are listed here once they end.")).toBeVisible();
  await expectAccessible(page, "an empty history");

  await rip(page, server, "one_match");
  // It appears by itself.
  await expect(rows(page)).toHaveCount(1);
  await rip(page, server, "scratched", "failed");
  await expect(rows(page)).toHaveCount(2);
  await expect(rows(page).first().getByText("Failed", { exact: true })).toBeVisible();
  await expect(rows(page).first().getByRole("link", { name: "See it in Failed rips" })).toBeVisible();
  await expect(rows(page).nth(1).getByText("Finished", { exact: true })).toBeVisible();
  await expectAccessible(page, "the history");
  const width = () => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  expect(await width()).toBe(0);

  await page.getByRole("combobox", { name: "Result" }).selectOption("Finished");
  await expect(page.getByText("1 rip matches")).toBeVisible();
  await page.getByRole("textbox", { name: "Search by album or artist" }).fill("nothing like this");
  await expect(page.getByText("No rips match")).toBeVisible();
  await expectAccessible(page, "a search without matches");
  await page.getByRole("button", { name: "Clear search" }).click();
  await expect(page.getByText("2 rips", { exact: true })).toBeVisible();
  await expect(page.getByRole("textbox")).toBeFocused();
});

test("opening and removing a rip", async ({ signedIn: page, server, context }) => {
  await rip(page, server, "one_match");
  await rip(page, server, "scratched", "failed");
  await open(page);
  await rows(page).nth(1).getByRole("button", { name: "Details" }).focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Drive 1", { exact: true })).toBeVisible();
  await expect(dialog.getByText("It took 1 minute.")).toBeVisible();
  await expect(dialog.getByRole("button", { name: /^Play 1\./ })).toBeVisible();
  await dialog.getByText("whipper's log").click();
  await expect(dialog.getByText("Log created by: a pretend whipper")).toBeVisible();
  await expectAccessible(page, "a rip in the history");
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await dialog.getByRole("button", { name: "Copy the log" }).click();
  await expect(dialog.getByText("Copied.")).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain("Tracks:");
  // Most people at home have no https address, where browsers refuse the usual way.
  await page.evaluate(() => Object.defineProperty(navigator, "clipboard", { value: undefined }));
  await dialog.getByRole("button", { name: "Copy the log" }).click();
  await expect(dialog.getByText("Copied.")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(rows(page).nth(1).getByRole("button", { name: "Details" })).toBeFocused();

  // One that still needs a decision can't be removed.
  await rows(page).first().getByRole("button", { name: "Details" }).click();
  await expect(dialog.getByText("Drive 1", { exact: true })).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Remove from history" })).toHaveCount(0);
  await page.keyboard.press("Escape");

  await rows(page).nth(1).getByRole("button", { name: "Details" }).click();
  await dialog.getByRole("button", { name: "Remove from history" }).click();
  await expect(dialog.getByText("Your music stays.")).toBeVisible();
  await expectAccessible(page, "removing a rip");
  await dialog.getByRole("button", { name: "Remove from history" }).click();
  await expect(page.getByText(/was removed from the history/)).toBeVisible();
  await expect(rows(page)).toHaveCount(1);
  await expect(page.getByRole("heading", { name: "History" })).toBeFocused();
});

test("clearing the history keeps what needs a decision", async ({ signedIn: page, server }) => {
  await rip(page, server, "one_match");
  await rip(page, server, "scratched", "failed");
  await open(page);
  await page.getByRole("button", { name: "Clear history" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("the records of 1 rip and")).toBeVisible();
  await expect(dialog.getByText("1 rip stays, because it still waits")).toBeVisible();
  await expectAccessible(page, "clearing the history");
  await dialog.getByRole("button", { name: "Clear history" }).click();
  await expect(page.getByText("The history was cleared.")).toBeVisible();
  await expect(rows(page)).toHaveCount(1);
  await expect(page.getByRole("button", { name: "Clear history" })).toHaveCount(0);
});

test("a long history comes in parts", async ({ signedIn: page, server }) => {
  await rip(page, server, "one_match");
  const [one] = (await (await page.request.get(`${server.url}/api/history`)).json()).rips;
  await page.route("**/api/history?*", (route) => {
    const limit = Number(new URL(route.request().url()).searchParams.get("limit"));
    const rips = Array.from({ length: 70 }, (_, n) => ({ ...one, id: 70 - n, title: `Album ${n + 1}` }));
    return route.fulfill({
      json: { rips: rips.slice(0, limit), matching: 70, removable: 70, waiting: 0 },
    });
  });
  await open(page);
  await expect(page.getByText("70 rips", { exact: true })).toBeVisible();
  await expect(rows(page)).toHaveCount(50);
  await page.getByRole("button", { name: "Show more" }).focus();
  await page.keyboard.press("Enter");
  await expect(rows(page)).toHaveCount(70);
  // Keyboards and screen readers go on where the new ones begin.
  await expect(page.getByRole("button", { name: "Details (Album 51)" })).toBeFocused();
  await expect(page.getByRole("button", { name: "Show more" })).toHaveCount(0);
});

test("the menu fits on the narrowest phones", async ({ signedIn: page }) => {
  for (const width of [320, 360, 390, 540, 560]) {
    await page.setViewportSize({ width, height: 640 });
    for (const item of [
      ...(await page.getByRole("navigation").getByRole("link").all()),
      page.getByRole("button", { name: "Sign out" }),
    ]) {
      const box = await item.boundingBox();
      expect(box && box.x >= 0 && box.x + box.width <= width, `${width} pixels`).toBe(true);
      expect(box!.y, `${width} pixels, on one line`).toBeLessThan(20);
    }
  }
});
