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
