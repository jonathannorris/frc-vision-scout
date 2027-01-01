// The "?" beside a title: what a chart shows, in a small panel over the page (the browser's own popover: Escape or a tap elsewhere closes it).
// A browser without popovers shows the text under the title.
let n = 0;
// title: what it is about, for screen readers; html: the explanation
export function helpHtml(title, html) {
  const id = `help${++n}`;
  return `<button type="button" class="help" popovertarget="${id}" aria-label="About: ${title}">?</button><span class="help-box" popover id="${id}">${html}</span>`;
}
// under its button, within the screen
export function bindHelp(root) {
  for (const box of root.querySelectorAll(".help-box")) box.addEventListener("toggle", (e) => {
    if (e.newState !== "open") return;
    const b = box.previousElementSibling.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight, below = b.bottom + 6;
    box.style.left = `${Math.max(10, Math.min(b.left - 12, document.documentElement.clientWidth - w - 10))}px`;
    box.style.top = `${below + h > window.innerHeight - 10 && b.top - h - 6 > 0 ? b.top - h - 6 : below}px`;
  });
}
