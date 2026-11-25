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
