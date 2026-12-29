// Reload the list by itself, but never while someone is typing or has a section open.
if (location.search.includes("saved=1")) {
  const url = new URL(location); url.searchParams.delete("saved"); history.replaceState(null, "", url);
}
setInterval(() => {
  const busy = document.activeElement && ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName);
  if (!busy && !document.hidden && !document.querySelector("details[open]")) location.reload();
}, 15000);
