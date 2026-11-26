// Release form helpers. The form also works without this script: the server
// accepts a typed or scanned serial/MAC and validates everything.
(function () {
    "use strict";
    var form = document.querySelector("[data-release-form]");
    if (!form) {
        return;
    }
    var product = form.querySelector("[data-release-product]");
    var activity = form.querySelector("select[name='activity']");
    var picker = form.querySelector("[data-unit-picker]");
    var results = form.querySelector("[data-unit-results]");
    var unitBlocks = form.querySelectorAll("[data-unit-mode='units']");
    var typedBlocks = form.querySelectorAll("[data-unit-mode='typed']");
    var pulled = form.querySelector("[data-pulled-section]");
    var searchUrl = form.getAttribute("data-unit-search-url");
    var TAKE_BACK = ["troubleshoot_change_modem", "replacement", "pull_out", "troubleshoot_extra"];
    var timer = null;

    function selectedOption() {
        return product && product.selectedIndex >= 0 ? product.options[product.selectedIndex] : null;
    }

    // Counted equipment: unit picker. Count pending: typed serial/MAC.
    function updateMode() {
        var option = selectedOption();
        var tracks = option && option.value ? option.getAttribute("data-tracks") === "1" : true;
        unitBlocks.forEach(function (el) { el.hidden = !tracks; });
        typedBlocks.forEach(function (el) { el.hidden = tracks; });
        if (results) { results.hidden = true; }
    }

    // Highlight the "taken from the customer" section for activities that take a unit back.
    function updatePulled() {
        if (pulled && activity) {
            pulled.classList.toggle("is-expected", TAKE_BACK.indexOf(activity.value) !== -1);
        }
    }

    function showResults(items) {
        results.innerHTML = "";
        if (!items.length) {
            var empty = document.createElement("li");
            empty.className = "inv-help px-2 py-1";
            empty.textContent = "No In Stock units match.";
            results.appendChild(empty);
        }
        items.forEach(function (item) {
            var li = document.createElement("li");
            var button = document.createElement("button");
            button.type = "button";
            var main = document.createElement("span");
            main.className = "inv-mono";
            main.textContent = item.value;
            var sub = document.createElement("span");
            sub.className = "inv-subline";
            sub.textContent = item.received ? "Received " + item.received : "";
            button.appendChild(main);
            button.appendChild(sub);
            button.addEventListener("click", function () {
                picker.value = item.value;
                results.hidden = true;
                picker.focus();
            });
            li.appendChild(button);
            results.appendChild(li);
        });
        results.hidden = false;
    }

    function search() {
        var option = selectedOption();
        if (!option || !option.value || option.getAttribute("data-tracks") !== "1") {
            return;
        }
        var url = searchUrl + "?product=" + encodeURIComponent(option.value) + "&q=" + encodeURIComponent(picker.value.trim());
        fetch(url, { headers: { "X-Requested-With": "XMLHttpRequest" }, credentials: "same-origin" })
            .then(function (response) { return response.ok ? response.json() : { results: [] }; })
            .then(function (data) { showResults(data.results || []); })
            .catch(function () { results.hidden = true; });
    }

    if (product) {
        product.addEventListener("change", function () {
            if (picker) { picker.value = ""; }
            updateMode();
        });
    }
    if (activity) {
        activity.addEventListener("change", updatePulled);
    }
    if (picker && results) {
        picker.addEventListener("input", function () {
            clearTimeout(timer);
            timer = setTimeout(search, 200);
        });
        picker.addEventListener("focus", search);
        picker.addEventListener("keydown", function (event) {
            if (event.key === "Escape") { results.hidden = true; }
        });
        document.addEventListener("click", function (event) {
            if (!results.contains(event.target) && event.target !== picker) { results.hidden = true; }
        });
    }
    updateMode();
    updatePulled();
})();
