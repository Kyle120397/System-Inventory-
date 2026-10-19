/* User Menu: Keep the dropdown visible outside a scrolling/collapsed sidebar. */
(function () {
    "use strict";
    if (!window.bootstrap) return;
    document.querySelectorAll(".account-trigger").forEach((toggle) => {
        bootstrap.Dropdown.getOrCreateInstance(toggle, {
            popperConfig: (configuration) => ({
                ...configuration,
                strategy: "fixed",
                modifiers: [
                    ...configuration.modifiers,
                    { name: "preventOverflow", options: { boundary: document.documentElement, padding: 12 } },
                ],
            }),
        });
    });
})();
