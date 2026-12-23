import type { Page } from "@playwright/test";
import { readList } from "../src/titles";
import { expect, expectAccessible, type Server, test } from "./fixtures";

const card = (page: Page) => page.getByRole("article", { name: "Drive 1" });
const onCard = (page: Page, name: string) =>
  card(page).getByRole("button", { name: `${name} for Drive 1` });
const dialogOf = (page: Page) => page.getByRole("dialog");
const pretend = async (page: Page, server: Server, action: string) =>
  expect(
    (await page.request.post(`${server.url}/api/simulation/SIM0000/${action}`)).status(),
  ).toBe(204);

/** A drive with a CD that MusicBrainz doesn't recognize. */
async function insertUnknown(page: Page, server: Server) {
  const [drive] = await (await page.request.get(`${server.url}/api/drives`)).json();
  const data = { name: "Drive 1", location: "", type: null, read_offset: 6 };
  await page.request.put(`${server.url}/api/drives/${drive.id}`, { data });
  await pretend(page, server, "unknown");
  await expect(card(page).getByText("No release matches")).toBeVisible();
}

async function enter(page: Page) {
  await onCard(page, "Enter details").click();
  await dialogOf(page).getByLabel("Album").fill("Kitchen Tapes");
  await dialogOf(page).getByLabel("Artist", { exact: true }).fill("The Low Tides");
}

const rip = (page: Page) =>
  dialogOf(page).getByRole("button", { name: "Rip", exact: true }).click();
const finished = (page: Page) =>
  expect(card(page).getByText("Rip finished")).toBeVisible({ timeout: 20_000 });

test("finding the release, by keyboard only", async ({ signedIn: page, server }) => {
  await insertUnknown(page, server);
  await onCard(page, "Find release").focus();
  await page.keyboard.press("Enter");
  const dialog = dialogOf(page);
  await dialog.getByRole("button", { name: "Search" }).focus();
  await page.keyboard.press("Enter");
  await expect(dialog.getByText("Enter the barcode, or the artist or album.")).toBeVisible();
  await expect(dialog.getByLabel("Barcode")).toBeFocused();
  await expectAccessible(page, "nothing to search for");

  await dialog.getByLabel("Artist").fill("nobody");
  await page.keyboard.press("Enter");
  await expect(dialog.getByRole("heading", { name: "No releases found" })).toBeVisible();
  await expectAccessible(page, "nothing found");
  await dialog.getByLabel("Artist").fill("low tides");
  await dialog.getByLabel("Album").fill("kitchen");
  await page.keyboard.press("Enter");
  await expect(dialog.getByRole("radio")).toHaveCount(2);
  await expect(dialog.getByRole("radio").nth(1)).toBeDisabled();
  await expect(dialog.getByRole("button").last()).toHaveText("Cancel");
  await expect(dialog.getByText("10. Your CD has 7, so this isn't it")).toBeVisible();
  await dialog.getByRole("button", { name: "Choose a release first" }).focus();
  await page.keyboard.press("Enter");
  await expect(dialog.getByText("Choose a release first.")).toBeVisible();
  await expectAccessible(page, "nothing chosen");
  await dialog.getByRole("radio").first().focus();
  await page.keyboard.press("Space");

  // Looking at the options doesn't lose the search.
  await dialog.getByRole("button", { name: "Rip options" }).click();
  await expect(dialog.getByText("Kitchen Tapes")).toBeVisible();
  await dialog.getByRole("button", { name: "Back to releases" }).click();
  await expect(dialog.getByRole("radio").first()).toBeChecked();
  await dialog.getByRole("button", { name: "Rip this release" }).focus();
  await page.keyboard.press("Enter");
  await finished(page);
  await expect(card(page).getByText("All 7 tracks accurate")).toBeVisible();
  await page.getByRole("link", { name: "Pending" }).click();
  await expect(page.getByText(/None right now/)).toBeVisible();
  await expectAccessible(page, "nothing pending");
});

