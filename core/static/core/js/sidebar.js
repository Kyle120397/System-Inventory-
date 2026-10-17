/* Collapsible sidebar state and accessibility helpers. */
document.addEventListener("DOMContentLoaded", function () {
    const sidebar = document.getElementById("sidebar");
    const toggle = document.getElementById("sidebarToggle");

    if (!sidebar || !toggle) {
        return;
    }

    try {
        if (localStorage.getItem("sidebarCollapsed") === "true") {
            sidebar.classList.add("collapsed");
        }
    } catch (error) {
        // The sidebar still works when browser storage is unavailable.
    }

    function syncToggleTitle() {
        const collapsed = sidebar.classList.contains("collapsed");
        const label = collapsed ? "Expand sidebar" : "Collapse sidebar";
        toggle.title = label;
        toggle.setAttribute("aria-label", label);
    }

    syncToggleTitle();

    toggle.addEventListener("click", function () {
        sidebar.classList.toggle("collapsed");

        try {
            localStorage.setItem(
                "sidebarCollapsed",
                sidebar.classList.contains("collapsed")
            );
        } catch (error) {
            // Ignore storage errors; the current page still updates normally.
        }

        syncToggleTitle();
    });
});
