window.addEventListener("pageshow", () => document.getElementById("errors")?.focus());
const network = document.getElementById("network");
window.addEventListener("offline", () => { network.hidden = false; });
document.addEventListener("submit", event => {
  if (!navigator.onLine && event.target.id !== "exit") {
    event.preventDefault();
    network.hidden = false;
  }
});
document.getElementById("print")?.addEventListener("click", () => window.print());
if (document.getElementById("expiry")) {
  setTimeout(() => { document.getElementById("expiry").hidden = false; }, 780000);
  setTimeout(() => location.replace("/"), 900000);
}
window.addEventListener("pageshow", event => {
  if (event.persisted) location.reload();
});
