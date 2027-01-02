// The video on the homepage: a picture that links to YouTube. A plain press puts YouTube's player in its place and starts it; until then
// nothing is asked of YouTube. Without this script, or opened in a new tab, the link goes to YouTube itself.
export const filmUrl = (id) => `https://www.youtube.com/embed/${encodeURIComponent(id)}?autoplay=1&playsinline=1&rel=0`;

// the player that takes the picture's place
export function filmPlayer(doc, id, title) {
  const f = doc.createElement("iframe");
  f.src = filmUrl(id);
  f.title = title;
  f.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
  f.allowFullscreen = true;
  f.referrerPolicy = "strict-origin-when-cross-origin"; // YouTube refuses to play without knowing the page's site
  return f;
}

export function film(doc) {
  const link = doc.querySelector("[data-film]");
  if (!link) return;
  link.addEventListener("click", (e) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    const f = filmPlayer(doc, link.dataset.film, "FRC Vision Scout: match video to data");
    link.replaceWith(f);
    f.focus();
  });
}

// Many videos in one list (the Data page's simulated matches, .dt-sim): one plays at a time, as wide as its card, with a way to YouTube under
// it. Gives back what stops it and puts its picture back.
export function films(root) {
  let now = null;
  const stop = () => { if (now) { now.box.replaceWith(now.link); now.card.classList.remove("playing"); now = null; } };
  root.addEventListener("click", (e) => {
    const link = e.target.closest("[data-film]");
    if (!link || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    const card = link.closest("li"), doc = root.ownerDocument, top = card.getBoundingClientRect().top, box = doc.createElement("div"), f = filmPlayer(doc, link.dataset.film, link.dataset.title);
    stop();
    box.className = "dt-simplayer";
    box.innerHTML = `<p>Not playing? <a href="${link.href}" target="_blank" rel="noopener">Watch on YouTube</a></p>`;
    box.prepend(f);
    link.replaceWith(box); card.classList.add("playing");
    now = { card, box, link };
    window.scrollBy(0, card.getBoundingClientRect().top - top); // a player closed above it must not move the card away
    const at = f.getBoundingClientRect(), below = at.bottom + 12 - window.innerHeight; // and the whole player in sight, if it fits under the top bar
    if (below > 0) window.scrollBy(0, Math.max(0, Math.min(below, at.top - 100)));
    f.focus({ preventScroll: true });
  });
  root.addEventListener("toggle", (e) => { if (now && !e.target.open && e.target.contains(now.card)) stop(); }, true); // its group was folded
  return stop;
}
