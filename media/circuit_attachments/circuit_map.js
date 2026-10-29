document.addEventListener("DOMContentLoaded", function () {
    L.TileLayer.prototype.options.referrerPolicy = 'strict-origin-when-cross-origin';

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
        layers: [osmLayer] 
    });


    var baseMaps = {
        "Street Map": osmLayer,
        "Satellite": satelliteLayer,
        "Terrain": terrainLayer
    };
    L.control.layers(baseMaps).addTo(map);


    const searchInput = document.getElementById('mapSearchInput');
    const searchResults = document.getElementById('searchResults');
    let searchTimeout;

    searchInput.addEventListener('input', function() {
        clearTimeout(searchTimeout);
        const query = this.value.trim();
        
        if (query.length < 3) {
            searchResults.style.display = 'none';
            return;
        }

        searchTimeout = setTimeout(() => {
            fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query)}&countrycodes=ph&limit=5`)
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
                                
                                window.currentMarker = L.marker([lat, lon], {draggable: true}).addTo(map)
                                    .bindPopup(item.display_name).openPopup();
                                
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

    document.addEventListener('click', function(e) {
        if (!searchInput.contains(e.target) && !searchResults.contains(e.target)) {
            searchResults.style.display = 'none';
        }
    });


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
        window.currentMarker = L.marker(e.latlng, {draggable: true}).addTo(map)
            .bindPopup("You are here").openPopup();
        updateLocationField(e.latlng.lat, e.latlng.lng);
        
        window.currentMarker.on('dragend', function(event) {
            var position = event.target.getLatLng();
            updateLocationField(position.lat, position.lng);
        });
    });

    map.on('click', function(e) {
        var lat = e.latlng.lat;
        var lng = e.latlng.lng;

        if (window.currentMarker) map.removeLayer(window.currentMarker);
        
        window.currentMarker = L.marker([lat, lng], {draggable: true}).addTo(map)
            .bindPopup("Location pinned").openPopup();

        updateLocationField(lat, lng);

        window.currentMarker.on('dragend', function(event) {
            var position = event.target.getLatLng();
            updateLocationField(position.lat, position.lng);
        });
    });

    // 7. Function to update the location_link input field
    function updateLocationField(lat, lng) {
        var googleMapsUrl = `https://www.google.com/maps/search/?api=1&query=${lat},${lng}`;
        document.getElementById('id_location_link').value = googleMapsUrl;
    }
});