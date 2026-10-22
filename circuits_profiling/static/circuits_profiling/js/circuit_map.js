document.addEventListener("DOMContentLoaded", function () {
    "use strict";

    // Fix for OpenStreetMap 403 policy
    L.TileLayer.prototype.options.referrerPolicy = 'strict-origin-when-cross-origin';

    // 1. Define the Custom Icon (Bootstrap Icon - No external images)
    var customIcon = L.divIcon({
        className: 'custom-map-pin',
        html: '<i class="bi bi-geo-alt-fill" style="color: #dc3545; font-size: 2.5rem; text-shadow: 0 2px 4px rgba(0,0,0,0.4);"></i>',
        iconSize: [30, 42],
        iconAnchor: [15, 42], // Point of the pin
        popupAnchor: [0, -42] // Where the popup opens
    });

    // 2. Define the Base Layers (Different map views)
    var osmLayer = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    });

    var satelliteLayer = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
        attribution: 'Tiles &copy; Esri'
    });

    var terrainLayer = L.tileLayer('https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png', {
        attribution: 'Map data: &copy; OpenStreetMap contributors, SRTM | Map style: &copy; OpenTopoMap'
    });

    // 3. Initialize the map with the default layer
    var map = L.map('map', {
        center: [12.8797, 121.7740], // Default center: Philippines
        zoom: 6,
        layers: [osmLayer], // Standard Street Map is default
        maxBounds: L.latLngBounds(L.latLng(4.5, 116.5), L.latLng(21.5, 127.5)),
        minZoom: 6
    });

    // 4. Add the layer control widget to switch between views
    var baseMaps = {
        "Street Map": osmLayer,
        "Satellite": satelliteLayer,
        "Terrain": terrainLayer
    };
    L.control.layers(baseMaps).addTo(map);

    // 5. Custom Autocomplete Search Bar
    const searchInput = document.getElementById('mapSearchInput');
    const searchResults = document.getElementById('searchResults');
    let searchTimeout;

    if (searchInput && searchResults) {
        searchInput.addEventListener('input', function() {
            clearTimeout(searchTimeout);
            const query = this.value.trim();

            if (query.length < 3) {
                searchResults.style.display = 'none';
                return;
            }

            searchTimeout = setTimeout(() => {
                // Nominatim API restricted to the Philippines (countrycodes=ph)
                fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query)}&countrycodes=ph&limit=5`, {
                    headers: { 'Accept-Language': 'en-US,en;q=0.9' } // Force English results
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

                                    const popup = document.createElement("span");
                                    popup.textContent = item.display_name;
                                    
                                    // Use customIcon here
                                    window.currentMarker = L.marker([lat, lon], {icon: customIcon, draggable: true}).addTo(map)
                                        .bindPopup(popup).openPopup();

                                    updateLocationField(lat, lon);

                                    window.currentMarker.on('dragend', function(event) {
                                        var position = event.target.getLatLng();
                                        updateLocationField(position.lat, position.lng);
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
                    })
                    .catch(error => console.error('Error fetching search results:', error));
            }, 600);
        });

        // Hide search results when clicking outside
        document.addEventListener('click', function(e) {
            if (!searchInput.contains(e.target) && !searchResults.contains(e.target)) {
                searchResults.style.display = 'none';
            }
        });
    }

    // 6. Add a "Locate Me" button to the map
    var locateControl = L.control({position: 'topleft'});
    locateControl.onAdd = function (map) {
        var div = L.DomUtil.create('div', 'leaflet-bar leaflet-control');
        div.innerHTML = '<a href="#" title="Find my location" role="button" aria-label="Find my location" style="font-size: 18px; line-height: 26px;">📍</a>';
        div.onclick = function(e) {
            e.preventDefault();
            map.locate({setView: true, maxZoom: 16});
        };
        return div;
    };
    locateControl.addTo(map);

    map.on('locationfound', function(e) {
        if (window.currentMarker) map.removeLayer(window.currentMarker);
        
        // Use customIcon here
        window.currentMarker = L.marker(e.latlng, {icon: customIcon, draggable: true}).addTo(map)
            .bindPopup("You are here").openPopup();
        updateLocationField(e.latlng.lat, e.latlng.lng);

        window.currentMarker.on('dragend', function(event) {
            var position = event.target.getLatLng();
            updateLocationField(position.lat, position.lng);
        });
    });

    // 7. Handle clicking on the map to drop a pin
    map.on('click', function(e) {
        var lat = e.latlng.lat;
        var lng = e.latlng.lng;

        if (window.currentMarker) map.removeLayer(window.currentMarker);

        // Use customIcon here
        window.currentMarker = L.marker([lat, lng], {icon: customIcon, draggable: true}).addTo(map)
            .bindPopup("Location pinned").openPopup();

        updateLocationField(lat, lng);

        window.currentMarker.on('dragend', function(event) {
            var position = event.target.getLatLng();
            updateLocationField(position.lat, position.lng);
        });
    });

    // 8. Function to update the location_link input field
    function updateLocationField(lat, lng) {
        var googleMapsUrl = `https://www.google.com/maps/search/?api=1&query=${lat},${lng}`;
        var locationInput = document.getElementById('id_location_link');
        if (locationInput) {
            locationInput.value = googleMapsUrl;
        }
    }
});