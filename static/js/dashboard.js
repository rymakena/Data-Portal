(() => {
  let currentJobId = null;
  let currentFileType = null;
  const chartInstances = [];

  const els = {
    uploadZone: document.getElementById("upload-zone"),
    fileInput: document.getElementById("file-input"),
    fileMeta: document.getElementById("file-meta"),
    uploadBtn: document.getElementById("upload-btn"),
    processBtn: document.getElementById("process-btn"),
    exportBtn: document.getElementById("export-btn"),
    processHint: document.getElementById("process-hint"),
    tabularControls: document.getElementById("tabular-controls"),
    mediaControls: document.getElementById("media-controls"),
    resultsSection: document.getElementById("results-section"),
    statsGrid: document.getElementById("stats-grid"),
    insightsList: document.getElementById("insights-list"),
    summaryList: document.getElementById("summary-list"),
    previewTable: document.getElementById("preview-table"),
    tabularResults: document.getElementById("tabular-results"),
    chartsSection: document.getElementById("charts-section"),
    chartsGrid: document.getElementById("charts-grid"),
    imagePreviewWrap: document.getElementById("image-preview-wrap"),
    imagePreview: document.getElementById("image-preview"),
    pdfPreviewWrap: document.getElementById("pdf-preview-wrap"),
    pdfTextPreview: document.getElementById("pdf-text-preview"),
    pdfPagesList: document.getElementById("pdf-pages-list"),
    column: document.getElementById("column"),
    sortBy: document.getElementById("sort_by"),
    groupBy: document.getElementById("group_by"),
    valueColumn: document.getElementById("value_column"),
  };

  let selectedFile = null;

  const CHART_COLORS = [
    "rgba(37, 99, 235, 0.85)",
    "rgba(59, 130, 246, 0.75)",
    "rgba(96, 165, 250, 0.75)",
    "rgba(147, 197, 253, 0.9)",
    "rgba(30, 64, 175, 0.85)",
    "rgba(29, 78, 216, 0.8)",
  ];

  function esc(str) {
    const d = document.createElement("div");
    d.textContent = String(str);
    return d.innerHTML;
  }

  function setLoading(el, loading) {
    el.classList.toggle("loading", loading);
    el.disabled = loading;
  }

  function showFileMeta(file) {
    els.fileMeta.textContent = `Selected: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
    els.fileMeta.classList.add("visible");
    els.uploadBtn.disabled = false;
  }

  function fillSelect(select, columns, placeholder) {
    select.innerHTML = `<option value="">${placeholder}</option>`;
    columns.forEach((col) => {
      const opt = document.createElement("option");
      opt.value = col;
      opt.textContent = col;
      select.appendChild(opt);
    });
  }

  function configureForFileType(fileType, columns) {
    currentFileType = fileType;
    els.tabularControls.classList.toggle("hidden", fileType !== "tabular");
    els.mediaControls.classList.toggle("hidden", fileType === "tabular");
    els.exportBtn.classList.toggle("hidden", fileType !== "tabular");
    els.processBtn.disabled = false;

    if (fileType === "tabular") {
      els.processHint.textContent = "Filter, sort, aggregate, and chart your dataset.";
      fillSelect(els.column, columns, "All columns");
      fillSelect(els.sortBy, columns, "No sorting");
      fillSelect(els.groupBy, columns, "Auto-detect");
      fillSelect(els.valueColumn, columns, "Auto-detect");
    } else if (fileType === "pdf") {
      els.processHint.textContent = "Extract text, word frequency, and per-page analytics.";
    } else {
      els.processHint.textContent = "Analyze dimensions, colors, and image metadata.";
    }
  }

  function destroyCharts() {
    chartInstances.forEach((c) => c.destroy());
    chartInstances.length = 0;
    els.chartsGrid.innerHTML = "";
  }

  function renderCharts(charts) {
    destroyCharts();
    if (!charts?.length) {
      els.chartsSection.classList.add("hidden");
      return;
    }

    els.chartsSection.classList.remove("hidden");
    charts.forEach((cfg, index) => {
      const wrap = document.createElement("div");
      wrap.className = "chart-card";
      const title = document.createElement("h4");
      title.textContent = cfg.title || "Chart";
      const canvas = document.createElement("canvas");
      canvas.id = `chart-${index}`;
      wrap.append(title, canvas);
      els.chartsGrid.appendChild(wrap);

      const ctx = canvas.getContext("2d");
      const isScatter = cfg.type === "scatter";
      const dataset = cfg.datasets[0] || { data: [] };

      const config = {
        type: isScatter ? "scatter" : cfg.type,
        data: isScatter
          ? {
              datasets: [
                {
                  label: dataset.label,
                  data: dataset.data,
                  backgroundColor: CHART_COLORS[0],
                },
              ],
            }
          : {
              labels: cfg.labels || [],
              datasets: cfg.datasets.map((ds, i) => ({
                label: ds.label,
                data: ds.data,
                backgroundColor:
                  ds.backgroundColor || CHART_COLORS[i % CHART_COLORS.length],
                borderColor: "rgb(37, 99, 235)",
                borderWidth: 1,
                tension: 0.3,
              })),
            },
        options: {
          responsive: true,
          plugins: {
            legend: { display: ["pie", "doughnut"].includes(cfg.type) },
          },
        },
      };

      if (!["pie", "doughnut", "scatter"].includes(cfg.type)) {
        config.options.scales = { y: { beginAtZero: true } };
      }
      if (isScatter) {
        config.options.scales = {
          x: { type: "linear" },
          y: { beginAtZero: true },
        };
      }

      chartInstances.push(new Chart(ctx, config));
    });
  }

  function renderInsights(insights) {
    els.insightsList.innerHTML = (insights || [])
      .map((t) => `<li>${esc(t)}</li>`)
      .join("");
  }

  function renderStatsCards(items) {
    els.statsGrid.innerHTML = items
      .map(
        (s) => `
      <div class="stat-card">
        <div class="label">${esc(s.label)}</div>
        <div class="value">${esc(s.value)}</div>
      </div>`
      )
      .join("");
  }

  function renderTabular(data) {
    els.tabularResults.classList.remove("hidden");
    els.summaryList.innerHTML = (data.summary || [])
      .map((col) => {
        let extra = `${col.non_empty} filled · ${col.unique} unique`;
        if (col.avg !== undefined) extra += ` · avg ${col.avg}`;
        return `<li><strong>${esc(col.name)}</strong> — ${extra}</li>`;
      })
      .join("");

    const thead = els.previewTable.querySelector("thead");
    const tbody = els.previewTable.querySelector("tbody");
    thead.innerHTML = `<tr>${data.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr>`;
    tbody.innerHTML = (data.preview || [])
      .map(
        (row) =>
          `<tr>${data.columns.map((c) => `<td>${esc(row[c] ?? "")}</td>`).join("")}</tr>`
      )
      .join("");

    renderStatsCards([
      { label: "Rows", value: data.row_count },
      { label: "Original", value: data.original_count },
      { label: "Columns", value: data.columns.length },
    ]);
  }

  function renderPdf(data) {
    els.pdfPreviewWrap.classList.remove("hidden");
    els.pdfTextPreview.textContent = data.text_preview || "(No extractable text)";
    els.pdfPagesList.innerHTML = (data.pages || [])
      .map(
        (p) => `
      <div class="page-card">
        <strong>Page ${p.page}</strong> — ${p.chars} characters
        <p>${esc(p.preview || "")}</p>
      </div>`
      )
      .join("");

    renderStatsCards([
      { label: "Pages", value: data.page_count },
      { label: "Words", value: data.word_count.toLocaleString() },
      { label: "Unique words", value: data.unique_words.toLocaleString() },
    ]);
  }

  function renderImage(data) {
    els.imagePreviewWrap.classList.remove("hidden");
    els.imagePreview.src = data.preview_url || data.full_url;
    renderStatsCards([
      { label: "Width", value: data.width },
      { label: "Height", value: data.height },
      { label: "Megapixels", value: data.megapixels },
    ]);
  }

  function resetResults() {
    destroyCharts();
    els.statsGrid.innerHTML = "";
    els.insightsList.innerHTML = "";
    els.tabularResults.classList.add("hidden");
    els.imagePreviewWrap.classList.add("hidden");
    els.pdfPreviewWrap.classList.add("hidden");
    els.chartsSection.classList.add("hidden");
  }

  function handleProcessResult(data) {
    resetResults();
    els.resultsSection.classList.remove("hidden");
    renderInsights(data.insights);
    renderCharts(data.charts);

    if (data.file_type === "tabular") renderTabular(data);
    else if (data.file_type === "pdf") renderPdf(data);
    else if (data.file_type === "image") renderImage(data);
  }

  els.uploadZone.addEventListener("click", () => els.fileInput.click());
  els.uploadZone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      els.fileInput.click();
    }
  });

  els.fileInput.addEventListener("change", () => {
    if (els.fileInput.files[0]) {
      selectedFile = els.fileInput.files[0];
      showFileMeta(selectedFile);
    }
  });

  ["dragenter", "dragover"].forEach((evt) => {
    els.uploadZone.addEventListener(evt, (e) => {
      e.preventDefault();
      els.uploadZone.classList.add("dragover");
    });
  });

  ["dragleave", "drop"].forEach((evt) => {
    els.uploadZone.addEventListener(evt, (e) => {
      e.preventDefault();
      els.uploadZone.classList.remove("dragover");
    });
  });

  els.uploadZone.addEventListener("drop", (e) => {
    const file = e.dataTransfer.files[0];
    if (file) {
      selectedFile = file;
      els.fileInput.files = e.dataTransfer.files;
      showFileMeta(file);
    }
  });

  els.uploadBtn.addEventListener("click", async () => {
    if (!selectedFile) return;
    const formData = new FormData();
    formData.append("file", selectedFile);
    setLoading(els.uploadBtn, true);

    try {
      const res = await fetch("/api/upload", { method: "POST", body: formData });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Upload failed");

      currentJobId = data.job_id;
      configureForFileType(data.file_type, data.columns || []);
      resetResults();
      els.resultsSection.classList.add("hidden");

      const label =
        data.file_type === "pdf"
          ? `${data.row_count} pages`
          : data.file_type === "image"
            ? "image ready"
            : `${data.row_count} rows`;
      alert(`Uploaded ${data.filename} (${label})`);
    } catch (err) {
      alert(err.message);
    } finally {
      setLoading(els.uploadBtn, false);
    }
  });

  els.processBtn.addEventListener("click", async () => {
    if (!currentJobId) return;
    setLoading(els.processBtn, true);

    const body = {};
    if (currentFileType === "tabular") {
      Object.assign(body, {
        search: document.getElementById("search").value,
        column: els.column.value,
        sort_by: els.sortBy.value,
        sort_dir: document.getElementById("sort_dir").value,
        dedupe: document.getElementById("dedupe").checked,
        chart_type: document.getElementById("chart_type").value,
        aggregate: document.getElementById("aggregate").value,
        group_by: els.groupBy.value || null,
        value_column: els.valueColumn.value || null,
      });
    }

    try {
      const res = await fetch(`/api/process/${currentJobId}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Processing failed");
      handleProcessResult(data);
    } catch (err) {
      alert(err.message);
    } finally {
      setLoading(els.processBtn, false);
    }
  });

  els.exportBtn.addEventListener("click", () => {
    if (!currentJobId) return;
    const params = new URLSearchParams({
      search: document.getElementById("search")?.value || "",
      column: els.column?.value || "",
      dedupe: document.getElementById("dedupe")?.checked ? "1" : "0",
    });
    window.location.href = `/api/export/${currentJobId}?${params}`;
  });
})();
