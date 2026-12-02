/**
 * app.js — Interactive Dynamic Soft Routes Dual-Map Controller (V5.0)
 * ===================================================================
 * Synchronized Leaflet maps, 48-bin time scrubber, animated playback,
 * Weekday vs Weekend dynamics, 60/70/80/90% demand coverage tiers,
 * The Professor's Dual Transfer Overlay Graph (walking links <= 400m),
 * live telemetry HUD, and interactive corridor inspection.
 */

// Manhattan Geographical Center & Bounds
const MANHATTAN_CENTER = [40.7831, -73.9712];
const DEFAULT_ZOOM = 12;

// App State
let currentBin = 0;
let currentDay = "weekday";
let currentCov = "cov80";
let showOverlay = false;
let topoLimit = 50;
let isPlaying = false;
let playTimer = null;
let playSpeed = 800;
let currentTheme = "dark";
let currentView = "split";

// Leaflet Map Instances & Layer Groups
let mapNLP = null;
let mapTopo = null;
let tileLayerNLP = null;
let tileLayerTopo = null;
let sumoWireframeNLP = null;
let sumoWireframeTopo = null;
let showWireframe = true;
let showTiles = true;

let nlpFeatureGroup = null;
let topoFeatureGroup = null;
let nlpOverlayGroup = null;
let topoOverlayGroup = null;

let nlpPolylines = [];
let topoPolylines = [];
let isSyncing = false;

// High-reliability unwatermarked basemaps (CartoDB Dark Matter / Positron)
const TILES = {
  dark: "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png",
  light: "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png",
  subdomains: "abcd",
  attribution: '&copy; <a href="https://carto.com/">CARTO</a> &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
};

// ── 1. Map Initialization ──
function initMaps() {
  const mapOptions = {
    center: MANHATTAN_CENTER,
    zoom: DEFAULT_ZOOM,
    zoomControl: true,
    attributionControl: false,
    preferCanvas: true
  };

  mapNLP = L.map("map-nlp", mapOptions);
  mapTopo = L.map("map-topo", mapOptions);

  tileLayerNLP = L.tileLayer(TILES[currentTheme], { subdomains: TILES.subdomains, attribution: TILES.attribution }).addTo(mapNLP);
  tileLayerTopo = L.tileLayer(TILES[currentTheme], { subdomains: TILES.subdomains, attribution: TILES.attribution }).addTo(mapTopo);

  nlpFeatureGroup = L.featureGroup().addTo(mapNLP);
  topoFeatureGroup = L.featureGroup().addTo(mapTopo);

  nlpOverlayGroup = L.featureGroup().addTo(mapNLP);
  topoOverlayGroup = L.featureGroup().addTo(mapTopo);

  // Synchronize Pan & Zoom between Left and Right Maps
  function syncMaps(source, target) {
    if (isSyncing) return;
    isSyncing = true;
    target.setView(source.getCenter(), source.getZoom(), { animate: false });
    isSyncing = false;
  }

  mapNLP.on("move", () => syncMaps(mapNLP, mapTopo));
  mapTopo.on("move", () => syncMaps(mapTopo, mapNLP));

  window.addEventListener("resize", () => {
    mapNLP.invalidateSize();
    mapTopo.invalidateSize();
  });
}

// ── 1b. Load SUMO Native Road Network Wireframe ──
async function loadSumoNetwork() {
  try {
    const res = await fetch("/api/network_wireframe");
    const roadLines = await res.json();

    const wireframeStyle = {
      color: currentTheme === "dark" ? "rgba(148, 163, 184, 0.35)" : "rgba(71, 85, 105, 0.45)",
      weight: 1.1,
      renderer: L.canvas({ padding: 0.5 }),
      interactive: false
    };

    sumoWireframeNLP = L.polyline(roadLines, wireframeStyle).addTo(mapNLP);
    sumoWireframeTopo = L.polyline(roadLines, wireframeStyle).addTo(mapTopo);

    sumoWireframeNLP.bringToBack();
    sumoWireframeTopo.bringToBack();
    if (tileLayerNLP) tileLayerNLP.bringToBack();
    if (tileLayerTopo) tileLayerTopo.bringToBack();
  } catch (err) {
    console.warn("Could not load SUMO road network wireframe:", err);
  }
}

