// Filter forms marked [data-auto-filter] apply as soon as a dropdown changes,
// and a release's quick status form [data-quick-status] saves when its status changes.
// Both still work without JavaScript (Search / Set buttons).
(function () {
    "use strict";
    document.querySelectorAll("form[data-auto-filter], form[data-quick-status]").forEach(function (form) {
        form.querySelectorAll("select").forEach(function (select) {
            select.addEventListener("change", function () {
                if (form.requestSubmit) {
                    form.requestSubmit();
                } else {
                    form.submit();
                }
            });
        });
    });
})();
