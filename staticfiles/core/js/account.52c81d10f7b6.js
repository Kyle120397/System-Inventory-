/* Logout Confirmation: Intercept the quick sign-out and ask before leaving. */
(function () {
    "use strict";

    function initLogout() {
        if (!window.bootstrap) return;

        const modal = document.getElementById("accountLogoutModal");
        if (!modal) return;

        const instance = bootstrap.Modal.getOrCreateInstance(modal);
        const cancelButton = modal.querySelector("[data-account-logout-cancel]");

        const logoutButton = document.getElementById("accountLogoutForm")?.querySelector("[data-account-logout]");
        if (!logoutButton) {
            console.error("Logout button not found");
            return;
        }

        logoutButton.addEventListener("click", (event) => {
            console.log("Logout clicked");
            event.preventDefault();
            instance.show();
        });

        // Restore focus to the logout trigger when the modal is dismissed.
        modal.addEventListener("hidden.bs.modal", () => {
            document.querySelector("[data-account-logout]")?.focus({ preventScroll: true });
        });

        // The modal backdrop and close button also map to "Cancel".
        if (cancelButton) {
            modal.querySelectorAll("[data-bs-dismiss]").forEach((button) => {
                button.addEventListener("click", () => cancelButton.click());
            });
        }
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initLogout);
    } else {
        initLogout();
    }
})();