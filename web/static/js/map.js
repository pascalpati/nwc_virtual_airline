// NWC Route Profitability Map
// Leaflet.js visualization with real-time updates

let map, geoJsonLayer, airportLayer, allRoutes = [];

// Tracks the dispatch context for the currently open route detail panel.
// Set when the user clicks "Plan in SimBrief"; cleared when a new route is selected.
// Per-card SimBrief dispatch context (index 0 = primary, 1 = reverse)
let currentDispatches = [null, null];

// Initialize map on page load
document.addEventListener('DOMContentLoaded', () => {
    initMap();
    loadAirports();
    loadRoutes();
    setupFilters();
    setInterval(loadRoutes, 30000); // Refresh every 30 seconds
});

function initMap() {
    // Create map centered on EGNX hub (East Midlands, UK)
    map = L.map('map').setView([52.8, -1.3], 4);

    // Add basemap
    L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
        attribution: '&copy; CARTO',
        subdomains: 'abcd',
        maxZoom: 19
    }).addTo(map);

    // Create layers
    geoJsonLayer = L.featureGroup().addTo(map);
    airportLayer = L.featureGroup().addTo(map);
}

function loadAirports() {
    fetch('/api/airports')
        .then(r => r.json())
        .then(airports => {
            airportLayer.clearLayers();
            airports.forEach(ap => {
                // Create airport marker
                const marker = L.circleMarker([ap.lat, ap.lon], {
                    radius: 5,
                    fillColor: '#0066FF',
                    color: '#fff',
                    weight: 2,
                    opacity: 0.8,
                    fillOpacity: 0.7
                });

                // Popup with airport info
                const acList = (ap.aircraft_types || []).join(', ') || 'none';
                marker.bindPopup(
                    `<b>${ap.icao}</b><br>${ap.name}<br>` +
                    (ap.has_aircraft ? `✈ ${acList}` : 'No aircraft stationed')
                );

                // Label — show ✈ prefix if an aircraft is stationed here
                const labelText = ap.has_aircraft ? `✈ ${ap.icao}` : ap.icao;
                const label = L.tooltip({
                    permanent: true,
                    direction: 'top',
                    offset: [0, -10]
                })
                    .setContent(labelText)
                    .setLatLng([ap.lat, ap.lon]);

                marker.addTo(airportLayer);
                label.addTo(airportLayer);
            });

            updateStatus('Loaded ' + airports.length + ' airports');
        })
        .catch(err => {
            console.error('Failed to load airports:', err);
            updateStatus('Failed to load airports: ' + err.message);
        });
}

function loadRoutes() {
    fetch('/api/map')
        .then(r => r.json())
        .then(data => {
            allRoutes = data.features || [];
            renderRoutes();
            updateStatus('Loaded ' + allRoutes.length + ' routes');
        })
        .catch(err => {
            console.error('Failed to load routes:', err);
            updateStatus('Failed to load routes: ' + err.message);
        });
}

function renderRoutes() {
    // Clear existing routes
    geoJsonLayer.clearLayers();

    // Get filter values
    const marginFilter = parseInt(document.getElementById('marginFilter').value);
    const viableOnly = document.getElementById('viableOnly').checked;

    // Filter and render
    allRoutes.forEach(feature => {
        const props = feature.properties;

        // Apply filters
        if (viableOnly && !props.viable) return;
        if (props.margin_pct !== null && props.margin_pct < marginFilter) return;

        // Convert GeoJSON [lon,lat] → Leaflet [lat,lon]
        const latLonCoords = feature.geometry.coordinates.map(coord => [coord[1], coord[0]]);

        const line = L.polyline(latLonCoords, {
            color: props.color,
            weight: 2,
            opacity: 0.7,
            dashArray: props.viable ? '' : '5,5'
        });

        // Click → open detail panel (both directions if bidirectional)
        line.on('click', () => showRouteDetail(props));

        geoJsonLayer.addLayer(line);
    });
}

function fmt(val) {
    return val != null ? '$' + Math.round(val).toLocaleString() : 'N/A';
}

