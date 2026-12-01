/**
 * Presentation mode: hides the notes that say what is simulated or a test hook, for a
 * clean screen when the app is shown to an audience. Nothing else changes.
 *
 * Open the app with `?present=1` to turn it on for this browser tab, `?present=0` to
 * turn it off. Elements marked `data-sim-note` are the ones that are hidden.
 */
const KEY = "vps-present";

export function applyPresentationMode(): void {
  try {
    const choice = new URLSearchParams(window.location.search).get("present");
    if (choice === "1") window.sessionStorage.setItem(KEY, "1");
    if (choice === "0") window.sessionStorage.removeItem(KEY);
    if (window.sessionStorage.getItem(KEY))
      document.documentElement.dataset.present = "";
  } catch {
    // Storage can be blocked; the app then simply shows every note.
  }
}

/** True when presentation mode is on. Values that are invented are left out of the screen. */
export function isPresenting(): boolean {
  return "present" in document.documentElement.dataset;
}