test("adding the disc to MusicBrainz, then checking again", async ({ signedIn: page, server }) => {
  await insertUnknown(page, server);
  await onCard(page, "Find release").click();
  const dialog = dialogOf(page);
  await dialog.getByRole("button", { name: "Add to MusicBrainz" }).click();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toHaveCount(0);
  await onCard(page, "Find release").click();
  await dialog.getByRole("button", { name: "Add to MusicBrainz" }).click();
  const link = dialog.getByRole("link", { name: /Open MusicBrainz/ });
  await expect(link).toHaveAttribute("href", /^https:\/\/musicbrainz\.org\//);
  await expect(link).toHaveAttribute("target", "_blank");
  await dialog.getByRole("button", { name: "Check again" }).click();
  await expect(dialog.getByText(/still doesn't know this disc/)).toBeVisible();
  await expectAccessible(page, "add to MusicBrainz");
  await pretend(page, server, "add-to-musicbrainz");
  await dialog.getByRole("button", { name: "Check again" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(card(page).getByText("Kitchen Tapes")).toBeVisible();
  await expect(onCard(page, "Rip")).toBeVisible();
});

test("typing the details, then the titles under Pending", async ({ signedIn: page, server }) => {
  await insertUnknown(page, server);
  const before = await card(page).boundingBox();
  await onCard(page, "Enter details").click();
  const dialog = dialogOf(page);
  await dialog.getByLabel("Year").fill("90");
  await dialog.getByLabel("Disc number").fill("3");
  await rip(page);
  await expect(dialog.getByText("Enter the name of the album.")).toBeVisible();
  await expect(dialog.getByText("Disc 3 of 1 isn't possible.")).toBeVisible();
  await expect(dialog.getByLabel("Album")).toBeFocused();
  await expectAccessible(page, "missing details");
  await dialog.getByLabel("Album").fill("Kitchen Tapes");
  await dialog.getByLabel("Artist", { exact: true }).fill("The Low Tides");
  await dialog.getByLabel("Year").fill("2009");
  await dialog.getByLabel("Disc number").fill("1");
  // Enter goes on to the next title instead of starting the rip.
  await dialog.getByLabel("Title of track 1", { exact: true }).fill("Salt Road");
  await page.keyboard.press("Enter");
  await expect(dialog.getByLabel("Title of track 2")).toBeFocused();
  await dialog.getByRole("button", { name: "Rip options" }).click();
  await dialog.getByRole("button", { name: "Back to details" }).click();
  await expect(dialog.getByLabel("Title of track 1", { exact: true })).toHaveValue("Salt Road");
  await rip(page);
  await finished(page);
  await expect(card(page).getByText("Needs track titles")).toBeVisible();
  expect(await card(page).boundingBox()).toEqual(before);
  await expectAccessible(page, "needs track titles");
  await onCard(page, "Show tracks").click();
  await expect(dialog.getByText(/It waits under Pending/)).toBeVisible();
  await dialog.getByRole("button", { name: "Play 2. Unknown Track 2" }).click();
  await expect(dialog.getByRole("button", { name: "Pause 2. Unknown Track 2" })).toBeVisible();
  await page.keyboard.press("Escape");

  await page.getByRole("link", { name: "Pending" }).click();
  await expect(page.getByText("1 of 7 titles entered")).toBeVisible();
  await expect(page.getByText(/Ripped today in Drive 1/)).toBeVisible();
  await expectAccessible(page, "pending");
  await page.getByRole("button", { name: /^Add track titles/ }).click();
  await expect(dialog.getByLabel("Title of track 2")).toBeFocused();
  await dialog.getByRole("button", { name: "Paste a list" }).click();
  const list = dialog.getByLabel("List of titles");
  const lines = (count: number) =>
    Array.from({ length: count }, (_, n) => `${n + 1}. Song ${n + 1}`).join("\n");
  await list.fill(lines(8));
  await dialog.getByRole("button", { name: "Use these titles" }).click();
  await expect(dialog.getByText("This list has 8 lines, but the disc has 7 tracks.")).toBeVisible();
  await expectAccessible(page, "a list that is too long");
  await list.fill(lines(7));
  await dialog.getByRole("button", { name: "Use these titles" }).click();
  await expect(dialog.getByLabel("Title of track 7")).toHaveValue("Song 7");
  await expectAccessible(page, "every title");
  await dialog.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Kitchen Tapes is now in your library.")).toBeVisible();
  await expect(page.getByText(/None right now/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Pending" })).toBeFocused();
  await page.getByRole("link", { name: "Drives" }).click();
  await expect(card(page).getByText("All 7 tracks accurate")).toBeVisible();
});

test("moving to the library anyway, and deleting", async ({ signedIn: page, server }) => {
  await insertUnknown(page, server);
  await enter(page);
  const dialog = dialogOf(page);
  await dialog.getByLabel("Each track has its own artist").check();
  await expect(dialog.getByLabel("Artist", { exact: true })).toHaveCount(0);
  await dialog.getByLabel("Artist of track 1", { exact: true }).fill("Sable & Finch");
  await expectAccessible(page, "a compilation");
  await rip(page);
  await finished(page);
  await page.getByRole("link", { name: "Pending" }).click();
  await expect(page.getByText("Various Artists")).toBeVisible();
  await page.getByRole("button", { name: /^Move to library anyway/ }).click();
  await expect(dialog.getByText("gwhipper can't change the album after that.")).toBeVisible();
  await expect(dialog.getByText(/“Unknown Track 1”/)).toBeVisible();
  await expectAccessible(page, "move anyway");
  // The list can change before the answer arrives. The focus must survive that, too.
  await page.route("**/to-library", async (route) => {
    const reply = await route.fetch();
    await expect(page.getByText(/None right now/)).toBeVisible();
    await route.fulfill({ response: reply });
  });
  await dialog.getByRole("button", { name: "Move to library" }).click();
  await expect(page.getByText("Kitchen Tapes is now in your library.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Pending" })).toBeFocused();

  // The same CD again. gwhipper only now knows what it is called.
  await page.getByRole("link", { name: "Drives" }).click();
  await pretend(page, server, "insert-again");
  await enter(page);
  await rip(page);
  await expect(dialog.getByText("You may already have this.")).toBeVisible();
  await expectAccessible(page, "may already have it");
  await dialog.getByRole("button", { name: "Rip anyway" }).click();
  await finished(page);
  await page.getByRole("link", { name: "Pending" }).click();
  await page.getByRole("button", { name: /^Delete/ }).click();
  await expect(dialog.getByText(/This deletes every file/)).toBeVisible();
  await dialog.getByRole("button", { name: "Delete files" }).click();
  await expect(page.getByText(/None right now/)).toBeVisible();
});

test("titles can be added during the rip", async ({ page, server }) => {
  await server.stop();
  await server.start({ GWHIPPER_SIMULATED_TRACK_MS: "1500", GWHIPPER_DISABLE_LOGIN: "true" });
  await page.goto(server.url);
  await insertUnknown(page, server);
  await enter(page);
  await rip(page);
  await expect(card(page).getByText(/Ripping track/)).toBeVisible({ timeout: 30_000 });
  await onCard(page, "Add track titles").click();
  const dialog = dialogOf(page);
  for (let n = 1; n <= 7; n++) {
    await dialog.getByLabel(`Title of track ${n}`, { exact: true }).fill(`Song ${n}`);
  }
  await dialog.getByRole("button", { name: "Save" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(onCard(page, "Add track titles")).toHaveCount(0);
  await finished(page);
  await expect(card(page).getByText("All 7 tracks accurate")).toBeVisible();
});

test("only numbers that count the tracks are removed from a list", () => {
  expect(readList("1. One\n\n 2) Two\r\n03 - Three\n4 Four")).toEqual(["One", "Two", "Three", "Four"]);
  expect(readList("99 Luftballons\n1979\n7 Seconds")).toEqual(["99 Luftballons", "1979", "7 Seconds"]);
  expect(readList("1\n2")).toEqual(["1", "2"]);
  expect(readList(" \n")).toEqual([]);
});
