/** The titles in a pasted list. A title such as "99 Luftballons" keeps its number. */
export function readList(text: string): string[] {
  const lines = text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  const numbered = /^(\d{1,3})(?:\s*[.):\-–—]\s*|\s+)(?=\S)/;
  const inOrder = lines.every((line, n) => Number(numbered.exec(line)?.[1]) === n + 1);
  return inOrder ? lines.map((line) => line.replace(numbered, "")) : lines;
}
