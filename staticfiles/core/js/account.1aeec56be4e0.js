/* Logout Confirmation: Intercept the quick sign-out and ask before leaving. */
(function () {
    "use strict";

    if (!window.bootstrap) return;

    const modal = document.getElementById("accountLogoutModal");
    if (!modal) return;

    const instance = bootstrap.Modal.getOrCreateInstance(modal);
    const cancelButton = modal.querySelector("[data-account-logout-cancel]");

    document.getElementById("accountLogoutForm")?.querySelector("[data-account-logout]").addEventListener("click", (event) => {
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
})();