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
    // Preserve the user's position when a schedule form submits and the page reloads.
    const scrollStateKey = "technicalScheduleScrollState";
    const tableScroll = document.querySelector(".schedule-table-scroll");

    function saveScrollState() {
        const state = {
            pageY: window.scrollY || 0,
            tableLeft: tableScroll ? tableScroll.scrollLeft : 0,
            tableTop: tableScroll ? tableScroll.scrollTop : 0,
        };
        sessionStorage.setItem(scrollStateKey, JSON.stringify(state));
    }

    document.querySelectorAll("form").forEach(function (form) {
        if (form.closest(".schedule-page") || form.id === "scheduleEditForm" || form.classList.contains("schedule-add-row-form")) {
            form.addEventListener("submit", saveScrollState);
        }
    });

    const savedScrollState = sessionStorage.getItem(scrollStateKey);
    if (savedScrollState) {
        sessionStorage.removeItem(scrollStateKey);
        try {
            const state = JSON.parse(savedScrollState);
            requestAnimationFrame(function () {
                window.scrollTo(0, state.pageY || 0);
                if (tableScroll) {
                    tableScroll.scrollLeft = state.tableLeft || 0;
                    tableScroll.scrollTop = state.tableTop || 0;
                }
            });
        } catch (error) {
            // Ignore stale or invalid saved state.
        }
    }

})();
