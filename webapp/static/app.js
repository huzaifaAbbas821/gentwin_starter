/* Generator chart: each gauge's readings (dots) against the healthy twin at the same load (line),
   with the AI's health class for every reading as a coloured strip underneath. Uses d3 (bundled, works offline). */
(function () {
  const COLORS = { Normal: "#0ca30c", Warning: "#fab219", High: "#ec835a", Critical: "#d03b3b" };
  const parseTs = d3.timeParse("%Y-%m-%d %H:%M:%S");
  const fmtTs = d3.timeFormat("%-d %b, %H:%M");

  function draw(box, data, key) {
    const g = data.gauges[key];
    const W = Math.max(320, box.clientWidth), H = 330, m = { t: 12, r: 14, b: 54, l: 52 }, stripH = 10;
    const pts = data.ts.map((t, i) => ({ t: parseTs(t), v: g.reading[i], e: g.expected ? g.expected[i] : null, h: data.health[i], kw: data.kW[i] }));
    box.innerHTML = "";
    if (!pts.length) { box.innerHTML = '<p class="empty">No readings in this period yet.</p>'; return; }
    const svg = d3.select(box).append("svg").attr("viewBox", `0 0 ${W} ${H}`).attr("role", "img")
      .attr("aria-label", `${g.label} readings and healthy twin`);
    const x = d3.scaleTime().domain(d3.extent(pts, d => d.t)).range([m.l, W - m.r]);
    const vals = pts.flatMap(d => [d.v, d.e]).filter(v => v !== null && v !== undefined);
    const [lo, hi] = d3.extent(vals);
    const pad = (hi - lo) * 0.12 || Math.abs(hi) * 0.02 || 1;
    const y = d3.scaleLinear().domain([lo - pad, hi + pad]).nice().range([H - m.b - stripH - 10, m.t]);
    svg.append("g").attr("class", "grid").attr("transform", `translate(${m.l},0)`)
      .call(d3.axisLeft(y).ticks(5).tickSize(-(W - m.l - m.r)).tickFormat(""));
    svg.append("g").attr("class", "axis").attr("transform", `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(5));
    const spanDays = (x.domain()[1] - x.domain()[0]) / 864e5;
    const xAxis = d3.axisBottom(x);
    if (spanDays > 4) xAxis.ticks(d3.timeDay.every(Math.max(1, Math.ceil(spanDays / Math.max(2, Math.floor(W / 90)))))).tickFormat(d3.timeFormat("%-d %b"));
    else xAxis.ticks(Math.max(2, Math.floor(W / 110))).tickFormat(d3.timeFormat("%-d %b %H:%M"));
    svg.append("g").attr("class", "axis").attr("transform", `translate(0,${H - m.b + 4})`).call(xAxis);
    svg.append("text").attr("x", m.l).attr("y", H - 6).attr("class", "axis").attr("fill", "#4e5a5f").attr("font-size", 12)
      .text(`${g.label} (${g.unit})`);
    if (g.expected) {
      svg.append("path").datum(pts.filter(d => d.e !== null))
        .attr("fill", "none").attr("stroke", "#1e5a85").attr("stroke-width", 2).attr("stroke-linejoin", "round")
        .attr("d", d3.line().x(d => x(d.t)).y(d => y(d.e)));
    }
    svg.append("g").selectAll("circle").data(pts.filter(d => d.v !== null)).join("circle")
      .attr("cx", d => x(d.t)).attr("cy", d => y(d.v)).attr("r", pts.length > 400 ? 1.6 : 2.4).attr("fill", "#1d2528");
    // baseline resets after a repair: the AI starts learning this generator's normal level again
    (data.resets || []).map(parseTs).filter(t => t >= x.domain()[0]).forEach(t => {
      svg.append("line").attr("x1", x(t)).attr("x2", x(t)).attr("y1", m.t).attr("y2", H - m.b - stripH - 10)
        .attr("stroke", "#1e5a85").attr("stroke-width", 1.5).attr("stroke-dasharray", "5 4");
      const right = x(t) > W * 0.7;
      svg.append("text").attr("x", x(t) + (right ? -6 : 6)).attr("y", m.t + 12).attr("text-anchor", right ? "end" : "start")
        .attr("font-size", 12).attr("fill", "#1e5a85").text("Repaired, baseline reset");
    });
    // health strip: one block per reading, coloured by what the AI said
    const stripY = H - m.b - stripH;
    const bw = Math.max(1, (W - m.l - m.r) / pts.length + 0.5);
    svg.append("g").selectAll("rect").data(pts).join("rect")
      .attr("x", d => x(d.t) - bw / 2).attr("y", stripY).attr("width", bw).attr("height", stripH)
      .attr("fill", d => COLORS[d.h] || "#cbd2d0");
    // hover
    const tip = document.createElement("div"); tip.className = "tip"; box.appendChild(tip);
    const rule = svg.append("line").attr("stroke", "#78848a").attr("stroke-dasharray", "3 3").attr("y1", m.t).attr("y2", stripY + stripH).style("display", "none");
    const bis = d3.bisector(d => d.t).center;
    svg.append("rect").attr("x", m.l).attr("y", m.t).attr("width", W - m.l - m.r).attr("height", stripY + stripH - m.t)
      .attr("fill", "transparent")
      .on("mousemove", ev => {
        const [mx] = d3.pointer(ev);
        const d = pts[bis(pts, x.invert(mx))];
        rule.attr("x1", x(d.t)).attr("x2", x(d.t)).style("display", null);
        const scale = box.clientWidth / W;
        tip.style.display = "block";
        tip.style.left = `${x(d.t) * scale}px`;
        tip.style.top = `${(d.v !== null ? y(d.v) : m.t) * scale - 8}px`;
        tip.innerHTML = `${fmtTs(d.t)}<br>${g.label}: <b>${d.v ?? "—"} ${g.unit}</b>` +
          (d.e !== null && d.e !== undefined ? `<br>Healthy twin: ${d.e.toFixed(1)} ${g.unit}` : "") +
          `<br>Load: ${d.kw ?? "—"} kW<br>AI: ${d.h || "—"}`;
      })
      .on("mouseleave", () => { tip.style.display = "none"; rule.style("display", "none"); });
  }

  window.initGeneratorChart = function (box, url, firstGauge) {
    const tools = document.querySelector("[data-chart-tools]");
    let data = null, key = firstGauge, days = "14";
    const load = () => fetch(`${url}?days=${days}`).then(r => r.json()).then(d => { data = d; render(); });
    const render = () => { if (data && data.gauges) draw(box, data, key); else box.innerHTML = '<p class="empty">No readings yet.</p>'; };
    tools.querySelectorAll("[data-gauge]").forEach(b => b.addEventListener("click", () => {
      key = b.dataset.gauge;
      tools.querySelectorAll("[data-gauge]").forEach(o => o.setAttribute("aria-pressed", o === b));
      render();
    }));
    tools.querySelectorAll("[data-days]").forEach(b => b.addEventListener("click", () => {
      days = b.dataset.days;
      tools.querySelectorAll("[data-days]").forEach(o => o.setAttribute("aria-pressed", o === b));
      load();
    }));
    let t; new ResizeObserver(() => { clearTimeout(t); t = setTimeout(render, 120); }).observe(box);
    load();
  };

  // logbook form: show the extra-sensor fields only for generators that have those sensors
  window.initLogbook = function (select) {
    const sync = () => {
      const extra = select.selectedOptions[0].dataset.extra === "1";
      document.querySelectorAll("[data-extra-field]").forEach(f => { f.hidden = !extra; });
      document.querySelectorAll("[data-generator-field]").forEach(f => { f.value = select.value; });
    };
    select.addEventListener("change", sync); sync();
  };

  // technician report: show the fault list only when the technician found a different fault
  window.initReport = function (form) {
    const sync = () => {
      const v = (form.querySelector("input[name=result]:checked") || {}).value;
      form.querySelector("[data-found]").hidden = v !== "different_fault";
    };
    form.querySelectorAll("input[name=result]").forEach(r => r.addEventListener("change", sync)); sync();
  };
})();
