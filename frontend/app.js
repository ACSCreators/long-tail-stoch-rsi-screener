(() => {
  const CRITERIA_CONFIG = [
    {
      key: "oversold",
      label: "Oversold",
      description: "Daily Stoch RSI in oversold zone"
    },
    {
      key: "weekly_zero",
      label: "Weekly zero",
      description: "Weekly Stoch RSI %K or %D touched 0.00"
    },
    {
      key: "daily_zero",
      label: "Daily zero",
      description: "Daily Stoch RSI touched 0.00"
    },
    {
      key: "red_day",
      label: "Red day",
      description: "24h price change is negative"
    },
    {
      key: "divergence",
      label: "Divergence",
      description: "Bullish divergence: price lower low while %K makes a higher low"
    }
  ];

  const state = {
    coins: [],
    log: [],
    activeFilter: "all",
    selectedSymbol: null
  };

  const els = {
    updatedAt: document.getElementById("updated-at"),
    coinCount: document.getElementById("coin-count"),
    tbody: document.getElementById("screener-body"),
    chips: Array.from(document.querySelectorAll(".chip")),
    detailPanel: document.getElementById("detail-panel"),
    detailClose: document.getElementById("detail-close"),
    detailSymbol: document.getElementById("detail-symbol"),
    detailChain: document.getElementById("detail-chain"),
    detailScorePill: document.getElementById("detail-score-pill"),
    detailSubtitle: document.getElementById("detail-subtitle"),
    detailMetrics: document.getElementById("detail-metrics"),
    detailCriteria: document.getElementById("detail-criteria"),
    decisionLog: document.getElementById("decision-log"),
    logCount: document.getElementById("log-count")
  };

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function formatPrice(price) {
    if (typeof price !== "number" || Number.isNaN(price)) return "—";
    const abs = Math.abs(price);
    let decimals = 2;
    if (abs < 0.0001) {
      decimals = 8;
    } else if (abs < 0.01) {
      decimals = 6;
    } else if (abs < 0.1) {
      decimals = 5;
    } else if (abs < 10) {
      decimals = 4;
    } else {
      decimals = 2;
    }
    return `$${price.toLocaleString("en-US", {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals
    })}`;
  }

  function formatPercent(value) {
    if (typeof value !== "number" || Number.isNaN(value)) return "—";
    const sign = value > 0 ? "+" : "";
    return `${sign}${value.toFixed(2)}%`;
  }

  function formatStoch(pair) {
    if (!pair || typeof pair.k !== "number" || typeof pair.d !== "number") {
      return "—";
    }
    return `${pair.k.toFixed(2)} / ${pair.d.toFixed(2)}`;
  }

  function formatTimestamp(isoString) {
    if (!isoString) return "—";
    const date = new Date(isoString);
    if (Number.isNaN(date.getTime())) return isoString;
    return date.toLocaleString("en-US", {
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false
    });
  }

  function formatEventLabel(eventName) {
    return String(eventName || "event").replaceAll("_", " ");
  }

  function formatDivergence(div) {
    if (!div || div.flag === "none") {
      return '<span class="muted">none</span>';
    }
    const gapText = typeof div.gap === "number" ? ` (${div.gap.toFixed(2)})` : "";
    const flagClass = div.flag === "confirmed" ? "div-confirmed" : "div-forming";
    return `<span class="div-tag ${flagClass}">${escapeHtml(div.flag)}${escapeHtml(gapText)}</span>`;
  }

  function formatTier(tier) {
    const normalized = String(tier || "none").toLowerCase();
    const cls = `tier-${normalized.replace(/\s+/g, "-")}`;
    return `<span class="tier-badge ${escapeHtml(cls)}">${escapeHtml(tier || "none")}</span>`;
  }

  function getSortedCoins(coins) {
    return coins.slice().sort((a, b) => {
      if (b.score !== a.score) {
        return b.score - a.score;
      }
      const aDailyK = a.daily && typeof a.daily.k === "number" ? a.daily.k : Number.POSITIVE_INFINITY;
      const bDailyK = b.daily && typeof b.daily.k === "number" ? b.daily.k : Number.POSITIVE_INFINITY;
      return aDailyK - bDailyK;
    });
  }

  function matchesFilter(coin, filter) {
    const criteria = coin.criteria || {};
    switch (filter) {
      case "score3":
        return Number(coin.score) >= 3;
      case "oversold":
        return Boolean(criteria.oversold);
      case "weekly_zero":
        return Boolean(criteria.weekly_zero);
      case "divergence":
        return Boolean(criteria.divergence);
      case "all":
      default:
        return true;
    }
  }

  function renderTable() {
    const filtered = getSortedCoins(state.coins).filter((coin) =>
      matchesFilter(coin, state.activeFilter)
    );

    els.coinCount.textContent = `${filtered.length} of ${state.coins.length} coins`;

    if (filtered.length === 0) {
      els.tbody.innerHTML = `
        <tr>
          <td colspan="8" class="empty-state">No coins match the active filter.</td>
        </tr>
      `;
      return;
    }

    els.tbody.innerHTML = filtered
      .map((coin) => {
        const changeClass =
          coin.change_24h_pct > 0 ? "change-pos" : coin.change_24h_pct < 0 ? "change-neg" : "muted";
        const scoreClamped = Math.max(0, Math.min(5, Number(coin.score) || 0));
        const isSelected = state.selectedSymbol === coin.symbol;
        const weeklyHtml = coin.weekly
          ? escapeHtml(formatStoch(coin.weekly))
          : '<span class="muted">N/A</span>';

        return `
          <tr
            class="coin-row ${isSelected ? "selected" : ""}"
            data-symbol="${escapeHtml(coin.symbol)}"
            tabindex="0"
            role="button"
            aria-label="Inspect ${escapeHtml(coin.symbol)} signal criteria"
          >
            <td>
              <div class="coin-cell">
                <span class="coin-symbol">${escapeHtml(coin.symbol)}</span>
                <span class="coin-meta">${escapeHtml(coin.name)} &middot; ${escapeHtml(coin.chain)}</span>
              </div>
            </td>
            <td class="num mono">${escapeHtml(formatPrice(coin.price))}</td>
            <td class="num mono ${changeClass}">${escapeHtml(formatPercent(coin.change_24h_pct))}</td>
            <td class="num mono">${escapeHtml(formatStoch(coin.daily))}</td>
            <td class="num mono">${weeklyHtml}</td>
            <td>
              <div class="score-cell">
                <span class="score-pill score-${scoreClamped}">${scoreClamped}/5</span>
                <span class="rating-label">${escapeHtml(coin.rating)}</span>
              </div>
            </td>
            <td>${formatTier(coin.tier)}</td>
            <td>${formatDivergence(coin.divergence)}</td>
          </tr>
        `;
      })
      .join("");
  }

  function renderDetailPanel(coin) {
    if (!coin) {
      els.detailPanel.classList.add("hidden");
      return;
    }

    const scoreClamped = Math.max(0, Math.min(5, Number(coin.score) || 0));
    els.detailSymbol.textContent = `${coin.symbol} — ${coin.name}`;
    els.detailChain.textContent = coin.chain;
    els.detailScorePill.className = `score-pill score-${scoreClamped}`;
    els.detailScorePill.textContent = `${scoreClamped}/5 · ${coin.rating}`;
    els.detailSubtitle.textContent = `Address: ${coin.address}`;

    const lastClosedText =
      coin.weekly && typeof coin.weekly.last_closed_k === "number"
        ? `${coin.weekly.last_closed_k.toFixed(2)} / ${coin.weekly.last_closed_d.toFixed(2)}`
        : "N/A";

    const weeklyText = coin.weekly ? formatStoch(coin.weekly) : "N/A";
    const divSummary =
      coin.divergence && coin.divergence.flag !== "none"
        ? `${coin.divergence.flag} (gap ${coin.divergence.gap.toFixed(2)})`
        : "none";

    els.detailMetrics.innerHTML = `
      <div class="metric-item">
        <span class="metric-label">Price</span>
        <span class="metric-value mono">${escapeHtml(formatPrice(coin.price))}</span>
      </div>
      <div class="metric-item">
        <span class="metric-label">24h Change</span>
        <span class="metric-value mono ${coin.change_24h_pct >= 0 ? "change-pos" : "change-neg"}">${escapeHtml(formatPercent(coin.change_24h_pct))}</span>
      </div>
      <div class="metric-item">
        <span class="metric-label">Daily %K / %D</span>
        <span class="metric-value mono">${escapeHtml(formatStoch(coin.daily))}</span>
      </div>
      <div class="metric-item">
        <span class="metric-label">Weekly %K / %D</span>
        <span class="metric-value mono">${escapeHtml(weeklyText)}</span>
      </div>
      <div class="metric-item">
        <span class="metric-label">Weekly Last Closed</span>
        <span class="metric-value mono">${escapeHtml(lastClosedText)}</span>
      </div>
      <div class="metric-item">
        <span class="metric-label">Divergence</span>
        <span class="metric-value">${escapeHtml(divSummary)}</span>
      </div>
    `;

    const criteria = coin.criteria || {};
    els.detailCriteria.innerHTML = CRITERIA_CONFIG.map((item) => {
      const met = Boolean(criteria[item.key]);
      const pinned =
        (item.key === "weekly_zero" && coin.weekly_pinned) ||
        (item.key === "daily_zero" && coin.daily_pinned);
      return `
        <li class="criterion-card ${met ? "met" : "not-met"}">
          <div class="criterion-top">
            <span class="criterion-name">${escapeHtml(item.label)}${pinned ? " 📌 pinned" : ""}</span>
            <span class="criterion-status ${met ? "status-met" : "status-unmet"}">
              ${met ? "Met" : "Not met"}
            </span>
          </div>
          <p class="criterion-desc">${escapeHtml(item.description)}</p>
        </li>
      `;
    }).join("");

    els.detailPanel.classList.remove("hidden");
  }

  function renderLog() {
    const entries = state.log
      .slice()
      .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime());

    els.logCount.textContent = `${entries.length} ${entries.length === 1 ? "event" : "events"}`;

    if (entries.length === 0) {
      els.decisionLog.innerHTML = '<p class="empty-state">No decision log entries yet.</p>';
      return;
    }

    els.decisionLog.innerHTML = entries
      .map((entry) => {
        const snap = entry.snapshot || {};
        const dailySnap =
          typeof snap.daily_k === "number" && typeof snap.daily_d === "number"
            ? `${snap.daily_k.toFixed(2)}/${snap.daily_d.toFixed(2)}`
            : "—";
        const weeklySnap =
          typeof snap.weekly_k === "number" && typeof snap.weekly_d === "number"
            ? `${snap.weekly_k.toFixed(2)}/${snap.weekly_d.toFixed(2)}`
            : "N/A";
        const priceSnap = typeof snap.price === "number" ? formatPrice(snap.price) : "—";

        return `
          <article class="log-entry">
            <div class="log-main">
              <time class="log-time mono" datetime="${escapeHtml(entry.timestamp)}">${escapeHtml(formatTimestamp(entry.timestamp))}</time>
              <span class="log-symbol">${escapeHtml(entry.symbol)}</span>
              <span class="log-event">${escapeHtml(formatEventLabel(entry.event))}</span>
              <span class="log-transition mono">
                <span>${escapeHtml(entry.from)}</span>
                <span class="arrow">&rarr;</span>
                <span class="to-value">${escapeHtml(entry.to)}</span>
              </span>
            </div>
            <div class="log-snapshot mono">
              Price ${escapeHtml(priceSnap)} &middot; Daily ${escapeHtml(dailySnap)} &middot; Weekly ${escapeHtml(weeklySnap)}
            </div>
          </article>
        `;
      })
      .join("");
  }

  function selectCoin(symbol) {
    const coin = state.coins.find((item) => item.symbol === symbol);
    if (!coin) return;
    state.selectedSymbol = coin.symbol;
    renderTable();
    renderDetailPanel(coin);
  }

  function bindEvents() {
    els.chips.forEach((chip) => {
      chip.addEventListener("click", () => {
        state.activeFilter = chip.dataset.filter || "all";
        els.chips.forEach((btn) => {
          const isActive = btn === chip;
          btn.classList.toggle("active", isActive);
          btn.setAttribute("aria-pressed", String(isActive));
        });
        renderTable();
      });
    });

    els.tbody.addEventListener("click", (event) => {
      const row = event.target.closest("tr.coin-row");
      if (!row) return;
      selectCoin(row.dataset.symbol);
    });

    els.tbody.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      const row = event.target.closest("tr.coin-row");
      if (!row) return;
      event.preventDefault();
      selectCoin(row.dataset.symbol);
    });

    els.detailClose.addEventListener("click", () => {
      state.selectedSymbol = null;
      els.detailPanel.classList.add("hidden");
      renderTable();
    });
  }

  async function init() {
    bindEvents();
    try {
      const response = await fetch("/api/screener");
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      const data = await response.json();
      state.coins = Array.isArray(data.coins) ? data.coins : [];
      state.log = Array.isArray(data.log) ? data.log : [];
      els.updatedAt.textContent = `Updated ${formatTimestamp(data.generated_at)}`;
      renderTable();
      renderLog();
    } catch (error) {
      els.updatedAt.textContent = "Failed to load";
      els.tbody.innerHTML = `
        <tr>
          <td colspan="8" class="empty-state">Error loading screener data (${escapeHtml(error.message)}).</td>
        </tr>
      `;
      els.decisionLog.innerHTML = '<p class="empty-state">Unable to load decision log.</p>';
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
