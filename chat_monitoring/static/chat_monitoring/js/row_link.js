/* Table rows with data-href open that page when clicked (or Enter is pressed on the focused row). */
(function () {
    function go(row) { window.location.href = row.dataset.href; }
    document.addEventListener("click", function (e) {
        var row = e.target.closest("tr[data-href]");
        if (!row || e.target.closest("a, button, input, select, textarea")) return;
        if (window.getSelection && String(window.getSelection())) return;
        go(row);
    });
    document.addEventListener("keydown", function (e) {
        var row = e.target.closest && e.target.closest("tr[data-href]");
        if (row && e.target === row && e.key === "Enter") go(row);
    });
})();
