/* Schedule editor: quick fill, member dialogs, unsaved edits, and grab scrolling. */
(function () {
    "use strict";

    function initializeSchedule() {
        const page = document.querySelector("[data-schedule-page]");
        if (!page) return;

        // Modal Placement: keep dialogs above the shared page's stacking context.
        document.querySelectorAll(".schedule-modal").forEach(function (modal) {
            document.body.appendChild(modal);
        });

        const mainForm = document.getElementById("scheduleEditForm");
        const tableScroll = page.querySelector(".schedule-table-scroll");
        const panHandle = page.querySelector("[data-pan-handle]");
        const monthStart = page.dataset.monthStart;
        const monthEnd = page.dataset.monthEnd;
        const selects = Array.from(
            page.querySelectorAll(".schedule-shift-select"),
        );
        const nameInputs = Array.from(
            page.querySelectorAll("[data-member-name-input]"),
        );
        const baseline = new Map(
            selects.concat(nameInputs).map(function (field) {
                return [field, field.value];
            }),
        );
        const undoStack = [];
        let dirty = false;
        let submitting = false;
        let fillRow = null;
        let optionsRow = null;

        function memberRow(id) {
            return Array.from(page.querySelectorAll("[data-member-row]")).find(
                function (row) {
                    return row.dataset.memberRow === String(id);
                },
            );
        }

        function memberName(row) {
            return row.querySelector("[data-member-name-input]").value;
        }

        function applySelectColor(select) {
            const option = select.options[select.selectedIndex];
            // Narrow cells cut labels off; the tooltip shows the full one.
            select.title = option && option.value ? option.textContent.trim() : "";
            select.style.backgroundColor = option
                ? option.dataset.bg || "transparent"
                : "transparent";
            select.style.color = option
                ? option.dataset.color || "inherit"
                : "inherit";
        }

        function announce(message) {
            const notice = page.querySelector("[data-schedule-notice]");
            if (!notice) return;
            notice.textContent = message;
            notice.hidden = !message;
        }

        function refreshEditorState() {
            if (!mainForm) return;
            let shifts = 0;
            let names = 0;
            baseline.forEach(function (value, field) {
                const changed = field.value !== value;
                if (field.matches(".schedule-shift-select")) {
                    field.classList.toggle("is-unsaved", changed);
                    if (changed) shifts += 1;
                } else if (changed) {
                    names += 1;
                }
            });
            dirty = shifts + names > 0;
            page.querySelector("[data-unsaved-badge]").hidden = !dirty;
            page.querySelector("[data-save-schedule]").disabled = !dirty;
            const summary = page.querySelector("[data-save-summary]");
            const parts = [];
            if (shifts)
                parts.push(shifts + " date" + (shifts === 1 ? "" : "s"));
            if (names) parts.push(names + " name" + (names === 1 ? "" : "s"));
            summary.textContent = dirty
                ? parts.join(" and ") + " changed. Ready to save."
                : "No unsaved changes.";
            page.querySelector("[data-undo-fill]").hidden =
                undoStack.length === 0;
            document
                .querySelectorAll("[data-structure-warning]")
                .forEach(function (warning) {
                    warning.hidden = !dirty;
                });
            document
                .querySelectorAll("[data-structure-submit]")
                .forEach(function (button) {
                    button.disabled = dirty;
                });
        }

        // Custom shift: "Custom…" asks for the day's start and end time.
        const customModal = document.getElementById("scheduleCustomModal");
        const customForm = document.getElementById("scheduleCustomForm");
        let customSelect = null;
        let customApplied = false;

        function clockLabel(value) {
            const parts = value.split(":").map(Number);
            const hour = parts[0] % 12 || 12;
            const suffix = parts[0] < 12 ? "am" : "pm";
            return parts[1] ? hour + ":" + String(parts[1]).padStart(2, "0") + suffix : hour + suffix;
        }

        // Same rules as shift_style() in week.py: night, standard (8am-5pm), early, late, mid.
        function customStyle(start, end) {
            if (end <= start) return "night";
            if (start === "08:00" && end === "17:00") return "standard";
            if (start < "08:00") return "early";
            if (start >= "12:00") return "late";
            return "mid";
        }

        function openCustom(select) {
            if (!customModal || !customForm || !window.bootstrap) {
                select.value = select.dataset.prev || "";
                applySelectColor(select);
                return;
            }
            customSelect = select;
            customApplied = false;
            customForm.reset();
            const previous = select.dataset.prev || "";
            const match = /^custom:(\d{2}:\d{2})-(\d{2}:\d{2})$/.exec(previous);
            if (match) {
                customForm.querySelector("#customStart").value = match[1];
                customForm.querySelector("#customEnd").value = match[2];
            }
            customForm.querySelector("[data-custom-error]").hidden = true;
            customForm.querySelector("[data-custom-for]").textContent =
                memberName(select.closest("tr")) + " · " +
                new Date(select.dataset.date + "T12:00:00Z").toLocaleDateString(undefined, {
                    weekday: "short", month: "short", day: "numeric", timeZone: "UTC",
                });
            window.bootstrap.Modal.getOrCreateInstance(customModal).show();
        }

        if (customModal && customForm) {
            customModal.addEventListener("shown.bs.modal", function () {
                customForm.querySelector("#customStart").focus();
            });
            customModal.addEventListener("hidden.bs.modal", function () {
                if (customSelect && !customApplied) {
                    customSelect.value = customSelect.dataset.prev || "";
                    applySelectColor(customSelect);
                    refreshEditorState();
                }
                if (customSelect) customSelect.focus();
                customSelect = null;
            });
            customForm.addEventListener("input", function () {
                customForm.querySelector("[data-custom-error]").hidden = true;
            });
            customForm.addEventListener("submit", function (event) {
                event.preventDefault();
                const start = customForm.querySelector("#customStart").value;
                const end = customForm.querySelector("#customEnd").value;
                const error = customForm.querySelector("[data-custom-error]");
                if (!start || !end || start === end) {
                    error.textContent = !start || !end
                        ? "Enter both a start and an end time."
                        : "Start and end cannot be the same time.";
                    error.hidden = false;
                    return;
                }
                const select = customSelect;
                const pick = select.querySelector("[data-custom-pick]");
                let option = select.querySelector("[data-custom-times]");
                if (!option) {
                    option = document.createElement("option");
                    option.dataset.customTimes = "";
                    option.dataset.category = "work";
                    select.insertBefore(option, pick);
                }
                option.value = "custom:" + start + "-" + end;
                option.textContent = clockLabel(start) + "-" + clockLabel(end);
                const style = customStyle(start, end);
                option.dataset.bg = "var(--sel-" + style + "-bg)";
                option.dataset.color = "var(--sel-" + style + "-text)";
                select.value = option.value;
                select.dataset.prev = option.value;
                customApplied = true;
                applySelectColor(select);
                refreshEditorState();
                window.bootstrap.Modal.getInstance(customModal).hide();
            });
        }

        selects.forEach(function (select) {
            applySelectColor(select);
            select.dataset.prev = select.value;
            select.addEventListener("focus", function () {
                select.dataset.prev = select.value;
            });
            select.addEventListener("change", function () {
                if (select.value === "custom") {
                    openCustom(select);
                    return;
                }
                select.dataset.prev = select.value;
                applySelectColor(select);
                refreshEditorState();
            });
        });
        refreshEditorState();

        // Month Navigation and Printing.
        const monthPicker = document.getElementById("scheduleMonth");
        if (monthPicker)
            monthPicker.addEventListener("change", function () {
                if (!monthPicker.value) return;
                const url = new URL(window.location.href);
                url.searchParams.set("month", monthPicker.value);
                url.searchParams.delete("day");
                url.searchParams.delete("edit");
                window.location.assign(url.toString());
            });
        page.querySelectorAll("[data-print-schedule]").forEach(
            function (button) {
                button.addEventListener("click", function () {
                    window.print();
                });
            },
        );

        // Preserve Scroll Position after a Save or a Row Action.
        const scrollKey = "technicalScheduleScrollState:" + page.dataset.month;
        function saveScrollState() {
            try {
                sessionStorage.setItem(
                    scrollKey,
                    JSON.stringify({
                        pageY: window.scrollY,
                        tableLeft: tableScroll ? tableScroll.scrollLeft : 0,
                        tableTop: tableScroll ? tableScroll.scrollTop : 0,
                    }),
                );
            } catch (error) {
                // Scrolling and saving still work when browser storage is unavailable.
            }
        }
        try {
            const saved = sessionStorage.getItem(scrollKey);
            sessionStorage.removeItem(scrollKey);
            if (saved) {
                const state = JSON.parse(saved);
                requestAnimationFrame(function () {
                    window.scrollTo(0, state.pageY || 0);
                    if (tableScroll) {
                        tableScroll.scrollLeft = state.tableLeft || 0;
                        tableScroll.scrollTop = state.tableTop || 0;
                    }
                });
            }
        } catch (error) {
            // Ignore stale or inaccessible browser storage.
        }

        if (mainForm)
            mainForm.addEventListener("submit", function () {
                submitting = true;
                saveScrollState();
            });
        document
            .querySelectorAll("[data-structure-form]")
            .forEach(function (form) {
                form.addEventListener("submit", function (event) {
                    if (dirty) {
                        event.preventDefault();
                        refreshEditorState();
                        return;
                    }
                    submitting = true;
                    saveScrollState();
                });
            });
        window.addEventListener("beforeunload", function (event) {
            if (!dirty || submitting) return;
            event.preventDefault();
            event.returnValue = "";
        });

        // Fill Preview: plan only the displayed member's dates inside this month.
        const fillModal = document.getElementById("scheduleFillModal");
        const fillForm = document.getElementById("scheduleFillForm");
        if (fillModal && fillForm) {
            const shiftField = document.getElementById("fillShift");
            const startField = document.getElementById("fillStart");
            const endField = document.getElementById("fillEnd");
            const restField = document.getElementById("fillRestShift");
            const restChecks = Array.from(
                fillForm.querySelectorAll("[data-rest-weekday]"),
            );
            const applyButton = fillForm.querySelector("[data-apply-fill]");
            let lastShift = "";

            function fillPlan() {
                const emptyPlan = {
                    changes: [],
                    restKept: 0,
                    skipped: 0,
                    existing: 0,
                    work: 0,
                    rest: 0,
                    total: 0,
                };
                if (!fillRow || !shiftField.value)
                    return Object.assign(emptyPlan, {
                        error: "Choose a shift.",
                    });
                const leave = isLeave();
                const start = startField.value;
                const end = endField.value;
                if (
                    !start ||
                    !end ||
                    start < monthStart ||
                    end > monthEnd ||
                    start > end ||
                    start > monthEnd ||
                    end < monthStart
                ) {
                    return Object.assign(emptyPlan, {
                        error: "Choose a valid date range within this month.",
                    });
                }
                const weekdays = new Set(
                    restChecks
                        .filter(function (check) {
                            return check.checked && !leave;
                        })
                        .map(function (check) {
                            return Number(check.value);
                        }),
                );
                if (weekdays.size && !restField.value)
                    return Object.assign(emptyPlan, {
                        error: "A rest-day shift is needed for the selected weekdays.",
                    });
                const mode = fillForm.querySelector(
                    "[name='fillMode']:checked",
                ).value;
                fillRow
                    .querySelectorAll(".schedule-shift-select")
                    .forEach(function (select) {
                        const date = select.dataset.date;
                        if (date < start || date > end) return;
                        emptyPlan.total += 1;
                        if (mode === "empty" && select.value) {
                            emptyPlan.skipped += 1;
                            return;
                        }
                        // Leave never replaces a rest day.
                        const current = select.options[select.selectedIndex];
                        if (leave && current && current.dataset.category === "rest") {
                            emptyPlan.restKept += 1;
                            return;
                        }
                        const weekday = new Date(
                            date + "T12:00:00Z",
                        ).getUTCDay();
                        const rest = weekdays.has(weekday);
                        const value = rest ? restField.value : shiftField.value;
                        if (value === select.value) return;
                        emptyPlan.changes.push({
                            field: select,
                            before: select.value,
                            after: value,
                        });
                        if (select.value) emptyPlan.existing += 1;
                        if (rest) emptyPlan.rest += 1;
                        else emptyPlan.work += 1;
                    });
                return emptyPlan;
            }

            function isLeave() {
                const option = shiftField.options[shiftField.selectedIndex];
                return Boolean(option && option.dataset.category === "leave");
            }

            function refreshFillPreview() {
                const leave = isLeave();
                fillForm.querySelector("[data-rest-days-section]").hidden = leave;
                fillForm.querySelector("[data-leave-help]").hidden = !leave;
                const hasRestDays = !leave && restChecks.some(function (check) {
                    return check.checked;
                });
                fillForm.querySelector("[data-rest-shift-field]").hidden =
                    !hasRestDays || restField.options.length < 2;
                const plan = fillPlan();
                const title = fillForm.querySelector(
                    "[data-fill-preview-title]",
                );
                const detail = fillForm.querySelector(
                    "[data-fill-preview-detail]",
                );
                const warning = fillForm.querySelector(
                    "[data-fill-overwrite-warning]",
                );
                applyButton.disabled =
                    Boolean(plan.error) || plan.changes.length === 0;
                if (plan.error) {
                    title.textContent = plan.error;
                    detail.textContent = "";
                } else {
                    title.textContent =
                        plan.changes.length +
                        " date" +
                        (plan.changes.length === 1 ? "" : "s") +
                        " will change for " +
                        memberName(fillRow) +
                        ".";
                    const unchanged = plan.total - plan.changes.length;
                    detail.textContent =
                        (leave
                            ? plan.work + " leave day" + (plan.work === 1 ? "" : "s") +
                              " · " + plan.restKept + " rest day" + (plan.restKept === 1 ? "" : "s") + " kept. "
                            : plan.work + " regular shift" + (plan.work === 1 ? "" : "s") +
                              " · " + plan.rest + " rest day" + (plan.rest === 1 ? "" : "s") + ". ") +
                        unchanged +
                        " date" +
                        (unchanged === 1 ? "" : "s") +
                        " in the range will stay unchanged.";
                }
                warning.hidden = plan.existing === 0;
                warning.textContent = plan.existing
                    ? plan.existing +
                      " existing assignment" +
                      (plan.existing === 1 ? "" : "s") +
                      " will be replaced, including any leave on those dates."
                    : "";
            }

            fillModal.addEventListener("show.bs.modal", function (event) {
                const trigger = event.relatedTarget;
                fillRow = trigger ? memberRow(trigger.dataset.memberId) : null;
                if (!fillRow) {
                    event.preventDefault();
                    return;
                }
                fillForm.reset();
                startField.value = monthStart;
                endField.value = monthEnd;
                fillForm.querySelector("[data-fill-member]").textContent =
                    memberName(fillRow);
                const frequencies = new Map();
                const allowed = new Set(
                    Array.from(shiftField.options).map(function (option) {
                        return option.value;
                    }),
                );
                fillRow
                    .querySelectorAll(".schedule-shift-select")
                    .forEach(function (select) {
                        const chosen = select.options[select.selectedIndex];
                        if (select.value && allowed.has(select.value) && chosen.dataset.category !== "leave")
                            frequencies.set(
                                select.value,
                                (frequencies.get(select.value) || 0) + 1,
                            );
                    });
                const common = Array.from(frequencies).sort(function (a, b) {
                    return b[1] - a[1];
                });
                shiftField.value = common.length
                    ? common[0][0]
                    : lastShift ||
                      (shiftField.options[1]
                          ? shiftField.options[1].value
                          : "");
                const noRestShift = restField.options.length === 0;
                restChecks.forEach(function (check) {
                    check.disabled = noRestShift;
                });
                fillForm.querySelector("[data-rest-help]").textContent =
                    noRestShift
                        ? "No rest-day shift is available. Weekly rest days cannot be added yet."
                        : "Checked weekdays become rest days. Leave all unchecked to use the regular shift every day.";
                refreshFillPreview();
            });
            fillForm.addEventListener("change", refreshFillPreview);
            fillForm.addEventListener("input", refreshFillPreview);
            fillForm.addEventListener("submit", function (event) {
                event.preventDefault();
                if (!fillForm.reportValidity()) return;
                const plan = fillPlan();
                if (plan.error || !plan.changes.length) {
                    refreshFillPreview();
                    return;
                }
                plan.changes.forEach(function (change) {
                    change.field.value = change.after;
                    change.field.dataset.prev = change.after;
                    applySelectColor(change.field);
                });
                undoStack.push({ row: fillRow, changes: plan.changes });
                if (undoStack.length > 30) undoStack.shift();
                lastShift = shiftField.value;
                refreshEditorState();
                announce(
                    "Filled " +
                        plan.changes.length +
                        " dates for " +
                        memberName(fillRow) +
                        ". Review the row, then save the schedule.",
                );
                window.bootstrap.Modal.getInstance(fillModal).hide();
            });
        }

        // Undo Fill: retain any different manual edits made after that fill.
        const undoButton = page.querySelector("[data-undo-fill]");
        if (undoButton)
            undoButton.addEventListener("click", function () {
                const operation = undoStack.pop();
                if (!operation) return;
                let restored = 0;
                operation.changes.forEach(function (change) {
                    if (change.field.value !== change.after) return;
                    change.field.value = change.before;
                    applySelectColor(change.field);
                    restored += 1;
                });
                refreshEditorState();
                const kept = operation.changes.length - restored;
                announce(
                    "Undid fill for " +
                        memberName(operation.row) +
                        "." +
                        (kept
                            ? " Kept " +
                              kept +
                              " later manual edit" +
                              (kept === 1 ? "" : "s") +
                              "."
                            : ""),
                );
            });

        // Member Options: rename locally; use existing endpoints for row actions.
        const memberModal = document.getElementById("scheduleMemberModal");
        if (memberModal) {
            const renameForm = document.getElementById("scheduleRenameForm");
            const renameField = document.getElementById("memberRenameName");
            const removeConfirm = memberModal.querySelector(
                "[data-remove-confirm]",
            );
            const removeToggle =
                memberModal.querySelector("[data-show-remove]");
            memberModal.addEventListener("show.bs.modal", function (event) {
                const trigger = event.relatedTarget;
                optionsRow = trigger
                    ? memberRow(trigger.dataset.memberId)
                    : null;
                if (!optionsRow) {
                    event.preventDefault();
                    return;
                }
                const name = memberName(optionsRow);
                memberModal.querySelector("[data-options-member]").textContent =
                    name;
                memberModal.querySelector("[data-remove-member]").textContent =
                    name;
                memberModal.querySelector("[data-options-team]").textContent =
                    trigger.dataset.memberTeam;
                renameField.value = name;
                renameField.setCustomValidity("");
                memberModal.querySelector("[data-member-management]").hidden =
                    trigger.dataset.canManage !== "1";
                memberModal.querySelector("[data-move-up]").formAction =
                    trigger.dataset.moveUpUrl;
                memberModal.querySelector("[data-move-down]").formAction =
                    trigger.dataset.moveDownUrl;
                memberModal.querySelector("[data-confirm-remove]").formAction =
                    trigger.dataset.removeUrl;
                removeConfirm.hidden = true;
                removeToggle.hidden = false;
                refreshEditorState();
            });
            renameField.addEventListener("input", function () {
                renameField.setCustomValidity("");
            });
            renameForm.addEventListener("submit", function (event) {
                event.preventDefault();
                const name = renameField.value.trim();
                const duplicate = nameInputs.some(function (input) {
                    const row = input.closest("[data-member-row]");
                    return (
                        row !== optionsRow &&
                        row.dataset.teamId === optionsRow.dataset.teamId &&
                        input.value.toLocaleLowerCase() ===
                            name.toLocaleLowerCase()
                    );
                });
                renameField.setCustomValidity(
                    !name
                        ? "Enter a name."
                        : duplicate
                          ? "This name already exists in this team."
                          : "",
                );
                if (!renameForm.reportValidity()) return;
                optionsRow.querySelector("[data-member-name-input]").value =
                    name;
                optionsRow.querySelector("[data-member-display]").textContent =
                    name;
                optionsRow
                    .querySelector(".schedule-fill-trigger")
                    .setAttribute("aria-label", "Fill schedule for " + name);
                optionsRow
                    .querySelector(".schedule-options-trigger")
                    .setAttribute("aria-label", "Options for " + name);
                optionsRow
                    .querySelectorAll(".schedule-shift-select")
                    .forEach(function (select) {
                        select.setAttribute(
                            "aria-label",
                            name + " shift for " + select.dataset.date,
                        );
                    });
                refreshEditorState();
                announce(
                    "Name updated to " +
                        name +
                        ". Save the schedule to keep this change.",
                );
                window.bootstrap.Modal.getInstance(memberModal).hide();
            });
            removeToggle.addEventListener("click", function () {
                removeToggle.hidden = true;
                removeConfirm.hidden = false;
                memberModal.querySelector("[data-cancel-remove]").focus();
            });
            memberModal
                .querySelector("[data-cancel-remove]")
                .addEventListener("click", function () {
                    removeConfirm.hidden = true;
                    removeToggle.hidden = false;
                    removeToggle.focus();
                });
        }
        const addModal = document.getElementById("scheduleAddMemberModal");
        if (addModal)
            addModal.addEventListener("show.bs.modal", refreshEditorState);

        // Grab Scrolling: mouse only; inputs, buttons, links, and touch stay native.
        function enableGrabScroll(surface) {
            if (!surface || !tableScroll) return;
            let gesture = null;
            let suppressClick = false;
            surface.addEventListener("pointerdown", function (event) {
                suppressClick = false;
                if (
                    event.pointerType !== "mouse" ||
                    event.button !== 0 ||
                    event.target.closest(
                        "input, select, textarea, button, a, label",
                    )
                )
                    return;
                gesture = {
                    id: event.pointerId,
                    x: event.clientX,
                    y: event.clientY,
                    left: tableScroll.scrollLeft,
                    top: tableScroll.scrollTop,
                    dragging: false,
                };
            });
            surface.addEventListener(
                "pointermove",
                function (event) {
                    if (!gesture || event.pointerId !== gesture.id) return;
                    if (event.buttons === 0) {
                        finishGesture();
                        return;
                    }
                    const dx = event.clientX - gesture.x;
                    const dy = event.clientY - gesture.y;
                    if (!gesture.dragging && Math.hypot(dx, dy) < 5) return;
                    if (!gesture.dragging) {
                        gesture.dragging = true;
                        surface.classList.add("is-grabbing");
                        surface.setPointerCapture(event.pointerId);
                    }
                    event.preventDefault();
                    const selection = window.getSelection();
                    if (selection) selection.removeAllRanges();
                    tableScroll.scrollLeft = gesture.left - dx;
                    tableScroll.scrollTop = gesture.top - dy;
                },
                { passive: false },
            );
            function finishGesture() {
                if (!gesture) return;
                const finished = gesture;
                gesture = null;
                suppressClick = finished.dragging;
                surface.classList.remove("is-grabbing");
                if (surface.hasPointerCapture(finished.id))
                    surface.releasePointerCapture(finished.id);
            }
            surface.addEventListener("pointerup", finishGesture);
            surface.addEventListener("pointercancel", finishGesture);
            surface.addEventListener("lostpointercapture", finishGesture);
            surface.addEventListener(
                "click",
                function (event) {
                    if (!suppressClick) return;
                    suppressClick = false;
                    event.preventDefault();
                    event.stopPropagation();
                },
                true,
            );
            surface.addEventListener("keydown", function (event) {
                if (event.target !== surface) return;
                const steps = {
                    ArrowLeft: [-84, 0],
                    ArrowRight: [84, 0],
                    ArrowUp: [0, -56],
                    ArrowDown: [0, 56],
                };
                if (!steps[event.key]) return;
                event.preventDefault();
                tableScroll.scrollBy({
                    left: steps[event.key][0],
                    top: steps[event.key][1],
                    behavior: "smooth",
                });
            });
        }
        enableGrabScroll(tableScroll);
        enableGrabScroll(panHandle);
        if (tableScroll && panHandle) {
            function refreshScrollHint() {
                const nameCell = tableScroll.querySelector(".schedule-name");
                const teamCell = tableScroll.querySelector(".schedule-team");
                const nameWidth = nameCell
                    ? nameCell.getBoundingClientRect().width
                    : 0;
                const teamWidth = teamCell
                    ? teamCell.getBoundingClientRect().width
                    : 0;
                const daysVisible = Math.max(
                    1,
                    Math.floor(
                        (tableScroll.clientWidth - nameWidth - teamWidth) / 84,
                    ),
                );
                const dayCount = tableScroll.querySelectorAll(
                    ".schedule-day-heading",
                ).length;
                const start = Math.min(
                    dayCount,
                    1 + Math.floor(tableScroll.scrollLeft / 84),
                );
                const end = Math.min(dayCount, start + daysVisible - 1);
                panHandle.querySelector("[data-scroll-position]").textContent =
                    "Dates " + start + "–" + end;
            }
            tableScroll.addEventListener("scroll", refreshScrollHint, {
                passive: true,
            });
            window.addEventListener("resize", refreshScrollHint);
            refreshScrollHint();
        }
    }

    if (document.readyState === "loading")
        document.addEventListener("DOMContentLoaded", initializeSchedule);
    else initializeSchedule();
})();
