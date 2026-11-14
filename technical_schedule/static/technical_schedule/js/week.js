// Technical Schedule week view: select a day without reloading, collapse team groups.
(function () {
    "use strict";

    const page = document.querySelector("[data-week-page]");
    if (!page) return;

    // Day Selection: updates the column tint, the summary strip and the timeline.
    function selectDay(iso, updateUrl) {
        if (!iso) return;
        page.dataset.selected = iso;
        page.querySelectorAll(".wk-grid [data-day]").forEach(function (cell) {
            cell.classList.toggle("is-selected", cell.dataset.day === iso);
        });
        page.querySelectorAll("[data-select-day]").forEach(function (button) {
            button.setAttribute("aria-pressed", button.dataset.selectDay === iso ? "true" : "false");
        });
        page.querySelectorAll("[data-day-panel]").forEach(function (panel) {
            panel.hidden = panel.dataset.dayPanel !== iso;
        });
        if (updateUrl && window.history && window.history.replaceState) {
            const url = new URL(window.location.href);
            url.searchParams.delete("week");
            url.searchParams.set("day", iso);
            window.history.replaceState(null, "", url);
        }
    }

    page.addEventListener("click", function (event) {
        const button = event.target.closest("[data-select-day]");
        if (button) {
            selectDay(button.dataset.selectDay, true);
            return;
        }
        const cell = event.target.closest(".wk-cell[data-day]");
        if (cell) selectDay(cell.dataset.day, true);
    });

    // Team Groups: collapse state is remembered per browser when storage is available.
    const storageKey = "schedule-week-collapsed";
    let collapsed = [];
    try {
        collapsed = JSON.parse(window.localStorage.getItem(storageKey) || "[]");
    } catch (error) {
        collapsed = [];
    }

    function setGroup(button, open) {
        const group = button.closest(".wk-group");
        button.setAttribute("aria-expanded", open ? "true" : "false");
        if (group) group.classList.toggle("is-collapsed", !open);
    }

    page.querySelectorAll("[data-toggle-team]").forEach(function (button) {
        if (collapsed.indexOf(button.dataset.toggleTeam) !== -1) setGroup(button, false);
        button.addEventListener("click", function () {
            const open = button.getAttribute("aria-expanded") !== "true";
            setGroup(button, open);
            const id = button.dataset.toggleTeam;
            collapsed = collapsed.filter(function (value) { return value !== id; });
            if (!open) collapsed.push(id);
            try {
                window.localStorage.setItem(storageKey, JSON.stringify(collapsed));
            } catch (error) {
                // Storage unavailable: the page still works, the choice just isn't remembered.
            }
        });
    });
})();
