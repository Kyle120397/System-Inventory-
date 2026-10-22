document.addEventListener("DOMContentLoaded", function () {
    "use strict";
    
    if (window.L) {
        var _pinSvg = '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="42" viewBox="0 0 32 42">' +
            '<path d="M16 0C7.163 0 0 7.163 0 16c0 12 16 26 16 26s16-14 16-26C32 7.163 24.837 0 16 0z" fill="#dc3545"/>' +
            '<circle cx="16" cy="16" r="6" fill="#ffffff"/></svg>';
        var _pinUrl = "data:image/svg+xml;charset=UTF-8," + encodeURIComponent(_pinSvg);

        L.Icon.Default.mergeOptions({
            iconUrl: _pinUrl,
            iconRetinaUrl: _pinUrl,
            shadowUrl: _pinUrl,
            iconSize: [32, 42],
            iconAnchor: [16, 42],
            popupAnchor: [0, -42]
        });

        L.Marker.prototype.options.icon = L.icon({
            iconUrl: _pinUrl,
            iconSize: [32, 42],
            iconAnchor: [16, 42],
            popupAnchor: [0, -42]
        });
    }

    const circuitDetail = document.getElementById("circuitDetail");
    if (!circuitDetail) return;

    const csrfToken = circuitDetail.querySelector("[name=csrfmiddlewaretoken]").value;
    const updateUrl = circuitDetail.dataset.updateUrl;
    const relatedDeleteUrlTemplate = circuitDetail.dataset.relatedDeleteUrlTemplate;
    const canChange = circuitDetail.dataset.canChange === 'true';
    const toastEl = document.getElementById("cdToast");

    function showToast(message, type = 'success') {
        if (!toastEl) return;
        toastEl.innerHTML = `<i class="bi ${type === 'success' ? 'bi-check-circle-fill' : 'bi-x-circle-fill'}" aria-hidden="true"></i> ${message}`;
        toastEl.className = `cd-toast show ${type}`;
        setTimeout(() => { toastEl.classList.remove("show"); }, 3000);
    }

    if (canChange && updateUrl) {
        document.querySelectorAll(".cd-field").forEach(field => {
            const editBtn = field.querySelector('[data-role="edit"]');
            const display = field.querySelector('[data-role="display"]');
            if (!editBtn || !display) return;

            editBtn.addEventListener("click", function () {
                if (field.classList.contains("is-editing")) return;

                const fieldName = field.dataset.field;
                const type = field.dataset.type;
                const currentValue = field.dataset.value;
                const placeholder = field.dataset.placeholder || "";

                field.classList.add("is-editing");
                display.style.display = "none";
                editBtn.style.display = "none";

                let inputHtml = "";
                if (type === "select") {
                    const choicesId = fieldName === "local" ? "local-choices" : "status-choices";
                    const choicesEl = document.getElementById(choicesId);
                    if (choicesEl) {
                        const choices = JSON.parse(choicesEl.textContent);
                        inputHtml = `<select class="form-select" data-role="input">`;
                        choices.forEach(choice => {
                            const val = choice[0] !== undefined ? choice[0] : choice.value;
                            const label = choice[1] !== undefined ? choice[1] : choice.label;
                            inputHtml += `<option value="${val}" ${val === currentValue ? 'selected' : ''}>${label}</option>`;
                        });
                        inputHtml += `</select>`;
                    }
                } else if (type === "textarea") {
                    inputHtml = `<textarea class="form-control" rows="3" data-role="input" placeholder="${placeholder}">${currentValue}</textarea>`;
                } else if (type === "date") {
                    inputHtml = `<input type="date" class="form-control" data-role="input" value="${currentValue}">`;
                } else {
                    inputHtml = `<input type="text" class="form-control" data-role="input" value="${currentValue}" placeholder="${placeholder}">`;
                }

                const editorWrap = document.createElement("div");
                editorWrap.className = "cd-edit-wrap";
                editorWrap.innerHTML = `
                    <div class="cd-editor">
                        ${inputHtml}
                        <button type="button" class="cd-icon-btn cd-save" data-role="save" title="Save" aria-label="Save"><i class="bi bi-check-lg"></i></button>
                        <button type="button" class="cd-icon-btn cd-cancel" data-role="cancel" title="Cancel" aria-label="Cancel"><i class="bi bi-x-lg"></i></button>
                    </div>
                    <div class="cd-error" style="display:none;"></div>
                `;

                field.querySelector(".cd-field-body").appendChild(editorWrap);
                const inputEl = editorWrap.querySelector('[data-role="input"]');
                if (inputEl) inputEl.focus();

                editorWrap.querySelector('[data-role="cancel"]').addEventListener("click", function () {
                    field.classList.remove("is-editing");
                    editorWrap.remove();
                    display.style.display = "";
                    editBtn.style.display = "";
                });

                editorWrap.querySelector('[data-role="save"]').addEventListener("click", async function () {
                    const saveBtn = this;
                    const errorDiv = editorWrap.querySelector(".cd-error");
                    const newValue = inputEl.value;

                    saveBtn.disabled = true;
                    saveBtn.innerHTML = '<span class="spinner-border spinner-border-sm" role="status" aria-hidden="true"></span>';
                    errorDiv.style.display = "none";

                    try {
                        const formData = new FormData();
                        formData.append("field", fieldName);
                        formData.append("value", newValue);

                        const response = await fetch(updateUrl, {
                            method: "POST",
                            headers: { "X-CSRFToken": csrfToken, "X-Requested-With": "XMLHttpRequest" },
                            credentials: "same-origin",
                            body: formData
                        });

                        const data = await response.json();
                        if (!response.ok || !data.ok) throw new Error(data.error || "Failed to update.");

                        field.dataset.value = data.value;
                        display.innerHTML = data.display || (data.value ? data.value : '<span class="cd-empty">Not set</span>');

                        if (fieldName === "company_name" || fieldName === "circuit_id") {
                            const heroBind = document.querySelector(`.cd-hero [data-bind="${fieldName}"]`);
                            if (heroBind) heroBind.textContent = data.display;
                        }

                        showToast("Field updated successfully.");
                        field.classList.remove("is-editing");
                        editorWrap.remove();
                        display.style.display = "";
                        editBtn.style.display = "";
                    } catch (err) {
                        errorDiv.textContent = err.message;
                        errorDiv.style.display = "block";
                    } finally {
                        saveBtn.disabled = false;
                        saveBtn.innerHTML = '<i class="bi bi-check-lg"></i>';
                    }
                });
            });
        });
    }

    if (canChange && relatedDeleteUrlTemplate) {
        document.querySelectorAll('[data-role="related-link-delete"]').forEach(btn => {
            btn.addEventListener("click", async function () {
                if (!confirm("Are you sure you want to remove this related circuit link?")) return;
                const item = btn.closest(".cd-attachment-item");
                const linkId = item.dataset.linkId;
                const url = relatedDeleteUrlTemplate.replace("/0/", `/${linkId}/`);
                btn.disabled = true;
                try {
                    const response = await fetch(url, {
                        method: "POST",
                        headers: { "X-CSRFToken": csrfToken, "X-Requested-With": "XMLHttpRequest" },
                        credentials: "same-origin"
                    });
                    if (!response.ok) throw new Error("Failed to remove link.");
                    item.remove();
                    showToast("Related circuit removed.");
                } catch (err) {
                    alert(err.message);
                    btn.disabled = false;
                }
            });
        });
    }

    const mapEl = document.getElementById("detailMap");
    if (mapEl) {
        var customIcon = L.icon({
            iconUrl: "data:image/svg+xml;charset=UTF-8," + encodeURIComponent(
                '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="42" viewBox="0 0 32 42">' +
                '<path d="M16 0C7.163 0 0 7.163 0 16c0 12 16 26 16 26s16-14 16-26C32 7.163 24.837 0 16 0z" fill="#dc3545"/>' +
                '<circle cx="16" cy="16" r="6" fill="#ffffff"/></svg>'
            ),
            iconSize: [32, 42],
            iconAnchor: [16, 42],
            popupAnchor: [0, -42]
        });

        L.TileLayer.prototype.options.referrerPolicy = 'strict-origin-when-cross-origin';
        var osmLayer = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { attribution: '&copy; OpenStreetMap' });
        var satelliteLayer = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', { attribution: '&copy; Esri' });

        var map = L.map('detailMap', {
            center: [12.8797, 121.7740],
            zoom: 6,
            layers: [osmLayer],
            maxBounds: L.latLngBounds(L.latLng(4.5, 116.5), L.latLng(21.5, 127.5)),
            minZoom: 6
        });

        L.control.layers({"Street Map": osmLayer, "Satellite": satelliteLayer}).addTo(map);

        var mapDataEl = document.getElementById("map-data");
        var mapData = mapDataEl ? JSON.parse(mapDataEl.textContent) : null;
        var currentMarker = null;
        var originalLatLng = null;

        var coordsLabel = document.getElementById("coordsLabel");
        var openInMaps = document.getElementById("openInMaps");
        var mapEmpty = document.getElementById("mapEmpty");
        var mapCard = document.getElementById("mapCard");
        var mapEditBtn = document.getElementById("mapEditBtn");
        var mapCancelBtn = document.getElementById("mapCancelBtn");
        var mapSaveBtn = document.getElementById("mapSaveBtn");
        var mapPinBtn = document.getElementById("mapPinBtn");
        var mapSearchInput = document.getElementById("mapSearchInput");
        var searchResults = document.getElementById("searchResults");

        function updateLocationUI(lat, lng) {
            if (!lat || !lng) {
                if (coordsLabel) coordsLabel.textContent = "No pin set";
                if (openInMaps) openInMaps.hidden = true;
                return;
            }
            if (coordsLabel) coordsLabel.textContent = `Lat: ${lat.toFixed(6)}, Lng: ${lng.toFixed(6)}`;
            if (openInMaps) {
                openInMaps.href = `https://www.google.com/maps/search/?api=1&query=${lat},${lng}`;
                openInMaps.hidden = false;
            }
        }

        function placeMarker(lat, lng, draggable = false) {
            if (currentMarker) map.removeLayer(currentMarker);
            currentMarker = L.marker([lat, lng], { icon: customIcon, draggable: draggable }).addTo(map);
            updateLocationUI(lat, lng);
            if (mapEmpty) mapEmpty.hidden = true;
            if (draggable) {
                currentMarker.on('dragend', function (e) {
                    var pos = e.target.getLatLng();
                    updateLocationUI(pos.lat, pos.lng);
                });
            }
        }

        function extractCoordsFromUrl(url) {
            if (!url) return null;
            var decoded = decodeURIComponent(url);
            var patterns = [
                /@(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)/,
                /[?&]q=(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)/,
                /[?&]query=(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)/,
                /!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)/,
                /[?&]ll=(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)/,
                /[?&]center=(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)/
            ];
            for (var i = 0; i < patterns.length; i++) {
                var match = decoded.match(patterns[i]);
                if (match) {
                    var lat = parseFloat(match[1]);
                    var lng = parseFloat(match[2]);
                    if (lat >= -90 && lat <= 90 && lng >= -180 && lng <= 180) {
                        return { lat: lat, lng: lng };
                    }
                }
            }
            return null;
        }

        if (mapData && mapData.lat && mapData.lng) {
            map.setView([mapData.lat, mapData.lng], 16);
            placeMarker(mapData.lat, mapData.lng, false);
        } else {
            if (mapEmpty) mapEmpty.hidden = false;
        }

        if (canChange && mapEditBtn) {
            mapEditBtn.addEventListener("click", function () {
                mapCard.classList.add("is-editing");
                mapSearchInput.value = "";
                if (currentMarker) {
                    originalLatLng = currentMarker.getLatLng();
                    currentMarker.dragging.enable();
                }
            });

            mapCancelBtn.addEventListener("click", function () {
                mapCard.classList.remove("is-editing");
                if (originalLatLng) {
                    placeMarker(originalLatLng.lat, originalLatLng.lng, false);
                } else {
                    if (currentMarker) map.removeLayer(currentMarker);
                    currentMarker = null;
                    updateLocationUI(null, null);
                    if (mapEmpty) mapEmpty.hidden = false;
                }
                mapEmpty.hidden = (currentMarker !== null);
            });

            mapSaveBtn.addEventListener("click", async function () {
                if (!currentMarker) return alert("Please drop a pin on the map first.");
                const pos = currentMarker.getLatLng();
                mapSaveBtn.disabled = true;
                mapSaveBtn.innerHTML = '<span class="spinner-border spinner-border-sm"></span>';

                try {
                    const formData = new FormData();
                    formData.append("field", "location_link");
                    formData.append("value", `https://www.google.com/maps/search/?api=1&query=${pos.lat},${pos.lng}`);

                    const response = await fetch(updateUrl, {
                        method: "POST",
                        headers: { "X-CSRFToken": csrfToken, "X-Requested-With": "XMLHttpRequest" },
                        body: formData
                    });
                    const data = await response.json();
                    if (!response.ok || !data.ok) throw new Error("Failed to save.");

                    mapCard.classList.remove("is-editing");
                    currentMarker.dragging.disable();
                    originalLatLng = pos;
                    showToast("Location saved.");
                } catch (err) {
                    alert(err.message);
                } finally {
                    mapSaveBtn.disabled = false;
                    mapSaveBtn.innerHTML = '<i class="bi bi-check-lg"></i>';
                }
            });

            mapPinBtn.addEventListener("click", function () {
                mapCard.classList.add("is-editing");
                map.setView([12.8797, 121.7740], 6);
            });

            map.on('click', function (e) {
                if (!mapCard.classList.contains("is-editing")) return;
                placeMarker(e.latlng.lat, e.latlng.lng, true);
            });

            let searchTimeout;
            mapSearchInput.addEventListener("input", function () {
                clearTimeout(searchTimeout);
                const query = this.value.trim();

                const coords = extractCoordsFromUrl(query);
                if (coords) {
                    map.setView([coords.lat, coords.lng], 16);
                    placeMarker(coords.lat, coords.lng, true);
                    searchResults.hidden = true;
                    return; 
                } else if (query.includes("goo.gl") || query.includes("maps.app")) {
                    alert("Shortened Google Maps links cannot be read automatically. Please open the link in your browser and copy the full URL from the address bar.");
                    searchResults.hidden = true;
                    return;
                }

                if (query.length < 3) {
                    searchResults.hidden = true;
                    return;
                }

                searchTimeout = setTimeout(() => {
                    fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query)}&countrycodes=ph&limit=5`)
                        .then(r => r.json())
                        .then(data => {
                            searchResults.innerHTML = "";
                            if (data.length > 0) {
                                data.forEach(item => {
                                    const li = document.createElement("li");
                                    li.className = "list-group-item";
                                    li.textContent = item.display_name;
                                    li.onclick = () => {
                                        const lat = parseFloat(item.lat);
                                        const lon = parseFloat(item.lon);
                                        map.setView([lat, lon], 16);
                                        placeMarker(lat, lon, true);
                                        searchResults.hidden = true;
                                        mapSearchInput.value = item.display_name;
                                    };
                                    searchResults.appendChild(li);
                                });
                                searchResults.hidden = false;
                            } else {
                                searchResults.hidden = true;
                            }
                        });
                }, 600);
            });

            document.addEventListener('click', e => {
                if (!mapSearchInput.contains(e.target) && !searchResults.contains(e.target)) {
                    searchResults.hidden = true;
                }
            });
        }
    }
});