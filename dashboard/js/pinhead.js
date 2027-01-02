// The header of a team's and an event's page: while scrolling its row of tabs stays at the top, with the name beside it. The header sticks
// (position: sticky, class pin-head) with all but that row out of sight.
import { glide } from "./eventcharts.js";

// the name in the row of tabs, seen only while the header sticks; a tap goes back to the top
export const stickName = (html) => `<a class="stick-name" href="#" tabindex="-1" aria-hidden="true">${html}</a>`;

let head = null, seen = null;
function place() {
  const nav = head && head.querySelector(".subtabs"), bar = document.querySelector(".topbar");
  if (!nav || !head.offsetHeight) return;
  const top = bar && getComputedStyle(bar).position === "sticky" ? bar.offsetHeight : 0, at = top - (head.offsetHeight - nav.offsetHeight);
  head.style.top = `${at}px`; document.documentElement.style.setProperty("--pinned", `${top + nav.offsetHeight}px`);
  head.classList.toggle("stuck", window.scrollY > 0 && head.getBoundingClientRect().top <= at + 1);
}
// el: the page's header, drawn; only one is on the page at a time
export function pinHead(el) {
  const name = el.querySelector(".stick-name");
  if (name) name.onclick = (e) => { e.preventDefault(); e.stopPropagation(); window.scrollTo({ top: 0, behavior: glide() }); };
  if (!seen) { window.addEventListener("scroll", place, { passive: true }); seen = new ResizeObserver(place); }
  if (head !== el) { if (head) seen.unobserve(head); head = el; seen.observe(el); }
  place();
}
