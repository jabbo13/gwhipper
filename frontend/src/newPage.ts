/** Loads the new page after gwhipper was updated, for a tab that was open all the time. */

const script = () =>
  document.querySelector<HTMLScriptElement>('script[type="module"][src]')?.getAttribute("src");

/** Whether loading the page again now would interrupt someone or lose what they typed. */
const isBusy = () =>
  document.querySelector("dialog[open]") !== null ||
  document.activeElement?.matches("input, textarea, select") === true;

let waiting = false;

/** For each time that the server is back. */
export async function loadNewPage(): Promise<void> {
  const mine = script();
  if (!mine || waiting) return;
  waiting = true;
  try {
    const reply = await fetch("/", { cache: "no-store" });
    // The script's name changes with every version.
    if (!reply.ok || (await reply.text()).includes(mine)) return;
    while (isBusy()) await new Promise((done) => setTimeout(done, 1000));
    location.reload();
  } catch {
    // The server is gone again. The next time it is back, this runs again.
  } finally {
    waiting = false;
  }
}
