import type { Page } from "@playwright/test";
import { expect, expectAccessible, Server, test } from "./fixtures";

/** Puts drives in every state, over the same address the page uses. */
async function prepare(page: Page, url: string): Promise<void> {
  const drives = await (await page.request.get(`${url}/api/drives`)).json();
  for (const [n, action] of ["one_match", "insert-data", "open"].entries()) {
    await page.request.post(`${url}/api/simulation/SIM000${n}/${action}`);
    if (n === 2) break;
    const settings = { name: `Drive ${n + 1}`, location: "", type: null, read_offset: 6 };
    await page.request.put(`${url}/api/drives/${drives[n].id}`, { data: settings });
  }
}

const places = (page: Page) =>
  page.getByRole("article").evaluateAll((cards) =>
    cards.map((card) => {
      const { x, y, width, height } = card.getBoundingClientRect();
      return [card.id, x, Math.round(y + window.scrollY), width, height].join(" ");
    }),
  );

test("a card moves only when its drive is first set up", async ({
  signedIn: page,
  server,
}) => {
  const untouched = await places(page);
  await page.getByRole("button", { name: /^Set up/ }).last().click();
  await page.getByLabel("Read offset").fill("+6");
  await page.getByRole("button", { name: "Save and continue" }).click();
  await page.getByRole("button", { name: "Do this later" }).click();
  // The others may be left for later, so they aren't highlighted or counted.
  await expect(page.getByText("Nothing needs you right now")).toBeVisible();
  await expect(page.getByText("3 drives connected, 2 not set up")).toBeVisible();

  // Drives that are set up come first. The page follows the card there.
  const saved = page.getByRole("article").first();
  const edit = saved.getByRole("button", { name: "Drive settings for SIMULAT DVD-RW TOWER 24" });
  await expect(saved).toBeFocused();
  await expect(edit).toBeInViewport();
  const before = await places(page);
  const spots = (cards: string[]) => cards.map((card) => card.slice(card.indexOf(" ")));
  expect(spots(before)).toEqual(spots(untouched));

  await edit.click();
  await page.getByLabel("Name (optional)").fill("Tower");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(saved.getByRole("heading", { name: "Tower" })).toBeVisible();
  expect(await places(page), "saved again").toEqual(before);

  for (const [action, words] of [
    ["one_match", "Disc ready"],
    ["insert-data", "Not an audio CD"],
    ["open", "Tray open"],
    ["unplug", "Not connected"],
  ] as const) {
    await page.request.post(`${server.url}/api/simulation/SIM0002/${action}`);
    await expect(saved.getByText(words, { exact: true })).toBeVisible();
    expect(await places(page), words).toEqual(before);
  }

  await server.stop();
  await expect(page.getByText("Connection lost. Reconnecting…")).toBeVisible();
  expect(await places(page), "connection lost").toEqual(before);
});

test("no state makes a card bigger, and every state is accessible", async ({
  signedIn: page,
  server,
}) => {
  await prepare(page, server.url);
  const drives = await (await page.request.get(`${server.url}/api/drives`)).json();
  let state = "no_disc";
  // Simulated drives can always be opened, so these states are made up.
  await page.route("**/api/events", (route) => {
    const shown = drives.map((drive: object) => ({ ...drive, state }));
    const body = `retry: 60000\nevent: update\ndata: ${JSON.stringify({ drives: shown, failed_rips: [] })}\n\n`;
    return route.fulfill({ contentType: "text/event-stream", body });
  });
  await page.reload();
  await expect(page.getByText("No disc")).toHaveCount(3);
  const before = await places(page);
  for (const [next, words] of [
    ["cant_open", "Can't open"],
    ["reading", "Reading disc"],
    ["not_audio", "Not an audio CD"],
    ["not_connected", "Not connected"],
  ] as const) {
    state = next;
    await page.reload();
    await expect(page.getByText(words, { exact: true })).toHaveCount(3);
    expect(await places(page), words).toEqual(before);
    await expectAccessible(page, words);
  }
});

