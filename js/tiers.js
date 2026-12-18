// The High / Moderate / Low buttons in the map key: each one shows or hides that tier, on the
// map and in the area list. All three start switched on.

// Connect the buttons. `onChange` is called with the set of tiers to show, now and after every
// click. Returns a function that switches one tier back on (used when the reader opens an area
// whose tier is hidden, e.g. from a town search).
export function enableTierToggles(keyEl, onChange) {
  const buttons = [...keyEl.querySelectorAll(".tier-toggle")];

  // The tiers currently switched on.
  function shown() {
    return new Set(buttons.filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.dataset.tier));
  }

  // Switch one button on or off, then tell the page.
  function set(button, on) {
    button.setAttribute("aria-pressed", String(on));
    onChange(shown());
  }

  buttons.forEach((b) => b.addEventListener("click", () => set(b, b.getAttribute("aria-pressed") !== "true")));
  onChange(shown());

  return function showTier(tier) {
    const b = buttons.find((x) => x.dataset.tier === tier);
    if (b && b.getAttribute("aria-pressed") !== "true") set(b, true);
  };
}
