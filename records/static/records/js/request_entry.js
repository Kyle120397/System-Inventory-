/* Inline Request Entry: Fast repeated entry, validation focus, and draft protection. */
(function () {
    "use strict";
    const form = document.querySelector("[data-request-entry-form]");
    if (!form) return;
    let submitting = false;
    function snapshot() {
        return JSON.stringify(Array.from(form.elements)
            .filter((field) => field.name && !["hidden", "submit", "button"].includes(field.type))
            .map((field) => [field.name, field.value]));
    }
    const baseline = snapshot();
    const error = form.querySelector("[data-entry-errors]");
    function focusEntry() {
        if (error) error.focus();
        else if (form.hasAttribute("data-entry-ready")) form.elements.client_entry.focus();
    }

    form.addEventListener("keydown", (event) => {
        if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
            event.preventDefault();
            if (!submitting) form.requestSubmit();
        }
    });
    form.addEventListener("submit", (event) => {
        if (submitting) { event.preventDefault(); return; }
        submitting = true;
        form.querySelector("button[type=submit]").disabled = true;
    });
    window.addEventListener("beforeunload", (event) => {
        if (!submitting && (error || snapshot() !== baseline)) {
            event.preventDefault();
            event.returnValue = "";
        }
    });
    // A browser history restore must allow the next save.
    window.addEventListener("pageshow", () => {
        submitting = false;
        form.querySelector("button[type=submit]").disabled = false;
        // Fragment navigation runs after DOMContentLoaded and otherwise steals focus.
        focusEntry();
    });
})();
