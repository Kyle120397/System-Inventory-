
(function () {
    "use strict";
    const modal = document.getElementById("recordsDialog");
    if (!modal || !window.bootstrap) return;

    document.body.appendChild(modal);
    const dialogBody = modal.querySelector("[data-records-dialog-body]");
    const controller = bootstrap.Modal.getOrCreateInstance(modal);
    let getController = null;
    let generation = 0;
    let busy = false;
    let closing = false;
    let baseline = "";
    let forceDirty = false;
    let dirty = false;
    let pendingDiscard = null;
    let sourceURL = window.location.pathname + window.location.search;
    let sourceState = null;
    let originalTrigger = null;
    let disabledFields = [];

    function currentForm() {
        return modal.querySelector("[data-records-form]");
    }
    function fieldSnapshot() {
        const form = currentForm();
        if (!form) return "";
        return JSON.stringify(
            Array.from(form.elements)
                .filter(
                    (field) =>
                        field.name &&
                        !["hidden", "submit", "button"].includes(field.type),
                )
                .map((field) => [field.name, field.value]),
        );
    }
    function updateDirty() {
        dirty =
            Boolean(currentForm()) &&
            (forceDirty || fieldSnapshot() !== baseline);
    }
    function focusContent() {
        const error = modal.querySelector("[data-records-error-summary]");
        const field = modal.querySelector(
            "[data-records-form] input:not([type=hidden]), [data-records-form] textarea",
        );
        const heading = modal.querySelector("#recordsDialogTitle");
        const target = error || field || heading;
        if (target) {
            if (target === heading) target.tabIndex = -1;
            target.focus({ preventScroll: true });
        }
    }
    function setContent(html, invalid) {
        dialogBody.innerHTML = html;
        if (window.itLiquidSelectInit) window.itLiquidSelectInit(dialogBody);
        const card = dialogBody.querySelector(".modal-content");
        if (!card)
            throw new Error(
                "The request could not be displayed. Please reload the page.",
            );
        baseline = fieldSnapshot();
        forceDirty = Boolean(invalid);
        pendingDiscard = null;
        updateDirty();
        if (modal.classList.contains("show")) focusContent();
    }
    function notice(message, error) {
        const box = document.querySelector(
            "[data-records-workspace] [data-records-notice]",
        );
        if (!box) return;
        box.textContent = message;
        box.hidden = false;
        box.classList.toggle("is-error", Boolean(error));
    }
    function capturePosition() {
        return {
            x: window.scrollX,
            y: window.scrollY,
            tables: Array.from(
                document.querySelectorAll(
                    "[data-records-workspace] .table-responsive",
                ),
            ).map((element) => ({
                left: element.scrollLeft,
                top: element.scrollTop,
            })),
        };
    }
    function restorePosition() {
        if (!sourceState) return;
        document
            .querySelectorAll("[data-records-workspace] .table-responsive")
            .forEach((element, index) => {
                const saved = sourceState.tables[index];
                if (saved) {
                    element.scrollLeft = saved.left;
                    element.scrollTop = saved.top;
                }
            });
        window.scrollTo(sourceState.x, sourceState.y);
    }
    function setBusy(value) {
        busy = value;
        modal.classList.toggle("is-busy", value);
        modal.setAttribute("aria-busy", String(value));
        if (value) {
            disabledFields = Array.from(
                modal.querySelectorAll("button, input, select, textarea"),
            ).map((field) => [field, field.disabled]);
            disabledFields.forEach(([field]) => {
                field.disabled = true;
            });
        } else {
            disabledFields.forEach(([field, previous]) => {
                field.disabled = previous;
            });
            disabledFields = [];
        }
    }


    function askToDiscard(action) {
        updateDirty();
        if (!dirty) {
            action();
            return;
        }
        pendingDiscard = action;
        const prompt = modal.querySelector("[data-records-discard-prompt]");
        if (prompt) {
            prompt.hidden = false;
            prompt.scrollIntoView({ block: "nearest" });
            prompt
                .querySelector("[data-records-keep-editing]")
                .focus({ preventScroll: true });
        }
    }
    modal.addEventListener("input", updateDirty);
    modal.addEventListener("change", updateDirty);
    // Keep Tab inside the dialog even when it is the last element in body.
    modal.addEventListener("keydown", (event) => {
        if (event.key !== "Tab") return;
        const fields = Array.from(
            modal.querySelectorAll(
                'a[href], button, input:not([type="hidden"]), select, textarea, [tabindex]:not([tabindex="-1"])',
            ),
        ).filter((field) => !field.disabled && field.getClientRects().length);
        if (!fields.length) return;
        const first = fields[0];
        const last = fields[fields.length - 1];
        if (
            event.shiftKey &&
            (document.activeElement === first ||
                !fields.includes(document.activeElement))
        ) {
            event.preventDefault();
            last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
        }
    });
    modal.addEventListener("hide.bs.modal", (event) => {
        if (busy) {
            event.preventDefault();
            return;
        }
        updateDirty();
        if (dirty) {
            event.preventDefault();
            askToDiscard(() => controller.hide());
        } else {
            closing = true;
        }
    });
    modal.addEventListener("shown.bs.modal", focusContent);
    modal.addEventListener("hidden.bs.modal", () => {
        closing = false;
        if (getController) getController.abort();
        generation += 1;
        dirty = false;
        forceDirty = false;
        pendingDiscard = null;
        dialogBody.replaceChildren();
        requestAnimationFrame(() => {
            restorePosition();
            const links = Array.from(
                document.querySelectorAll(
                    "[data-records-workspace] [data-records-dialog]",
                ),
            );
            const target =
                links.find(
                    (link) =>
                        originalTrigger &&
                        link.dataset.recordId === originalTrigger.id &&
                        new URL(link.href).pathname === originalTrigger.path,
                ) || document.querySelector("[data-records-heading]");
            if (target) target.focus({ preventScroll: true });
        });
    });
    window.addEventListener("beforeunload", (event) => {
        updateDirty();
        if (dirty) {
            event.preventDefault();
            event.returnValue = "";
        }
    });

    // Load a Single Dialog; normal links remain usable without JavaScript.
    function responseError(response, operation = "loaded") {
        if (response.status === 403)
            return "You no longer have permission for this action. Reload the list to check your access.";
        if (response.status === 404)
            return "This request could not be found. Reload the list to see the latest records.";
        if (response.redirected)
            return "Your session may have expired. Open the page again to sign in.";
        return `The request could not be ${operation}. Check your connection and try again.`;
    }
    function loadingContent() {
        setContent(
            '<div class="modal-content records-dialog-card"><div class="modal-header"><h2 class="modal-title fs-5" id="recordsDialogTitle">Loading request…</h2><button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button></div><div class="modal-body records-dialog-loading" role="status"><span class="spinner-border spinner-border-sm mx-auto" aria-hidden="true"></span><span>Getting the latest request information</span></div></div>',
        );
    }
    async function loadDialog(href) {
        // Let the previous backdrop finish closing before reusing the dialog.
        if (closing) {
            await new Promise((resolve) =>
                modal.addEventListener("hidden.bs.modal", resolve, {
                    once: true,
                }),
            );
        }
        const url = new URL(href, window.location.href);
        if (url.origin !== window.location.origin) return;
        url.searchParams.set("return_to", sourceURL);
        if (getController) getController.abort();
        getController = new AbortController();
        const ticket = ++generation;
        loadingContent();
        controller.show();
        try {
            const response = await fetch(url, {
                headers: { "X-Records-Dialog": "1" },
                cache: "no-store",
                signal: getController.signal,
            });
            if (
                !response.ok ||
                response.headers.get("X-Records-Dialog") !== "1"
            )
                throw new Error(responseError(response));
            const html = await response.text();
            if (ticket !== generation) return;
            setContent(html);
        } catch (error) {
            if (error.name === "AbortError" || ticket !== generation) return;
            setContent(
                '<div class="modal-content records-dialog-card"><div class="modal-header"><h2 class="modal-title fs-5" id="recordsDialogTitle">Unable to open request</h2><button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button></div><div class="modal-body"><p data-load-error role="alert"></p></div><div class="modal-footer"><button type="button" class="btn btn-outline-secondary" data-bs-dismiss="modal">Close</button><a class="btn btn-primary" data-open-page>Open page</a></div></div>',
            );
            modal.querySelector("[data-load-error]").textContent =
                error.message;
            modal.querySelector("[data-open-page]").href = url.href;
        }
    }
    document.addEventListener("click", (event) => {
        const keep = event.target.closest("[data-records-keep-editing]");
        if (keep) {
            pendingDiscard = null;
            modal.querySelector("[data-records-discard-prompt]").hidden = true;
            focusContent();
            return;
        }
        const discard = event.target.closest("[data-records-discard]");
        if (discard) {
            const action = pendingDiscard;
            pendingDiscard = null;
            forceDirty = false;
            baseline = fieldSnapshot();
            dirty = false;
            if (action) action();
            return;
        }
        const link = event.target.closest("a[data-records-dialog]");
        if (
            !link ||
            event.defaultPrevented ||
            event.button !== 0 ||
            event.ctrlKey ||
            event.metaKey ||
            event.shiftKey ||
            event.altKey
        )
            return;
        if (
            !document.querySelector("[data-records-workspace]") &&
            !modal.contains(link)
        )
            return;
        event.preventDefault();
        if (busy) return;
        if (!modal.contains(link)) {
            sourceURL = window.location.pathname + window.location.search;
            sourceState = capturePosition();
            originalTrigger = {
                id: link.dataset.recordId,
                path: new URL(link.href).pathname,
            };
        }
        askToDiscard(() => loadDialog(link.href));
    });

    // Save and Refresh the Existing List, Keeping Filters, Page, Sort and Scroll.
    async function refreshWorkspace(message) {
        const response = await fetch(sourceURL, { cache: "no-store" });
        if (!response.ok || response.redirected)
            throw new Error(
                "The request was saved. Reload the list to see the latest records.",
            );
        const documentCopy = new DOMParser().parseFromString(
            await response.text(),
            "text/html",
        );
        const replacement = documentCopy.querySelector(
            "[data-records-workspace]",
        );
        const current = document.querySelector("[data-records-workspace]");
        if (!replacement || !current)
            throw new Error(
                "The request was saved. Reload the list to see the latest records.",
            );
        const updated = document.importNode(replacement, true);
        // Inline Entry: Editing/completing a queued item must preserve a Viber draft.
        const entry = current.querySelector("[data-request-entry]");
        const newEntry = updated.querySelector("[data-request-entry]");
        if (entry && newEntry) newEntry.replaceWith(entry);
        current.replaceWith(updated);
        restorePosition();
        notice(message);
    }
    modal.addEventListener("submit", async (event) => {
        const form = event.target.closest("[data-records-form]");
        if (!form) return;
        event.preventDefault();
        if (busy || !form.reportValidity()) return;
        const data = new FormData(form);
        if (event.submitter && event.submitter.name)
            data.set(event.submitter.name, event.submitter.value);
        const formError = form.querySelector("[data-records-form-error]");
        if (formError) formError.hidden = true;
        setBusy(true);
        try {
            const response = await fetch(form.action, {
                method: "POST",
                body: data,
                headers: { "X-Records-Dialog": "1" },
                cache: "no-store",
            });
            if (response.headers.get("X-Records-Dialog") !== "1")
                throw new Error(responseError(response));
            if (response.status === 422) {
                const html = await response.text();
                setBusy(false);
                setContent(html, true);
                return;
            }
            if (
                !response.ok ||
                !response.headers
                    .get("Content-Type")
                    .includes("application/json")
            )
                throw new Error(responseError(response));
            const result = await response.json();
            if (!result.saved)
                throw new Error("The request was not saved. Please try again.");
            forceDirty = false;
            dirty = false;
            baseline = fieldSnapshot();
            let refreshWarning = "";
            try {
                await refreshWorkspace(result.message);
            } catch (error) {
                refreshWarning = error.message;
                notice(refreshWarning, true);
            }
            setBusy(false);
            if (result.dialog_html) {
                setContent(result.dialog_html);
                if (refreshWarning) {
                    const box = modal.querySelector(
                        "[data-records-form-error]",
                    );
                    box.textContent = refreshWarning;
                    box.hidden = false;
                }
            } else controller.hide();
        } catch (error) {
            if (formError) {
                formError.textContent =
                    error.message ||
                    "The request could not be saved. Check your connection and try again.";
                formError.hidden = false;
                formError.scrollIntoView({ block: "nearest" });
            }
        } finally {
            setBusy(false);
        }
    });

    // Complete directly from the queue or Details; no review dialog is opened.
    document.addEventListener("submit", async (event) => {
        const form = event.target.closest("form[data-records-complete]");
        if (!form) return;
        event.preventDefault();
        if (busy) return;
        const button = form.querySelector("button[type=submit]");
        const label = button.querySelector("[data-records-complete-label]");
        const originalLabel = label.textContent;
        const formError = form.querySelector("[data-records-complete-error]");
        const inDialog = modal.contains(form);
        const hasWorkspace = Boolean(document.querySelector("[data-records-workspace]"));
        const data = new FormData(form);
        if (!inDialog) {
            sourceURL = window.location.pathname + window.location.search;
            sourceState = capturePosition();
        }
        formError.hidden = true;
        setBusy(true);
        button.disabled = true;
        label.textContent = "Completing…";
        form.setAttribute("aria-busy", "true");
        try {
            const response = await fetch(form.action, {
                method: "POST",
                body: data,
                headers: { "X-Records-Dialog": "1" },
                cache: "no-store",
            });
            if (
                response.redirected ||
                response.headers.get("X-Records-Dialog") !== "1" ||
                !(response.headers.get("Content-Type") || "").includes("application/json")
            )
                throw new Error(responseError(response, "completed"));
            const result = await response.json();
            if (!response.ok || !result.saved)
                throw new Error(result.message || "The request could not be completed. Please try again.");
            if (!hasWorkspace) {
                window.location.assign(result.return_to);
                return;
            }
            try {
                await refreshWorkspace(result.message);
            } catch (error) {
                notice(error.message, true);
            }
            setBusy(false);
            if (inDialog) controller.hide();
            else {
                const heading = document.querySelector("[data-records-heading]");
                if (heading) heading.focus({ preventScroll: true });
            }
        } catch (error) {
            const message = error.message || "The request could not be completed. Check your connection and try again.";
            formError.textContent = message;
            formError.hidden = false;
            if (!inDialog) notice(message, true);
        } finally {
            setBusy(false);
            button.disabled = false;
            label.textContent = originalLabel;
            form.removeAttribute("aria-busy");
        }
    });

    // One-Click Copy, Including Internal HTTP Hosts without Clipboard API Support.
    document.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-copy-client]");
        if (!button) return;
        const text = button.dataset.copyClient;
        // Copy Feedback: Update the label without removing its icon.
        const label = button.querySelector("[data-copy-label]") || button;
        const oldLabel = label.dataset.copyOriginalLabel || label.textContent;
        label.dataset.copyOriginalLabel = oldLabel;
        try {
            if (navigator.clipboard && window.isSecureContext)
                await navigator.clipboard.writeText(text);
            else {
                const textarea = document.createElement("textarea");
                textarea.value = text;
                textarea.readOnly = true;
                textarea.style.cssText = "position:fixed;left:-9999px;top:0";
                document.body.appendChild(textarea);
                textarea.select();
                try {
                    if (!document.execCommand("copy"))
                        throw new Error("Clipboard unavailable");
                } finally {
                    textarea.remove();
                }
            }
            label.textContent = "Copied!";
            button.classList.add("is-copied");
            setTimeout(() => {
                label.textContent = oldLabel;
                button.classList.remove("is-copied");
            }, 1600);
        } catch (error) {
            window.prompt("Copy this account (Ctrl+C, then Enter):", text);
        }
    });

    // Dashboard chart filter: apply as soon as the month or year changes.
    document.addEventListener("change", (event) => {
        const form = event.target.closest("form[data-auto-submit]");
        if (!form || !event.target.matches("select, input[type=month]")) return;
        if (event.target.type === "month" && !event.target.value) return;
        if (form.requestSubmit) form.requestSubmit();
        else form.submit();
    });
})();