test("long names never widen a card or the page", async ({ signedIn: page, server }) => {
  const drives = await (await page.request.get(`${server.url}/api/drives`)).json();
  const title = "The Complete Recordings of a Remarkably Longwinded Orchestra, Volume 12";
  const tracks = Array.from({ length: 99 }, (_, n) => {
    return { number: n + 1, title, artist: title, seconds: 45, state: n % 3 ? "ripped" : "failed" };
  });
  const rip = {
    id: 1, disc_id: "x", release_id: null, title, artist: title, drive_name: "One", tracks,
    options: { max_retries: 5, keep_going: false, eject: "success", cover_art: "complete" },
    reason: "tracks_unreadable", messages: [], has_files: true, disc_in: drives[0].id,
    current_track: null, attempt: 1, minutes_left: null,
  };
  const states = ["failed", "ripping", "finished"];
  const shown = drives.map((drive: object, n: number) => {
    return { ...drive, needs_setup: false, state: "disc_ready", rip: { ...rip, state: states[n] } };
  });
  let sent = { drives, failed_rips: [] as object[] };
  await page.route("**/api/events", (route) => {
    const body = `retry: 60000\nevent: update\ndata: ${JSON.stringify(sent)}\n\n`;
    return route.fulfill({ contentType: "text/event-stream", body });
  });
  await page.reload();
  await expect(page.getByText("Needs setup")).toHaveCount(3);
  const before = await places(page);
  sent = { drives: shown, failed_rips: [{ ...rip, state: "failed" }] };
  await page.reload();
  await expect(page.getByText("Rip failed")).toBeVisible();
  expect(await places(page)).toEqual(before);
  await expectAccessible(page, "long names");
  const outside = await page.getByRole("article").evaluateAll((cards) =>
    cards.flatMap((card) =>
      [...card.querySelectorAll("p, button")]
        .filter((e) => e.getBoundingClientRect().right > card.getBoundingClientRect().right)
        .map((e) => e.textContent),
    ),
  );
  expect(outside).toEqual([]);
  await page.getByRole("link", { name: "Failed rips" }).click();
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await expectAccessible(page, "long names in failed rips");
});

test("people choose how many drives are side by side", async ({ page }) => {
  const server = new Server();
  try {
    await server.start({ GWHIPPER_SIMULATED_DRIVES: "8", GWHIPPER_DISABLE_LOGIN: "true" });
    await page.goto(`${server.url}/#/settings/dashboard`);
    await page.getByRole("radio", { name: "3", exact: true }).check();
    await expect(page.getByText("Saved.", { exact: true })).toBeVisible();
    await expectAccessible(page, "columns");
    await page.getByRole("link", { name: "Drives" }).click();
    const across = () =>
      page.getByRole("article").evaluateAll((cards) => new Set(cards.map((c) => c.getBoundingClientRect().x)).size);
    const phone = (page.viewportSize()?.width ?? 0) < 500;
    await expect(page.getByRole("article")).toHaveCount(8);
    for (const columns of [3, 1, 2, 4, 6]) {
      await page.request.put(`${server.url}/api/settings/dashboard`, { data: { columns } });
      if (!phone) await page.setViewportSize({ width: 1920, height: 1080 });
      await page.reload();
      await expect(page.getByRole("article")).toHaveCount(8);
      expect(await across(), `${columns} columns`).toBe(phone ? 1 : columns);
      await expectAccessible(page, `${columns} columns`);
    }
    // Six don't fit here, so there are fewer. None is too narrow.
    if (!phone) {
      await page.setViewportSize({ width: 1280, height: 800 });
      expect(await across()).toBe(4);
    }
  } finally {
    await server.cleanUp();
  }
});

test("identical drives are told apart in words", async ({ signedIn: page }) => {
  for (const serial of ["SIM0000", "SIM0001"]) {
    const name = `SIMULAT BD-RE SLIM 10 (${serial})`;
    await expect(page.getByRole("article", { name })).toHaveCount(1);
    await page.getByRole("button", { name: `Set up for ${name}` }).click();
    await expect(page.getByRole("heading", { name: `Set up ${name}` })).toBeVisible();
    await page.keyboard.press("Escape");
  }
});

