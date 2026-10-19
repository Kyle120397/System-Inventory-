/* Password Visibility: Each control reveals only its adjacent field. */
(function () {
    "use strict";
    document.querySelectorAll("[data-password-target]").forEach(function (button) {
        const input = document.getElementById(button.dataset.passwordTarget);
        if (!input) return;
        button.addEventListener("click", function () {
            const visible = input.type === "password";
            input.type = visible ? "text" : "password";
            button.setAttribute("aria-pressed", String(visible));
            const label = (visible ? "Hide " : "Show ") + button.dataset.passwordLabel.toLowerCase();
            button.setAttribute("aria-label", label);
            button.title = label;
            button.querySelector("i").className = "bi " + (visible ? "bi-eye-slash" : "bi-eye");
        });
    });
})();
