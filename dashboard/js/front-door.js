// Front door (index.html, the landing page). Loaded in the head as a plain script, before the page paints.
// Every link shared before the landing page existed is "/#/<route>" (the app used to live at "/"). An address that
// carries such a route goes straight to the app, same route, without adding a history entry, so Back still works.
// "/" and "/#" (and in-page anchors such as "#main") stay on the landing page. The same check runs when only the
// part after "#" changes while the landing page is open (an old link opened in a tab that already shows it).
(function () {
  function toApp() { if (location.hash.startsWith("#/")) location.replace("app.html" + location.hash); }
  toApp();
  window.addEventListener("hashchange", toApp);
})();