test("the summary leads to the drive that needs someone", async ({ signedIn: page, server }) => {
  await prepare(page, server.url);
  const drives = await (await page.request.get(`${server.url}/api/drives`)).json();
  const save = (name: string) =>
    page.request.put(`${server.url}/api/drives/${drives[2].id}`, {
      data: { name, location: "", type: null, read_offset: 6 },
    });
  await save("");
  await page.request.post(`${server.url}/api/simulation/SIM0002/insert-data`);
  await expect(page.getByText("2 drives need you")).toBeVisible();
  // One of them has no name of its own, so the names aren't listed.
  // Only for keyboards and screen readers, so it appears once it has the focus.
  await page.getByRole("button", { name: "Show the first one" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("article", { name: "Drive 2" })).toBeFocused();

  const long = "A drive with a really rather long name that keeps on going";
  await save(long);
  await expect(page.getByRole("button", { name: long, exact: true })).toBeVisible();
  const link = page.getByRole("button", { name: "Drive 2", exact: true });
  // A short name is never cut to make room for a long one.
  expect(await link.evaluate((e) => e.scrollWidth <= e.clientWidth && e.clientWidth > 40)).toBe(true);
  await link.click();
  await expect(page.getByRole("article", { name: "Drive 2" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Eject for Drive 2" })).toBeFocused();
});

test("appearance is saved for every browser, by keyboard only", async ({
  signedIn: page,
  server,
  browser,
}) => {
  await page.getByRole("link", { name: "Settings" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Settings", level: 1 })).toBeFocused();
  await expect(page).toHaveTitle("Settings - gwhipper");
  await page.getByRole("link", { name: "Appearance" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("radio", { name: "Dark" })).toBeChecked();
  await expect(page.getByRole("radio", { name: "Lime" })).toBeChecked();
  await expectAccessible(page, "settings");

  await page.getByRole("radio", { name: "Dark" }).focus();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Tab");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("radio", { name: "Light" })).toBeChecked();
  await expect(page.getByRole("radio", { name: "Pink" })).toBeChecked();
  await expect(page.getByText("Saved.")).toBeVisible();

  const other = await browser.newPage();
  await other.goto(server.url);
  await expect(other.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(other.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(other.locator("html")).toHaveAttribute("data-highlight", "pink");
  await other.close();

  await page.goBack();
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Drives", level: 1 })).toBeFocused();
});

test("a choice that can't be saved is undone and explained", async ({ signedIn: page, server }) => {
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByRole("link", { name: "Appearance" }).click();
  await expect(page.getByRole("radio", { name: "Lime" })).toBeChecked();
  await server.stop();
  await page.getByText("Pink", { exact: true }).click();
  await expect(page.getByText("Can't reach gwhipper.")).toBeVisible();
  await expect(page.getByRole("radio", { name: "Lime" })).toBeChecked();
});

for (const theme of ["dark", "light"]) {
  test(`every highlight color is readable in the ${theme} theme`, async ({
    signedIn: page,
    server,
  }) => {
    await prepare(page, server.url);
    for (const highlight of ["yellow", "orange", "lime", "mint", "pink"]) {
      const reply = await page.request.put(`${server.url}/api/appearance`, {
        data: { theme, highlight },
      });
      expect(reply.status()).toBe(204);
      await page.reload();
      await expect(page.locator("html")).toHaveAttribute("data-highlight", highlight);
      await expect(page.getByRole("article")).toHaveCount(3);
      await expectAccessible(page, `${theme}, ${highlight}`);
    }
  });
}

test("one drive fills the page, and no drives says what to do", async ({ page }) => {
  const server = new Server();
  try {
    await server.start({ GWHIPPER_SIMULATED_DRIVES: "1", GWHIPPER_DISABLE_LOGIN: "true" });
    await page.goto(server.url);
    const drive = page.getByRole("article");
    await expect(drive.getByText("SIM0000", { exact: true })).toBeVisible();
    await expectAccessible(page, "one drive");
    await page.request.post(`${server.url}/api/simulation/SIM0000/unplug`);
    await expect(page.getByRole("heading", { name: "No drives found" })).toBeVisible();
    await expectAccessible(page, "no drives");
  } finally {
    await server.cleanUp();
  }
});

test("a wave goes round the disc while it is read and looked up", async ({ signedIn: page, server }) => {
  await page.request.post(`${server.url}/api/simulation/SIM0001/one_match`);
  const loaded = async () => {
    const drives = await (await page.request.get(`${server.url}/api/drives`)).json();
    return drives.find((drive: { disc: { lookup: string } | null }) => drive.disc?.lookup === "found");
  };
  await expect.poll(loaded).toBeTruthy();
  const ready = { ...(await loaded()), needs_setup: false };
  const shown = [
    { ...ready, id: "a", name: "Reading", state: "reading", disc: null },
    { ...ready, id: "b", name: "Looking", disc: { ...ready.disc, lookup: "looking", releases: [] } },
    { ...ready, id: "c", name: "Ready" },
  ];
  await page.route("**/api/events", (route) => {
    const body = `retry: 60000\nevent: update\ndata: ${JSON.stringify({ drives: shown, failed_rips: [], pending_rips: [] })}\n\n`;
    return route.fulfill({ contentType: "text/event-stream", body });
  });
  const moving = (name: string) =>
    page.getByRole("article", { name }).locator(".wave").evaluateAll((parts) => {
      return parts.filter((part) => part.getAnimations().length > 0).length;
    });
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.reload();
  await expect(page.getByRole("article", { name: "Ready" })).toBeVisible();
  expect([await moving("Reading"), await moving("Looking"), await moving("Ready")]).toEqual([12, 12, 0]);
  await expectAccessible(page, "discs being read");

  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(page.getByRole("article", { name: "Reading" }).locator(".wave")).toHaveCount(12);
  expect([await moving("Reading"), await moving("Looking")]).toEqual([0, 0]);
});