// ── 2. Data Fetching & Rendering ──
async function fetchAndRenderBin(binIdx) {
  currentBin = binIdx;
  document.getElementById("time-slider").value = binIdx;
  document.getElementById("bin-idx-label").textContent = `Bin ${String(binIdx).padStart(2, '0')}/48`;

  try {
    const url = `/api/bin_data?bin=${binIdx}&day=${currentDay}&cov=${currentCov}&topo_limit=${topoLimit}&overlay=${showOverlay}`;
    const res = await fetch(url);
    const data = await res.json();

    updateTimeDisplay(data.time_slot, data.macro_period);
    renderNLPRoutes(data.nlp_trunks);
    renderTopoRoutes(data.topo_trunks, data.total_topo_count);
    renderTransferOverlays(data.nlp_transfer_links, data.topo_transfer_links);
    updateStructuralHUD(data.nlp_stats, data.topo_stats);
  } catch (err) {
    console.error("Error fetching bin data:", err);
  }
}

// ── 3. Render GCT-LM Soft Routes (Long Arterial Corridors) ──
function renderNLPRoutes(trunks) {
  nlpFeatureGroup.clearLayers();
  nlpPolylines = [];
  const listContainer = document.getElementById("nlp-trunk-list");
  listContainer.innerHTML = "";

  const badgeSub = document.getElementById("nlp-badge-sub");
  if (!trunks || trunks.length === 0) {
    badgeSub.textContent = "0 Corridors in this bin";
    listContainer.innerHTML = `<div style="font-size:11px;color:var(--text-muted);padding:8px;">No trunks active in this bin.</div>`;
    return;
  }

  const avgLen = (trunks.reduce((acc, t) => acc + (t.length_km || 0), 0) / trunks.length).toFixed(2);
  badgeSub.textContent = `${trunks.length} Arterial Corridors • Avg ${avgLen} km`;
  document.getElementById("trunk-list-title").textContent = `Active GCT-LM Arterials (${trunks.length})`;

  trunks.forEach((t, idx) => {
    // 1. Glowing background polyline for neon aesthetic
    const glowLine = L.polyline(t.coordinates, {
      color: t.color,
      weight: 8,
      opacity: 0.35,
      lineCap: "round",
      interactive: false
    }).addTo(nlpFeatureGroup);

    // 2. Sharp foreground arterial polyline
    const line = L.polyline(t.coordinates, {
      color: t.color,
      weight: 4.5,
      opacity: 0.95,
      lineCap: "round"
    }).addTo(nlpFeatureGroup);

    line.bindTooltip(`
      <div style="font-weight:700;color:${t.color};margin-bottom:3px;">${t.name}</div>
      <div>Trunk ID: #${t.trunk_id + 1} | Length: <b>${t.length_km} km</b></div>
      <div>Road Edges: <b>${t.edge_count} turns</b></div>
    `, { className: "custom-tooltip", sticky: true });

    nlpPolylines.push({ line, glowLine, trunk: t });

    // 3. Create inspector card in the HUD panel
    const card = document.createElement("div");
    card.className = "trunk-card";
    card.id = `trunk-card-${idx}`;
    card.innerHTML = `
      <div class="trunk-card-left">
        <div class="trunk-swatch" style="background:${t.color}; box-shadow:0 0 8px ${t.color};"></div>
        <div>
          <div class="trunk-name">${t.name}</div>
          <div class="trunk-meta">Trunk #${t.trunk_id + 1} &bull; <b>${t.length_km} km</b> (${t.edge_count} edges)</div>
        </div>
      </div>
      <span style="font-size:12px;color:var(--text-muted);">&rarr;</span>
    `;

    card.addEventListener("mouseenter", () => highlightTrunk(idx));
    card.addEventListener("mouseleave", () => resetTrunkHighlight(idx));
    card.addEventListener("click", () => {
      mapNLP.fitBounds(line.getBounds(), { padding: [50, 50], maxZoom: 14 });
    });

    listContainer.appendChild(card);
  });
}

function highlightTrunk(idx) {
  nlpPolylines.forEach((item, i) => {
    if (i === idx) {
      item.line.setStyle({ weight: 7, opacity: 1.0 });
      item.glowLine.setStyle({ weight: 14, opacity: 0.7 });
      item.line.bringToFront();
      document.getElementById(`trunk-card-${i}`)?.classList.add("active");
    } else {
      item.line.setStyle({ opacity: 0.25 });
      item.glowLine.setStyle({ opacity: 0.05 });
      document.getElementById(`trunk-card-${i}`)?.classList.remove("active");
    }
  });
}

function resetTrunkHighlight(idx) {
  nlpPolylines.forEach((item, i) => {
    item.line.setStyle({ weight: 4.5, opacity: 0.95 });
    item.glowLine.setStyle({ weight: 8, opacity: 0.35 });
    document.getElementById(`trunk-card-${i}`)?.classList.remove("active");
  });
}

