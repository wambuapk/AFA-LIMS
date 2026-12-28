// Apply the palette before the stylesheet paints, including on staff pages.
const appearance = (() => {
    const key = "afa-lims.theme";
    const system = window.matchMedia("(prefers-color-scheme: dark)");
    const root = document.documentElement;
    let choice = "system";

    function apply(value) {
        choice = value === "dark" || value === "light" ? value : "system";
        const dark = choice === "dark" || (choice === "system" && system.matches);
        const next = dark ? "dark" : "light";
        if (root.dataset.theme !== next) {
            // Change foregrounds and backgrounds together, even on hoverable controls.
            root.setAttribute("data-switching-theme", "");
            root.dataset.theme = next;
            if (document.body) void root.offsetWidth;
            root.removeAttribute("data-switching-theme");
        }
        const button = document.getElementById("themeToggle");
        if (button) {
            button.title = dark ? "Switch to light mode" : "Switch to dark mode";
            button.setAttribute("aria-label", button.title);
        }
        const field = document.getElementById("themeChoice");
        if (field) field.value = choice;
    }

    function select(value) {
        apply(value);
        try {
            if (choice === "system") localStorage.removeItem(key);
            else localStorage.setItem(key, choice);
        } catch {
            // Storage may be disabled on shared workstations or local files.
        }
    }

    try { choice = localStorage.getItem(key); } catch { /* Use the device setting. */ }
    apply(choice);
    system.addEventListener("change", () => apply(choice));
    window.addEventListener("storage", event => {
        if (event.key === key || event.key === null) apply(event.newValue);
    });
    document.addEventListener("DOMContentLoaded", () => {
        apply(choice);
        document.getElementById("themeToggle").addEventListener("click", () => {
            select(root.dataset.theme === "dark" ? "light" : "dark");
        });
    });
    return {select, get choice() { return choice; }};
})();