/** Build the HTML for a single route card. idx is used to unique-ID the buttons. */
function buildRouteCardHTML(props, idx) {
    const margin      = props.margin_pct != null ? props.margin_pct.toFixed(1) + '%' : 'N/A';
    const profit      = props.profit != null ? Math.round(props.profit) : null;
    const payload     = props.payload_kg != null ? Math.round(props.payload_kg).toLocaleString() + ' kg' : 'N/A';
    const util        = props.payload_utilisation_pct != null ? props.payload_utilisation_pct.toFixed(0) + '%' : 'N/A';
    const status      = props.viable
        ? (props.margin_pct >= 50 ? '✅ EXCELLENT' : '✓ VIABLE')
        : '❌ LOSS-MAKING';
    const profitColor = profit != null && profit >= 0 ? '#00cc44' : '#ff4444';

    return `
        <h3 style="margin:0 0 8px">${props.from} → ${props.to}</h3>
        <table style="width:100%;font-size:12px;border-collapse:collapse">
          <tr><td style="color:#aaa">Route tier</td><td><b>${props.tier || 'N/A'}</b></td></tr>
          <tr><td style="color:#aaa">Distance</td><td><b>${Math.round(props.distance_nm)} nm</b></td></tr>
          <tr><td style="color:#aaa">Aircraft</td><td><b>${props.aircraft || 'N/A'}</b></td></tr>
          <tr><td colspan="2" style="padding-top:8px;font-weight:bold;border-top:1px solid #444">📦 Cargo</td></tr>
          <tr><td style="color:#aaa">Active jobs</td><td>${props.cargo_jobs ?? 'N/A'}</td></tr>
          <tr><td style="color:#aaa">Payload loaded</td><td>${payload}</td></tr>
          <tr><td style="color:#aaa">Capacity used</td><td>${util}</td></tr>
          <tr><td colspan="2" style="padding-top:8px;font-weight:bold;border-top:1px solid #444">💰 Revenue &amp; Costs</td></tr>
          <tr><td style="color:#aaa">Cargo revenue</td><td>${fmt(props.revenue)}</td></tr>
          <tr><td style="color:#aaa;padding-left:12px">— Fuel</td><td>${fmt(props.opex_fuel)}</td></tr>
          <tr><td style="color:#aaa;padding-left:12px">— Crew</td><td>${fmt(props.opex_crew)}</td></tr>
          <tr><td style="color:#aaa;padding-left:12px">— Maintenance</td><td>${fmt(props.opex_maintenance)}</td></tr>
          <tr><td style="color:#aaa;padding-left:12px">— Landing fees</td><td>${fmt(props.opex_landing)}</td></tr>
          <tr><td style="color:#aaa;padding-left:12px">— Handling</td><td>${fmt(props.opex_handling)}</td></tr>
          <tr><td style="color:#aaa;padding-left:12px">— Insurance</td><td>${fmt(props.opex_insurance)}</td></tr>
          <tr><td style="color:#aaa;padding-left:12px">— ATC / Overflight</td><td>${fmt(props.opex_atc)}</td></tr>
          <tr><td style="color:#aaa;padding-left:12px">— Positioning</td><td>${fmt(props.opex_positioning)}</td></tr>
          <tr style="border-top:1px solid #444">
            <td style="color:#aaa">Total operating costs</td><td><b>${fmt(props.opex_total)}</b></td>
          </tr>
          <tr><td colspan="2" style="padding-top:8px;border-top:1px solid #444">
            <span style="font-size:14px;font-weight:bold;color:${profitColor}">
              Net Profit: ${profit != null ? '$' + Math.abs(profit).toLocaleString() + (profit < 0 ? ' loss' : '') : 'N/A'}
            </span>
          </td></tr>
          <tr><td style="color:#aaa">Margin</td><td><b>${margin}</b></td></tr>
          <tr><td style="color:#aaa">Status</td><td><b>${status}</b></td></tr>
        </table>
        ${props.aircraft_name ? `
        <div style="margin-top:12px;">
          <button id="planBtn_${idx}" style="width:100%;padding:8px;background:#1a6aff;color:#fff;
              border:none;border-radius:4px;cursor:pointer;font-size:13px;">
            ✈ Plan in SimBrief ↗
          </button>
          <button id="recordBtn_${idx}" style="display:none;width:100%;padding:8px;background:#1a6aff;
              color:#fff;border:none;border-radius:4px;cursor:pointer;font-size:13px;margin-top:6px;">
            ✅ Record Flight
          </button>
          <div id="msg_${idx}" style="font-size:11px;margin-top:6px;"></div>
        </div>` : ''}
    `;
}