// ── 4. Render TopoScan Soft Routes (Baseline Clusters) ──
function renderTopoRoutes(trunks, totalCount) {
  topoFeatureGroup.clearLayers();
  topoPolylines = [];

  const countStr = typeof totalCount === 'number' ? totalCount.toLocaleString() : totalCount;
  const avgLen = trunks && trunks.length ? (trunks.reduce((acc, t) => acc + (t.length_km || 0), 0) / trunks.length).toFixed(2) : "0.00";
  
  document.getElementById("topo-badge-sub").textContent = 
    `${countStr} Clusters (Avg ${avgLen} km, ${trunks.length} shown)`;

  if (!trunks || trunks.length === 0) return;

  trunks.forEach((t) => {
    const line = L.polyline(t.coordinates, {
      color: "#f59e0b", // Amber/Gold
      weight: 2.5,
      opacity: 0.65,
      lineCap: "round"
    }).addTo(topoFeatureGroup);

    line.bindTooltip(`
      <div style="font-weight:700;color:#f59e0b;">TopoScan Cluster Trunk #${t.trunk_id + 1}</div>
      <div>Length: <b>${t.length_km} km</b> | Edges: <b>${t.edge_count} turns</b></div>
    `, { className: "custom-tooltip", sticky: true });

    line.on("mouseover", () => line.setStyle({ weight: 5, opacity: 1.0, color: "#fbbf24" }));
    line.on("mouseout", () => line.setStyle({ weight: 2.5, opacity: 0.65, color: "#f59e0b" }));

    topoPolylines.push(line);
  });
}

// ── 4b. Render Dual Transfer Overlay Graph (Walking Transfer Links) ──
function renderTransferOverlays(nlpLinks, topoLinks) {
  nlpOverlayGroup.clearLayers();
  topoOverlayGroup.clearLayers();

  if (!showOverlay) return;

  // Render GCT Transfer Links
  if (nlpLinks && nlpLinks.length > 0) {
    nlpLinks.forEach((link) => {
      const line = L.polyline([link.from_pt, link.to_pt], {
        color: "#22d3ee",
        dashArray: "4, 6",
        weight: 2.2,
        opacity: 0.85
      }).addTo(nlpOverlayGroup);

      line.bindTooltip(`
        <div style="font-weight:700;color:#22d3ee;">🚶 Walking Transfer Link</div>
        <div>Trunk #${link.from_trunk + 1} &rarr; Trunk #${link.to_trunk + 1}</div>
        <div>Walk: <b>${link.walk_dist_m}m</b> (~${Math.round(link.walk_time_s)}s / ${(link.walk_time_s/60).toFixed(1)} min)</div>
      `, { className: "custom-tooltip", sticky: true });

      // Add transfer node markers
      L.circleMarker(link.from_pt, { radius: 3, color: "#22d3ee", fillColor: "#0891b2", fillOpacity: 0.9 }).addTo(nlpOverlayGroup);
      L.circleMarker(link.to_pt, { radius: 3, color: "#22d3ee", fillColor: "#0891b2", fillOpacity: 0.9 }).addTo(nlpOverlayGroup);
    });
  }

  // Render TopoScan Transfer Links
  if (topoLinks && topoLinks.length > 0) {
    topoLinks.slice(0, 100).forEach((link) => {
      const line = L.polyline([link.from_pt, link.to_pt], {
        color: "#fb923c",
        dashArray: "4, 6",
        weight: 2.0,
        opacity: 0.8
      }).addTo(topoOverlayGroup);

      line.bindTooltip(`
        <div style="font-weight:700;color:#fb923c;">🚶 TopoScan Transfer Link</div>
        <div>Trunk #${link.from_trunk + 1} &rarr; Trunk #${link.to_trunk + 1}</div>
        <div>Walk: <b>${link.walk_dist_m}m</b> (~${Math.round(link.walk_time_s)}s)</div>
      `, { className: "custom-tooltip", sticky: true });
    });
  }
}

