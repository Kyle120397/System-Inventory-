(function () {
    "use strict";

    const monthPicker = document.getElementById("scheduleMonth");
    if (monthPicker) {
        monthPicker.addEventListener("change", function () {
            if (!monthPicker.value) return;
            const url = new URL(window.location.href);
            url.searchParams.set("month", monthPicker.value);
            url.searchParams.delete("day");
            url.searchParams.delete("edit");
            window.location.assign(url.toString());
        });
    }

    document.querySelectorAll("[data-print-schedule]").forEach(function (button) {
        button.addEventListener("click", function () {
            window.print();
        });
    });

    function applySelectColor(select) {
        const option = select.options[select.selectedIndex];
        select.style.backgroundColor = option.dataset.bg || "transparent";
        select.style.color = option.dataset.color || "inherit";
    }

    document.querySelectorAll(".schedule-shift-select").forEach(function (select) {
        applySelectColor(select);
        select.addEventListener("change", function () {
            applySelectColor(select);
        });
    });
})();
