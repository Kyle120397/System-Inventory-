(function () {
    "use strict";

    // On DOMContentLoaded, set up counters for all [data-maxlength] inputs/texareas inside forms
    document.addEventListener("DOMContentLoaded", function () {
        setupCounters();
    });

    function setupCounters() {
        // Collect all forms on the page that contain [data-maxlength] fields
        var forms = document.querySelectorAll("form");

        forms.forEach(function (form) {
            // Find all inputs/texareas with data-maxlength inside this form
            var fields = form.querySelectorAll(
                "[data-maxlength]:not(:disabled)"
            );

            fields.forEach(function (field) {
                // Generate a stable counter id if the field has no id
                if (!field.id) {
                    field.id = "id_" + generateId();
                }

                // Create counter element
                var counterId = field.id + "-counter";
                var existingCounter = document.getElementById(counterId);
                if (existingCounter) {
                    // Counter already exists (e.g., from a previous render), skip
                    return;
                }

                var counter = document.createElement("div");
                counter.className = "ml-counter";
                counter.id = counterId;
                counter.setAttribute("aria-live", "polite");
                counter.setAttribute("aria-describedby", field.id);
                counter.textContent = "0 / " + field.getAttribute("data-maxlength");

                // Insert counter after the field
                // If the field is inside a div.form-control wrapper, insert after it
                // Otherwise insert after the field itself
                var parent = field.parentElement;
                if (parent && parent.classList && parent.classList.contains("input-group")) {
                    // For inputs in input-group, insert after the wrapper div
                    var wrapper = parent;
                    if (wrapper.nextElementSibling) {
                        wrapper.parentNode.insertBefore(counter, wrapper.nextElementSibling);
                    } else {
                        wrapper.parentNode.appendChild(counter);
                    }
                } else if (parent && parent.tagName === "DIV") {
                    // Field is inside a div (common in Django horizontal forms)
                    if (parent.nextElementSibling) {
                        parent.parentNode.insertBefore(counter, parent.nextElementSibling);
                    } else {
                        parent.parentNode.appendChild(counter);
                    }
                } else {
                    // Insert after the field directly
                    if (field.nextElementSibling) {
                        field.parentNode.insertBefore(counter, field.nextElementSibling);
                    } else {
                        field.parentNode.appendChild(counter);
                    }
                }

                // Initial update
                updateCounter(field, counter);

                // Add input event listener for live updates
                field.addEventListener("input", function () {
                    updateCounter(field, counter);
                });

                // Also handle change for pastes etc. (input fires for paste too, but also for programmatic .value=)
                field.addEventListener("change", function () {
                    updateCounter(field, counter);
                });
            });
        });

        // Add submit listener to each form to block submission if any field over limit
        forms.forEach(function (form) {
            form.addEventListener("submit", function (e) {
                var hasOverLimit = false;
                var firstOverField = null;
                var firstOverCounter = null;

                // Check all [data-maxlength] fields in this form
                var fields = form.querySelectorAll(
                    "[data-maxlength]:not(:disabled)"
                );

                fields.forEach(function (field) {
                    var max = parseInt(field.getAttribute("data-maxlength"), 10);
                    var value = field.value || "";
                    var len = String(value).length;

                    if (len > max) {
                        hasOverLimit = true;
                        if (!firstOverField) {
                            firstOverField = field;
                            firstOverCounter = document.getElementById(field.id + "-counter");
                        }
                    }
                });

                if (hasOverLimit && firstOverField) {
                    e.preventDefault();

                    // Focus the first offending field
                    firstOverField.focus();

                    // Show inline error message
                    var labelText = getFieldLabel(firstOverField);
                    var maxVal = firstOverField.getAttribute("data-maxlength");

                    // Create error element
                    var errorId = firstOverField.id + "-ml-error";
                    var existingError = document.getElementById(errorId);
                    if (!existingError) {
                        var error = document.createElement("div");
                        error.className = "ml-error";
                        error.id = errorId;
                        error.setAttribute("role", "alert");
                        error.textContent = labelText + " is " + len + " characters over the maximum of " + maxVal + ".";
                        // Insert after the counter
                        var counter = document.getElementById(firstOverField.id + "-counter");
                        if (counter && counter.nextElementSibling) {
                            counter.parentNode.insertBefore(error, counter.nextElementSibling);
                        } else if (counter) {
                            counter.parentNode.appendChild(error);
                        } else {
                            firstOverField.parentNode.appendChild(error);
                        }
                    } else {
                        // Update existing error text
                        existingError.textContent =
                            labelText + " is " + len + " characters over the maximum of " + maxVal + ".";
                    }

                    // Set aria-invalid on the field
                    firstOverField.setAttribute("aria-invalid", "true");
                }
            });
        });
    }

    function updateCounter(field, counter) {
        var max = parseInt(field.getAttribute("data-maxlength"), 10);
        var value = field.value || "";
        var len = String(value).length;

        // Update counter text
        counter.textContent = len + " / " + max;

        // Remove previous state classes
        counter.classList.remove("ml-counter--warn", "ml-counter--over");

        // Apply state classes
        if (len >= max) {
            // Over or exactly at limit
            counter.classList.add("ml-counter--over");
            field.setAttribute("aria-invalid", "true");
        } else if (len >= Math.ceil(max * 0.9)) {
            // Warning threshold (≥ 90%)
            counter.classList.add("ml-counter--warn");
            // Do NOT set aria-invalid here — user hasn't exceeded yet
        } else {
            // Normal — under 90%
            // Ensure aria-invalid is not set
            field.removeAttribute("aria-invalid");
        }
    }

    function getFieldLabel(field) {
        // Try to get the label from the associated <label> element
        var label = field.getAttribute("aria-label");
        if (label) return label;

        // Try the <label> for attribute pointing to this field's id
        var labelEl = document.querySelector("label[for='" + field.id + "']");
        if (labelEl) {
            return labelEl.textContent || labelEl.innerText || "";
        }

        // Fall back to the field's placeholder or a reasonable default
        var placeholder = field.getAttribute("placeholder");
        if (placeholder) return placeholder;

        // Last resort: use the field name
        return "Field";
    }

    // Generate a simple unique ID suffix
    function generateId() {
        var text = "";
        var possible = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
        for (var i = 0; i < 8; i++) {
            text += possible.charAt(Math.floor(Math.random() * possible.length));
        }
        return text;
    }
})();