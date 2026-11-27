// Live "N units" counter under the bulk unit box. Saving works without it.
(function () {
    "use strict";
    var HEADER = /^(serial|serial #|serial no\.?|serial number|sn|s\/n)\b/i;

    function countUnits(text) {
        var lines = text.split(/\r?\n/).filter(function (line) { return line.trim() !== ""; });
        if (lines.length && HEADER.test(lines[0].trim())) {
            lines.shift();
        }
        return lines.length;
    }

    document.querySelectorAll("[data-unit-lines]").forEach(function (box) {
        var scope = box.closest("form") || document;
        var label = scope.querySelector("[data-unit-count]");
        if (!label) {
            return;
        }
        function update() {
            var count = countUnits(box.value);
            label.textContent = count ? count + (count === 1 ? " unit" : " units") : "";
        }
        box.addEventListener("input", update);
        update();
    });
})();

// Add stock: the units box follows the chosen product (its code, and whether a
// typed count is allowed for items without codes).
(function () {
    "use strict";
    var select = document.querySelector("[data-stock-product]");
    if (!select) {
        return;
    }
    var form = select.closest("form");
    var label = form.querySelector("[data-unit-label]");
    var help = form.querySelector("[data-unit-help]");
    var box = form.querySelector("[data-unit-lines]");
    var countField = form.querySelector("[data-unit-count-field]");
    var PLACEHOLDERS = { mac: "08:8A:F1:BA:96:13", pon: "GPON003AFADD" };

    function update() {
        var option = select.options[select.selectedIndex];
        var chosen = option && option.value;
        var kindLabel = chosen ? option.getAttribute("data-kind-label") : "";
        if (label) {
            label.textContent = chosen ? kindLabel + ", one per line" : "Units, one per line";
        }
        if (help) {
            help.textContent = chosen ? kindLabel + " of each unit." : "Choose the product first.";
        }
        if (box) {
            box.placeholder = chosen ? (PLACEHOLDERS[option.getAttribute("data-kind")] || "One S/N per line") : "";
        }
        if (countField) {
            countField.hidden = Boolean(chosen && option.getAttribute("data-serialized"));
        }
    }
    select.addEventListener("change", update);
    update();
})();

