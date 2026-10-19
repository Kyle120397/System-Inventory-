/* Shared Dialog Placement, Focus, and Save Announcements */
(function () {
    "use strict";

    function initializeWorkspace() {
        const icons = {
            records: "bi-clipboard-check",
            schedule: "bi-calendar3-week",
            inventory: "bi-box-seam",
            circuits: "bi-hdd-network"
        };
        const icon = icons[document.body.dataset.module] || "bi-grid-1x2";

        // Modal Shell: Keep dialogs above the page and Bootstrap backdrop.
        document.querySelectorAll(".modal").forEach(function (modal) {
            if (modal.parentElement !== document.body) {
                document.body.appendChild(modal);
            }
            function decorateHeader() {
                const header = modal.querySelector(".modal-header");
                if (!header || header.querySelector(".workspace-dialog-icon")) return;
                const badge = document.createElement("span");
                badge.className = "workspace-dialog-icon";
                badge.setAttribute("aria-hidden", "true");
                const glyph = document.createElement("i");
                glyph.className = "bi " + icon;
                badge.appendChild(glyph);
                header.prepend(badge);
            }
            decorateHeader();
            // Records loads each form/detail into the same dialog shell.
            if (modal.classList.contains("records-modal")) {
                new MutationObserver(decorateHeader).observe(modal, { childList: true, subtree: true });
            }

            // Dialog Focus: Return to the control that opened this layer.
            let opener = null;
            modal.addEventListener("show.bs.modal", function (event) {
                opener = event.relatedTarget || document.activeElement;
            });
            modal.addEventListener("hidden.bs.modal", function () {
                if (opener && opener.isConnected && !opener.disabled &&
                    opener !== document.body && opener.getClientRects().length) {
                    opener.focus({ preventScroll: true });
                }
            });
        });

        // Existing Save Notices: Announce success without duplicating messages.
        document.querySelectorAll(".alert-success").forEach(function (notice) {
            if (!notice.hasAttribute("role")) notice.setAttribute("role", "status");
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initializeWorkspace);
    } else {
        initializeWorkspace();
    }
})();
