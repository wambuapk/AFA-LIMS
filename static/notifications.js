(() => {
    const bell = document.getElementById("notificationBell");
    if (!bell) return;
    const badge = bell.querySelector(".bellBadge");
    const live = document.getElementById("bellUpdate");
    const inbox = document.getElementById("inboxTotal");
    let previous = inbox ? Number(inbox.dataset.unread) : null;
    let loading = false;
    async function update() {
        if (document.hidden || !navigator.onLine || loading) return;
        loading = true;
        try {
            const response = await fetch(bell.dataset.countUrl, {
                credentials: "same-origin", redirect: "error", cache: "no-store"
            });
            if (!response.ok) {
                if (response.status === 403) {
                    badge.hidden = true;
                    bell.setAttribute("aria-label", "Notifications");
                }
                return;
            }
            const { unread } = await response.json();
            if (!Number.isSafeInteger(unread) || unread < 0) return;
            badge.hidden = !unread;
            badge.textContent = unread > 99 ? "99+" : String(unread);
            const label = unread ? "Notifications, " + unread + " unread" : "Notifications";
            bell.setAttribute("aria-label", label);
            bell.title = label;
            bell.dataset.unread = String(unread);
            if (previous !== null && unread > previous) live.textContent = label;
            if (inbox && unread !== Number(inbox.dataset.unread)) {
                document.getElementById("inboxRefresh").hidden = false;
            }
            previous = unread;
        } catch {
            // Keep the last successful count when disconnected. The link still works.
        } finally {
            loading = false;
        }
    }
    if (!inbox) update();
    else {
        bell.dataset.unread = String(previous);
        if (previous) bell.setAttribute("aria-label", "Notifications, " + previous + " unread");
    }
    setInterval(update, 60000);
    document.addEventListener("visibilitychange", update);
    window.addEventListener("online", update);
})();
