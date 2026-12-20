// Scout's schematic uses slot identities. It never projects camera points or commands a motor.
(() => {
  const names = ["blue", "red", "black"];
  const hues = {
    blue: ["#163c93", "#2876ec", "#75beff"],
    red: ["#982723", "#ed4643", "#ff9b80"],
    black: ["#03070d", "#151c2a", "#77869a"],
  };
  const previous = new WeakMap();
  const metal = "#192b39",
    frost = "#f5f5eb",
    amber = "#ff8a43";
  const colors = Object.keys(hues);
  const point = (p) => Array.isArray(p) && p.length >= 2 && p.every(Number.isFinite);
  const same = (p, q) => point(p) && point(q) && Math.hypot(p[0] - q[0], p[1] - q[1]) < 6;
  const rect = (x, y, w, h, r, f, s = "none", sw = 1) =>
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${f}" stroke="${s}" stroke-width="${sw}"/>`;
  const circle = (x, y, r, f, s = "none", sw = 1) =>
    `<circle cx="${x}" cy="${y}" r="${r}" fill="${f}" stroke="${s}" stroke-width="${sw}"/>`;
  const path = (d, f = "none", s = "none", w = 1) =>
    `<path d="${d}" fill="${f}" stroke="${s}" stroke-width="${w}"/>`;
  const group = (x, y, html, transform = "") =>
    `<g transform="translate(${x} ${y}) ${transform}">${html}</g>`;
  const label = (x, y, t) =>
    `<text x="${x}" y="${y}" text-anchor="middle" fill="#b5ceda" font-family="'IBM Plex Mono', ui-monospace, monospace" font-size="17" font-weight="500" letter-spacing="2.1">${t}</text>`;
  const repeat = (n, fn) => Array.from({ length: n }, (_, i) => fn(i)).join("");
  const deck = "matrix(1 .17 -.68 .62 0 0)";

  function pen(name) {
    if (!colors.includes(name)) return "";
    const [dark, mid, light] = hues[name];
    // Axis runs up and down the tray. Cap, chrome clip, shaft and exposed writing tip.
    return `<g>
      ${rect(-8, -69, 21, 147, 8, "#15213155")}
      ${path("M-6 63 L-2 80 Q0 85 2 80 L6 63Z", "#bfcbd0", "#425460", 1.3)}
      ${path("M-2 78 L0 85 L2 78Z", dark)}
      ${rect(-8, -57, 16, 125, 5, "url(#st-" + name + ")", dark, 1.4)}
      ${rect(-8, 39, 16, 27, 4, mid)}
      ${repeat(5, (i) => path("M-7 " + (43 + i * 4) + "h14", "none", dark, 1.2))}
      ${rect(-9, -72, 18, 48, 6, "url(#st-" + name + ")", dark, 1.5)}
      ${rect(-9, -31, 18, 5, 1, "#ced9dc", "#60727e")}
      ${rect(-10, -65, 4, 31, 2, "#f0f3ef", "#82939b")}
      ${rect(-5, -21, 2, 52, 1, light)}
      ${rect(-5, -74, 10, 3, 1, light)}
    </g>`;
  }
  function item(name) {
    if (colors.includes(name)) return pen(name);
    if (name === "@eraser" || name === "@sponge") {
      return (
        rect(-19, -31, 39, 70, 8, "#11202c88") +
        rect(-21, -38, 40, 70, 7, name === "@eraser" ? "#f68996" : "#ffc850", frost, 1.5)
      );
    }
    return "";
  }

  function pad(x, y, text, name) {
    const line = name ? "#6cdfbc" : "#688697";
    return (
      group(
        x,
        y,
        rect(-96, -40, 192, 80, 14, "#1d3342") +
          `<rect x="-96" y="-40" width="192" height="80" rx="14" stroke="${line}" stroke-width="2" stroke-dasharray="7 6" fill="none"/>` +
          path(
            "M-96-21v-4q0-15 15-15h15M66-40h15q15 0 15 15v4M96 21v4q0 15-15 15h-15M-66 40h-15q-15 0-15-15v-4",
            "none",
            line,
            3,
          ) +
          (name
            ? group(0, -5, item(name), "rotate(90)")
            : path("M-10 0h20 M0-10v20", "none", line, 2)),
        deck,
      ) + label(x, y + 68, text)
    );
  }

  function tray(slots, targets) {
    let wells = "";
    for (let i = 0; i < 3; i++) {
      const x = 43 + i * 66;
      wells += rect(x - 28, 9, 56, 180, 12, "#7f94a3", "#f9fbf7", 2);
      wells += rect(x - 26, 16, 52, 171, 10, "#c2cfd5");
      wells += rect(x - 12, 22, 24, 160, 12, "#abbcc5");
      wells += group(x, 99, item(slots[i]));
      if (hues[targets[i]]) wells += rect(x - 12, 190, 24, 6, 3, hues[targets[i]][1]);
    }
    return group(
      407,
      224,
      rect(9, 13, 218, 198, 17, "#647b8d", "#0e1d26", 2) +
        rect(6, 9, 218, 198, 17, "#93a8b4") +
        rect(0, 0, 218, 198, 17, "url(#st-ceramic)", frost, 2) +
        wells,
      deck,
    );
  }

  function box(open, inside) {
    const wall =
      path("M627 230l156 27v48l-156-27Z", "#536e7f", "#142330", 2) +
      path("M783 257l137-125v48L783 305Z", "#354c5e", "#142330", 2);
    let lid = group(
      764,
      104,
      rect(0, 0, 156, 201, 12, "#435d70", "#a2b4c0", 3) +
        rect(9, 9, 138, 183, 8, "#1b3244", "#142230", 2) +
        rect(16, 18, 124, 166, 5, "#91a6af") +
        repeat(4, (i) => rect(25 + i * 31, 23, 8, 156, 3, "#8196a3")) +
        group(77, 99, item(inside)),
      deck,
    );
    if (!open) {
      lid += group(
        764,
        90,
        rect(8, 13, 156, 201, 11, "#bc552e") +
          rect(0, 0, 156, 201, 10, "url(#st-orange)", "#ffd09b", 2) +
          rect(9, 10, 138, 182, 7, "none", "#ea713b", 2) +
          repeat(3, (i) => rect(34, 29 + i * 9, 88, 4, 2, "#f58b4c")) +
          repeat(3, (i) => rect(34, 145 + i * 9, 88, 4, 2, "#ef733b")) +
          rect(36, 95, 94, 24, 9, "#aa4e29"),
        deck,
      );
      lid +=
        path("M730 156v-15q0-12 13-10l61 11q8 2 8 10v15", "none", "#172737", 13) +
        path("M729 148v-9q0-12 12-10l62 11", "none", "#596c74", 3);
    }
    return (
      wall +
      lid +
      path("M678 239v17l27 5v-18Z", "#1f3445", "#bbccd3", 1.4) +
      path("M684 251l14 3", "none", "#819ba9", 3)
    );
  }

  function link(x, y, angle, length, mark) {
    // Separate back plate and cover create the housing rim around each motor.
    return group(
      x,
      y,
      rect(4, -32, length, 60, 26, "#576c7c", "#132536", 2) +
        rect(0, -23, length, 49, 19, "url(#st-shell)", "#fffdf2", 1.8) +
        rect(15, -14, length - 33, 31, 11, "#d9e1e0", "#93a6ae", 1.3) +
        rect(20, -13, length - 42, 25, 10, "#efefe5") +
        repeat(3, (i) => rect(33 + i * 8, -7, 4, 14, 1.8, "#536673")) +
        rect(length - 44, -6, 15, 12, 3, mark ? amber : "#8498a3") +
        path("M12 21h" + (length - 23), "none", "#83939d", 2),
      "rotate(" + angle + ")",
    );
  }
  function joint(x, y, scale = 1) {
    return group(
      x,
      y,
      circle(5, -5, 39, "#1c3240") +
        circle(0, 0, 38, "url(#st-ceramic)", frost, 1.5) +
        circle(0, 0, 29, metal, "#768990", 2.5) +
        circle(0, 0, 22, "#233c4c", "#4a5e6c", 1.8) +
        circle(0, 0, 14, "#132737", amber, 3) +
        circle(0, 0, 6, "#778997") +
        repeat(6, (i) => group(0, 0, circle(0, -32.7, 1.9, "#344855"), "rotate(" + i * 60 + ")")),
      "scale(" + scale + ")",
    );
  }
  function arm(held) {
    const delta = held ? 8 : 0;
    const fingers = [-1, 1]
      .map((sign) =>
        group(
          sign * (19 - delta),
          0,
          path("M-7 0h15v12L1 26v14H-8V23l6-12Z", "#b2c2c8", "#152637", 1.5) +
            path("M-8 26H1v15h-9z", metal, "#8fa6ad", 1.2) +
            circle(0, 5, 3, "#122532"),
          "scale(" + sign + " 1)",
        ),
      )
      .join("");
    const base = `
      <ellipse cx="167" cy="313" rx="98" ry="26" fill="#071420" opacity=".6"/>
      ${group(
        119,
        248,
        rect(6, 8, 155, 100, 17, "#597584") +
          rect(0, 0, 155, 100, 18, "url(#st-ceramic)", frost, 1.7) +
          repeat(4, (i) => circle(16 + 121 * (i % 2), 15 + 70 * Math.floor(i / 2), 5, metal)),
        deck,
      )}
      ${path("M99 263v24c0 38 126 38 126 0v-24Z", "url(#st-hub)")}
      <ellipse cx="162" cy="262" rx="63" ry="26" fill="#e9eeeb" stroke="#fffcf2" stroke-width="2"/>
      ${path("M110 255v14c0 26 102 26 102 0v-14Z", metal)}
      ${path("M117 251v12c0 22 90 22 90 0v-12Z", amber)}
      ${rect(117, 199, 89, 66, 16, "url(#st-hub)", "#f3f6ed", 2)}
      ${rect(132, 250, 29, 5, 2, "#425868")}${circle(138, 252, 2, "#75ffdb")}
    `;
    return (
      base +
      path("M167 215C144 177 198 69 236 52C284 19 420 58 452 100", "none", "#08141f", 9) +
      path("M165 211C145 177 199 70 237 52C284 18 420 58 452 100", "none", "#506a78", 2) +
      link(156, 210, -56, 172, true) +
      link(253, 67, 13, 191, false) +
      joint(156, 211, 1.08) +
      joint(253, 67) +
      group(
        439,
        133,
        rect(-26, -32, 51, 57, 10, "url(#st-hub)", "#aab8b9", 2) +
          rect(-23, 15, 45, 16, 4, metal) +
          rect(-21, 22, 42, 6, 2, amber) +
          rect(-30, 30, 59, 19, 5, "url(#st-shell)", "#8ca0a9", 2) +
          rect(18, -10, 27, 33, 4, metal, "#7b929f", 1.4) +
          circle(32, 7, 9, "#071722", "#91aab4", 2) +
          circle(34, 4, 3, "#64b5eb") +
          (held ? group(0, 75, item(held), "rotate(48) scale(.95 .75)") : "") +
          group(0, 42, fingers),
      ) +
      joint(439, 110, 0.79)
    );
  }
  window.drawTable = (element, scene = {}) => {
    const pens = scene.pens || {};
    const targets = names.map(
      (n, i) => Object.keys(scene.layout || {}).find((c) => same(scene.layout[c], [0, i * 60])) || n,
    );
    const at = (p) => Object.keys(pens).find((n) => n !== scene.held && same(pens[n], p));
    const slots = names.map((n, i) => at(scene.layout?.[targets[i]] || [0, i * 60]));
    const delivery = at([0, 240]) || scene.out;
    const buffer = at([0, 180]);
    const inBox = at([200, 180]);
    const key = JSON.stringify([
      slots,
      targets,
      scene.box,
      scene.held,
      delivery,
      buffer,
      inBox,
      at([160, 0]),
      at([160, 80]),
    ]);
    if (previous.get(element) === key && element.firstElementChild) return;
    previous.set(element, key);
    const defs = [
      ["ceramic", "#fbfaf1", "#c1cdd5", "#8ca2b1"],
      ["shell", "#fffff5", "#e4eae6", "#b2c1c9"],
      ["hub", "#8ea4b1", "#f5f5ec", "#93a8b4"],
      ["orange", "#ffbf77", "#ff914f", "#dc6537"],
      ...names.map((n) => [n, hues[n][1], hues[n][2], hues[n][0]]),
    ]
      .map(
        ([n, a, b, c]) =>
          `<linearGradient id="st-${n}" x2="${n === "shell" ? "0%" : "100%"}" y2="${["ceramic", "orange", "shell"].includes(n) ? "100%" : "0%"}">
        <stop stop-color="${a}"/><stop offset=".35" stop-color="${b}"/><stop offset="1" stop-color="${c}"/>
      </linearGradient>`,
      )
      .join("");
    const desc = [
      "Pen tray",
      slots.map((c, i) => i + 1 + " " + (c || "empty")).join(", "),
      "Toolbox " + (scene.box === "open" ? "open" : scene.box === "absent" ? "absent" : "closed"),
      scene.held && "Holding " + scene.held,
      delivery && "Delivered " + delivery,
      buffer && "Buffer " + buffer,
    ]
      .filter(Boolean)
      .join(". ");
    let toolbox =
      group(10, -4, box(scene.box === "open", inBox)) +
      label(792, 50, scene.box === "open" ? "BOX OPEN" : "TOOLBOX") +
      path("M792 61V" + (scene.box === "open" ? 104 : 90), "none", "#9cb7c4", 1.3) +
      circle(792, scene.box === "open" ? 104 : 90, 3, frost);
    if (scene.box === "absent") {
      toolbox =
        label(770, 87, "SUPPLY") +
        group(
          760,
          184,
          rect(-101, -89, 202, 178, 14, "#243d4d", "#587586", 2) +
            group(-43, 0, item(at([160, 0]))) +
            group(43, 0, item(at([160, 80]))),
          deck,
        );
    }
    element.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 480" style="display:block;width:100%;height:auto" role="img" stroke-linejoin="round" stroke-linecap="round">
      <title>Scout · schematic table</title>
      <defs>
        ${defs}
        <radialGradient id="st-bg" cx="52%" cy="50%" r="67%">
          <stop stop-color="#203b4c"/><stop offset="1" stop-color="#101f2e"/>
        </radialGradient>
        <pattern id="st-grid" width="47" height="47" patternUnits="userSpaceOnUse" patternTransform="matrix(1 .17 -.68 .62 0 0)">
          <path d="M47 0H0V47" fill="none" stroke="#7499ad" stroke-width="1.3" opacity=".25"/>
          <circle r="1.7" fill="#587e90" opacity=".4"/>
        </pattern>
      </defs>
      ${rect(0, 0, 960, 480, 0, "url(#st-bg)")}${rect(0, 0, 960, 480, 0, "url(#st-grid)")}
      <g fill="#030f1b" opacity=".45">
        <ellipse cx="269" cy="283" rx="201" ry="53" transform="rotate(-13 269 283)"/>
        <ellipse cx="477" cy="334" rx="163" ry="52" transform="rotate(-6 477 334)"/>
        <ellipse cx="753" cy="262" rx="148" ry="54" transform="rotate(-13 753 262)"/>
      </g>
      ${toolbox}${tray(slots, targets)}
      ${pad(155, 383, "BUFFER", buffer)}
      ${pad(783, 383, "OUTPUT", delivery)}
      ${label(430, 435, "TRAY")}
      ${path("M430 411v-32", "none", "#9cb7c4", 1.3)}${circle(430, 379, 3, frost)}
      ${arm(scene.held)}
    </svg>`;
    element.firstElementChild.setAttribute("aria-label", desc);
  };
})();
