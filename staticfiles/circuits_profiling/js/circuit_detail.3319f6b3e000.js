(function () {
    "use strict";

    var root = document.getElementById("circuitDetail");
    if (!root) return;

    var updateUrl = root.dataset.updateUrl;
    var uploadUrl = root.dataset.uploadUrl;
    var deleteUrlTemplate = root.dataset.deleteUrlTemplate;
    var relatedDeleteUrlTemplate = root.dataset.relatedDeleteUrlTemplate;
    var csrfToken = root.querySelector("[name=csrfmiddlewaretoken]").value;
    var localChoices = JSON.parse(document.getElementById("local-choices").textContent);
    var statusChoices = JSON.parse(document.getElementById("status-choices").textContent);
    var initialPin = JSON.parse(document.getElementById("map-data").textContent);

    var activeField = null;
    var mapApi = null;

    /* Toast */
    var toastEl = document.getElementById("cdToast");
    var toastTimer;

    function toast(message, kind) {
        kind = kind || "success";
        toastEl.replaceChildren();
        var icon = document.createElement("i");
        icon.className = "bi " + (kind === "success" ? "bi-check-circle-fill" : "bi-exclamation-triangle-fill");
        var text = document.createElement("span");
        text.textContent = message;
        toastEl.append(icon, text);
        toastEl.className = "cd-toast show " + kind;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(function () {
            toastEl.classList.remove("show");
        }, 2800);
    }

    /* Server call */
    async function postField(field, value) {
        var body = new FormData();
        body.append("field", field);
        body.append("value", value);

        var response = await fetch(updateUrl, {
            method: "POST",
            headers: { "X-CSRFToken": csrfToken, "X-Requested-With": "XMLHttpRequest" },
            credentials: "same-origin",
            body: body
        });

        var data;
        try {
            data = await response.json();
        } catch (e) {
            throw new Error("Unexpected server response. Please try again.");
        }
        if (!response.ok || !data.ok) {
            throw new Error(data.error || "Could not save the change.");
        }
        return data;
    }

    /* Inline editing */
    function iconButton(extraClass, icon, title) {
        var b = document.createElement("button");
        b.type = "button";
        b.className = "cd-icon-btn " + extraClass;
        b.title = title;
        b.setAttribute("aria-label", title);
        b.innerHTML = '<i class="bi bi-' + icon + '"></i>';
        return b;
    }

    function buildInput(fieldEl) {
        var type = fieldEl.dataset.type;
        var current = fieldEl.dataset.value || "";
        var input;

        if (type === "select") {
            input = document.createElement("select");
            input.className = "form-select";
            if (fieldEl.dataset.field === "status") {
                statusChoices.forEach(function (choice) {
                    input.add(new Option(choice[1], choice[0]));
                });
            } else {
                input.add(new Option("\u2014 Not set \u2014", ""));
                localChoices.forEach(function (choice) {
                    input.add(new Option(choice[1], choice[0]));
                });
            }
            input.value = current;
        } else if (type === "textarea") {
            input = document.createElement("textarea");
            input.className = "form-control";
            input.rows = 4;
            input.value = current;
            if (fieldEl.dataset.placeholder) input.placeholder = fieldEl.dataset.placeholder;
        } else {
            input = document.createElement("input");
            input.type = type === "date" ? "date" : "text";
            input.className = "form-control";
            input.value = current;
            if (fieldEl.dataset.placeholder) input.placeholder = fieldEl.dataset.placeholder;
        }

        input.setAttribute("aria-label", fieldEl.querySelector(".cd-field-label").textContent.trim());
        return input;
    }

    function renderDisplay(fieldEl, data) {
        var display = fieldEl.querySelector("[data-role=display]");
        display.replaceChildren();

        if (fieldEl.dataset.field === "status") {
            var badge = document.createElement("span");
            badge.className = "badge " + (data.value === "active" ? "bg-success" : "bg-secondary");
            badge.textContent = data.display;
            display.append(badge);
            return;
        }

        if (data.display) {
            if (fieldEl.dataset.field === "remarks") {
                display.style.whiteSpace = "pre-wrap";
                display.textContent = data.display;
            } else {
                display.textContent = data.display;
            }
            return;
        }

        var empty = document.createElement("span");
        empty.className = "cd-empty";
        empty.textContent = "Not set";
        display.append(empty);
    }

    function closeEdit(fieldEl) {
        var state = fieldEl._state;
        if (!state) return;
        fieldEl.querySelector(".cd-field-body").replaceChildren(state.display, state.editBtn);
        fieldEl.classList.remove("is-editing");
        fieldEl._state = null;
        if (activeField === fieldEl) activeField = null;
    }

    function startEdit(fieldEl) {
        if (fieldEl === activeField) return;
        if (activeField) closeEdit(activeField);
        if (mapApi) mapApi.cancel();

        var body = fieldEl.querySelector(".cd-field-body");
        var input = buildInput(fieldEl);
        var saveBtn = iconButton("cd-save", "check-lg", "Save");
        var cancelBtn = iconButton("cd-cancel", "x-lg", "Cancel");

        var error = document.createElement("div");
        error.className = "cd-error";
        error.hidden = true;

        var row = document.createElement("div");
        row.className = "cd-editor";
        row.append(input, saveBtn, cancelBtn);

        var wrap = document.createElement("div");
        wrap.className = "cd-edit-wrap";
        wrap.append(row, error);

        fieldEl._state = {
            display: body.querySelector("[data-role=display]"),
            editBtn: body.querySelector("[data-role=edit]")
        };

        body.replaceChildren(wrap);
        fieldEl.classList.add("is-editing");
        activeField = fieldEl;
        input.focus();

        function showError(message) {
            error.textContent = message;
            error.hidden = false;
        }

        function setBusy(busy) {
            input.disabled = busy;
            cancelBtn.disabled = busy;
            saveBtn.disabled = busy;
            saveBtn.innerHTML = busy
                ? '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span>'
                : '<i class="bi bi-check-lg"></i>';
        }

        async function commit() {
            error.hidden = true;
            var value = input.value.trim();

            if (value === (fieldEl.dataset.value || "")) {
                closeEdit(fieldEl);
                return;
            }

            setBusy(true);
            try {
                var data = await postField(fieldEl.dataset.field, value);
                fieldEl.dataset.value = data.value;
                closeEdit(fieldEl);
                renderDisplay(fieldEl, data);
                document
                    .querySelectorAll('[data-bind="' + fieldEl.dataset.field + '"]')
                    .forEach(function (el) { el.textContent = data.display; });
                toast("Saved");
            } catch (err) {
                setBusy(false);
                showError(err.message);
                input.focus();
            }
        }

        saveBtn.addEventListener("click", commit);
        cancelBtn.addEventListener("click", function () { closeEdit(fieldEl); });
        input.addEventListener("keydown", function (e) {
            if (e.key === "Enter") {
                if (fieldEl.dataset.type === "textarea") {
                    if (e.ctrlKey || e.metaKey) {
                        e.preventDefault();
                        commit();
                    }
                    // otherwise allow newline insertion
                } else {
                    e.preventDefault();
                    commit();
                }
            } else if (e.key === "Escape") {
                closeEdit(fieldEl);
            }
        });
    }

    root.addEventListener("click", function (e) {
        var btn = e.target.closest("[data-role=edit]");
        if (!btn) return;
        var fieldEl = btn.closest(".cd-field");
        if (fieldEl) startEdit(fieldEl);
    });

    /* Map */
    var mapCard = document.getElementById("mapCard");
    var coordsLabel = document.getElementById("coordsLabel");
    var openLink = document.getElementById("openInMaps");
    var emptyEl = document.getElementById("mapEmpty");
    var editBtn = document.getElementById("mapEditBtn");
    var saveMapBtn = document.getElementById("mapSaveBtn");
    var cancelMapBtn = document.getElementById("mapCancelBtn");
    var pinBtn = document.getElementById("mapPinBtn");
    var searchInput = document.getElementById("mapSearchInput");
    var searchResults = document.getElementById("searchResults");

    L.TileLayer.prototype.options.referrerPolicy = "strict-origin-when-cross-origin";

    var street = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    });
    var satellite = L.tileLayer(
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        { attribution: "Tiles &copy; Esri" }
    );

    var savedPin = initialPin ? L.latLng(initialPin.lat, initialPin.lng) : null;
    var marker = null;
    var editing = false;

    var map = L.map("detailMap", {
        center: savedPin || [12.8797, 121.7740],
        zoom: savedPin ? 17 : 6,
        layers: [street],
        zoomControl: false,
        scrollWheelZoom: false
    });
    L.control.zoom({ position: "bottomright" }).addTo(map);
    L.control.layers({ "Street Map": street, "Satellite": satellite }).addTo(map);
    map.on("focus", function () { map.scrollWheelZoom.enable(); });
    map.on("blur", function () { map.scrollWheelZoom.disable(); });

    function refreshFooter(latlng) {
        coordsLabel.textContent = latlng
            ? latlng.lat.toFixed(6) + ", " + latlng.lng.toFixed(6)
            : "No pin set";
    }

    function refreshEmpty() {
        emptyEl.hidden = Boolean(marker) || editing;
    }

    function placeMarker(latlng) {
        if (marker) {
            marker.setLatLng(latlng);
        } else {
            marker = L.marker(latlng, { draggable: false }).addTo(map);
            marker.on("dragend", function () { refreshFooter(marker.getLatLng()); });
        }
        if (editing) marker.dragging.enable(); else marker.dragging.disable();
        refreshFooter(marker.getLatLng());
        refreshEmpty();
    }

    function enterMapEdit() {
        if (editing) return;
        if (activeField) closeEdit(activeField);
        editing = true;
        mapCard.classList.add("is-editing");
        if (marker) marker.dragging.enable();
        refreshEmpty();
        setTimeout(function () { map.invalidateSize(); }, 0);
    }

    function exitMapEdit(revert) {
        if (!editing) return;
        editing = false;
        mapCard.classList.remove("is-editing");
        searchInput.value = "";
        searchResults.hidden = true;

        if (revert) {
            if (savedPin) {
                placeMarker(savedPin);
                map.setView(savedPin, Math.max(map.getZoom(), 15));
            } else if (marker) {
                map.removeLayer(marker);
                marker = null;
                refreshFooter(null);
            }
        }
        if (marker) marker.dragging.disable();
        refreshEmpty();
    }

    function setMapBusy(busy) {
        saveMapBtn.disabled = busy;
        cancelMapBtn.disabled = busy;
        saveMapBtn.innerHTML = busy
            ? '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span>'
            : '<i class="bi bi-check-lg"></i>';
    }

    async function saveLocation() {
        if (!marker) {
            toast("Click the map to drop a pin first.", "error");
            return;
        }
        var ll = marker.getLatLng().wrap();
        var url = "https://www.google.com/maps/search/?api=1&query=" +
            ll.lat.toFixed(6) + "," + ll.lng.toFixed(6);

        setMapBusy(true);
        try {
            var data = await postField("location_link", url);
            savedPin = L.latLng(ll.lat, ll.lng);
            openLink.href = data.value;
            openLink.hidden = false;
            exitMapEdit(false);
            toast("Location updated");
        } catch (err) {
            toast(err.message, "error");
        } finally {
            setMapBusy(false);
        }
    }

    map.on("click", function (e) {
        if (editing) placeMarker(e.latlng);
    });

    editBtn.addEventListener("click", enterMapEdit);
    pinBtn.addEventListener("click", enterMapEdit);
    cancelMapBtn.addEventListener("click", function () { exitMapEdit(true); });
    saveMapBtn.addEventListener("click", saveLocation);
    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && editing) exitMapEdit(true);
    });

    mapApi = { cancel: function () { exitMapEdit(true); } };

    var searchTimer;
    searchInput.addEventListener("input", function () {
        clearTimeout(searchTimer);
        var query = this.value.trim();
        if (query.length < 3) {
            searchResults.hidden = true;
            return;
        }
        searchTimer = setTimeout(function () {
            fetch("https://nominatim.openstreetmap.org/search?format=json&q=" +
                encodeURIComponent(query) + "&countrycodes=ph&limit=5")
                .then(function (r) { return r.json(); })
                .then(function (items) {
                    searchResults.replaceChildren();
                    if (!items.length) {
                        searchResults.hidden = true;
                        return;
                    }
                    items.forEach(function (item) {
                        var li = document.createElement("li");
                        li.className = "list-group-item list-group-item-action";
                        li.textContent = item.display_name;
                        li.addEventListener("click", function () {
                            var ll = L.latLng(parseFloat(item.lat), parseFloat(item.lon));
                            placeMarker(ll);
                            map.setView(ll, 17);
                            searchResults.hidden = true;
                            searchInput.value = item.display_name;
                        });
                        searchResults.append(li);
                    });
                    searchResults.hidden = false;
                })
                .catch(function (err) { console.error("Search failed:", err); });
        }, 600);
    });

    document.addEventListener("click", function (e) {
        if (!searchInput.contains(e.target) && !searchResults.contains(e.target)) {
            searchResults.hidden = true;
        }
    });

    /* Attachments */
    var attachmentList = document.getElementById("attachmentList");
    var attachmentInput = document.getElementById("attachmentInput");
    var attachmentUploadBtn = document.getElementById("attachmentUploadBtn");
    var relatedLinkList = document.getElementById("relatedLinkList");

    function renderEmptyAttachments() {
        if (attachmentList.querySelector(".cd-attachment-item")) return;
        attachmentList.replaceChildren();
        var p = document.createElement("p");
        p.className = "cd-empty";
        p.textContent = "No attachments yet.";
        attachmentList.append(p);
    }

    function addAttachmentRow(att) {
        var empty = attachmentList.querySelector(".cd-empty");
        if (empty) empty.remove();

        var wrap = document.createElement("div");
        wrap.className = "cd-attachment-item";
        wrap.dataset.attachmentId = att.id;

        var link = document.createElement("a");
        link.className = "cd-file-link";
        link.href = att.url;
        link.target = "_blank";
        link.rel = "noopener";
        link.innerHTML = '<i class="bi bi-paperclip"></i> ';
        link.append(document.createTextNode(att.name));

        var btn = iconButton("cd-cancel", "trash", "Delete attachment");
        btn.dataset.role = "attachment-delete";

        wrap.append(link, btn);
        attachmentList.append(wrap);
    }

    attachmentUploadBtn.addEventListener("click", async function () {
        var files = attachmentInput.files;
        if (!files || !files.length) {
            toast("Choose at least one file.", "error");
            return;
        }
        var body = new FormData();
        for (var i = 0; i < files.length; i++) body.append("attachments", files[i]);

        attachmentUploadBtn.disabled = true;
        attachmentUploadBtn.innerHTML = '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span>';
        try {
            var response = await fetch(uploadUrl, {
                method: "POST",
                headers: { "X-CSRFToken": csrfToken, "X-Requested-With": "XMLHttpRequest" },
                credentials: "same-origin",
                body: body
            });
            var data = await response.json();
            if (!response.ok || !data.ok) throw new Error(data.error || "Upload failed.");
            data.attachments.forEach(addAttachmentRow);
            attachmentInput.value = "";
            toast("Attachment(s) uploaded");
        } catch (err) {
            toast(err.message, "error");
        } finally {
            attachmentUploadBtn.disabled = false;
            attachmentUploadBtn.innerHTML = '<i class="bi bi-upload"></i> Upload';
        }
    });

    attachmentList.addEventListener("click", async function (e) {
        var btn = e.target.closest("[data-role=attachment-delete]");
        if (!btn) return;
        var item = btn.closest(".cd-attachment-item");
        if (!item) return;

        var url = deleteUrlTemplate.replace(/0\/$/, item.dataset.attachmentId + "/");
        btn.disabled = true;
        try {
            var response = await fetch(url, {
                method: "POST",
                headers: { "X-CSRFToken": csrfToken, "X-Requested-With": "XMLHttpRequest" },
                credentials: "same-origin"
            });
            var data = await response.json();
            if (!response.ok || !data.ok) throw new Error(data.error || "Delete failed.");
            item.remove();
            renderEmptyAttachments();
            toast("Attachment removed");
        } catch (err) {
            toast(err.message, "error");
            btn.disabled = false;
        }
    });

    /* Related circuit links */
    function renderEmptyRelatedLinks() {
        if (!relatedLinkList) return;
        if (relatedLinkList.querySelector(".cd-attachment-item")) return;
        relatedLinkList.replaceChildren();
        var p = document.createElement("p");
        p.className = "cd-empty";
        p.textContent = "No related circuits yet.";
        relatedLinkList.append(p);
    }

    if (relatedLinkList) {
        relatedLinkList.addEventListener("click", async function (e) {
            var btn = e.target.closest("[data-role=related-link-delete]");
            if (!btn) return;
            var item = btn.closest(".cd-attachment-item");
            if (!item) return;

            var url = relatedDeleteUrlTemplate.replace(/0\/$/, item.dataset.linkId + "/");
            btn.disabled = true;
            try {
                var response = await fetch(url, {
                    method: "POST",
                    headers: { "X-CSRFToken": csrfToken, "X-Requested-With": "XMLHttpRequest" },
                    credentials: "same-origin"
                });
                var data = await response.json();
                if (!response.ok || !data.ok) throw new Error(data.error || "Remove failed.");
                item.remove();
                renderEmptyRelatedLinks();
                toast("Related circuit removed");
            } catch (err) {
                toast(err.message, "error");
                btn.disabled = false;
            }
        });
    }

    /* Initial state */
    if (savedPin) {
        placeMarker(savedPin);
    } else {
        refreshFooter(null);
        refreshEmpty();
    }
})();
