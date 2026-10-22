/* Logout Confirmation: Intercept the quick sign-out and ask before leaving. */
(function () {
    "use strict";

    function initLogout() {
        console.log("initLogout called");

        if (!window.bootstrap) {
            console.error("Bootstrap not available");
            return;
        }

        const modal = document.getElementById("accountLogoutModal");
        if (!modal) {
            console.error("Modal #accountLogoutModal not found in DOM");
            return;
        }

        console.log("Modal found, initializing...");
        const instance = bootstrap.Modal.getOrCreateInstance(modal);
        const cancelButton = modal.querySelector("[data-account-logout-cancel]");

        const logoutForm = document.getElementById("accountLogoutForm");
        if (!logoutForm) {
            console.error("Logout form #accountLogoutForm not found");
            return;
        }

        const logoutButton = logoutForm.querySelector("[data-account-logout]");
        if (!logoutButton) {
            console.error("Logout button [data-account-logout] not found inside form");
            return;
        }

        console.log("Logout button found, attaching listener");

        logoutButton.addEventListener("click", (event) => {
            console.log("Logout button clicked");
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
    }

    // Run on DOM ready, with a small delay to ensure template is rendered
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initLogout);
    } else {
        // DOM already ready, run immediately
        initLogout();
    }
})();