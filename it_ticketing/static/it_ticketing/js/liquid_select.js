(function () {
    if (!document.body || document.body.getAttribute("data-module") !== "it_ticketing") return;

    function optionLabel(option) {
        return (option.textContent || "").replace(/\u00a0/g, " ").trim();
    }

    function closeAll(except) {
        document.querySelectorAll(".it-liquid-select.is-open").forEach(function (wrap) {
            if (wrap !== except) closeMenu(wrap);
        });
    }

    function closeMenu(wrap) {
        wrap.classList.remove("is-open");
        var trigger = wrap.querySelector(".it-liquid-trigger");
        var menu = wrap.querySelector(".it-liquid-menu");
        if (trigger) trigger.setAttribute("aria-expanded", "false");
        if (menu) menu.hidden = true;
    }

    function openMenu(wrap) {
        closeAll(wrap);
        wrap.classList.add("is-open");
        var trigger = wrap.querySelector(".it-liquid-trigger");
        var menu = wrap.querySelector(".it-liquid-menu");
        if (trigger) trigger.setAttribute("aria-expanded", "true");
        if (menu) menu.hidden = false;
        var selected = menu && menu.querySelector('[aria-selected="true"]');
        if (selected) selected.focus();
    }

    function syncValue(wrap) {
        var select = wrap.querySelector("select");
        var label = wrap.querySelector(".it-liquid-value");
        if (!select || !label) return;
        var chosen = select.options[select.selectedIndex];
        label.textContent = chosen ? optionLabel(chosen) : "";
        wrap.querySelectorAll(".it-liquid-option").forEach(function (btn) {
            btn.setAttribute("aria-selected", btn.getAttribute("data-value") === select.value ? "true" : "false");
        });
    }

    function enhance(select) {
        if (select.closest(".it-liquid-select") || select.multiple || select.hidden) return;
        var wrap = document.createElement("div");
        wrap.className = "it-liquid-select";
        select.parentNode.insertBefore(wrap, select);
        wrap.appendChild(select);
        select.classList.add("it-liquid-native");
        select.setAttribute("tabindex", "-1");
        select.setAttribute("aria-hidden", "true");

        var trigger = document.createElement("button");
        trigger.type = "button";
        trigger.className = "it-liquid-trigger";
        trigger.setAttribute("aria-haspopup", "listbox");
        trigger.setAttribute("aria-expanded", "false");
        trigger.innerHTML = '<span class="it-liquid-value"></span><span class="it-liquid-chevron" aria-hidden="true"></span>';

        var menu = document.createElement("div");
        menu.className = "it-liquid-menu";
        menu.setAttribute("role", "listbox");
        menu.hidden = true;
        Array.prototype.forEach.call(select.options, function (option) {
            var item = document.createElement("button");
            item.type = "button";
            item.className = "it-liquid-option";
            item.setAttribute("role", "option");
            item.setAttribute("data-value", option.value);
            item.textContent = optionLabel(option);
            item.addEventListener("click", function () {
                select.value = option.value;
                select.dispatchEvent(new Event("change", { bubbles: true }));
                syncValue(wrap);
                closeMenu(wrap);
                trigger.focus();
            });
            menu.appendChild(item);
        });

        wrap.appendChild(trigger);
        wrap.appendChild(menu);
        syncValue(wrap);

        trigger.addEventListener("click", function () {
            if (wrap.classList.contains("is-open")) closeMenu(wrap);
            else openMenu(wrap);
        });
        select.addEventListener("change", function () { syncValue(wrap); });
    }

    document.querySelectorAll(".it-form-panel select.form-select:not([multiple])").forEach(enhance);

    document.addEventListener("click", function (event) {
        if (!event.target.closest(".it-liquid-select")) closeAll();
    });
    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") closeAll();
    });
})();