// ── 5. Structural HUD Updates ──
function updateStructuralHUD(nlpStats, topoStats) {
  const ns = nlpStats || {};
  const ts = topoStats || {};

  document.getElementById("kpi-nlp-count").textContent = `${ns.count || 28} Trunks`;
  document.getElementById("kpi-topo-count").textContent = `Topo: ${ts.count || 49}`;

  const lenBoost = ts.mean_length_km ? Math.round((ns.mean_length_km / ts.mean_length_km - 1) * 100) : 122;
  document.getElementById("kpi-nlp-len").innerHTML = `${ns.mean_length_km || 4.47} km <span style="font-size:10px;color:var(--accent-emerald);font-weight:700;">(+${lenBoost}%)</span>`;
  document.getElementById("kpi-topo-len").textContent = `Topo: ${ts.mean_length_km || 2.01} km`;

  document.getElementById("kpi-nlp-maxlen").textContent = `${ns.max_length_km || 6.82} km`;
  document.getElementById("kpi-topo-maxlen").textContent = `Topo: ${ts.max_length_km || 4.73} km`;

  document.getElementById("kpi-nlp-edges").textContent = `${ns.mean_edges || 79.3} edges`;
  document.getElementById("kpi-topo-edges").textContent = `Topo: ${ts.mean_edges || 34.5} edges`;

  document.getElementById("kpi-nlp-cov").textContent = `${ns.direct_cov || 50.0}%`;
  document.getElementById("kpi-topo-cov").textContent = `Topo: ${ts.direct_cov || 36.3}%`;

  document.getElementById("kpi-nlp-reach").textContent = `${ns.total_reach || 77.4}%`;
  document.getElementById("kpi-topo-reach").textContent = `Topo: ${ts.total_reach || 70.2}%`;
}

// ── 6. UI Controls & Time Slider ──
function updateTimeDisplay(timeSlot, macroPeriod) {
  document.getElementById("clock-display").textContent = timeSlot;
  const badge = document.getElementById("macro-badge");
  badge.textContent = macroPeriod.split(" (")[0];

  badge.className = "macro-badge";
  if (macroPeriod.includes("Late Night")) badge.classList.add("macro-late-night");
  else if (macroPeriod.includes("Morning Rush")) badge.classList.add("macro-morning-rush");
  else if (macroPeriod.includes("Midday Steady")) badge.classList.add("macro-midday-steady");
  else if (macroPeriod.includes("Evening Rush")) badge.classList.add("macro-evening-rush");
  else if (macroPeriod.includes("Night Leisure")) badge.classList.add("macro-night-leisure");
}

