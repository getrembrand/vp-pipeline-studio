/**
 * Clean screen: the notes that say which parts are not connected yet, and the test hooks,
 * are hidden. This is how the app always opens.
 *
 * For development, open the app with `?notes=1` to show those notes in this browser tab,
 * and `?notes=0` to hide them again. Elements marked `data-sim-note` are the ones affected.
 */
const KEY = "vps-notes";

export function applyPresentationMode(): void {
  let showNotes = false;
  try {
    const choice = new URLSearchParams(window.location.search).get("notes");
    if (choice === "1") window.sessionStorage.setItem(KEY, "1");
    if (choice === "0") window.sessionStorage.removeItem(KEY);
    showNotes = Boolean(window.sessionStorage.getItem(KEY));
  } catch {
    // Storage can be blocked; the notes then simply stay hidden.
  }
  if (showNotes) delete document.documentElement.dataset.present;
  else document.documentElement.dataset.present = "";
}

/** True unless the development notes were asked for. Invented values are then left out. */
export function isPresenting(): boolean {
  return "present" in document.documentElement.dataset;
}
