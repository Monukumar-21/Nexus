(() => {
  const stage = document.getElementById("stage");
  const canvas = document.getElementById("canvas");
  const ctx = canvas.getContext("2d");

  const startInput = document.getElementById("startInput");
  const targetInput = document.getElementById("targetInput");
  const startDrop = document.getElementById("startDrop");
  const targetDrop = document.getElementById("targetDrop");
  const algoSelect = document.getElementById("algoSelect");
  const policyBar = document.getElementById("policyBar");
  const outageBar = document.getElementById("outageBar");
  const outageChips = document.getElementById("outageChips");
  const restoreAllBtn = document.getElementById("restoreAllBtn");
  const themeBtn = document.getElementById("themeBtn");
  const shareBtn = document.getElementById("shareBtn");
  const policyToggleBtn = document.getElementById("policyToggleBtn");
  const inspToggleBtn = document.getElementById("inspToggleBtn");
  const inspCloseBtn = document.getElementById("inspCloseBtn");

  const valleyFreeCheck = document.getElementById("valleyFreeCheck");
  const ttlInput = document.getElementById("ttlInput");
  const tier1Check = document.getElementById("tier1Check");
  const avoidAsSelect = document.getElementById("avoidAsSelect");
  const preferAsSelect = document.getElementById("preferAsSelect");

  const runBtn = document.getElementById("runBtn");
  const randomBtn = document.getElementById("randomBtn");
  const swapBtn = document.getElementById("swapBtn");
  const replayBtn = document.getElementById("replayBtn");
  const galaxyBtn = document.getElementById("galaxyBtn");
  const resetCamBtn = document.getElementById("resetCamBtn");
  const speedSlider = document.getElementById("speedSlider");
  const paceReadout = document.getElementById("paceReadout");
  const routeHint = document.getElementById("routeHint");
  const overviewBtn = document.getElementById("overviewBtn");
  const overviewDialog = document.getElementById("overviewDialog");
  const overviewCloseBtn = document.getElementById("overviewCloseBtn");
  const overviewExploreBtn = document.getElementById("overviewExploreBtn");
  const overviewTutorialBtn = document.getElementById("overviewTutorialBtn");
  const overviewGraphStats = document.getElementById("overviewGraphStats");
  const welcomeCard = document.getElementById("welcomeCard");
  const welcomeTutorialBtn = document.getElementById("welcomeTutorialBtn");
  const welcomeDetailsBtn = document.getElementById("welcomeDetailsBtn");
  const welcomeDismissBtn = document.getElementById("welcomeDismissBtn");

  const inspector = document.getElementById("inspector");
  const statusCard = document.getElementById("statusCard");
  const reconvCard = document.getElementById("reconvCard");
  const fibStrip = document.getElementById("fibStrip");
  const asPathSection = document.getElementById("asPathSection");
  const asPathChain = document.getElementById("asPathChain");
  const vfMeta = document.getElementById("vfMeta");
  const statsHeading = document.getElementById("statsHeading");
  const statsHead = document.getElementById("statsHead");
  const statsBody = document.getElementById("statsBody");
  const speedupBadge = document.getElementById("speedupBadge");
  const pathList = document.getElementById("pathList");
  const ribSection = document.getElementById("ribSection");
  const ribBox = document.getElementById("ribBox");
  const waveStatus = document.getElementById("waveStatus");
  const graphMeta = document.getElementById("graphMeta");
  const tooltip = document.getElementById("tooltip");
  const nodeMenu = document.getElementById("nodeMenu");

  const directorPill = document.getElementById("directorPill");
  const directorStep = document.getElementById("directorStep");
  const directorText = document.getElementById("directorText");
  const directorNextBtn = document.getElementById("directorNextBtn");
  const directorStopBtn = document.getElementById("directorStopBtn");
  const scenarioDock = document.getElementById("scenarioDock");
  const dBars = [
    document.getElementById("dBar0"),
    document.getElementById("dBar1"),
    document.getElementById("dBar2"),
  ];

  const REL_LABEL = { c2p: "c2p ↑", p2p: "p2p ↔", p2c: "p2c ↓" };
  const isMobile = () => window.matchMedia("(max-width: 860px)").matches;

  const AS_PALETTE_DARK = [
    "#28a9d6", "#e35d3f", "#1cc97e", "#e0b341", "#8b86d6",
    "#36b8b0", "#d46a87", "#7ab84f", "#d98b44", "#588fe0",
    "#47b897", "#c77860", "#9c82cf", "#b8ad49", "#429ec4", "#cf6367"
  ];

  const AS_PALETTE_LIGHT = [
    "#23526e", "#9e3f28", "#235e43", "#8a621c", "#5c4a78",
    "#205c63", "#854152", "#476128", "#8f5524", "#384c82",
    "#276354", "#7d4834", "#55497a", "#6e6122", "#285373", "#85383c"
  ];

  let themeCache = {};
  function refreshThemeCache() {
    const cs = getComputedStyle(document.documentElement);
    const keys = [
      "--canvas-bg", "--grid-dot", "--border-strong", "--pill-bg", "--pill-text",
      "--accent-kicker", "--accent-primary", "--accent-secondary", "--accent-route",
      "--accent-border", "--accent-danger", "--danger-bg", "--node-dim"
    ];
    keys.forEach((k) => {
      themeCache[k] = cs.getPropertyValue(k).trim();
    });
  }

  function getTheme() {
    return document.documentElement.getAttribute("data-theme") || "dark";
  }

  function applyTheme(next) {
    document.documentElement.setAttribute("data-theme", next);
    themeBtn.title = next === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode";
    themeBtn.setAttribute("aria-label", themeBtn.title);
    try {
      localStorage.setItem("nexus_theme", next);
    } catch (e) {}
    refreshThemeCache();
    requestDraw();
  }

  function closeProjectGuide() {
    if (overviewDialog.open) overviewDialog.close();
  }

  function openProjectGuide() {
    if (!overviewDialog.open) overviewDialog.showModal();
  }

  function updatePaceReadout() {
    const pace = Number(speedSlider.value);
    paceReadout.textContent = pace < 1100 ? "Fast" : pace < 2200 ? "Steady" : "Slow";
  }

  function cssVar(name) {
    return themeCache[name] || "";
  }

  function hexToRgba(hex, alpha) {
    const n = parseInt(hex.slice(1), 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
  }

  function asColor(asn, alpha = 1) {
    if (!asn) return hexToRgba("#708296", alpha);
    const pal = getTheme() === "light" ? AS_PALETTE_LIGHT : AS_PALETTE_DARK;
    return hexToRgba(pal[(asn - 1) % pal.length], alpha);
  }

  const outages = { cutEdges: new Map(), failedNodes: new Map(), cutAsLinks: new Map() };
  const clientSummaryCache = new Map();
  const cam = { x: 0, y: 0, zoom: 0.78 };

  let isDragging = false;
  let dragMoved = false;
  let lastMouse = { x: 0, y: 0 };
  let hoveredNode = null;
  let graphReady = false;
  let graphLoadFailed = false;
  let routeRequestActive = false;
  let universe = { nodes: [], edges: [], as_clusters: [], nodeById: new Map() };
  let mode = "galaxy";
  let trace = null;
  let routeCameraPhase = "idle";
  let demoToken = 0;
  let demoRunning = false;
  let guidedStep = null;
  let skipWaitResolver = null;

  let anim = {
    waveIndex: 0,
    waveProgress: 0,
    finished: false,
    finishPulse: 0,
    lastTime: performance.now(),
    nodesPos: new Map(),
    asZones: [],
    pathSet: new Set(),
    borderEdges: new Set(),
    ripples: [],
  };

  let rafId = null;
  function requestDraw() {
    if (rafId === null) rafId = requestAnimationFrame(render);
  }

  try {
    const saved = localStorage.getItem("nexus_theme");
    if (saved === "light" || saved === "dark") {
      document.documentElement.setAttribute("data-theme", saved);
    }
  } catch (e) {}
  refreshThemeCache();
  themeBtn.title = getTheme() === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode";

  let stageW = 800;
  let stageH = 600;
  function resizeCanvas() {
    const rect = stage.getBoundingClientRect();
    stageW = Math.max(200, rect.width);
    stageH = Math.max(200, rect.height);
    const dpr = Math.min(window.devicePixelRatio || 1, isMobile() ? 1.5 : 2);
    canvas.width = stageW * dpr;
    canvas.height = stageH * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    requestDraw();
  }

  const ro = new ResizeObserver(resizeCanvas);
  ro.observe(stage);
  resizeCanvas();

  function worldToScreen(wx, wy) {
    return { x: stageW / 2 + (wx + cam.x) * cam.zoom, y: stageH / 2 + (wy + cam.y) * cam.zoom };
  }

  function screenToWorld(sx, sy) {
    return { x: (sx - stageW / 2) / cam.zoom - cam.x, y: (sy - stageH / 2) / cam.zoom - cam.y };
  }

  function resetCamera() {
    routeCameraPhase = "idle";
    cam.x = 0;
    cam.y = 0;
    cam.zoom = mode === "spread"
      ? Math.min(stageW / 1060, stageH / 620, 1.08)
      : Math.min(stageW / 1180, stageH / 1120, 0.84);
    requestDraw();
  }

  function animateRouteCamera(dt) {
    if (routeCameraPhase === "idle" || !trace || !trace.found || trace.path.length < 2) return;

    let targetX;
    let targetY;
    let targetZoom;

    if (routeCameraPhase === "follow" && !anim.finished) {
      const progress = Math.min(anim.waveIndex + anim.waveProgress, trace.path.length - 1);
      const fromIndex = Math.min(Math.floor(progress), trace.path.length - 1);
      const toIndex = Math.min(fromIndex + 1, trace.path.length - 1);
      const from = anim.nodesPos.get(trace.path[fromIndex].id);
      const to = anim.nodesPos.get(trace.path[toIndex].id);
      if (!from || !to) return;

      const fraction = progress - fromIndex;
      targetX = -(from.x + (to.x - from.x) * fraction);
      targetY = -(from.y + (to.y - from.y) * fraction);
      targetZoom = isMobile() ? 1.05 : 1.32;
    } else {
      routeCameraPhase = "fit";
      const points = trace.path
        .map((node) => anim.nodesPos.get(node.id))
        .filter(Boolean);
      if (!points.length) return;

      let minX = Infinity;
      let maxX = -Infinity;
      let minY = Infinity;
      let maxY = -Infinity;
      for (const point of points) {
        minX = Math.min(minX, point.x);
        maxX = Math.max(maxX, point.x);
        minY = Math.min(minY, point.y);
        maxY = Math.max(maxY, point.y);
      }
      const padding = 360;
      const availableWidth = Math.max(220, stageW - 140);
      const availableHeight = Math.max(180, stageH - 190);

      targetX = -(minX + maxX) / 2;
      targetZoom = Math.max(
        0.12,
        Math.min(
          1.15,
          availableWidth / (maxX - minX + padding),
          availableHeight / (maxY - minY + padding)
        )
      );
      targetY = -(minY + maxY) / 2 - 48 / targetZoom;
    }

    const easing = 1 - Math.exp(-dt / 700);
    cam.x += (targetX - cam.x) * easing;
    cam.y += (targetY - cam.y) * easing;
    cam.zoom += (targetZoom - cam.zoom) * easing;
    if (routeCameraPhase === "fit"
      && Math.hypot(cam.x - targetX, cam.y - targetY) < 4
      && Math.abs(cam.zoom - targetZoom) < 0.02) {
      routeCameraPhase = "idle";
    }
  }

  function hash01(id, salt = 1) {
    let x = (id * 374761393 + salt * 668265263) ^ 0x5bf03635;
    x = Math.imul(x ^ (x >>> 13), 1274126177);
    return ((x ^ (x >>> 16)) >>> 0) / 4294967296;
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[c]));
  }

  themeBtn.addEventListener("click", () => {
    applyTheme(getTheme() === "dark" ? "light" : "dark");
  });

  overviewBtn.addEventListener("click", openProjectGuide);
  overviewCloseBtn.addEventListener("click", closeProjectGuide);
  overviewExploreBtn.addEventListener("click", closeProjectGuide);
  overviewTutorialBtn.addEventListener("click", () => {
    closeProjectGuide();
    startGuidedTutorial();
  });
  speedSlider.addEventListener("input", updatePaceReadout);
  updatePaceReadout();
  welcomeTutorialBtn.addEventListener("click", () => startGuidedTutorial());
  welcomeDetailsBtn.addEventListener("click", openProjectGuide);
  welcomeDismissBtn.addEventListener("click", () => welcomeCard.classList.add("hidden"));

  policyToggleBtn.addEventListener("click", () => {
    policyBar.classList.toggle("mobile-expanded");
    resizeCanvas();
  });

  function toggleMobileInspector(forceCollapsed) {
    const collapsed = typeof forceCollapsed === "boolean"
      ? forceCollapsed
      : !inspector.classList.contains("mobile-collapsed");
    inspector.classList.toggle("mobile-collapsed", collapsed);
    inspToggleBtn.textContent = collapsed ? "Details" : "Hide";
  }

  inspToggleBtn.addEventListener("click", () => toggleMobileInspector());
  if (inspCloseBtn) {
    inspCloseBtn.addEventListener("click", () => toggleMobileInspector(true));
  }

  function syncAlgoUI() {
    const isBgp = algoSelect.value === "bgp_policy";
    const hasOrigin = Boolean(startInput.value.trim());
    const hasTarget = Boolean(targetInput.value.trim());
    policyBar.classList.toggle("open", isBgp);
    policyToggleBtn.classList.toggle("hidden", !isBgp);
    const hasOutages = isBgp && (outages.cutEdges.size || outages.failedNodes.size || outages.cutAsLinks.size);
    outageBar.classList.toggle("open", Boolean(hasOutages));
    runBtn.classList.toggle("needs-input", !(hasOrigin && hasTarget) && guidedStep !== "route");

    if (routeRequestActive) {
      runBtn.disabled = true;
      runBtn.textContent = "Routing…";
      routeHint.textContent = "Finding a route through the article network…";
      return;
    }

    if (!graphReady) {
      runBtn.disabled = true;
      runBtn.textContent = graphLoadFailed ? "Map unavailable" : "Loading map…";
      routeHint.textContent = graphLoadFailed
        ? "The map could not load. Check that the backend is running."
        : "Preparing the article map. You can set the pace now.";
      return;
    }

    runBtn.disabled = false;
    if (guidedStep === "origin") {
      runBtn.textContent = "Choose origin";
      routeHint.textContent = "Tap an article dot on the map.";
    } else if (guidedStep === "destination") {
      runBtn.textContent = "Choose destination";
      routeHint.textContent = "Tap another article dot to choose where the packet should go.";
    } else if (hasOrigin && hasTarget) {
      runBtn.textContent = isBgp ? "Route Packet" : "Find Path";
      routeHint.textContent = `Ready from ${startInput.value.trim()} to ${targetInput.value.trim()}. Set the pace, then click once.`;
    } else {
      runBtn.textContent = "Choose 2 pages";
      routeHint.textContent = "Pick a start and destination, or click here for a guided start.";
    }
    runBtn.classList.toggle("bgp-mode", isBgp);
  }

  function renderOutageChips() {
    const chips = [];
    for (const [key, item] of outages.cutEdges) {
      chips.push(`<span class="cut-chip mono">LINK CUT: ${escapeHtml(item.label)} <button data-type="edge" data-key="${key}" type="button">×</button></span>`);
    }
    for (const [id, item] of outages.failedNodes) {
      chips.push(`<span class="cut-chip mono">NODE DOWN: ${escapeHtml(item.label)} <button data-type="node" data-key="${id}" type="button">×</button></span>`);
    }
    for (const [key, item] of outages.cutAsLinks) {
      chips.push(`<span class="cut-chip mono">PEERING CUT: ${escapeHtml(item.label)} <button data-type="as" data-key="${key}" type="button">×</button></span>`);
    }
    outageChips.innerHTML = chips.join("");
    syncAlgoUI();
  }

  outageChips.addEventListener("click", (e) => {
    const btn = e.target.closest("button");
    if (!btn) return;
    const { type, key } = btn.dataset;
    if (type === "edge") outages.cutEdges.delete(key);
    if (type === "node") outages.failedNodes.delete(Number(key));
    if (type === "as") outages.cutAsLinks.delete(key);
    renderOutageChips();
    if (trace && algoSelect.value === "bgp_policy") runSearch();
  });

  function clearOutages(rerun = true) {
    outages.cutEdges.clear();
    outages.failedNodes.clear();
    outages.cutAsLinks.clear();
    renderOutageChips();
    if (rerun && trace && algoSelect.value === "bgp_policy") runSearch();
  }

  restoreAllBtn.addEventListener("click", () => clearOutages(true));
  syncAlgoUI();

  function buildShareUrl() {
    const url = new URL(window.location.href);
    url.search = "";
    const s = startInput.value.trim();
    const t = targetInput.value.trim();
    if (!s || !t) return url.toString();

    url.searchParams.set("from", s);
    url.searchParams.set("to", t);
    url.searchParams.set("mode", algoSelect.value);

    if (algoSelect.value === "bgp_policy") {
      if (ttlInput.value !== "16") url.searchParams.set("ttl", ttlInput.value);
      if (!valleyFreeCheck.checked) url.searchParams.set("vf", "0");
      if (tier1Check.checked) url.searchParams.set("t1", "1");
      if (avoidAsSelect.value) url.searchParams.set("avoid", avoidAsSelect.value);
      if (preferAsSelect.value) url.searchParams.set("prefer", preferAsSelect.value);
      if (outages.cutEdges.size) url.searchParams.set("cuts", [...outages.cutEdges.keys()].join(","));
      if (outages.failedNodes.size) url.searchParams.set("down", [...outages.failedNodes.keys()].join(","));
      if (outages.cutAsLinks.size) url.searchParams.set("pcuts", [...outages.cutAsLinks.keys()].join(","));
    }
    return url.toString();
  }

  function syncUrlBar() {
    if (!startInput.value.trim() || !targetInput.value.trim()) return;
    try {
      window.history.replaceState(null, "", buildShareUrl());
    } catch (e) {}
  }

  shareBtn.addEventListener("click", async () => {
    const link = buildShareUrl();
    try {
      await navigator.clipboard.writeText(link);
      shareBtn.textContent = "Copied";
      setTimeout(() => { shareBtn.textContent = "Link"; }, 1600);
    } catch (e) {
      window.prompt("Copy shareable route URL:", link);
    }
  });

  async function toggleNodeSummary(rawTitle, cardEl) {
    if (cardEl.classList.contains("open")) {
      cardEl.classList.remove("open");
      return;
    }
    cardEl.classList.add("open");
    if (cardEl.dataset.loaded === "1") return;

    cardEl.innerHTML = `<div class="mono" style="color:var(--text-muted)">Fetching Wikipedia summary...</div>`;
    try {
      let info = clientSummaryCache.get(rawTitle);
      if (!info) {
        const res = await fetch(`/api/article-summary?title=${encodeURIComponent(rawTitle)}`);
        info = await res.json();
        clientSummaryCache.set(rawTitle, info);
      }
      const shortExtract = (info.extract || "No summary available.").split(/(?<=[.!?])\s+/).slice(0, 2).join(" ");
      cardEl.innerHTML = `
        ${info.thumbnail ? `<img src="${escapeHtml(info.thumbnail)}" alt="" loading="lazy" />` : ""}
        <div style="min-width:0">
          ${info.description ? `<div class="node-inspector-desc">${escapeHtml(info.description)}</div>` : ""}
          <div>${escapeHtml(shortExtract)}</div>
          <a class="node-inspector-link mono" href="${escapeHtml(info.wiki_url)}" target="_blank" rel="noopener">Open on Wikipedia ↗</a>
        </div>
      `;
      cardEl.dataset.loaded = "1";
    } catch (err) {
      cardEl.innerHTML = `<div style="color:var(--accent-danger)">Failed to load article summary.</div>`;
    }
  }

  async function initData() {
    try {
      const uLimit = isMobile() ? 900 : 2400;
      const [uRes, asRes] = await Promise.all([
        fetch(`/api/universe?limit=${uLimit}`),
        fetch("/api/as-topology"),
      ]);
      const uData = await uRes.json();
      const asData = await asRes.json();

      universe.nodes = uData.nodes;
      universe.edges = uData.edges;
      universe.as_clusters = uData.as_clusters || [];
      universe.nodeById = new Map(uData.nodes.map((n) => [n.id, n]));

      graphMeta.textContent =
        `${uData.total_nodes.toLocaleString()}N · ${uData.total_edges.toLocaleString()}E · ${uData.active_as_count || 0} AS`;
      overviewGraphStats.textContent =
        `${uData.total_nodes.toLocaleString()} articles · ${uData.total_edges.toLocaleString()} links · ${uData.active_as_count || 0} AS`;
      waveStatus.textContent = `READY · ${uData.active_as_count || 0} Autonomous Systems`;

      if (asData.available && asData.as_list.length) {
        const opts = `<option value="">None</option>` + asData.as_list.map((a) =>
          `<option value="${a.asn}">${escapeHtml(a.name)} [${a.tier || ""}]</option>`
        ).join("");
        avoidAsSelect.innerHTML = opts;
        preferAsSelect.innerHTML = opts;
      }
      graphReady = true;
      syncAlgoUI();
      resetCamera();
    } catch (e) {
      graphLoadFailed = true;
      graphMeta.textContent = "OFFLINE";
      overviewGraphStats.textContent = "Backend unavailable";
      waveStatus.textContent = "Backend unreachable";
      syncAlgoUI();
    }
  }

  function wireAutocomplete(inputEl, dropEl) {
    let timer = null;
    inputEl.addEventListener("input", () => {
      syncAlgoUI();
      clearTimeout(timer);
      const q = inputEl.value.trim();
      if (q.length < 1) {
        dropEl.classList.remove("open");
        return;
      }
      timer = setTimeout(async () => {
        const res = await fetch(`/api/search?q=${encodeURIComponent(q)}&limit=10`);
        const data = await res.json();
        if (!data.results.length) {
          dropEl.classList.remove("open");
          return;
        }
        dropEl.innerHTML = data.results.map((r) => `
          <div class="dropdown-item" data-title="${escapeHtml(r.title)}" role="option">
            <span>${escapeHtml(r.title)}</span>
            <span class="deg-pill mono">AS-${r.asn} · out ${r.out_deg}</span>
          </div>
        `).join("");
        dropEl.classList.add("open");
      }, 140);
    });

    dropEl.addEventListener("pointerdown", (e) => {
      const item = e.target.closest(".dropdown-item");
      if (!item) return;
      inputEl.value = item.dataset.title;
      dropEl.classList.remove("open");
      syncAlgoUI();
    });

    inputEl.addEventListener("blur", () => setTimeout(() => dropEl.classList.remove("open"), 160));
  }
  wireAutocomplete(startInput, startDrop);
  wireAutocomplete(targetInput, targetDrop);

  function prepareSpreadLayout(data) {
    const nodesPos = new Map();
    const startId = data.start.id;
    const targetId = data.target.id;
    const pathIds = (data.path || []).map((p) => p.id);
    const pathSet = new Set(pathIds);
    const borderEdges = new Set();
    const isBgp = data.algorithm === "bgp_policy";

    const startX = -410;
    const targetX = 410;
    const span = targetX - startX;
    const metaMap = data.visual.nodes || {};
    const getMeta = (id) => metaMap[String(id)] || {
      id, title: `#${id}`, out_deg: 0, in_deg: 0, asn: 0, as_name: "AS-0", side: "fwd", depth: 0
    };

    const galaxyPosition = (id, meta, fallback) => {
      const graphNode = universe.nodeById.get(id);
      if (graphNode) return { x: graphNode.x, y: graphNode.y };

      const cluster = universe.as_clusters.find((item) => item.asn === meta.asn);
      if (!cluster) return fallback;

      const angle = hash01(id, 17) * Math.PI * 2;
      const radius = cluster.r * (0.18 + hash01(id, 29) * 0.62);
      return {
        x: cluster.cx + Math.cos(angle) * radius,
        y: cluster.cy + Math.sin(angle) * radius,
      };
    };

    const startMeta = getMeta(startId);
    const targetMeta = getMeta(targetId);
    const startPos = isBgp
      ? galaxyPosition(startId, startMeta, { x: startX, y: 0 })
      : { x: startX, y: 0 };
    const targetPos = isBgp
      ? galaxyPosition(targetId, targetMeta, { x: targetX, y: 0 })
      : { x: targetX, y: 0 };
    nodesPos.set(startId, { ...startPos, meta: startMeta });
    nodesPos.set(targetId, { ...targetPos, meta: targetMeta });

    if (pathIds.length > 2) {
      const hops = pathIds.length - 1;
      for (let i = 1; i < hops; i++) {
        const t = i / hops;
        const fallback = { x: startX + t * span, y: Math.sin(t * Math.PI) * -22 };
        const meta = getMeta(pathIds[i]);
        const pos = isBgp ? galaxyPosition(pathIds[i], meta, fallback) : fallback;
        nodesPos.set(pathIds[i], {
          ...pos,
          meta,
        });
      }
    }

    const asZones = [];

    if (isBgp) {
      const seenAsns = new Set();
      for (let i = 0; i < pathIds.length; i++) {
        const current = data.path[i];
        const currentPos = nodesPos.get(pathIds[i]);
        const next = data.path[i + 1];
        if (next && next.asn !== current.asn) {
          borderEdges.add(`${pathIds[i]}->${pathIds[i + 1]}`);
        }
        if (!seenAsns.has(current.asn)) {
          seenAsns.add(current.asn);
          const cluster = universe.as_clusters.find((item) => item.asn === current.asn);
          asZones.push({
            asn: current.asn,
            name: current.as_name || `AS-${current.asn}`,
            cx: cluster ? cluster.cx : currentPos.x,
            cy: cluster ? cluster.cy : currentPos.y,
            r: cluster ? cluster.r : 72,
          });
        }
      }

      const outageIds = new Set(data.visual.outage_failed_nodes || []);
      for (const [u, v] of (data.visual.outage_cut_edges || [])) {
        outageIds.add(u);
        outageIds.add(v);
      }
      let oIdx = 0;
      for (const oid of outageIds) {
        if (!nodesPos.has(oid)) {
          const frac = (oIdx + 1) / (outageIds.size + 1);
          nodesPos.set(oid, { x: startX + frac * span, y: 148 + (oIdx % 2) * 32, meta: getMeta(oid) });
          oIdx++;
        }
      }

      for (const wave of data.visual.waves) {
        const byParent = new Map();
        for (const [u, v] of wave.edges) {
          if (!nodesPos.has(v)) {
            if (!byParent.has(u)) byParent.set(u, []);
            byParent.get(u).push(v);
          }
        }
        for (const [u, children] of byParent) {
          const pu = nodesPos.get(u) || { x: startX, y: 0 };
          children.forEach((cid, idx) => {
            const frac = children.length === 1 ? 0 : (idx / (children.length - 1)) - 0.5;
            const angle = frac * Math.PI * 1.4 + (hash01(cid, 5) - 0.5) * 0.22;
            const radius = 82 + hash01(cid, 9) * 135;
            nodesPos.set(cid, {
              x: pu.x + Math.cos(angle) * radius * 0.7 + 16,
              y: pu.y + Math.sin(angle) * radius * 1.1,
              meta: getMeta(cid),
            });
          });
        }
      }
    } else {
      const maxFwdDepth = Math.max(1, ...data.visual.waves.filter((w) => w.side === "fwd").map((w) => w.depth));
      const maxRevDepth = Math.max(1, ...data.visual.waves.filter((w) => w.side === "rev").map((w) => w.depth));
      const isBi = data.algorithm === "bidirectional_bfs";

      for (const wave of data.visual.waves) {
        const newNodes = [];
        for (const [, child] of wave.edges) if (!nodesPos.has(child)) newNodes.push(child);
        const count = newNodes.length;
        if (!count) continue;
        const isFwd = wave.side === "fwd";
        const originX = isFwd ? startX : targetX;
        const maxD = isFwd ? maxFwdDepth : maxRevDepth;
        const reach = isBi ? 345 : 730;
        const baseRadius = 90 + ((wave.depth - 1) / Math.max(1, maxD)) * (reach - 90);
        const angleSpread = isBi ? Math.PI * 0.9 : Math.PI * 0.84;

        newNodes.forEach((nid, idx) => {
          const frac = count === 1 ? 0 : (idx / (count - 1)) - 0.5;
          const push = frac >= 0 ? 0.14 : -0.14;
          const theta = (frac * angleSpread) + push + (hash01(nid, 3) - 0.5) * 0.08;
          const r = baseRadius + (hash01(nid, 7) - 0.5) * 44;
          nodesPos.set(nid, {
            x: originX + (isFwd ? Math.cos(theta) : -Math.cos(theta)) * r,
            y: Math.sin(theta) * r * 0.86,
            meta: getMeta(nid),
          });
        });
      }
    }

    anim.nodesPos = nodesPos;
    anim.asZones = asZones;
    routeCameraPhase = data.found && pathIds.length > 1
      ? (isBgp ? "follow" : "fit")
      : "idle";
    anim.pathSet = pathSet;
    anim.borderEdges = borderEdges;
    anim.waveIndex = 0;
    anim.waveProgress = 0;
    anim.finished = data.visual.waves.length === 0;
    anim.finishPulse = 0;
    anim.ripples = [];
    anim.lastTime = performance.now();
    spawnWaveRipple(0);
    requestDraw();
  }

  function spawnWaveRipple(wIdx) {
    if (!trace || wIdx >= trace.visual.waves.length) return;
    const w = trace.visual.waves[wIdx];
    let origin = null;
    let color = cssVar("--accent-primary");
    if (trace.algorithm === "bgp_policy") {
      const firstEdge = w.edges[0];
      origin = firstEdge ? anim.nodesPos.get(firstEdge[0]) : anim.nodesPos.get(trace.start.id);
      color = w.side === "border" ? cssVar("--accent-border") : asColor(w.from_asn, 1);
    } else {
      origin = w.side === "fwd" ? anim.nodesPos.get(trace.start.id) : anim.nodesPos.get(trace.target.id);
      color = w.side === "fwd" ? cssVar("--accent-primary") : cssVar("--accent-secondary");
    }
    if (!origin) return;
    anim.ripples.push({
      x: origin.x,
      y: origin.y,
      r: 12,
      maxR: w.side === "border" ? 185 : (115 + w.depth * 38),
      color,
      alpha: 0.45,
    });
  }

  function updateInspector(data) {
    inspector.classList.add("open");
    inspToggleBtn.classList.remove("hidden");

    if (isMobile()) {
      toggleMobileInspector(demoRunning);
    }

    reconvCard.style.display = "none";

    if (data.fib_cache) {
      const fc = data.fib_cache;
      const isHit = fc.status === "FIB_HIT";
      fibStrip.classList.add("open");
      fibStrip.innerHTML = `
        <span class="fib-badge ${isHit ? "hit" : "miss"}">${fc.status} · ${fc.lookup_ms} ms</span>
        <span>Hit ${fc.hit_ratio_pct}% (${fc.entries}/${fc.capacity})</span>
      `;
    } else {
      fibStrip.classList.remove("open");
    }

    if (data.algorithm === "bgp_policy") {
      asPathSection.style.display = "block";
      statsHeading.textContent = "BGP Policy vs. Exact Bi-BFS";
      statsHead.innerHTML = `<tr><th>Metric</th><th>BGP/OSPF</th><th>Bi-BFS</th></tr>`;

      statusCard.className = data.found ? "status-card" : "status-card miss";
      statusCard.textContent = data.found
        ? `${data.routing_mode} · ${data.hops} hops · TTL ${data.ttl_remaining} · Verified`
        : `Packet Dropped — ${data.status}`;

      if (data.reconvergence) {
        const rc = data.reconvergence;
        const sign = rc.hop_penalty >= 0 ? `+${rc.hop_penalty}` : `${rc.hop_penalty}`;
        reconvCard.style.display = "block";
        reconvCard.innerHTML = `
          <strong>${rc.as_path_changed ? "BGP Inter-AS Reconvergence" : "OSPF Intra-AS Fast Reroute"}</strong><br/>
          Pre-outage: <span class="mono">${rc.pre_outage_hops} hops</span> → Post-outage: <span class="mono">${rc.post_outage_hops} hops (${sign})</span>
          ${rc.withdrawn_count ? `<br/>Withdrew ${rc.withdrawn_count} failed RIB route(s)` : ""}
        `;
      }

      if (data.as_path && data.as_path.length) {
        const rels = data.rel_path || [];
        asPathChain.innerHTML = data.as_path.map((a, idx) => {
          let sep = "";
          if (idx > 0) {
            const prevAs = data.as_path[idx - 1].asn;
            const rel = rels[idx - 1] || "p2p";
            sep = `<button class="rel-btn mono cut-peering-btn" type="button" data-from="${prevAs}" data-to="${a.asn}" title="Click to sever peering AS-${prevAs} -> AS-${a.asn}">${REL_LABEL[rel] || rel}</button>`;
          }
          return `${sep}<span class="as-tag" style="border-left-color:${asColor(a.asn, 1)}" title="${escapeHtml(a.name)}">${escapeHtml(a.name)}</span>`;
        }).join("");
        vfMeta.textContent = data.is_valley_free
          ? `VALLEY-FREE OK · Pruned ${data.valley_pruned_routes || 0} invalid transit path(s)`
          : `VALLEY VIOLATION PERMITTED (enforcement disabled)`;
      } else {
        asPathChain.innerHTML = `<span style="color:var(--text-muted)">No convergent AS_PATH</span>`;
        vfMeta.textContent = data.valley_pruned_routes ? `Pruned ${data.valley_pruned_routes} valley path(s)` : "";
      }

      const ex = data.exact_baseline;
      statsBody.innerHTML = `
        <tr><td>Article Hops</td><td>${data.found ? data.hops : "—"}</td><td>${ex.found ? ex.hops : "—"}</td></tr>
        <tr><td>Nodes Visited</td><td>${(data.visited_nodes || 0).toLocaleString()}</td><td>${ex.visited_nodes.toLocaleString()}</td></tr>
        <tr><td>Stretch Factor</td><td>${data.stretch_factor ? data.stretch_factor + "x" : "—"}</td><td>1.00x</td></tr>
        <tr><td>Latency</td><td>${data.elapsed_ms} ms</td><td>${(ex.elapsed_us / 1000).toFixed(2)} ms</td></tr>
      `;
      speedupBadge.textContent = (data.found && data.stretch_factor)
        ? `ACTIVE RIB #${data.selected_rib_index || 1} · STRETCH ${data.stretch_factor}x`
        : "";

      const borderIds = new Set((data.border_crossings || []).map((b) => b.from_node.id));
      if (data.path && data.path.length) {
        let html = "";
        data.path.forEach((p, i) => {
          const isMid = i > 0 && i < data.path.length - 1;
          const rawT = p.raw_title || p.title.replace(/ /g, "_");
          html += `
            <div class="hop-row">
              <div class="hop-left">
                <span class="hop-num mono">${i}</span>
                <button class="hop-title-btn inspect-node-btn" type="button" data-raw="${escapeHtml(rawT)}" title="Click to inspect Wikipedia summary">${escapeHtml(p.title)}</button>
              </div>
              <div class="hop-tags">
                ${borderIds.has(p.id) ? `<span class="tag-sm tag-asbr mono">ASBR</span>` : ""}
                <span class="tag-sm mono" style="border-left:2px solid ${asColor(p.asn, 1)}">AS-${p.asn}</span>
                ${isMid ? `<button class="btn-cut mono fail-router-btn" type="button" data-id="${p.id}" data-title="${escapeHtml(p.title)}" title="Fail this router">DOWN</button>` : ""}
              </div>
            </div>
            <div class="node-inspector-card" data-raw="${escapeHtml(rawT)}"></div>
          `;
          if (i + 1 < data.path.length) {
            const nxt = data.path[i + 1];
            const isB = p.asn !== nxt.asn;
            html += `
              <div class="hop-edge-row ${isB ? "egp" : ""}">
                <span class="mono">${isB ? "EGP Border Crossing" : "IGP Intra-AS Link"}</span>
                <button class="btn-cut mono cut-edge-btn" type="button" data-u="${p.id}" data-v="${nxt.id}" data-label="${escapeHtml(p.title)} -> ${escapeHtml(nxt.title)}">CUT</button>
              </div>
            `;
          }
        });
        pathList.innerHTML = html;
      } else {
        pathList.innerHTML = `<div style="font-size:13px;color:var(--text-muted)">Restore outages, increase TTL, or disable Valley-Free to inspect alternate paths.</div>`;
      }

      if (data.rib_candidates && data.rib_candidates.length) {
        ribSection.style.display = "block";
        ribBox.innerHTML = data.rib_candidates.map((r, i) => {
          const st = r.status || "BACKUP";
          const cls = st === "ACTIVE" ? "active" : (st.startsWith("WITHDRAWN") ? "withdrawn" : "");
          const chain = r.as_path.map((a, idx) =>
            idx === 0 ? `AS-${a}` : ` ${REL_LABEL[(r.rel_path || [])[idx - 1]] || "->"} AS-${a}`
          ).join("");
          return `
            <div class="rib-card ${cls}">
              <div><strong>#${i + 1}</strong> ${chain}</div>
              <div style="font-size:11.5px;opacity:0.85;margin-top:3px">LP ${r.local_pref} · ${r.is_valley_free ? "VF" : "VALLEY"} · ${escapeHtml(st)}</div>
            </div>
          `;
        }).join("");
      } else {
        ribSection.style.display = "none";
      }
    } else {
      asPathSection.style.display = "none";
      ribSection.style.display = "none";
      statsHeading.textContent = "C++ Engine Benchmark (Exact)";
      statsHead.innerHTML = `<tr><th>Metric</th><th>Bi-BFS</th><th>BFS</th></tr>`;
      const activeStats = data.stats[data.algorithm];
      const bi = data.stats.bidirectional_bfs;
      const bfs = data.stats.bfs;

      statusCard.className = activeStats.found ? "status-card" : "status-card miss";
      statusCard.textContent = activeStats.found
        ? `Exact Shortest Path · ${activeStats.hops} hops · Edge-Verified`
        : `Unreachable (${activeStats.status})`;

      statsBody.innerHTML = `
        <tr><td>Hops</td><td>${bi.found ? bi.hops : "—"}</td><td>${bfs.found ? bfs.hops : "—"}</td></tr>
        <tr><td>Nodes Visited</td><td>${bi.visited_nodes.toLocaleString()}</td><td>${bfs.visited_nodes.toLocaleString()}</td></tr>
        <tr><td>Edges Scanned</td><td>${bi.examined_edges.toLocaleString()}</td><td>${bfs.examined_edges.toLocaleString()}</td></tr>
        <tr><td>C++ Latency</td><td>${bi.elapsed_us} µs</td><td>${bfs.elapsed_us} µs</td></tr>
      `;
      speedupBadge.textContent = (bi.visited_nodes && bfs.visited_nodes)
        ? `BI-BFS EXPLORED ${(bfs.visited_nodes / bi.visited_nodes).toFixed(1)}x FEWER NODES`
        : "";

      pathList.innerHTML = data.path.length
        ? data.path.map((p, i) => {
            const rawT = p.raw_title || p.title.replace(/ /g, "_");
            return `
              <div class="hop-row">
                <div class="hop-left">
                  <span class="hop-num mono">${i}</span>
                  <button class="hop-title-btn inspect-node-btn" type="button" data-raw="${escapeHtml(rawT)}" title="Click to inspect Wikipedia summary">${escapeHtml(p.title)}</button>
                </div>
                <span class="tag-sm mono" style="border-left:2px solid ${asColor(p.asn, 1)}">AS-${p.asn}</span>
              </div>
              <div class="node-inspector-card" data-raw="${escapeHtml(rawT)}"></div>
            `;
          }).join("")
        : `<div style="font-size:13px;color:var(--text-muted)">No directed hyperlink path found.</div>`;
    }
  }

  pathList.addEventListener("click", (e) => {
    const inspectBtn = e.target.closest(".inspect-node-btn");
    if (inspectBtn) {
      const row = inspectBtn.closest(".hop-row");
      const card = row && row.nextElementSibling;
      if (card && card.classList.contains("node-inspector-card")) {
        toggleNodeSummary(inspectBtn.dataset.raw, card);
      }
      return;
    }
    const cutBtn = e.target.closest(".cut-edge-btn");
    if (cutBtn) {
      const u = Number(cutBtn.dataset.u);
      const v = Number(cutBtn.dataset.v);
      outages.cutEdges.set(`${u}-${v}`, { u, v, label: cutBtn.dataset.label });
      renderOutageChips();
      runSearch();
      return;
    }
    const failBtn = e.target.closest(".fail-router-btn");
    if (failBtn) {
      const id = Number(failBtn.dataset.id);
      outages.failedNodes.set(id, { id, label: failBtn.dataset.title });
      renderOutageChips();
      runSearch();
    }
  });

  asPathChain.addEventListener("click", (e) => {
    const peerBtn = e.target.closest(".cut-peering-btn");
    if (!peerBtn) return;
    const a = Number(peerBtn.dataset.from);
    const b = Number(peerBtn.dataset.to);
    outages.cutAsLinks.set(`${a}-${b}`, { a, b, label: `AS-${a} -> AS-${b}` });
    renderOutageChips();
    runSearch();
  });

  async function runSearch() {
    if (routeRequestActive || !graphReady) return;
    const s = startInput.value.trim();
    const t = targetInput.value.trim();
    if (!s || !t) {
      waveStatus.textContent = "Select both Origin and Destination";
      return;
    }
    routeRequestActive = true;
    runBtn.disabled = true;
    syncAlgoUI();

    try {
      const algo = algoSelect.value;
      let url;
      if (algo === "bgp_policy") {
        const params = new URLSearchParams({
          start: s,
          target: t,
          ttl: String(Math.max(1, Math.min(32, Number(ttlInput.value) || 16))),
          avoid_tier1_hubs: String(tier1Check.checked),
          valley_free: String(valleyFreeCheck.checked),
        });
        if (avoidAsSelect.value) params.set("avoid_asns", avoidAsSelect.value);
        if (preferAsSelect.value) params.set("preferred_asns", preferAsSelect.value);
        if (outages.cutEdges.size) params.set("cut_edges", [...outages.cutEdges.keys()].join(","));
        if (outages.failedNodes.size) params.set("failed_nodes", [...outages.failedNodes.keys()].join(","));
        if (outages.cutAsLinks.size) params.set("cut_as_links", [...outages.cutAsLinks.keys()].join(","));
        url = `/api/bgp-trace?${params.toString()}`;
      } else {
        url = `/api/trace?start=${encodeURIComponent(s)}&target=${encodeURIComponent(t)}&algorithm=${algo}`;
      }

      const res = await fetch(url);
      const data = await res.json();
      if (!res.ok) {
        waveStatus.textContent = data.detail || "Search failed";
        if (guidedStep === "animating") {
          guidedStep = "route";
          setDirector(1, "GUIDED ROUTE · ROUTE NOT FOUND", "Try another article pair or adjust the routing policy, then press <strong>Route Packet</strong> again.");
          directorNextBtn.classList.add("hidden");
        }
        return;
      }

      trace = data;
      startInput.value = data.start.title;
      targetInput.value = data.target.title;
      mode = "spread";

      if (guidedStep === "animating" && !data.found) {
        guidedStep = "complete";
        setDirector(2, "GUIDED ROUTE · NO PATH FOUND", "This pair has no route under the selected policy. Try another destination or switch to a different routing engine.");
        directorNextBtn.classList.add("hidden");
      }

      if (data.policy) {
        for (const ce of (data.policy.cut_edges || [])) {
          const k = `${ce.u}-${ce.v}`;
          if (outages.cutEdges.has(k)) {
            outages.cutEdges.get(k).label = `${ce.u_title} -> ${ce.v_title}`;
          }
        }
        for (const fn of (data.policy.failed_nodes || [])) {
          if (outages.failedNodes.has(fn.id)) {
            outages.failedNodes.get(fn.id).label = fn.title;
          }
        }
        renderOutageChips();
      }

      updateInspector(data);
      syncUrlBar();
      requestAnimationFrame(() => {
        resizeCanvas();
        resetCamera();
        prepareSpreadLayout(data);
      });
    } catch (err) {
      waveStatus.textContent = "Backend request failed";
      if (guidedStep === "animating") {
        guidedStep = "route";
        setDirector(1, "GUIDED ROUTE · BACKEND UNAVAILABLE", "The routing request failed. Check that the backend is running, then press <strong>Route Packet</strong> to try again.");
        directorNextBtn.classList.add("hidden");
      }
    } finally {
      routeRequestActive = false;
      syncAlgoUI();
    }
  }

  async function pickRandomPair() {
    randomBtn.disabled = true;
    clearOutages(false);
    try {
      const res = await fetch("/api/random-pair?cross_as=true");
      const data = await res.json();
      startInput.value = data.start.title;
      targetInput.value = data.target.title;
      await runSearch();
    } finally {
      randomBtn.disabled = false;
    }
  }

  runBtn.addEventListener("click", () => {
    if (guidedStep === "origin" || guidedStep === "destination") {
      waveStatus.textContent = guidedStep === "origin"
        ? "Tap a graph node to choose the origin"
        : "Tap another graph node to choose the destination";
      return;
    }

    if (!startInput.value.trim() || !targetInput.value.trim()) {
      startGuidedTutorial(true);
      return;
    }

    if (guidedStep === "route") {
      guidedStep = "animating";
      setDirector(1, "GUIDED ROUTE · 2/3 · PACKET IN FLIGHT", "Watch the packet move through the colored neighborhoods. Each neighborhood is a network region called an Autonomous System.");
      directorNextBtn.classList.add("hidden");
    }
    runSearch();
  });
  [startInput, targetInput].forEach((input) => {
    input.addEventListener("input", syncAlgoUI);
  });
  randomBtn.addEventListener("click", pickRandomPair);
  swapBtn.addEventListener("click", () => {
    const tmp = startInput.value;
    startInput.value = targetInput.value;
    targetInput.value = tmp;
    syncAlgoUI();
  });

  algoSelect.addEventListener("change", () => {
    syncAlgoUI();
    if (trace) runSearch();
  });

  [valleyFreeCheck, ttlInput, tier1Check, avoidAsSelect, preferAsSelect].forEach((el) => {
    el.addEventListener("change", () => {
      if (trace && algoSelect.value === "bgp_policy") runSearch();
    });
  });

  replayBtn.addEventListener("click", () => {
    if (!trace) return;
    mode = "spread";
    if (guidedStep === "complete") {
      guidedStep = null;
      directorPill.classList.remove("open");
      scenarioDock.classList.remove("hidden");
    }
    resetCamera();
    prepareSpreadLayout(trace);
  });

  galaxyBtn.addEventListener("click", () => {
    mode = "galaxy";
    inspector.classList.remove("open");
    inspToggleBtn.classList.add("hidden");
    waveStatus.textContent = "AS TOPOLOGY · Tap or drag any node";
    requestAnimationFrame(() => {
      resizeCanvas();
      resetCamera();
    });
  });

  resetCamBtn.addEventListener("click", resetCamera);

  function canvasCoords(e) {
    const rect = canvas.getBoundingClientRect();
    return { x: e.clientX - rect.left, y: e.clientY - rect.top };
  }

  function findNodeUnderCursor(sx, sy, hitPx = 12) {
    const w = screenToWorld(sx, sy);
    const hitR2 = (hitPx / cam.zoom) ** 2;
    let best = null;
    let bestD = hitR2;
    if (mode === "spread" && trace) {
      for (const [, n] of anim.nodesPos) {
        const d2 = (n.x - w.x) ** 2 + (n.y - w.y) ** 2;
        if (d2 < bestD) { bestD = d2; best = n.meta; }
      }
    } else {
      for (const n of universe.nodes) {
        const d2 = (n.x - w.x) ** 2 + (n.y - w.y) ** 2;
        if (d2 < bestD) { bestD = d2; best = n; }
      }
    }
    return best;
  }

  const activePointers = new Map();
  let pinchDist = 0;

  function pointerDist() {
    const pts = [...activePointers.values()];
    return Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
  }

  function pointerMid() {
    const pts = [...activePointers.values()];
    return { x: (pts[0].x + pts[1].x) / 2, y: (pts[0].y + pts[1].y) / 2 };
  }

  canvas.addEventListener("pointerdown", (e) => {
    if (demoRunning) stopDemo(true);
    routeCameraPhase = "idle";
    nodeMenu.style.display = "none";
    canvas.setPointerCapture(e.pointerId);
    const pt = canvasCoords(e);
    activePointers.set(e.pointerId, pt);
    dragMoved = false;

    if (activePointers.size === 1) {
      isDragging = true;
      lastMouse = pt;
      canvas.classList.add("dragging");
    } else if (activePointers.size === 2) {
      isDragging = false;
      pinchDist = pointerDist();
    }
    requestDraw();
  });

  canvas.addEventListener("pointermove", (e) => {
    const pt = canvasCoords(e);

    if (activePointers.has(e.pointerId)) {
      activePointers.set(e.pointerId, pt);

      if (activePointers.size === 2) {
        const newDist = pointerDist();
        if (pinchDist > 0 && newDist > 0) {
          const mid = pointerMid();
          const before = screenToWorld(mid.x, mid.y);
          cam.zoom = Math.max(0.22, Math.min(6.0, cam.zoom * (newDist / pinchDist)));
          const after = screenToWorld(mid.x, mid.y);
          cam.x += after.x - before.x;
          cam.y += after.y - before.y;
        }
        pinchDist = newDist;
        dragMoved = true;
        tooltip.style.display = "none";
        requestDraw();
        return;
      }

      if (isDragging) {
        const dx = pt.x - lastMouse.x;
        const dy = pt.y - lastMouse.y;
        if (Math.abs(dx) + Math.abs(dy) > 4) dragMoved = true;
        cam.x += dx / cam.zoom;
        cam.y += dy / cam.zoom;
        lastMouse = pt;
        tooltip.style.display = "none";
        requestDraw();
        return;
      }
    }

    if (e.pointerType === "mouse") {
      hoveredNode = findNodeUnderCursor(pt.x, pt.y);
      if (hoveredNode) {
        canvas.style.cursor = "pointer";
        tooltip.style.display = "block";
        tooltip.style.left = `${Math.min(e.clientX + 14, window.innerWidth - 310)}px`;
        tooltip.style.top = `${Math.min(e.clientY + 14, window.innerHeight - 110)}px`;
        tooltip.innerHTML = `
          <strong>${escapeHtml(hoveredNode.title)}</strong><br/>
          <span class="mono" style="color:${asColor(hoveredNode.asn, 1)};font-weight:600">${escapeHtml(hoveredNode.as_name || ("AS-" + hoveredNode.asn))}</span><br/>
          <span class="mono" style="color:var(--text-muted);font-size:11.5px">ID #${hoveredNode.id} · out ${hoveredNode.out_deg} · in ${hoveredNode.in_deg}</span>
        `;
      } else {
        canvas.style.cursor = "grab";
        tooltip.style.display = "none";
      }
    }
  });

  function onPointerEnd(e) {
    const pt = canvasCoords(e);
    const wasSingle = activePointers.size === 1;
    activePointers.delete(e.pointerId);

    if (activePointers.size < 2) pinchDist = 0;
    if (activePointers.size === 0) {
      isDragging = false;
      canvas.classList.remove("dragging");
    }

    if (wasSingle && !dragMoved && e.type === "pointerup") {
      const clicked = findNodeUnderCursor(pt.x, pt.y, e.pointerType === "touch" ? 24 : 12);
      if (clicked) {
        if (guidedStep === "origin") {
          clearOutages(false);
          startInput.value = clicked.title;
          guidedStep = targetInput.value.trim() ? "route" : "destination";
          setDirector(0, guidedStep === "route"
            ? "GUIDED ROUTE · 2/3 · READY TO ROUTE"
            : "GUIDED ROUTE · 1/3 · CHOOSE DESTINATION",
          guidedStep === "route"
            ? `<strong>${escapeHtml(clicked.title)}</strong> is the origin. Press <strong>Route Packet</strong> to begin.`
            : `<strong>${escapeHtml(clicked.title)}</strong> is the origin. Tap a second article dot to choose the destination.`);
          directorNextBtn.classList.add("hidden");
          syncAlgoUI();
          waveStatus.textContent = guidedStep === "route"
            ? "GUIDED · Ready to route"
            : `GUIDED · Origin selected: ${clicked.title}`;
        } else if (guidedStep === "destination") {
          clearOutages(false);
          targetInput.value = clicked.title;
          guidedStep = "route";
          setDirector(
            1,
            "GUIDED ROUTE · 2/3 · READY TO ROUTE",
            `The packet will travel from <strong>${escapeHtml(startInput.value)}</strong> to <strong>${escapeHtml(clicked.title)}</strong>. Press <strong>Route Packet</strong> to begin the AS-by-AS journey.`
          );
          directorNextBtn.classList.add("hidden");
          syncAlgoUI();
          waveStatus.textContent = `GUIDED · Destination selected: ${clicked.title}`;
        } else {
          nodeMenu.style.display = "flex";
          nodeMenu.style.left = `${Math.max(8, Math.min(e.clientX + 8, window.innerWidth - 230))}px`;
          nodeMenu.style.top = `${Math.max(8, Math.min(e.clientY + 8, window.innerHeight - 210))}px`;
          nodeMenu.innerHTML = `
            <div class="menu-head">${escapeHtml(clicked.title)}<div class="mono" style="font-size:11.5px;color:${asColor(clicked.asn, 1)}">AS-${clicked.asn}</div></div>
            <button data-act="start" type="button">Set as Origin</button>
            <button data-act="target" type="button">Set as Destination</button>
            <button data-act="fail" type="button">Simulate Router Down</button>
            <button data-act="block" type="button">Block Transit AS-${clicked.asn}</button>
            <button data-act="wiki" type="button">Open Wikipedia Article ↗</button>
          `;
          nodeMenu.onclick = (ev) => {
            const act = ev.target.dataset.act;
            if (act === "start") { clearOutages(false); startInput.value = clicked.title; syncAlgoUI(); }
            if (act === "target") { clearOutages(false); targetInput.value = clicked.title; syncAlgoUI(); }
            if (act === "fail") {
              algoSelect.value = "bgp_policy";
              outages.failedNodes.set(clicked.id, { id: clicked.id, label: clicked.title });
              renderOutageChips();
              if (startInput.value && targetInput.value) runSearch();
            }
            if (act === "block" && clicked.asn) {
              algoSelect.value = "bgp_policy";
              syncAlgoUI();
              avoidAsSelect.value = String(clicked.asn);
              if (startInput.value && targetInput.value) runSearch();
            }
            if (act === "wiki") {
              window.open(`https://en.wikipedia.org/wiki/${encodeURIComponent(clicked.title.replace(/ /g, "_"))}`, "_blank");
            }
            nodeMenu.style.display = "none";
          };
        }
      }
    }
    requestDraw();
  }

  canvas.addEventListener("pointerup", onPointerEnd);
  canvas.addEventListener("pointercancel", onPointerEnd);

  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    routeCameraPhase = "idle";
    const pt = canvasCoords(e);
    const factor = e.deltaY < 0 ? 1.12 : 0.89;
    const before = screenToWorld(pt.x, pt.y);
    cam.zoom = Math.max(0.22, Math.min(6.0, cam.zoom * factor));
    const after = screenToWorld(pt.x, pt.y);
    cam.x += after.x - before.x;
    cam.y += after.y - before.y;
    requestDraw();
  }, { passive: false });

  function drawDotGrid() {
    const step = Math.max(26, 38 * cam.zoom);
    const ox = ((stageW / 2 + cam.x * cam.zoom) % step + step) % step;
    const oy = ((stageH / 2 + cam.y * cam.zoom) % step + step) % step;
    ctx.fillStyle = cssVar("--grid-dot");
    for (let x = ox; x < stageW; x += step) {
      for (let y = oy; y < stageH; y += step) {
        ctx.fillRect(x, y, 1.35, 1.35);
      }
    }
  }

  function drawGalaxy(dimmed) {
    const aScale = dimmed ? 0.14 : 1.0;

    for (const c of universe.as_clusters) {
      const p = worldToScreen(c.cx, c.cy);
      const sr = c.r * cam.zoom;
      if (p.x + sr < 0 || p.x - sr > stageW || p.y + sr < 0 || p.y - sr > stageH) continue;
      ctx.beginPath();
      ctx.arc(p.x, p.y, sr, 0, Math.PI * 2);
      ctx.fillStyle = asColor(c.asn, 0.06 * aScale);
      ctx.fill();
      ctx.strokeStyle = asColor(c.asn, 0.36 * aScale);
      ctx.lineWidth = 1;
      ctx.stroke();

      if (!dimmed && cam.zoom > 0.48) {
        ctx.font = "600 11.5px 'IBM Plex Mono', ui-monospace, monospace";
        ctx.fillStyle = asColor(c.asn, 0.94);
        ctx.textAlign = "center";
        ctx.fillText(c.name.slice(0, 26), p.x, p.y - sr - 6);
        ctx.textAlign = "start";
      }
    }

    const borderCol = cssVar("--border-strong");
    ctx.lineWidth = 0.7;
    for (const [u, v, isInter] of universe.edges) {
      const a = universe.nodeById.get(u);
      const b = universe.nodeById.get(v);
      if (!a || !b) continue;
      const sa = worldToScreen(a.x, a.y);
      const sb = worldToScreen(b.x, b.y);
      ctx.strokeStyle = isInter ? cssVar("--accent-border") : borderCol;
      ctx.globalAlpha = (isInter ? 0.15 : 0.13) * aScale;
      ctx.beginPath();
      ctx.moveTo(sa.x, sa.y);
      ctx.lineTo(sb.x, sb.y);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;

    for (const n of universe.nodes) {
      const p = worldToScreen(n.x, n.y);
      if (p.x < -12 || p.x > stageW + 12 || p.y < -12 || p.y > stageH + 12) continue;
      const r = Math.max(1.6, (1.6 + n.weight * 3.1) * Math.sqrt(cam.zoom));
      ctx.beginPath();
      ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
      ctx.fillStyle = asColor(n.asn, (0.48 + n.weight * 0.48) * aScale);
      ctx.fill();
    }
  }

  function drawSegment(p1, p2, progress, color, width, alpha, dashed = false, arrow = false) {
    const ex = p1.x + (p2.x - p1.x) * progress;
    const ey = p1.y + (p2.y - p1.y) * progress;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.globalAlpha = alpha;
    ctx.lineWidth = width;
    if (dashed) ctx.setLineDash([5, 4]);
    ctx.beginPath();
    ctx.moveTo(p1.x, p1.y);
    ctx.lineTo(ex, ey);
    ctx.stroke();
    if (arrow && progress > 0.85) {
      const ang = Math.atan2(p2.y - p1.y, p2.x - p1.x);
      const ax = ex - Math.cos(ang) * 9;
      const ay = ey - Math.sin(ang) * 9;
      ctx.setLineDash([]);
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.moveTo(ax, ay);
      ctx.lineTo(ax - Math.cos(ang - 0.4) * 7, ay - Math.sin(ang - 0.4) * 7);
      ctx.lineTo(ax - Math.cos(ang + 0.4) * 7, ay - Math.sin(ang + 0.4) * 7);
      ctx.closePath();
      ctx.fill();
    }
    ctx.restore();
  }

  function drawTag(x, y, text, accentColor) {
    ctx.font = "600 12px 'IBM Plex Mono', ui-monospace, monospace";
    const w = ctx.measureText(text).width + 18;
    const h = 24;
    const rx = x - w / 2;
    const ry = y - h - 12;
    ctx.fillStyle = cssVar("--pill-bg");
    ctx.strokeStyle = accentColor;
    ctx.lineWidth = 1.25;
    ctx.beginPath();
    ctx.roundRect(rx, ry, w, h, 2);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = cssVar("--pill-text");
    ctx.textAlign = "center";
    ctx.fillText(text, x, ry + 16);
    ctx.textAlign = "start";
  }

  function drawSpread(now) {
    const dt = Math.min(60, now - anim.lastTime);
    anim.lastTime = now;
    const waves = trace.visual.waves || [];
    const isBgp = trace.algorithm === "bgp_policy";

    const colPrimary = cssVar("--accent-primary");
    const colSecondary = cssVar("--accent-secondary");
    const colRoute = cssVar("--accent-route");
    const colBorder = cssVar("--accent-border");
    const colKicker = cssVar("--accent-kicker");
    const colDanger = cssVar("--accent-danger");

    if (!anim.finished && waves.length > 0) {
      anim.waveProgress += dt / Number(speedSlider.value);
      if (anim.waveProgress >= 1) {
        anim.waveProgress = 0;
        anim.waveIndex += 1;
        if (anim.waveIndex >= waves.length) {
          anim.finished = true;
          anim.waveIndex = waves.length;
          if (trace.visual.meeting_edge) {
            const m = anim.nodesPos.get(trace.visual.meeting_edge[1]);
            if (m) anim.ripples.push({ x: m.x, y: m.y, r: 8, maxR: 210, color: colRoute, alpha: 0.7 });
          }
        } else {
          spawnWaveRipple(anim.waveIndex);
        }
      }
      const cur = waves[Math.min(anim.waveIndex, waves.length - 1)];
      waveStatus.textContent = isBgp
        ? (cur.side === "border"
            ? `HOP ${cur.step}/${waves.length} · ASBR AS-${cur.from_asn} → AS-${cur.to_asn}`
            : `HOP ${cur.step}/${waves.length} · OSPF AS-${cur.from_asn}`)
        : `WAVE ${Math.min(anim.waveIndex + 1, waves.length)}/${waves.length}`;
    } else {
      anim.finishPulse += dt * 0.0024;
      waveStatus.textContent = isBgp
        ? (trace.found
            ? `CONVERGED · ${trace.hops} HOPS · ${trace.is_valley_free ? "VALLEY-FREE" : "VALLEY OK"}`
            : `DROPPED · ${trace.status}`)
        : (trace.path.length
            ? `VERIFIED · ${trace.path.length - 1}-HOP SHORTEST PATH`
            : `UNREACHABLE`);
    }

    animateRouteCamera(dt);

    if (isBgp && anim.asZones.length) {
      const progress = Math.min(anim.waveIndex + anim.waveProgress, trace.path.length - 1);
      const activeIndex = Math.min(Math.floor(progress + (anim.waveProgress > 0.55 ? 1 : 0)), trace.path.length - 1);
      const activeAsn = trace.path[activeIndex].asn;
      const activeZone = anim.asZones.find((zone) => zone.asn === activeAsn);

      if (activeZone) {
        const nearby = universe.as_clusters
          .filter((zone) => zone.asn !== activeAsn)
          .map((zone) => ({
            ...zone,
            distance: Math.hypot(zone.cx - activeZone.cx, zone.cy - activeZone.cy),
          }))
          .filter((zone) => zone.distance < 380)
          .sort((a, b) => a.distance - b.distance)
          .slice(0, 3);

        for (const zone of [activeZone, ...nearby]) {
          const center = worldToScreen(zone.cx, zone.cy);
          if (center.x < -160 || center.x > stageW + 160 || center.y < -160 || center.y > stageH + 160) continue;

          ctx.beginPath();
          ctx.arc(center.x, center.y, Math.max(26, zone.r * cam.zoom), 0, Math.PI * 2);
          ctx.strokeStyle = asColor(zone.asn, zone.asn === activeAsn ? 0.82 : 0.38);
          ctx.lineWidth = zone.asn === activeAsn ? 2 : 1;
          ctx.setLineDash(zone.asn === activeAsn ? [] : [4, 5]);
          ctx.stroke();
          ctx.setLineDash([]);
          drawTag(
            center.x,
            center.y - Math.max(26, zone.r * cam.zoom),
            zone.asn === activeAsn ? `IN ${zone.name}` : zone.name,
            asColor(zone.asn, 1)
          );
        }
      }
    }

    for (let i = anim.ripples.length - 1; i >= 0; i--) {
      const rp = anim.ripples[i];
      rp.r += dt * 0.24;
      rp.alpha *= Math.pow(0.994, dt);
      if (rp.alpha < 0.02 || rp.r > rp.maxR) {
        anim.ripples.splice(i, 1);
        continue;
      }
      const sp = worldToScreen(rp.x, rp.y);
      ctx.beginPath();
      ctx.arc(sp.x, sp.y, rp.r * cam.zoom, 0, Math.PI * 2);
      ctx.strokeStyle = rp.color;
      ctx.globalAlpha = rp.alpha;
      ctx.lineWidth = 1.4;
      ctx.stroke();
      ctx.globalAlpha = 1;
    }

    if (isBgp) {
      for (const [u, v] of (trace.visual.outage_cut_edges || [])) {
        const nu = anim.nodesPos.get(u);
        const nv = anim.nodesPos.get(v);
        if (!nu || !nv) continue;
        const pu = worldToScreen(nu.x, nu.y);
        const pv = worldToScreen(nv.x, nv.y);
        drawSegment(pu, pv, 1, colDanger, 2, 0.85, true);
        drawTag((pu.x + pv.x) / 2, (pu.y + pv.y) / 2 + 12, "LINK CUT", colDanger);
      }
      for (const fid of (trace.visual.outage_failed_nodes || [])) {
        const fn = anim.nodesPos.get(fid);
        if (!fn) continue;
        const pf = worldToScreen(fn.x, fn.y);
        ctx.beginPath();
        ctx.arc(pf.x, pf.y, 8, 0, Math.PI * 2);
        ctx.fillStyle = cssVar("--danger-bg");
        ctx.fill();
        ctx.strokeStyle = colDanger;
        ctx.lineWidth = 1.8;
        ctx.stroke();
        drawTag(pf.x, pf.y + 34, `DOWN: ${fn.meta.title}`, colDanger);
      }
    }

    const visibleIds = new Set([trace.start.id, trace.target.id]);
    const completedWaves = anim.finished ? waves.length : anim.waveIndex;
    for (let wIdx = 0; wIdx <= completedWaves && wIdx < waves.length; wIdx++) {
      const w = waves[wIdx];
      const prog = wIdx < completedWaves ? 1.0 : Math.min(1.0, anim.waveProgress);
      const eased = 1 - Math.pow(1 - prog, 3);
      const color = isBgp
        ? (w.side === "border" ? colBorder : asColor(w.from_asn, 1))
        : (w.side === "fwd" ? colPrimary : colSecondary);
      const edgeAlpha = anim.finished ? 0.2 : (wIdx < completedWaves ? 0.38 : 0.78);
      for (const [u, v] of w.edges) {
        const nu = anim.nodesPos.get(u);
        const nv = anim.nodesPos.get(v);
        if (!nu || !nv) continue;
        const isB = isBgp && anim.borderEdges.has(`${u}->${v}`);
        drawSegment(
          worldToScreen(nu.x, nu.y),
          worldToScreen(nv.x, nv.y),
          eased,
          isB ? colBorder : color,
          isB ? 2.2 : 1.1,
          isB ? 0.92 : edgeAlpha,
          isB
        );
        if (eased > 0.7) visibleIds.add(v);
      }
    }

    const dimAlpha = Number(cssVar("--node-dim")) || 0.24;
    for (const nid of visibleIds) {
      const n = anim.nodesPos.get(nid);
      if (!n) continue;
      const isStart = nid === trace.start.id;
      const isTarget = nid === trace.target.id;
      const onPath = anim.finished && anim.pathSet.has(nid);
      const p = worldToScreen(n.x, n.y);
      let color = isBgp ? asColor(n.meta.asn, 1) : (n.meta.side === "fwd" ? colPrimary : colSecondary);
      let r = 3.4 * Math.sqrt(cam.zoom);
      if (onPath) { color = colRoute; r = 6.2 * Math.sqrt(cam.zoom); }
      if (isStart) { color = colPrimary; r = 8.0 * Math.sqrt(cam.zoom); }
      if (isTarget) { color = colSecondary; r = 8.0 * Math.sqrt(cam.zoom); }

      ctx.beginPath();
      ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.globalAlpha = (anim.finished && !onPath && !isStart && !isTarget) ? dimAlpha : 1;
      ctx.fill();
      if (isStart || isTarget || onPath) {
        ctx.strokeStyle = cssVar("--canvas-bg");
        ctx.lineWidth = 1.6;
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }

    if (anim.finished && trace.path && trace.path.length > 1) {
      const borderRel = new Map((trace.border_crossings || []).map((b) => [`${b.from_node.id}->${b.to_node.id}`, b.rel]));
      for (let i = 0; i + 1 < trace.path.length; i++) {
        const uId = trace.path[i].id;
        const vId = trace.path[i + 1].id;
        const a = anim.nodesPos.get(uId);
        const b = anim.nodesPos.get(vId);
        if (!a || !b) continue;
        const pa = worldToScreen(a.x, a.y);
        const pb = worldToScreen(b.x, b.y);
        const key = `${uId}->${vId}`;
        const isB = anim.borderEdges.has(key);
        drawSegment(pa, pb, 1, isB ? colBorder : colRoute, isB ? 3.2 : 2.6, 0.96, isB, true);

        if (isB) {
          const relTxt = REL_LABEL[borderRel.get(key)] || "ASBR";
          drawTag((pa.x + pb.x) / 2, (pa.y + pb.y) / 2 + 30, `ASBR · ${relTxt}`, colBorder);
        }

        const t = (anim.finishPulse - i * 0.22) % 1;
        const frac = t < 0 ? t + 1 : t;
        const px = pa.x + (pb.x - pa.x) * frac;
        const py = pa.y + (pb.y - pa.y) * frac;
        ctx.beginPath();
        ctx.arc(px, py, 3.8, 0, Math.PI * 2);
        ctx.fillStyle = colKicker;
        ctx.fill();
      }

      for (let i = 1; i < trace.path.length - 1; i++) {
        const n = anim.nodesPos.get(trace.path[i].id);
        if (!n) continue;
        const p = worldToScreen(n.x, n.y);
        drawTag(
          p.x,
          p.y,
          isBgp ? `${i}. ${n.meta.title} [AS-${n.meta.asn}]` : `${i}. ${n.meta.title}`,
          isBgp ? asColor(n.meta.asn, 1) : colRoute
        );
      }
    }

    const sp = anim.nodesPos.get(trace.start.id);
    const tp = anim.nodesPos.get(trace.target.id);
    if (sp) {
      const p = worldToScreen(sp.x, sp.y);
      drawTag(p.x, p.y, `ORIGIN: ${trace.start.title} [AS-${trace.start.asn}]`, colPrimary);
    }
    if (tp && trace.target.id !== trace.start.id) {
      const p = worldToScreen(tp.x, tp.y);
      drawTag(p.x, p.y, `DEST: ${trace.target.title} [AS-${trace.target.asn}]`, colSecondary);
    }

    if (guidedStep === "animating" && anim.finished) {
      guidedStep = "complete";
      setDirector(
        2,
        "GUIDED ROUTE · 3/3 · JOURNEY COMPLETE",
        `The packet reached <strong>${escapeHtml(trace.target.title)}</strong>. The full route is now in view. Replay it, inspect each page hop, or break a link to see how the journey changes.`
      );
      directorPill.classList.add("route-complete");
    }
  }

  function render(now) {
    rafId = null;
    ctx.fillStyle = cssVar("--canvas-bg");
    ctx.fillRect(0, 0, stageW, stageH);
    drawDotGrid();
    drawGalaxy(mode === "spread");
    if (mode === "spread" && trace) {
      drawSpread(now);
      rafId = requestAnimationFrame(render);
    }
  }

  function setDirector(actIdx, kicker, htmlText) {
    directorPill.classList.remove("route-complete");
    directorPill.classList.add("open");
    scenarioDock.classList.add("hidden");
    directorStep.textContent = kicker;
    directorText.innerHTML = htmlText;
    dBars.forEach((b, i) => {
      b.classList.toggle("done", i < actIdx);
      b.classList.toggle("active", i === actIdx);
    });
  }

  function stopDemo(showDock = true) {
    demoToken++;
    demoRunning = false;
    guidedStep = null;
    if (skipWaitResolver) {
      skipWaitResolver();
      skipWaitResolver = null;
    }
    directorNextBtn.classList.remove("hidden");
    directorStopBtn.textContent = "Explore Freely";
    directorPill.classList.remove("route-complete");
    directorPill.classList.remove("open");
    if (showDock) scenarioDock.classList.remove("hidden");
  }

  function startGuidedTutorial(preserveInputs = false) {
    stopDemo(false);
    clearOutages(false);
    if (!preserveInputs) {
      startInput.value = "";
      targetInput.value = "";
    }
    trace = null;
    mode = "galaxy";
    guidedStep = !startInput.value.trim()
      ? "origin"
      : !targetInput.value.trim()
        ? "destination"
        : "route";
    algoSelect.value = "bgp_policy";
    avoidAsSelect.value = "";
    preferAsSelect.value = "";
    tier1Check.checked = false;
    valleyFreeCheck.checked = true;
    ttlInput.value = "16";
    syncAlgoUI();
    inspector.classList.remove("open");
    resetCamera();
    welcomeCard.classList.add("hidden");
    const guideCopy = guidedStep === "origin"
      ? ["1/3 · CHOOSE ORIGIN", "Tap an article dot. This is where your packet starts."]
      : guidedStep === "destination"
        ? ["1/3 · CHOOSE ORIGIN", `Your destination is <strong>${escapeHtml(targetInput.value)}</strong>. Tap an article dot to choose the starting page.`]
        : ["2/3 · CHOOSE DESTINATION", `Your origin is <strong>${escapeHtml(startInput.value)}</strong>. Tap another article dot to set the destination.`];
    setDirector(0, `GUIDED ROUTE · ${guideCopy[0]}`, guideCopy[1]);
    directorNextBtn.classList.add("hidden");
    directorStopBtn.textContent = "Exit Tutorial";
    waveStatus.textContent = guidedStep === "origin"
      ? "GUIDED · Tap a node to choose the origin"
      : guidedStep === "destination"
        ? "GUIDED · Tap a node to choose the destination"
        : "GUIDED · Tap Route Packet to start the journey";
  }

  function waitInterruptible(ms, token) {
    return new Promise((resolve) => {
      const timer = setTimeout(() => {
        if (skipWaitResolver === done) skipWaitResolver = null;
        resolve();
      }, ms);
      function done() {
        clearTimeout(timer);
        if (skipWaitResolver === done) skipWaitResolver = null;
        resolve();
      }
      skipWaitResolver = done;
      if (token !== demoToken) done();
    });
  }

  async function waitForWaveFinish(token, holdMs = 2400) {
    const waveCount = trace && trace.visual && trace.visual.waves ? trace.visual.waves.length : 0;
    const animationBudget = waveCount * Number(speedSlider.value) + 3000;
    const deadline = performance.now() + Math.max(9000, animationBudget);
    while (token === demoToken && !anim.finished && performance.now() < deadline) {
      await waitInterruptible(120, token);
    }
    if (token === demoToken) {
      await waitInterruptible(holdMs, token);
    }
  }

  async function fetchDemoPair() {
    const res = await fetch("/api/random-pair?cross_as=true");
    if (!res.ok) throw new Error("No demo pair available");
    return res.json();
  }

  async function runFullShowcase() {
    const token = ++demoToken;
    demoRunning = true;
    clearOutages(false);
    avoidAsSelect.value = "";
    preferAsSelect.value = "";
    tier1Check.checked = false;
    valleyFreeCheck.checked = true;
    ttlInput.value = "16";

    try {
      setDirector(
        0,
        "OVERVIEW · WIKIPEDIA AS TOPOLOGY",
        "Every dot is a Wikipedia article mapped via <strong>C++ mmap CSR</strong> and partitioned into <strong>Autonomous Systems</strong>. Starting live routing demo..."
      );
      const pair = await fetchDemoPair();
      await waitInterruptible(1800, token);
      if (token !== demoToken) return;

      startInput.value = pair.start.title;
      targetInput.value = pair.target.title;

      algoSelect.value = "bidirectional_bfs";
      syncAlgoUI();
      setDirector(
        0,
        "ACT 1 / 3 · C++ EXACT BIDIRECTIONAL BFS",
        `Finding the exact shortest hyperlink path from <strong>${escapeHtml(pair.start.title)}</strong> to <strong>${escapeHtml(pair.target.title)}</strong> by colliding two frontiers in C++17.`
      );
      await runSearch();
      if (token !== demoToken) return;
      await waitForWaveFinish(token, 2500);
      if (token !== demoToken) return;

      if (trace && trace.stats) {
        const bi = trace.stats.bidirectional_bfs;
        const bfs = trace.stats.bfs;
        const ratio = (bfs.visited_nodes / Math.max(1, bi.visited_nodes)).toFixed(1);
        setDirector(
          0,
          "ACT 1 / 3 · VERIFIED EXACTNESS",
          `Verified <strong>${bi.hops}-hop</strong> path in <strong>${bi.elapsed_us} µs</strong> — exploring <strong>${ratio}x fewer nodes</strong> than standard BFS (${bi.visited_nodes.toLocaleString()} vs ${bfs.visited_nodes.toLocaleString()}).`
        );
        await waitInterruptible(2600, token);
        if (token !== demoToken) return;
      }

      algoSelect.value = "bgp_policy";
      syncAlgoUI();
      setDirector(
        1,
        "ACT 2 / 3 · GAO-REXFORD BGP + OSPF ROUTING",
        `Routing the <strong>same pair</strong> like the real Internet: BGP picks a <strong>Valley-Free AS_PATH</strong> while OSPF steers inside each Autonomous System across <strong>ASBR</strong> border links.`
      );
      await runSearch();
      if (token !== demoToken) return;
      await waitForWaveFinish(token, 2600);
      if (token !== demoToken) return;

      if (trace && trace.found && trace.path && trace.path.length > 2) {
        let cutIdx = 0;
        for (let i = 0; i + 1 < trace.path.length; i++) {
          if (trace.path[i].asn !== trace.path[i + 1].asn) {
            cutIdx = i;
            break;
          }
        }
        const uNode = trace.path[cutIdx];
        const vNode = trace.path[cutIdx + 1];

        setDirector(
          2,
          "ACT 3 / 3 · LIVE FIBER CUT & FAILOVER",
          `Injecting a live link cut on <strong>${escapeHtml(uNode.title)} → ${escapeHtml(vNode.title)}</strong> to trigger real-time OSPF rerouting / BGP RIB withdrawal...`
        );
        outages.cutEdges.set(`${uNode.id}-${vNode.id}`, {
          u: uNode.id,
          v: vNode.id,
          label: `${uNode.title} -> ${vNode.title}`,
        });
        renderOutageChips();
        await runSearch();
        if (token !== demoToken) return;
        await waitForWaveFinish(token, 2600);
        if (token !== demoToken) return;

        const outcome = trace.found && trace.reconvergence
          ? `Reconverged via <strong>${trace.reconvergence.as_path_changed ? "BGP RIB Failover" : "OSPF Fast Reroute"}</strong> (${trace.reconvergence.pre_outage_hops} → ${trace.reconvergence.post_outage_hops} hops). Tap any hop to inspect Wikipedia summaries or try a scenario below.`
          : `Outage severed the only reachable route — BGP withdrew the path cleanly. Tap <strong>Restore All</strong> or any scenario below to experiment.`;

        setDirector(2, "DEMO COMPLETE · READY TO EXPLORE", outcome);
        dBars[2].classList.remove("active");
        dBars[2].classList.add("done");
        await waitInterruptible(3800, token);
      }
    } catch (e) {
      waveStatus.textContent = e instanceof Error ? e.message : "The automatic demo could not start.";
    } finally {
      if (token === demoToken) stopDemo(true);
    }
  }

  async function runSingleScenario(kind) {
    if (kind === "guided") {
      startGuidedTutorial();
      return;
    }

    stopDemo(false);
    clearOutages(false);
    avoidAsSelect.value = "";
    preferAsSelect.value = "";
    tier1Check.checked = false;
    valleyFreeCheck.checked = true;
    ttlInput.value = "16";

    if (kind === "tour") {
      runFullShowcase();
      return;
    }

    if (!startInput.value.trim() || !targetInput.value.trim()) {
      const pair = await fetchDemoPair();
      startInput.value = pair.start.title;
      targetInput.value = pair.target.title;
    }

    if (kind === "bibfs") {
      algoSelect.value = "bidirectional_bfs";
      syncAlgoUI();
      await runSearch();
    } else if (kind === "bgp") {
      algoSelect.value = "bgp_policy";
      syncAlgoUI();
      await runSearch();
    } else if (kind === "cut") {
      algoSelect.value = "bgp_policy";
      syncAlgoUI();
      if (!trace || trace.algorithm !== "bgp_policy" || !trace.found || trace.path.length < 2) {
        await runSearch();
      }
      if (trace && trace.found && trace.path.length >= 2) {
        const u = trace.path[0];
        const v = trace.path[1];
        outages.cutEdges.set(`${u.id}-${v.id}`, { u: u.id, v: v.id, label: `${u.title} -> ${v.title}` });
        renderOutageChips();
        await runSearch();
      }
    } else if (kind === "ttl") {
      algoSelect.value = "bgp_policy";
      ttlInput.value = "2";
      syncAlgoUI();
      await runSearch();
    }
    scenarioDock.classList.remove("hidden");
  }

  directorNextBtn.addEventListener("click", () => {
    if (skipWaitResolver) skipWaitResolver();
  });

  directorStopBtn.addEventListener("click", () => stopDemo(true));

  scenarioDock.addEventListener("click", (e) => {
    const btn = e.target.closest(".scenario-chip");
    if (btn) runSingleScenario(btn.dataset.demo);
  });

  [startInput, targetInput, algoSelect, runBtn, randomBtn, galaxyBtn, shareBtn].forEach((el) => {
    el.addEventListener("pointerdown", () => {
      if (demoRunning) stopDemo(true);
    });
  });

  function hydrateFromUrl() {
    const p = new URLSearchParams(window.location.search);
    const from = p.get("from");
    const to = p.get("to");
    if (!from || !to) return false;

    startInput.value = from.replace(/_/g, " ");
    targetInput.value = to.replace(/_/g, " ");

    const m = p.get("mode");
    const modeMap = {
      bgp: "bgp_policy",
      bgp_policy: "bgp_policy",
      bibfs: "bidirectional_bfs",
      bidirectional_bfs: "bidirectional_bfs",
      bfs: "bfs",
    };
    if (m && modeMap[m]) algoSelect.value = modeMap[m];

    if (p.has("ttl")) ttlInput.value = p.get("ttl");
    if (p.has("vf")) valleyFreeCheck.checked = p.get("vf") !== "0";
    if (p.has("t1")) tier1Check.checked = p.get("t1") === "1";
    if (p.has("avoid")) avoidAsSelect.value = p.get("avoid");
    if (p.has("prefer")) preferAsSelect.value = p.get("prefer");

    if (p.get("cuts")) {
      for (const item of p.get("cuts").split(",")) {
        const [u, v] = item.split("-").map(Number);
        if (!Number.isNaN(u) && !Number.isNaN(v)) {
          outages.cutEdges.set(`${u}-${v}`, { u, v, label: `#${u} -> #${v}` });
        }
      }
    }
    if (p.get("down")) {
      for (const idStr of p.get("down").split(",")) {
        const id = Number(idStr);
        if (!Number.isNaN(id)) {
          outages.failedNodes.set(id, { id, label: `Router #${id}` });
        }
      }
    }
    if (p.get("pcuts")) {
      for (const item of p.get("pcuts").split(",")) {
        const [a, b] = item.split("-").map(Number);
        if (!Number.isNaN(a) && !Number.isNaN(b)) {
          outages.cutAsLinks.set(`${a}-${b}`, { a, b, label: `AS-${a} -> AS-${b}` });
        }
      }
    }

    renderOutageChips();
    syncAlgoUI();
    return true;
  }

  initData().then(() => {
    scenarioDock.classList.remove("hidden");
    if (hydrateFromUrl()) {
      welcomeCard.classList.add("hidden");
      runSearch();
    } else {
      welcomeCard.classList.remove("hidden");
    }
  });
})();