/* Logout Confirmation: Intercept the quick sign-out and ask before leaving. */
(function () {
    "use strict";

    function initLogout() {
        console.log("initLogout called");

        if (!window.bootstrap) {
            console.error("Bootstrap not available");
            return;
        }

        // Find all logout forms and modals on the page
        const logoutForms = document.querySelectorAll(".account-logout-form");
        if (!logoutForms.length) {
            console.error("No .account-logout-form found");
            return;
        }

        const modals = document.querySelectorAll(".account-logout-modal");
        if (!modals.length) {
            console.error("No .account-logout-modal found");
            return;
        }

        // Initialize each modal and connect to its corresponding form
        logoutForms.forEach((form, index) => {
            const modal = modals[index] || modals[0];

            // Move modal to body to avoid stacking context issues (like workspace.js does)
            if (modal.parentElement !== document.body) {
                document.body.appendChild(modal);
            }

            const instance = bootstrap.Modal.getOrCreateInstance(modal);
            const cancelButton = modal.querySelector("[data-account-logout-cancel]");

            const logoutButton = form.querySelector("[data-account-logout]");
            if (!logoutButton) {
                console.error("Logout button not found in form", index);
                return;
            }

            console.log("Logout button found in form", index, "attaching listener");

            logoutButton.addEventListener("click", (event) => {
                console.log("Logout button clicked in form", index);
                event.preventDefault();
                event.stopPropagation();
                instance.show();
            });

            // Restore focus to the logout trigger when the modal is dismissed.
            modal.addEventListener("hidden.bs.modal", () => {
                logoutButton.focus({ preventScroll: true });
            });

            // The modal backdrop and close button also map to "Cancel".
            if (cancelButton) {
                modal.querySelectorAll("[data-bs-dismiss]").forEach((button) => {
                    button.addEventListener("click", () => cancelButton.click());
                });
            }
        });
    }

    // Run on DOM ready, with a small delay to ensure template is rendered
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initLogout);
    } else {
        // DOM already ready, run immediately
        initLogout();
    }
})();