/* Account-backed theme picker for Activation Records. */
(function () {
    "use strict";

    const root = document.documentElement;
    const allowed = ["standard-light", "modern-light", "dark", "cyber"];
    const themeNames = {
        "standard-light": "Standard Light", "modern-light": "Modern Light",
        "dark": "Dark", "cyber": "Cyber"
    };
    const saveUrl = root.dataset.themeSaveUrl;
    let saving = false;

    function normalizeTheme(theme) {
        return allowed.includes(theme) ? theme : "standard-light";
    }

    function applyTheme(theme) {
        const validTheme = normalizeTheme(theme);
        root.dataset.theme = validTheme;
        root.dataset.bsTheme = (validTheme === "dark" || validTheme === "cyber")
            ? "dark"
            : "light";
        syncPicker();
        return validTheme;
    }

    function syncPicker() {
        const theme = normalizeTheme(root.dataset.theme);

        document.querySelectorAll("[data-theme-option]").forEach((button) => {
            const selected = button.dataset.themeOption === theme;
            button.classList.toggle("is-selected", selected);
            button.setAttribute("aria-pressed", String(selected));
        });
        document.querySelectorAll("[data-current-theme-label]").forEach((label) => {
            label.textContent = themeNames[theme];
        });
    }

    // Save Guard: Keep one account update in flight while retaining keyboard focus.
    function setPickerBusy(busy) {
        saving = busy;
        document.querySelectorAll(".settings-theme-list").forEach((group) => {
            group.setAttribute("aria-busy", String(busy));
        });
        document.querySelectorAll("[data-theme-option]").forEach((button) => {
            button.setAttribute("aria-disabled", String(busy));
        });
    }

    async function saveTheme(theme) {
        const csrfInput = document.querySelector(
            "#themePreferenceForm input[name='csrfmiddlewaretoken']"
        );

        if (!saveUrl || !csrfInput) {
            throw new Error("Theme preference form is unavailable.");
        }

        const response = await fetch(saveUrl, {
            method: "POST",
            headers: {
                "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
                "X-CSRFToken": csrfInput.value,
                "X-Requested-With": "XMLHttpRequest"
            },
            body: new URLSearchParams({ theme })
        });

        if (!response.ok) {
            throw new Error("Theme preference could not be saved.");
        }

        const result = await response.json();
        if (!result.ok || result.theme !== theme) {
            throw new Error("Theme preference was not confirmed.");
        }
        return result;
    }

    function initializePicker() {
        syncPicker();

        document.querySelectorAll("[data-theme-option]").forEach((button) => {
            button.addEventListener("click", async () => {
                if (saving) return;
                const previousTheme = normalizeTheme(root.dataset.theme);
                const requestedTheme = normalizeTheme(button.dataset.themeOption);
                const status = document.getElementById("themePreferenceStatus");
                const selectedName = button.querySelector("strong")?.textContent?.trim()
                    || requestedTheme;

                setPickerBusy(true);
                applyTheme(requestedTheme);

                if (status) {
                    status.textContent = selectedName + " selected. Saving to your account...";
                }

                try {
                    await saveTheme(requestedTheme);
                    root.dataset.themeCurrent = requestedTheme;

                    if (status) {
                        status.textContent = selectedName + " selected. Saved to your account.";
                    }
                } catch (error) {
                    applyTheme(previousTheme);

                    if (status) {
                        status.textContent = "Could not save the theme. Your previous theme was restored.";
                    }
                } finally {
                    setPickerBusy(false);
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
