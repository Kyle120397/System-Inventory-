/* Chat log form: saves one chat at a time, then reloads so the recent list updates. */
(function () {
    var form = document.getElementById("cmLogForm");
    var statusEl = document.getElementById("cmGridStatus");
    var csrf = form ? form.querySelector("input[name=csrfmiddlewaretoken]").value : "";
    var submitBtn = form ? form.querySelector("button[type=submit]") : null;

    function say(text) { if (statusEl) statusEl.textContent = text || ""; }

    // Searchable concern picker: a text box filters the list, the hidden input holds the id.
    var combo = document.getElementById("cmConcernCombo");
    if (!combo) return;
    var concernInput = document.getElementById("cmConcern");
    var search = document.getElementById("cmConcernSearch");
    var menu = document.getElementById("cmConcernList");
    var options = Array.prototype.slice.call(menu.querySelectorAll(".cm-combo-option"));
    var emptyMsg = menu.querySelector(".cm-combo-empty");
    var active = -1;

    function visible() { return options.filter(function (o) { return !o.hidden; }); }
    function setActive(i) {
        var list = visible();
        options.forEach(function (o) { o.classList.remove("is-active"); });
        active = list.length ? (i + list.length) % list.length : -1;
        if (active >= 0) { list[active].classList.add("is-active"); list[active].scrollIntoView({ block: "nearest" }); }
    }
    function filter() {
        var q = search.value.trim().toLowerCase();
        if (concernInput.value && search.value === concernInput.dataset.label) q = "";
        options.forEach(function (o) { o.hidden = q && o.dataset.label.toLowerCase().indexOf(q) === -1; });
        menu.querySelectorAll("[data-group]").forEach(function (g) { g.hidden = !g.querySelector(".cm-combo-option:not([hidden])"); });
        emptyMsg.hidden = visible().length > 0;
        setActive(0);
    }
    function openMenu() { menu.hidden = false; search.setAttribute("aria-expanded", "true"); filter(); }
    function closeMenu() {
        menu.hidden = true;
        search.setAttribute("aria-expanded", "false");
        search.value = concernInput.dataset.label || "";
    }
    function choose(option) {
        concernInput.value = option.dataset.value;
        concernInput.dataset.label = option.dataset.label;
        search.value = option.dataset.label;
        options.forEach(function (o) { o.setAttribute("aria-selected", o === option ? "true" : "false"); });
        closeMenu();
    }
    search.addEventListener("focus", function () { search.select(); openMenu(); });
    search.addEventListener("input", function () { concernInput.value = ""; delete concernInput.dataset.label; if (menu.hidden) openMenu(); else filter(); });
    search.addEventListener("keydown", function (e) {
        if (e.key === "ArrowDown") { e.preventDefault(); if (menu.hidden) openMenu(); else setActive(active + 1); }
        else if (e.key === "ArrowUp") { e.preventDefault(); setActive(active - 1); }
        else if (e.key === "Enter" && !menu.hidden) { e.preventDefault(); var list = visible(); if (list[active]) choose(list[active]); }
        else if (e.key === "Escape") { closeMenu(); }
    });
    menu.addEventListener("mousedown", function (e) { e.preventDefault(); });
    menu.addEventListener("click", function (e) { var o = e.target.closest(".cm-combo-option"); if (o) choose(o); });
    document.addEventListener("click", function (e) { if (!combo.contains(e.target) && !menu.hidden) closeMenu(); });
    search.addEventListener("blur", function () { if (!menu.hidden) closeMenu(); });

    // The edit page has the picker but saves with a normal form post.
    if (!form) {
        var editForm = combo.closest("form");
        if (editForm) editForm.addEventListener("submit", function (e) { if (!concernInput.value) { e.preventDefault(); search.focus(); search.setCustomValidity("Choose a concern from the list."); search.reportValidity(); search.setCustomValidity(""); } });
        return;
    }
    form.addEventListener("submit", function (e) {
        e.preventDefault();
        if (!concernInput.value) { say("Choose a concern from the list."); search.focus(); return; }
        if (!form.elements.date.value || !form.elements.time.value) { say("Date and time are required."); return; }
        var data = new FormData();
        data.append("csrfmiddlewaretoken", csrf);
        ["local", "facebook_name", "concern", "date", "time", "remarks"].forEach(function (n) { data.append(n, form.elements[n].value); });
        submitBtn.disabled = true;
        say("Saving…");
        fetch(form.dataset.saveUrl, { method: "POST", body: data, credentials: "same-origin" })
            .then(function (r) { return r.json().catch(function () { return { ok: false }; }).then(function (j) { return { status: r.status, body: j }; }); })
            .then(function (res) {
                if (res.body.ok) { window.location.reload(); return; }
                submitBtn.disabled = false;
                var errs = res.body.errors || {};
                var first = Object.keys(errs)[0];
                say(first && errs[first][0] ? first + ": " + errs[first][0].message : "Could not save this chat.");
            })
            .catch(function () { submitBtn.disabled = false; say("Network problem. The chat was not saved."); });
    });

    var table = document.querySelector(".cm-recent table");
    if (table) {
        table.addEventListener("click", function (e) {
            var button = e.target.closest(".cm-row-delete");
            if (!button) return;
            if (!window.confirm("Delete this chat?")) return;
            var row = button.closest("tr");
            var data = new FormData();
            data.append("csrfmiddlewaretoken", csrf);
            fetch(form.dataset.deleteUrl.replace("/0/", "/" + row.dataset.id + "/"), { method: "POST", body: data, credentials: "same-origin" })
                .then(function (r) { if (!r.ok) throw new Error(); window.location.reload(); })
                .catch(function () { say("Could not delete this chat."); });
        });
    }
})();
