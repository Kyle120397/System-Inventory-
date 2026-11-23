/* "View all" toggles on the dashboard lists: show the first 8 rows, expand to the rest. */
(function () {
    document.querySelectorAll("[data-expand]").forEach(function (box) {
        var button = box.querySelector("[data-toggle-all]");
        if (!button) return;
        var count = box.querySelector(".cm-rank-count");
        var total = count.dataset.total;
        var expanded = false;
        button.addEventListener("click", function () {
            expanded = !expanded;
            box.querySelectorAll(".cm-extra").forEach(function (row) { row.hidden = !expanded; });
            button.textContent = expanded ? "Show less" : "View all " + total;
            if (expanded) count.textContent = "Showing all " + total + " " + count.dataset.noun;
            else count.textContent = "Showing 8 of " + total + " " + count.dataset.noun;
        });
    });
})();

/* "Copy all": every row of the ranked list as "Label: count", one per line (including rows hidden by View all). */
(function () {
    document.querySelectorAll("[data-copy-ranked]").forEach(function (button) {
        button.addEventListener("click", function () {
            var card = button.closest("section");
            var lines = Array.prototype.map.call(card.querySelectorAll(".cm-rank li"), function (li) {
                var label = li.querySelector(".cm-rank-label").textContent.trim();
                var value = li.querySelector(".cm-rank-value").textContent.trim();
                return label + ": " + value;
            });
            var text = lines.join("\n");
            var label = button.querySelector("span");
            function done(ok) {
                label.textContent = ok ? "Copied!" : "Copy failed";
                setTimeout(function () { label.textContent = "Copy all"; }, 1800);
            }
            function fallback() {
                var area = document.createElement("textarea");
                area.value = text;
                area.style.position = "fixed";
                area.style.opacity = "0";
                document.body.appendChild(area);
                area.select();
                var ok = false;
                try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
                document.body.removeChild(area);
                done(ok);
            }
            if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(function () { done(true); }, fallback);
            else fallback();
        });
    });
})();
