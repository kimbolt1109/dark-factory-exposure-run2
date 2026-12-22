// The floor: every event of a Band room on four lanes. Used by the deck, the video and the room viewer.
// Floor.svg(data, {w, h, until, ...}) returns an SVG string; colours come from CSS variables.
(function (root) {
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const f1 = n => n.toFixed(1);

  function layout(data, o) {
    const w = o.w, h = o.h, left = o.left ?? 150, right = o.right ?? 24, top = o.top ?? 46, bottom = o.bottom ?? 40;
    const lanes = data.seats.length, laneH = (h - top - bottom) / lanes;
    const from = o.from ?? 0, span = o.span ?? data.seconds - from;
    const x = t => left + (w - left - right) * Math.min(1, Math.max(0, (t - from) / span));
    const y = i => top + laneH * (i + 0.5);
    return { w, h, left, right, top, bottom, laneH, x, y, span, from, inside: t => t >= from && t <= from + span };
  }

  function stages(data) {
    return data.human.map((d, i) => ({
      n: i + 1, from: d.t, to: i + 1 < data.human.length ? data.human[i + 1].t : data.seconds,
    }));
  }

  function svg(data, opts) {
    const o = Object.assign({ until: Infinity, labels: true, hours: true, links: true, marks: true, fs: 20 }, opts);
    const L = layout(data, o), { x, y, laneH } = L, fs = o.fs, out = [];
    const now = Math.min(o.until, data.seconds), seat = Object.fromEntries(data.seats.map((s, i) => [s, i]));
    const half = laneH * 0.34;
    out.push(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${L.w} ${L.h}" width="${L.w}" height="${L.h}" role="img" aria-label="Every event of the room on four seat lanes">`);
    data.seats.forEach((s, i) => {
      out.push(`<rect x="${L.left}" y="${f1(y(i) - half)}" width="${f1(L.w - L.left - L.right)}" height="${f1(half * 2)}" fill="var(--lane)"/>`);
      if (o.labels) out.push(`<text x="${L.left - 16}" y="${f1(y(i) + fs * 0.34)}" text-anchor="end" font-size="${fs}" fill="var(--ink)" class="seat">${s}</text>`);
      let d = "";
      for (const t of data.ticks[s]) { if (t > now) break; if (!L.inside(t)) continue; d += `M${f1(x(t))} ${f1(y(i) - half)}v${f1(half * 2)}`; }
      if (d) out.push(`<path d="${d}" stroke="var(--tick)" stroke-width="${o.tick ?? 1.3}" stroke-opacity="${o.tickAlpha ?? 0.42}" fill="none"/>`);
    });
    if (o.hours) {
      const step = o.hourStep ?? 4;
      if (o.clock) for (let t = Math.ceil((data.zeroSec + L.from) / o.clock) * o.clock - data.zeroSec; t <= L.from + L.span; t += o.clock) {
        const c = (data.zeroSec + t) % 86400;
        out.push(`<text x="${f1(x(t))}" y="${f1(L.h - L.bottom + fs * 1.25)}" font-size="${fs * 0.86}" text-anchor="middle" fill="var(--dim)">${String(Math.floor(c / 3600)).padStart(2, "0")}:${String(Math.floor(c % 3600 / 60)).padStart(2, "0")}</text>`);
      }
      else for (let hr = 0; hr * 3600 <= L.span; hr += step) {
        const px = x(hr * 3600);
        out.push(`<text x="${f1(px)}" y="${f1(L.h - L.bottom + fs * 1.25)}" font-size="${fs * 0.86}" text-anchor="middle" fill="var(--dim)">${hr === 0 ? "start" : hr + " h"}</text>`);
      }
    }
    if (o.links) {
      let d = "";
      for (const m of data.texts) {
        if (m.t > now) break;
        if (!L.inside(m.t)) continue;
        const a = seat[m.from];
        for (const to of m.to) {
          const b = seat[to], dir = b > a ? 1 : -1;
          d += `M${f1(x(m.t))} ${f1(y(a) + dir * half)}V${f1(y(b) - dir * half)}`;
        }
      }
      out.push(`<path d="${d}" stroke="var(--link)" stroke-width="${o.link ?? 1.2}" stroke-opacity="${o.linkAlpha ?? 0.75}" fill="none"/>`);
    }
    for (const s of stages(data)) {
      if (s.from > now) break;
      if (!L.inside(s.from)) continue;
      const px = Math.max(x(s.from), L.left + 2);
      out.push(`<path d="M${f1(px)} ${f1(L.top - fs * 0.5)}V${f1(L.h - L.bottom)}" stroke="var(--human)" stroke-width="${o.pole ?? 4}"/>`);
      if (o.labels) out.push(`<text x="${f1(px + 10)}" y="${f1(L.top - fs * 0.62)}" font-size="${fs}" fill="var(--human-ink)" class="stage">${o.short ? "" : "Stage "}${s.n}</text>`);
    }
    if (o.marks) for (const m of data.texts) {
      if (m.t > now) break;
      if (!L.inside(m.t)) continue;
      const px = x(m.t), py = y(seat[m.from]), r = o.mark ?? Math.max(6, laneH * 0.12);
      if (m.kind === "block") out.push(`<rect x="${f1(px - r)}" y="${f1(py - r)}" width="${f1(r * 2)}" height="${f1(r * 2)}" fill="var(--block)" stroke="var(--ground)" stroke-width="2.5"/>`);
      else if (m.kind === "accept") out.push(`<path d="M${f1(px)} ${f1(py - r * 1.25)}l${f1(r * 1.25)} ${f1(r * 1.25)}l${f1(-r * 1.25)} ${f1(r * 1.25)}l${f1(-r * 1.25)} ${f1(-r * 1.25)}z" fill="var(--pass)" stroke="var(--ground)" stroke-width="2.5"/>`);
      else if (m.kind === "pass") out.push(`<circle cx="${f1(px)}" cy="${f1(py)}" r="${f1(r)}" fill="var(--pass)" stroke="var(--ground)" stroke-width="2.5"/>`);
    }
    if (o.head && now < data.seconds) out.push(`<path d="M${f1(x(now))} ${f1(L.top - fs * 0.5)}V${f1(L.h - L.bottom)}" stroke="var(--ink)" stroke-width="2"/>`);
    out.push("</svg>");
    return out.join("");
  }

  root.Floor = { svg, layout, stages, esc };
})(typeof window === "undefined" ? globalThis : window);