/** Wire Plan / Record buttons for card at index idx. */
function wireCardButtons(props, idx) {
    const planBtn   = document.getElementById(`planBtn_${idx}`);
    const recordBtn = document.getElementById(`recordBtn_${idx}`);
    const msgDiv    = document.getElementById(`msg_${idx}`);
    if (!planBtn) return;

    planBtn.onclick = () => {
        planBtn.disabled    = true;
        planBtn.textContent = '⏳ Generating plan…';
        msgDiv.style.color  = '#aaa';
        msgDiv.textContent  = '';

        const params = new URLSearchParams({
            orig:          props.from,
            dest:          props.to,
            aircraft_name: props.aircraft_name || '',
            cargo_kg:      Math.round(props.payload_kg || 25000),
        });
        fetch('/api/simbrief/dispatch?' + params)
            .then(r => r.json())
            .then(data => {
                if (data.error) {
                    planBtn.disabled    = false;
                    planBtn.textContent = '✈ Plan in SimBrief ↗';
                    msgDiv.style.color  = '#ff6666';
                    msgDiv.textContent  = 'Error: ' + data.error;
                    return;
                }
                window.open(data.url, '_blank');
                currentDispatches[idx] = {
                    static_id:     data.static_id,
                    orig:          props.from,
                    dest:          props.to,
                    aircraft_name: props.aircraft_name,
                };
                planBtn.style.display   = 'none';
                recordBtn.style.display = 'block';
                msgDiv.style.color  = '#aaa';
                msgDiv.textContent  = '✈ Plan generated — review in the new tab, then click Record Flight.';
            })
            .catch(err => {
                planBtn.disabled    = false;
                planBtn.textContent = '✈ Plan in SimBrief ↗';
                msgDiv.style.color  = '#ff6666';
                msgDiv.textContent  = 'Request failed: ' + err;
            });
    };

    recordBtn.onclick = () => {
        if (!currentDispatches[idx]) {
            msgDiv.style.color = '#ff6666';
            msgDiv.textContent = 'Click "Plan in SimBrief" first to open the planner.';
            return;
        }
        recordBtn.disabled = true;
        recordBtn.textContent = 'Recording…';
        msgDiv.textContent = '';

        fetch('/api/simbrief/record?' + new URLSearchParams(currentDispatches[idx]))
            .then(r => r.json())
            .then(data => {
                if (data.error) {
                    recordBtn.disabled = false;
                    recordBtn.textContent = '✅ Record Flight';
                    msgDiv.style.color = '#ff6666';
                    const notFound = data.error.toLowerCase().includes('no flight plan found') ||
                                     data.error.toLowerCase().includes('generate the plan');
                    msgDiv.textContent = notFound
                        ? '⚠ No plan found in SimBrief yet. Complete the plan generation there and try again.'
                        : data.error;
                    return;
                }
                recordBtn.style.background = '#00aa44';
                recordBtn.textContent = '✓ Recorded';
                msgDiv.style.color = '#88ffaa';
                msgDiv.textContent =
                    `NWC${data.flight_number} recorded — ${data.jobs_delivered} job(s) delivered. ` +
                    `${data.aircraft} now stationed at ${data.destination}.`;
                currentDispatches[idx] = null;
                setTimeout(() => { loadRoutes(); loadAirports(); }, 2000);
            })
            .catch(err => {
                recordBtn.disabled = false;
                recordBtn.textContent = '✅ Record Flight';
                msgDiv.style.color = '#ff6666';
                msgDiv.textContent = 'Request failed: ' + err;
            });
    };
}

function showRouteDetail(props) {
    currentDispatches = [null, null];

    // Look for the reverse route in the already-loaded route set
    const reverseFeature = allRoutes.find(f =>
        f.properties.from === props.to && f.properties.to === props.from
    );
    const reverseProps = reverseFeature ? reverseFeature.properties : null;

    const panel = document.getElementById('routeDetail');

    if (reverseProps) {
        // Two cards side by side — widen the panel to fit both
        panel.style.maxWidth = '780px';
        document.getElementById('routeContent').innerHTML = `
            <div style="display:flex;gap:16px;align-items:flex-start;">
                <div style="flex:1;min-width:0;">${buildRouteCardHTML(props, 0)}</div>
                <div style="width:1px;background:#444;align-self:stretch;"></div>
                <div style="flex:1;min-width:0;">${buildRouteCardHTML(reverseProps, 1)}</div>
            </div>`;
    } else {
        panel.style.maxWidth = '';   // reset to CSS default (500px)
        document.getElementById('routeContent').innerHTML = buildRouteCardHTML(props, 0);
    }

    panel.style.display = 'block';

    wireCardButtons(props, 0);
    if (reverseProps) wireCardButtons(reverseProps, 1);
}

function closeDetail() {
    const panel = document.getElementById('routeDetail');
    panel.style.display = 'none';
    panel.style.maxWidth = '';
    currentDispatches = [null, null];
}

function setupFilters() {
    const marginFilter = document.getElementById('marginFilter');
    marginFilter.addEventListener('change', () => {
        document.getElementById('marginValue').textContent = marginFilter.value + '%';
        renderRoutes();
    });
    
    document.getElementById('viableOnly').addEventListener('change', renderRoutes);
    document.getElementById('refreshBtn').addEventListener('click', loadRoutes);
}

function updateStatus(msg) {
    console.log(msg);
}
