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

    L.TileLayer.prototype.options.referrerPolicy = 'strict-origin-when-cross-origin';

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

    var osmLayer = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    });
    var satelliteLayer = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
        attribution: 'Tiles &copy; Esri'
    });
    var terrainLayer = L.tileLayer('https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png', {
        attribution: 'Map data: &copy; OpenStreetMap contributors, SRTM | Map style: &copy; OpenTopoMap'
    });

    var map = L.map('map', {
        center: [12.8797, 121.7740],
        zoom: 6,
        layers: [osmLayer], // Standard Street Map is default
        maxBounds: L.latLngBounds(L.latLng(4.5, 116.5), L.latLng(21.5, 127.5)),
        minZoom: 6
    });

    L.control.layers({
        "Street Map": osmLayer,
        "Satellite": satelliteLayer,
        "Terrain": terrainLayer
    }).addTo(map);

    const searchInput = document.getElementById('mapSearchInput');
    const searchResults = document.getElementById('searchResults');
    let searchTimeout;

    // --- BULLETPROOF COORDINATE EXTRACTOR ---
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

    function updateLocationField(lat, lng) {
        var googleMapsUrl = `https://www.google.com/maps/search/?api=1&query=${lat},${lng}`;
        var locationInput = document.getElementById('id_location_link');
        if (locationInput && locationInput.value !== googleMapsUrl) {
            locationInput.value = googleMapsUrl;
        }
    }

    function dropPinFromUrl(url) {
        var coords = extractCoordsFromUrl(url);
        if (!coords) {
            if (url.includes("goo.gl") || url.includes("maps.app")) {
                alert("The link you pasted is a shortened Google Maps link (e.g., maps.app.goo.gl).\n\nJavaScript cannot read coordinates from shortened links. Please open the link in your browser, wait for it to load, and copy the full URL from your address bar.");
            }
            return false;
        }

        var currentLatLng = window.currentMarker ? window.currentMarker.getLatLng() : null;
        if (!currentLatLng || Math.abs(currentLatLng.lat - coords.lat) > 0.000001 || Math.abs(currentLatLng.lng - coords.lng) > 0.000001) {
            map.setView([coords.lat, coords.lng], 16);
            
            if (window.currentMarker) map.removeLayer(window.currentMarker);

            window.currentMarker = L.marker([coords.lat, coords.lng], { icon: customIcon, draggable: true }).addTo(map)
                .bindPopup("Location pinned from link").openPopup();

            window.currentMarker.on('dragend', function (event) {
                var position = event.target.getLatLng();
                updateLocationField(position.lat, position.lng);
            });
        }
        return true;
    }

    // 1. Listen to the Location Link input field (Auto-pin)
    var locationInput = document.getElementById('id_location_link');
    if (locationInput) {
        ['input', 'paste', 'change'].forEach(function(evt) {
            locationInput.addEventListener(evt, function () {
                setTimeout(() => dropPinFromUrl(this.value), 100);
            });
        });
    }

    // 2. Search Bar Logic
    if (searchInput && searchResults) {
        searchInput.addEventListener('input', function () {
            clearTimeout(searchTimeout);
            const query = this.value.trim();

            // Check if user pasted a Google Maps URL in the search bar
            if (dropPinFromUrl(query)) {
                searchResults.style.display = 'none';
                return;
            } else if (query.includes("goo.gl") || query.includes("maps.app")) {
                searchResults.style.display = 'none';
                return;
            }

            if (query.length < 3) {
                searchResults.style.display = 'none';
                return;
            }

            searchTimeout = setTimeout(() => {
                fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query)}&countrycodes=ph&limit=5`, {
                    headers: { 'Accept-Language': 'en-US,en;q=0.9' }
                })
                    .then(response => response.json())
                    .then(data => {
                        searchResults.innerHTML = '';
                        if (data.length > 0) {
                            data.forEach(item => {
                                const li = document.createElement('li');
                                li.className = 'list-group-item list-group-item-action';
                                li.style.cursor = 'pointer';
                                li.textContent = item.display_name;
                                li.addEventListener('click', () => {
                                    const lat = parseFloat(item.lat);
                                    const lon = parseFloat(item.lon);
                                    map.setView([lat, lon], 16);
                                    if (window.currentMarker) map.removeLayer(window.currentMarker);
                                    window.currentMarker = L.marker([lat, lon], { icon: customIcon, draggable: true }).addTo(map).bindPopup(item.display_name).openPopup();
                                    updateLocationField(lat, lon);
                                    window.currentMarker.on('dragend', function (e) {
                                        var p = e.target.getLatLng();
                                        updateLocationField(p.lat, p.lng);
                                    });
                                    searchResults.style.display = 'none';
                                    searchInput.value = item.display_name;
                                });
                                searchResults.appendChild(li);
                            });
                            searchResults.style.display = 'block';
                        } else {
                            searchResults.style.display = 'none';
                        }
                    });
            }, 600);
        });

        document.addEventListener('click', function (e) {
            if (!searchInput.contains(e.target) && !searchResults.contains(e.target)) {
                searchResults.style.display = 'none';
            }
        });
    }

    // 3. Locate Me Button & Map Click
    var locateControl = L.control({ position: 'topleft' });
    locateControl.onAdd = function (map) {
        var div = L.DomUtil.create('div', 'leaflet-bar leaflet-control');
        div.innerHTML = '<a href="#" title="Find my location" role="button" aria-label="Find my location" style="font-size: 18px; line-height: 26px;">📍</a>';
        div.onclick = function (e) {
            e.preventDefault();
            map.locate({ setView: true, maxZoom: 16 });
        };
        return div;
    };
    locateControl.addTo(map);

    map.on('locationfound', function (e) {
        if (window.currentMarker) map.removeLayer(window.currentMarker);
        window.currentMarker = L.marker(e.latlng, { icon: customIcon, draggable: true }).addTo(map).bindPopup("You are here").openPopup();
        updateLocationField(e.latlng.lat, e.latlng.lng);
        window.currentMarker.on('dragend', function (event) {
            var position = event.target.getLatLng();
            updateLocationField(position.lat, position.lng);
        });
    });

    map.on('click', function (e) {
        var lat = e.latlng.lat;
        var lng = e.latlng.lng;
        if (window.currentMarker) map.removeLayer(window.currentMarker);
        window.currentMarker = L.marker([lat, lng], { icon: customIcon, draggable: true }).addTo(map).bindPopup("Location pinned").openPopup();
        updateLocationField(lat, lng);
        window.currentMarker.on('dragend', function (event) {
            var position = event.target.getLatLng();
            updateLocationField(position.lat, position.lng);
        });
    });
});