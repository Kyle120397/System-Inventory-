/* Liquid dropdown: replaces single-choice <select class="form-select"> controls
   inside a .it-form-panel with an animated menu. The native select stays in the
   form (hidden) and keeps its name, value and change events, so server-side
   handling and other scripts listening to the select are unchanged. */
(function () {
    function optionLabel(option) {
        return (option.textContent || "").replace(/ /g, " ").trim();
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
        label.classList.toggle("is-placeholder", !select.value);
        wrap.querySelectorAll(".it-liquid-option").forEach(function (btn) {
            btn.setAttribute("aria-selected", btn.getAttribute("data-value") === select.value ? "true" : "false");
        });
    }

    function enhance(select) {
        if (select.closest(".it-liquid-select") || select.multiple || select.hidden || select.disabled) return;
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
        var labelledBy = select.id && document.querySelector('label[for="' + select.id + '"]');
        if (labelledBy) {
            trigger.setAttribute("aria-label", (labelledBy.textContent || "").trim());
        }
        trigger.innerHTML = '<span class="it-liquid-value"></span><span class="it-liquid-chevron" aria-hidden="true"></span>';

        var menu = document.createElement("div");
        menu.className = "it-liquid-menu";
        menu.setAttribute("role", "listbox");
        menu.hidden = true;

        function addOption(option) {
            var item = document.createElement("button");
            item.type = "button";
            item.className = "it-liquid-option";
            item.setAttribute("role", "option");
            item.setAttribute("data-value", option.value);
            item.textContent = optionLabel(option);
            if (option.disabled) item.disabled = true;
            item.addEventListener("click", function () {
                select.value = option.value;
                select.dispatchEvent(new Event("change", { bubbles: true }));
                syncValue(wrap);
                closeMenu(wrap);
                trigger.focus();
            });
            menu.appendChild(item);
        }

        // Keep <optgroup> labels as section headings inside the menu.
        Array.prototype.forEach.call(select.children, function (child) {
            if (child.tagName === "OPTGROUP") {
                var group = document.createElement("div");
                group.className = "it-liquid-group";
                group.textContent = child.label;
                menu.appendChild(group);
                Array.prototype.forEach.call(child.children, addOption);
            } else if (child.tagName === "OPTION") {
                addOption(child);
            }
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

    // Re-runnable so dialogs that load their form later (Records) get the same dropdowns.
    window.itLiquidSelectInit = function (root) {
        (root || document).querySelectorAll(".it-form-panel select.form-select:not([multiple])").forEach(enhance);
    };
    window.itLiquidSelectInit(document);

    document.addEventListener("click", function (event) {
        if (!event.target.closest(".it-liquid-select")) closeAll();
    });
    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") closeAll();
    });
})();
