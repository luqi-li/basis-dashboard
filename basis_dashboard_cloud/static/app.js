const state = { sheets: [], current: null, chart: null };
const $ = (id) => document.getElementById(id);

function showToast(message, isError = false) {
  const el = $("toast");
  el.textContent = message;
  el.style.color = isError ? "#b42318" : "#075f4f";
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => { el.textContent = ""; }, 5000);
}

async function api(url, options = {}) {
  const response = await fetch(url, options);
  let payload;
  try { payload = await response.json(); } catch { payload = {}; }
  if (!response.ok) throw new Error(payload.detail || "请求失败");
  return payload;
}

function formatValue(v) {
  if (v === null || v === undefined) return "—";
  return Number(v).toLocaleString("zh-CN", { maximumFractionDigits: 1 });
}

function currentMeta() {
  return state.sheets.find((s) => s.sheet_name === state.current);
}

async function loadSheets(preferredSheet = null) {
  state.sheets = await api("/api/sheets");
  if (!state.sheets.length) return;
  if (preferredSheet && state.sheets.some((s) => s.sheet_name === preferredSheet)) {
    state.current = preferredSheet;
  } else if (!state.current || !state.sheets.some((s) => s.sheet_name === state.current)) {
    state.current = state.sheets[0].sheet_name;
  }
  renderTabs();
  configureSheet();
  await refreshChart();
}

function renderTabs() {
  const root = $("sheetTabs");
  root.innerHTML = "";
  state.sheets.forEach((sheet) => {
    const btn = document.createElement("button");
    btn.textContent = sheet.sheet_name.replace("基差", "");
    btn.className = sheet.sheet_name === state.current ? "active" : "";
    btn.addEventListener("click", async () => {
      state.current = sheet.sheet_name;
      renderTabs();
      configureSheet();
      await refreshChart();
    });
    root.appendChild(btn);
  });
}

function configureSheet() {
  const meta = currentMeta();
  if (!meta) return;
  $("startDate").min = meta.min_date;
  $("startDate").max = meta.max_date;
  $("endDate").min = meta.min_date;
  $("endDate").max = meta.max_date;
  $("startDate").value = meta.min_date;
  $("endDate").value = meta.max_date;
  $("recordDate").value = meta.max_date;

  const inputs = $("regionInputs");
  inputs.innerHTML = "";
  meta.regions.forEach((region) => {
    const row = document.createElement("div");
    row.className = "region-row";
    row.innerHTML = `<label>${region}</label><input type="number" step="0.01" data-region="${region}" placeholder="输入基差" />`;
    inputs.appendChild(row);
  });
}

function buildSeries(payload) {
  return payload.regions.map((region) => ({
    x: payload.dates,
    y: payload.series[region],
    name: region,
    type: "scatter",
    mode: "lines",
    connectgaps: false,
    hovertemplate: `<b>${region}</b><br>%{x}<br>%{y:.1f} 元/吨<extra></extra>`,
    line: { width: 2.2 }
  }));
}

function renderChart(payload) {
  const traces = buildSeries(payload);
  const layout = {
    autosize: true,
    margin: { l: 68, r: 28, t: 64, b: 42 },
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "#ffffff",
    font: { family: 'Inter, "PingFang SC", "Microsoft YaHei", sans-serif', color: "#344054" },
    hovermode: "x unified",
    hoverlabel: { bgcolor: "#ffffff", bordercolor: "#d0d5dd", font: { color: "#15202b" } },
    legend: {
      orientation: "h",
      x: 0,
      xanchor: "left",
      y: 1.13,
      yanchor: "top",
      itemclick: "toggle",
      itemdoubleclick: "toggleothers"
    },
    xaxis: {
      type: "date",
      showgrid: false,
      showline: true,
      linecolor: "#ccd3dc",
      tickfont: { color: "#6b7785" },
      rangeslider: { visible: true, thickness: 0.10, bgcolor: "#f4f6f8", bordercolor: "#e5e9ef", borderwidth: 1 },
      rangeselector: {
        x: 1,
        xanchor: "right",
        y: 1.13,
        yanchor: "top",
        buttons: [
          { count: 30, label: "30日", step: "day", stepmode: "backward" },
          { count: 90, label: "90日", step: "day", stepmode: "backward" },
          { count: 1, label: "1年", step: "year", stepmode: "backward" },
          { step: "all", label: "全部" }
        ]
      }
    },
    yaxis: {
      title: { text: "基差（元/吨）", standoff: 12 },
      zeroline: true,
      zerolinecolor: "#98a2b3",
      zerolinewidth: 1,
      gridcolor: "#edf0f4",
      griddash: "dash",
      tickfont: { color: "#6b7785" },
      fixedrange: false
    }
  };
  const config = {
    responsive: true,
    displaylogo: false,
    locale: "zh-CN",
    modeBarButtonsToRemove: ["lasso2d", "select2d"]
  };
  Plotly.react("basisChart", traces, layout, config);
}

