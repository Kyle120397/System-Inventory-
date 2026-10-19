/* Sidebar State: Desktop Preference and a Collapsible Mobile Rail */
(function () {
    "use strict";
    const sidebar = document.getElementById("sidebar");
    const toggle = document.getElementById("sidebarToggle");
    if (!sidebar || !toggle) return;

    const narrow = window.matchMedia("(max-width: 640px)");
    let desktopCollapsed = false;
    try { desktopCollapsed = localStorage.getItem("sidebarCollapsed") === "true"; }
    catch (error) { /* Navigation still works without browser storage. */ }

    function syncToggle() {
        const collapsed = sidebar.classList.contains("collapsed");
        const label = collapsed ? "Expand sidebar" : "Collapse sidebar";
        toggle.title = label;
        toggle.setAttribute("aria-label", label);
        toggle.setAttribute("aria-expanded", String(!collapsed));
        toggle.setAttribute("aria-controls", sidebar.id);
    }
    function setCollapsed(collapsed) {
        sidebar.classList.toggle("collapsed", collapsed);
        syncToggle();
    }
    function restoreLayout() { setCollapsed(narrow.matches || desktopCollapsed); }
    restoreLayout();

    toggle.addEventListener("click", function () {
        setCollapsed(!sidebar.classList.contains("collapsed"));
        if (!narrow.matches) {
            desktopCollapsed = sidebar.classList.contains("collapsed");
            try { localStorage.setItem("sidebarCollapsed", String(desktopCollapsed)); }
            catch (error) { /* The current page remains usable. */ }
        }
    });
    narrow.addEventListener("change", restoreLayout);
    document.addEventListener("pointerdown", function (event) {
        if (narrow.matches && !sidebar.contains(event.target)) setCollapsed(true);
    });
    document.addEventListener("keydown", function (event) {
        // The account dropdown handles its own Escape key and focus return.
        if (event.key === "Escape" && event.target.closest(".account-dropdown")) return;
        if (event.key === "Escape" && narrow.matches && !sidebar.classList.contains("collapsed")) {
            setCollapsed(true);
            toggle.focus();
        }
    });
})();
