import type { Page } from "@playwright/test";
import { expect, expectAccessible, type Server, test } from "./fixtures";

const card = (page: Page) => page.getByRole("article", { name: "Drive 1" });
const onCard = (page: Page, name: string) =>
  card(page).getByRole("button", { name: `${name} for Drive 1` });
const pretend = async (page: Page, server: Server, action: string) =>
  expect(
    (await page.request.post(`${server.url}/api/simulation/SIM0000/${action}`)).status(),
  ).toBe(204);

async function setUp(page: Page, server: Server) {
  const [drive] = await (await page.request.get(`${server.url}/api/drives`)).json();
  const data = { name: "Drive 1", location: "", type: null, read_offset: 6 };
  await page.request.put(`${server.url}/api/drives/${drive.id}`, { data });
}

async function turnOn(page: Page, country = "", pick = false) {
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByRole("checkbox", { name: "Rip automatically" }).check();
  await page.getByRole("combobox", { name: "Preferred country" }).selectOption(country);
  await page.getByRole("checkbox", { name: "Let gwhipper choose the release" }).setChecked(pick);
  await expect(page.getByText("Saved.").first()).toBeVisible();
}
const toDrives = (page: Page) => page.getByRole("link", { name: "Drives" }).click();
const finished = (page: Page) =>
  expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 20_000 });

test("ripping starts when a CD is put in", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await turnOn(page, "US", true);
  await expect(page.getByText("gwhipper can choose the wrong release")).toBeVisible();
  await expect(page.getByText("No alert service is set up.")).toBeVisible();
  await page.getByText("How gwhipper chooses").click();
  await expectAccessible(page, "automatic ripping settings");
  // They are still there after a reload.
  await page.reload();
  await expect(page.getByRole("checkbox", { name: "Rip automatically" })).toBeChecked();
  await expect(page.getByRole("combobox", { name: "Preferred country" })).toHaveValue("US");
  const options = page.getByRole("combobox", { name: "Preferred country" }).locator("option");
  const names = await options.allTextContents();
  expect(names.slice(0, 7)).toEqual([
    "No preference", "United States", "United Kingdom", "Canada", "Germany", "Japan", "Afghanistan",
  ]);
  await expect(options.nth(5).locator("+ hr")).toHaveCount(1);
  expect(new Set(names).size).toBe(names.length);

  await toDrives(page);
  await expect(card(page).getByText("Insert an audio CD to rip it automatically.")).toBeVisible();
  await pretend(page, server, "several");
  await finished(page);
  await onCard(page, "Show tracks").click();
  await expect(
    page.getByText("Release chosen automatically, by country: United States."),
  ).toBeVisible();
  await expectAccessible(page, "tracks of an automatic rip");
});

test("the only match is from another country", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await turnOn(page, "US");
  await toDrives(page);
  await expect(card(page)).toBeVisible();
  const before = await card(page).boundingBox();
  await pretend(page, server, "one_match");
  await expect(card(page).getByText("Check the release")).toBeVisible();
  await expect(card(page).getByText("Released in Germany")).toBeVisible();
  expect(await card(page).boundingBox()).toEqual(before);
  await expectAccessible(page, "a release to check");
  await onCard(page, "Check release").focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("radio")).toBeChecked();
  await expect(dialog.getByText("isn't from your preferred country")).toBeVisible();
  await expectAccessible(page, "checking a release");
  // One press is enough.
  await dialog.getByRole("button", { name: "Rip this release" }).focus();
  await page.keyboard.press("Enter");
  await finished(page);
});

test("the barcode on the disc, without automatic ripping", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await pretend(page, server, "other_barcode");
  await expect(card(page).getByText("Barcode differs from the CD")).toBeVisible();
  await onCard(page, "Check release").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("0012345678905")).toBeVisible();
  await expect(dialog.getByText("Not this one?")).toBeVisible();
  await expectAccessible(page, "another barcode");
  await page.keyboard.press("Escape");

  // The barcode can belong to another release, so people choose.
  await pretend(page, server, "same_barcode");
  await expect(card(page).getByText("Which release?")).toBeVisible();
  await onCard(page, "Choose release").click();
  await expect(dialog.getByRole("radio", { checked: true })).toHaveCount(0);
  await expect(dialog.getByText("some CDs carry another release's barcode")).toBeVisible();
  await page.keyboard.press("Escape");

  // If gwhipper may, it picks one of three. People can still choose another.
  const { ripping } = await (await page.request.get(`${server.url}/api/settings`)).json();
  await page.request.put(`${server.url}/api/settings/ripping`, {
    data: { ...ripping, pick_release: true },
  });
  await pretend(page, server, "same_barcode");
  await expect(card(page).getByText("Disc ready")).toBeVisible();
  await expect(onCard(page, "Rip")).toBeVisible();
  await onCard(page, "Rip options").click();
  await dialog.getByRole("button", { name: "Choose another release" }).click();
  await expect(dialog.getByRole("radio")).toHaveCount(3);
  await expect(dialog.getByRole("radio").first()).toBeChecked();
  await expect(dialog.getByText("Same as your CD")).toHaveCount(1);
  await expect(dialog.getByRole("button").last()).toHaveText("Cancel");
  await expectAccessible(page, "one release with the same barcode");
  await dialog.getByRole("radio").nth(1).check();
  await dialog.getByRole("button", { name: "Rip this release" }).click();
  await finished(page);
});

test("the album has other releases", async ({ signedIn: page, server }) => {
  await setUp(page, server);
  await turnOn(page);
  const anyway = page.getByRole("checkbox", { name: "Let gwhipper choose the release" });
  await expect(anyway).not.toBeChecked();
  await toDrives(page);
  await pretend(page, server, "other_releases");
  await expect(card(page).getByText("Check the release")).toBeVisible();
  await expect(card(page).getByText("The album has other releases")).toBeVisible();
  await expect(onCard(page, "Choose another release")).toHaveCount(0);
  await expectAccessible(page, "an album with other releases");
  await onCard(page, "Check release").click();
  const dialog = page.getByRole("dialog", { name: "Check the release in Drive 1" });
  await expect(dialog.getByRole("radio")).toHaveCount(3);
  await expect(dialog.getByRole("radio").first()).toBeChecked();
  await page.keyboard.press("Escape");

  await page.getByRole("link", { name: "Settings" }).click();
  await anyway.check();
  await expect(page.getByText("Saved.").first()).toBeVisible();
  await page.reload();
  await expect(anyway).toBeChecked();
  await toDrives(page);
  await expect(card(page)).toBeVisible();
  await pretend(page, server, "insert-again");
  await finished(page);
});