function renderMetrics(payload) {
  const latestIndex = payload.dates.length - 1;
  const latestDate = latestIndex >= 0 ? payload.dates[latestIndex] : "—";
  const latestValues = payload.regions
    .map((r) => ({ region: r, value: payload.series[r][latestIndex] }))
    .filter((x) => x.value !== null && x.value !== undefined);
  const maxItem = latestValues.length ? latestValues.reduce((a, b) => a.value > b.value ? a : b) : null;
  const minItem = latestValues.length ? latestValues.reduce((a, b) => a.value < b.value ? a : b) : null;
  const avg = latestValues.length ? latestValues.reduce((s, x) => s + x.value, 0) / latestValues.length : null;
  const metrics = [
    ["最新数据日期", latestDate, `${payload.regions.length} 个区域`],
    ["最新区域均值", avg === null ? "—" : `${formatValue(avg)} 元/吨`, "当前筛选区间的最后一个交易日"],
    ["最新最高基差", maxItem ? `${formatValue(maxItem.value)} 元/吨` : "—", maxItem ? maxItem.region : "—"],
    ["最新最低基差", minItem ? `${formatValue(minItem.value)} 元/吨` : "—", minItem ? minItem.region : "—"]
  ];
  $("metricsGrid").innerHTML = metrics.map(([label, value, note]) => `
    <div class="metric-card"><div class="metric-label">${label}</div><div class="metric-value">${value}</div><div class="metric-note">${note}</div></div>
  `).join("");
}

async function refreshChart() {
  const start = $("startDate").value;
  const end = $("endDate").value;
  const url = `/api/data?sheet=${encodeURIComponent(state.current)}&start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`;
  const payload = await api(url);
  $("chartTitle").textContent = `${state.current}区域走势`;
  $("chartSubtitle").textContent = `${payload.regions.join("、")} · 共 ${payload.dates.length} 个交易日`;
  $("rangeBadge").textContent = `${start} 至 ${end}`;
  renderChart(payload);
  renderMetrics(payload);
}

function setQuickRange(days) {
  const meta = currentMeta();
  if (!meta) return;
  if (days === "all") {
    $("startDate").value = meta.min_date;
    $("endDate").value = meta.max_date;
  } else {
    const end = new Date(`${meta.max_date}T00:00:00`);
    const start = new Date(end);
    start.setDate(start.getDate() - Number(days) + 1);
    const min = new Date(`${meta.min_date}T00:00:00`);
    if (start < min) start.setTime(min.getTime());
    $("startDate").value = start.toISOString().slice(0, 10);
    $("endDate").value = meta.max_date;
  }
  refreshChart().catch((e) => showToast(e.message, true));
}

$("applyFilter").addEventListener("click", () => refreshChart().catch((e) => showToast(e.message, true)));
document.querySelectorAll(".quick-range button").forEach((btn) => btn.addEventListener("click", () => setQuickRange(btn.dataset.days)));

$("dailyForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const values = [...document.querySelectorAll("#regionInputs input")]
    .filter((input) => input.value !== "")
    .map((input) => ({ region: input.dataset.region, value: Number(input.value) }));
  if (!values.length) { showToast("请至少填写一个区域数据。", true); return; }
  try {
    await api("/api/records", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sheet_name: state.current, trade_date: $("recordDate").value, values })
    });
    document.querySelectorAll("#regionInputs input").forEach((x) => { x.value = ""; });
    await loadSheets(state.current);
    showToast("数据已写入数据库，图表已刷新。", false);
  } catch (e) { showToast(e.message, true); }
});

$("excelFile").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  const form = new FormData();
  form.append("file", file);
  try {
    const result = await api("/api/import", { method: "POST", body: form });
    await loadSheets(state.current);
    showToast(`Excel 导入完成，共写入/更新 ${result.updated.toLocaleString("zh-CN")} 条区域记录。`);
  } catch (e) { showToast(e.message, true); }
  event.target.value = "";
});

window.addEventListener("resize", () => Plotly.Plots.resize($("basisChart")));
loadSheets().catch((e) => showToast(e.message, true));
