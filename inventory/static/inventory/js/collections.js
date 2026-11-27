/* F.E. collections: open Add / Edit in a popup instead of a separate page.
   Without JavaScript (or if loading fails) the links open the normal form page. */
(function () {
    "use strict";
    const modal = document.getElementById("collectionDialog");
    if (!modal || !window.bootstrap || !window.fetch) return;

    document.body.appendChild(modal);
    const body = modal.querySelector("[data-collection-dialog-body]");
    const popup = bootstrap.Modal.getOrCreateInstance(modal);
    const SCROLL_KEY = "inv-collections-scroll";
    let opener = null;

    function dialogURL(url) {
        const target = new URL(url, window.location.href);
        target.searchParams.set("dialog", "1");
        return target;
    }

    function show(html) {
        body.innerHTML = html;
        if (window.itLiquidSelectInit) window.itLiquidSelectInit(body);
    }

    function focusFirst() {
        const target = body.querySelector("[data-form-error]")
            || body.querySelector("input:not([type=hidden]), select, textarea");
        if (target) target.focus({ preventScroll: true });
    }

    document.addEventListener("click", async function (event) {
        const link = event.target.closest("a[data-collection-dialog]");
        if (!link || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        opener = link;
        try {
            const response = await fetch(dialogURL(link.href), {
                credentials: "same-origin",
                headers: { "X-Requested-With": "XMLHttpRequest" },
            });
            if (!response.ok) throw new Error(String(response.status));
            show(await response.text());
            popup.show();
        } catch (error) {
            window.location.href = link.href;
        }
    });

    body.addEventListener("submit", async function (event) {
        const form = event.target.closest("[data-collection-form]");
        if (!form) return;
        event.preventDefault();
        const button = form.querySelector("[type=submit]");
        if (button) button.disabled = true;
        try {
            const response = await fetch(form.action, {
                method: "POST",
                body: new FormData(form),
                credentials: "same-origin",
                headers: { "X-Requested-With": "XMLHttpRequest" },
            });
            const type = response.headers.get("Content-Type") || "";
            if (type.includes("application/json")) {
                const data = await response.json();
                // Reload the list where it was, so the change shows in the table and charts.
                try { sessionStorage.setItem(SCROLL_KEY, String(window.scrollY)); } catch (e) { /* storage off */ }
                window.location.assign(data.redirect);
                return;
            }
            if (!response.ok) throw new Error(String(response.status));
            show(await response.text());
            focusFirst();
        } catch (error) {
            form.removeAttribute("data-collection-form");
            form.querySelector("[name=dialog]")?.remove();
            form.submit();
        } finally {
            if (button) button.disabled = false;
        }
    });

    modal.addEventListener("shown.bs.modal", focusFirst);
    modal.addEventListener("hidden.bs.modal", function () {
        body.innerHTML = "";
        if (opener) opener.focus({ preventScroll: true });
    });

    try {
        const saved = sessionStorage.getItem(SCROLL_KEY);
        if (saved !== null) {
            sessionStorage.removeItem(SCROLL_KEY);
            window.scrollTo(0, Number(saved) || 0);
        }
    } catch (e) { /* storage off */ }
})();
