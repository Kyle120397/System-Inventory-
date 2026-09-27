/* Theme picker for the unified Requests system.
   localStorage is scoped to the Django user's database ID in this browser. */
(function () {
    "use strict";

    const root = document.documentElement;
    const allowed = ["standard-light", "modern-light", "dark", "cyber"];
    const userId = root.dataset.themeUser || "anonymous";
    const storageKey = "activationRecordsTheme:user:" + userId;

    function applyTheme(theme) {
        const validTheme = allowed.includes(theme) ? theme : "standard-light";
        root.dataset.theme = validTheme;
        root.dataset.bsTheme = (validTheme === "dark" || validTheme === "cyber")
            ? "dark" : "light";
        try {
            localStorage.setItem(storageKey, validTheme);
        } catch (error) {
            // Theme still works for the current page when storage is restricted.
        }
        syncPicker();
    }

    function syncPicker() {
        const theme = root.dataset.theme;
        document.querySelectorAll("[data-theme-option]").forEach((button) => {
            const selected = button.dataset.themeOption === theme;
            button.classList.toggle("is-selected", selected);
            button.setAttribute("aria-pressed", String(selected));
        });
    }

    function initializePicker() {
        syncPicker();
        document.querySelectorAll("[data-theme-option]").forEach((button) => {
            button.addEventListener("click", () => {
                applyTheme(button.dataset.themeOption);
                const status = document.getElementById("themePreferenceStatus");
                if (status) {
                    const selectedName = button.querySelector("strong")?.textContent?.trim()
                        || button.dataset.themeOption;
                    status.textContent = selectedName + " selected. Saved for this browser and account.";
                }
            });
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initializePicker);
    } else {
        initializePicker();
    }
})();
