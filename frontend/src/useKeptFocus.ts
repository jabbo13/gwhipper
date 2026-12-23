import { useEffect, useRef } from "react";

/** When a pressed button disappears, its card takes the focus instead of nothing.
 * On a page with a list, `target` can name what takes it. */
export function useKeptFocus<T extends HTMLElement>(target?: string) {
  const card = useRef<T>(null);
  const inside = useRef(false);
  useEffect(() => {
    const element = card.current;
    if (!element) return;
    const came = () => (inside.current = true);
    const left = (event: FocusEvent) => {
      const from = event.target as Node;
      // A button that was removed is no longer on the page a moment later.
      queueMicrotask(() => {
        // One that is only disabled, such as while something is saved, lost it by itself.
        const lost = !from.isConnected || (from as Element).matches(":disabled");
        if (!lost) inside.current = element.contains(document.activeElement);
      });
    };
    element.addEventListener("focusin", came);
    element.addEventListener("focusout", left);
    return () => {
      element.removeEventListener("focusin", came);
      element.removeEventListener("focusout", left);
    };
  }, []);
  useEffect(() => {
    if (!inside.current || document.activeElement !== document.body) return;
    const element = target ? card.current?.querySelector<HTMLElement>(target) : card.current;
    element?.focus();
  });
  return card;
}