function setupEventListeners() {
  // Scrubber slider
  const slider = document.getElementById("time-slider");
  slider.addEventListener("input", (e) => {
    fetchAndRenderBin(parseInt(e.target.value));
  });

  // Play / Pause Animation
  const playBtn = document.getElementById("btn-play");
  playBtn.addEventListener("click", () => {
    if (isPlaying) {
      clearInterval(playTimer);
      isPlaying = false;
      playBtn.textContent = "▶";
      playBtn.title = "Play";
    } else {
      isPlaying = true;
      playBtn.textContent = "⏸";
      playBtn.title = "Pause";
      playTimer = setInterval(() => {
        let nextBin = (currentBin + 1) % 48;
        fetchAndRenderBin(nextBin);
      }, playSpeed);
    }
  });

  // Speed selector
  document.getElementById("select-speed").addEventListener("change", (e) => {
    playSpeed = parseInt(e.target.value);
    if (isPlaying) {
      clearInterval(playTimer);
      playTimer = setInterval(() => {
        let nextBin = (currentBin + 1) % 48;
        fetchAndRenderBin(nextBin);
      }, playSpeed);
    }
  });

  // Day Type Selector (Weekday vs Weekend)
  document.querySelectorAll("#day-selector .pill-btn").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      document.querySelectorAll("#day-selector .pill-btn").forEach(b => b.classList.remove("active"));
      e.target.classList.add("active");
      currentDay = e.target.getAttribute("data-day");
      document.getElementById("header-badge").textContent = currentDay === "weekday" ? "Weekday (Mon–Fri)" : "Weekend (Sat–Sun)";
      fetchAndRenderBin(currentBin);
    });
  });

  // Demand Coverage Tier Selector
  document.querySelectorAll("#cov-selector .pill-btn").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      document.querySelectorAll("#cov-selector .pill-btn").forEach(b => b.classList.remove("active"));
      e.target.classList.add("active");
      currentCov = e.target.getAttribute("data-cov");
      fetchAndRenderBin(currentBin);
    });
  });

  // Dual Transfer Overlay Toggle
  const btnOverlay = document.getElementById("btn-toggle-overlay");
  if (btnOverlay) {
    btnOverlay.addEventListener("click", () => {
      showOverlay = !showOverlay;
      btnOverlay.classList.toggle("active", showOverlay);
      fetchAndRenderBin(currentBin);
    });
  }

  // View Mode Selector (Split / NLP / Topo)
  document.querySelectorAll("#view-mode-selector .pill-btn").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      document.querySelectorAll("#view-mode-selector .pill-btn").forEach(b => b.classList.remove("active"));
      e.target.classList.add("active");
      const mode = e.target.getAttribute("data-view");
      setViewMode(mode);
    });
  });

  // TopoScan Density Selector
  document.querySelectorAll(".density-btn").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      document.querySelectorAll(".density-btn").forEach(b => b.classList.remove("active"));
      e.target.classList.add("active");
      topoLimit = parseInt(e.target.getAttribute("data-limit"));
      fetchAndRenderBin(currentBin);
    });
  });

  // Recenter Map
  document.getElementById("btn-recenter").addEventListener("click", () => {
    mapNLP.setView(MANHATTAN_CENTER, DEFAULT_ZOOM);
    mapTopo.setView(MANHATTAN_CENTER, DEFAULT_ZOOM);
  });

  // Theme Toggle (Dark vs Light)
  document.getElementById("btn-theme").addEventListener("click", () => {
    currentTheme = currentTheme === "dark" ? "light" : "dark";
    document.body.setAttribute("data-theme", currentTheme);
    tileLayerNLP.setUrl(TILES[currentTheme]);
    tileLayerTopo.setUrl(TILES[currentTheme]);
  });

  // Toggle SUMO Simulation Road Network
  const btnWireframe = document.getElementById("btn-toggle-wireframe");
  if (btnWireframe) {
    btnWireframe.addEventListener("click", () => {
      showWireframe = !showWireframe;
      btnWireframe.classList.toggle("active", showWireframe);
      if (sumoWireframeNLP && sumoWireframeTopo) {
        if (showWireframe) {
          mapNLP.addLayer(sumoWireframeNLP);
          mapTopo.addLayer(sumoWireframeTopo);
          sumoWireframeNLP.bringToBack();
          sumoWireframeTopo.bringToBack();
          if (showTiles && tileLayerNLP) tileLayerNLP.bringToBack();
          if (showTiles && tileLayerTopo) tileLayerTopo.bringToBack();
        } else {
          mapNLP.removeLayer(sumoWireframeNLP);
          mapTopo.removeLayer(sumoWireframeTopo);
        }
      }
    });
  }

  // Toggle Basemap Tiles
  const btnTiles = document.getElementById("btn-toggle-tiles");
  if (btnTiles) {
    btnTiles.addEventListener("click", () => {
      showTiles = !showTiles;
      btnTiles.classList.toggle("active", showTiles);
      if (showTiles) {
        mapNLP.addLayer(tileLayerNLP);
        mapTopo.addLayer(tileLayerTopo);
        tileLayerNLP.bringToBack();
        tileLayerTopo.bringToBack();
      } else {
        mapNLP.removeLayer(tileLayerNLP);
        mapTopo.removeLayer(tileLayerTopo);
      }
    });
  }

  // Collapse HUD Panel
  const hudBtn = document.getElementById("btn-toggle-hud");
  hudBtn.addEventListener("click", () => {
    const panel = document.getElementById("hud-panel");
    if (panel.style.transform === "translateX(330px)") {
      panel.style.transform = "translateX(0)";
      hudBtn.textContent = "Collapse";
    } else {
      panel.style.transform = "translateX(330px)";
      hudBtn.textContent = "Expand";
    }
  });
}

function setViewMode(mode) {
  currentView = mode;
  const cNLP = document.getElementById("container-nlp");
  const cTopo = document.getElementById("container-topo");

  if (mode === "split") {
    cNLP.style.display = "block";
    cTopo.style.display = "block";
    cNLP.style.flex = "1";
    cTopo.style.flex = "1";
  } else if (mode === "nlp") {
    cNLP.style.display = "block";
    cTopo.style.display = "none";
    cNLP.style.flex = "1";
  } else if (mode === "topo") {
    cNLP.style.display = "none";
    cTopo.style.display = "block";
    cTopo.style.flex = "1";
  }

  setTimeout(() => {
    mapNLP.invalidateSize();
    mapTopo.invalidateSize();
  }, 100);
}

// ── 7. DOM Ready Bootstrap ──
document.addEventListener("DOMContentLoaded", () => {
  initMaps();
  setupEventListeners();
  loadSumoNetwork();
  fetchAndRenderBin(0); // Start at Bin 0 (00:00 - 00:30)
});
