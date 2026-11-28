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
            if (modal.classList.contains("records-modal")) {
                new MutationObserver(decorateHeader).observe(modal, { childList: true, subtree: true });
            }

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

        document.querySelectorAll(".alert-success").forEach(function (notice) {
            if (!notice.hasAttribute("role")) notice.setAttribute("role", "status");
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initializeWorkspace);
    } else {
        initializeWorkspace();
    }

    // Dashboard chart filters (core/_np_chart.html): apply as soon as the month or year changes.
    document.addEventListener("change", function (event) {
        const form = event.target.closest("form[data-auto-submit]");
        if (!form || !event.target.matches("select, input[type=month]")) return;
        if (event.target.type === "month" && !event.target.value) return;
        if (form.requestSubmit) form.requestSubmit();
        else form.submit();
    });
})();
