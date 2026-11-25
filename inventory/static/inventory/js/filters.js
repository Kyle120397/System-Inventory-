// Filter forms marked [data-auto-filter] apply as soon as a dropdown changes.
// The Search button still works without JavaScript.
(function () {
    "use strict";
    document.querySelectorAll("form[data-auto-filter]").forEach(function (form) {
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
