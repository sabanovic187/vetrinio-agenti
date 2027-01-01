// Chuck Goes First - 2D vektorski animacijski engine.
// Epizoda je JSON (window.EP): scena, kamera, likovi s ključnim kadrovima, brojevi, titlovi.
// window.seek(t) iscrta tačan kadar za vrijeme t (determinističko, za render kadar po kadar).

const W = 1080, H = 1920;
const C = {
  sky1: "#8fd0ec", sky2: "#cfeaf2", brick: "#d9725e", brickDark: "#c2604d", trim: "#fbe9cf",
  navy: "#2c2f5a", road: "#4e5478", walk: "#eadcc4", teal: "#2fb3a0", tealDark: "#238a7c",
  hoodie: "#f0623f", hoodieDark: "#d9502f", skin: "#f7c79b", hair: "#4a2c52", pants: "#3a4a8f",
  shoe: "#ffffff", sole: "#f0623f", dog: "#b9682f", dogDark: "#8f4d1f", yellow: "#ffd23f",
  win1: "#ffd77a", win2: "#ffb6a0", win3: "#7fd8cf", city: "#a9cfe0"
};
const lerp = (a, b, k) => a + (b - a) * k;
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const ease = k => k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
const easeOut = k => 1 - Math.pow(1 - k, 3);
const easeIn = k => k * k * k;
const EASE = { linear: k => k, inout: ease, out: easeOut, in: easeIn };

// vrijednost traga (niz {t, ...}) u vremenu t, s interpolacijom brojeva
function track(keys, t) {
  if (!keys || !keys.length) return {};
  if (t <= keys[0].t) return keys[0];
  for (let i = 0; i < keys.length - 1; i++) {
    const a = keys[i], b = keys[i + 1];
    if (t >= a.t && t <= b.t) {
      const k = (EASE[b.ease || "inout"])(clamp((t - a.t) / Math.max(1e-6, b.t - a.t)));
      const out = {};
      for (const key in b) {
        if (key === "t" || key === "ease") continue;
        out[key] = (typeof b[key] === "number" && typeof a[key] === "number") ? lerp(a[key], b[key], k) : (k < 0.5 ? a[key] : b[key]);
      }
      for (const key in a) if (!(key in out)) out[key] = a[key];
      return out;
    }
  }
  return keys[keys.length - 1];
}

const svg = (tag, attrs, inner = "") => `<${tag} ${Object.entries(attrs).map(([k, v]) => `${k}="${v}"`).join(" ")}>${inner}</${tag}>`;

// ---------------- likovi ----------------
function chuck(p) {
  // p: armL, armR (stepeni), legs (0..1 raširenost), mouth, eyes, cup, look (-1..1), squash
  const aL = p.armL ?? 20, aR = p.armR ?? -20, legs = p.legs ?? 0, look = (p.look ?? 0) * 7;
  const mouth = {
    o: svg("ellipse", { cx: 0, cy: -232, rx: 13, ry: 17, fill: "#8c1d2a" }),
    smile: `<path d="M-26,-242 Q0,-205 26,-242 Q0,-225 -26,-242Z" fill="#8c1d2a"/>`,
    grin: `<path d="M-34,-246 Q0,-196 34,-246 Z" fill="#8c1d2a"/><path d="M-26,-242 L26,-242 L22,-236 L-22,-236Z" fill="#fff"/>`,
    flat: `<path d="M-18,-232 L18,-232" stroke="#5a2430" stroke-width="7" stroke-linecap="round"/>`,
    scream: svg("ellipse", { cx: 0, cy: -228, rx: 20, ry: 28, fill: "#8c1d2a" }),
    gulp: `<path d="M-20,-228 Q0,-240 20,-228" stroke="#5a2430" stroke-width="7" fill="none" stroke-linecap="round"/>`
  }[p.mouth || "smile"];
  const eyeR = p.eyes === "wide" ? 27 : 22, pup = p.eyes === "wide" ? 9 : 10;
  const eyes = p.eyes === "closed"
    ? `<path d="M-52,-300 q16,12 32,0 M20,-300 q16,12 32,0" stroke="${C.navy}" stroke-width="7" fill="none" stroke-linecap="round"/>`
    : `<circle cx="-36" cy="-300" r="${eyeR}" fill="#fff"/><circle cx="36" cy="-300" r="${eyeR}" fill="#fff"/>
       <circle cx="${-36 + look}" cy="${-298 + (p.eyesDown ? 9 : 0)}" r="${pup}" fill="${C.navy}"/>
       <circle cx="${36 + look}" cy="${-298 + (p.eyesDown ? 9 : 0)}" r="${pup}" fill="${C.navy}"/>`;
  const hair = `<path d="M-92,-330 L-100,-410 L-72,-362 L-66,-440 L-40,-370 L-22,-455 L-4,-372 L16,-452 L30,-370 L56,-440 L60,-362 L92,-412 L88,-330 Q0,-380 -92,-330Z" fill="${C.hair}"/>`;
  const cupAt = (ang) => p.cup === false ? "" : `<g transform="translate(0,100) rotate(${-ang + (p.cupRot ?? 0)}) translate(8,-10)"><path d="M-20,-52 L20,-52 L15,8 L-15,8Z" fill="#fff"/><rect x="-19" y="-34" width="38" height="14" fill="${C.teal}"/><ellipse cx="0" cy="-54" rx="21" ry="7" fill="#6b3b1f"/></g>`;
  const arm = (side, ang) => `<g transform="translate(${side * 62},-130) rotate(${ang})"><rect x="-17" y="-8" width="34" height="100" rx="17" fill="${C.hoodie}"/><circle cx="0" cy="98" r="19" fill="${C.skin}"/>${side > 0 ? cupAt(ang) : ""}</g>`;
  const legX = 24 + legs * 26;
  return `<g>
    <ellipse cx="0" cy="8" rx="${90 * (p.shadow ?? 1)}" ry="14" fill="rgba(0,0,0,${0.18 * (p.shadow ?? 1)})"/>
    <g transform="rotate(${-legs * 10},-${legX},-70)"><rect x="${-legX - 18}" y="-80" width="36" height="84" rx="12" fill="${C.pants}"/><path d="M${-legX - 26},0 h50 q6,0 6,10 v6 h-60 v-6 q0,-10 4,-10Z" fill="${C.shoe}"/><rect x="${-legX - 26}" y="12" width="56" height="8" rx="4" fill="${C.sole}"/></g>
    <g transform="rotate(${legs * 10},${legX},-70)"><rect x="${legX - 18}" y="-80" width="36" height="84" rx="12" fill="${C.pants}"/><path d="M${legX - 26},0 h50 q6,0 6,10 v6 h-60 v-6 q0,-10 4,-10Z" fill="${C.shoe}"/><rect x="${legX - 26}" y="12" width="56" height="8" rx="4" fill="${C.sole}"/></g>
    ${arm(-1, aL)}
    <path d="M-66,-160 Q-70,-70 -60,-66 L60,-66 Q70,-70 66,-160 Q0,-190 -66,-160Z" fill="${C.hoodie}"/>
    <rect x="-34" y="-118" width="68" height="34" rx="10" fill="${C.hoodieDark}"/>
    <path d="M-14,-168 q-6,14 -4,22 M14,-168 q6,14 4,22" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round"/>
    ${arm(1, aR)}
    <rect x="-16" y="-196" width="32" height="30" fill="${C.skin}"/>
    <circle cx="-90" cy="-286" r="16" fill="${C.skin}"/><circle cx="90" cy="-286" r="16" fill="${C.skin}"/>
    <circle cx="0" cy="-290" r="92" fill="${C.skin}"/>
    ${hair}${eyes}
    <ellipse cx="0" cy="-262" rx="9" ry="7" fill="#e8a77f"/>
    ${mouth}
  </g>`;
}

function dog(p) {
  const wag = p.wag ?? 0, legSwing = p.legs ?? 0;
  const leg = (x, s) => `<g transform="translate(${x},-18) rotate(${s})"><rect x="-8" y="0" width="16" height="34" rx="7" fill="${C.dogDark}"/></g>`;
  return `<g>
    <ellipse cx="0" cy="14" rx="${70 * (p.shadow ?? 1)}" ry="9" fill="rgba(0,0,0,${0.15 * (p.shadow ?? 1)})"/>
    ${leg(-42, legSwing)}${leg(42, -legSwing)}
    <g transform="translate(-74,-44) rotate(${-30 + wag})"><path d="M0,0 Q-30,-10 -46,-34" stroke="${C.dog}" stroke-width="10" fill="none" stroke-linecap="round"/></g>
    <rect x="-78" y="-64" width="150" height="50" rx="25" fill="${C.dog}"/>
    ${leg(-30, -legSwing)}${leg(50, legSwing)}
    <rect x="52" y="-66" width="14" height="40" rx="4" fill="${C.teal}"/>
    <g transform="translate(92,-78)">
      <ellipse cx="0" cy="0" rx="36" ry="28" fill="${C.dog}"/>
      <ellipse cx="34" cy="8" rx="22" ry="15" fill="${C.dog}"/><circle cx="54" cy="6" r="7" fill="${C.navy}"/>
      <path d="M-18,-16 Q-34,10 -22,34 Q-6,18 -6,-12Z" fill="${C.dogDark}"/>
      <circle cx="12" cy="-6" r="9" fill="#fff"/><circle cx="${14 + (p.look ?? 0) * 3}" cy="-6" r="4.5" fill="${C.navy}"/>
    </g>
  </g>`;
}

function neighbor(kind) {
  const face = (hair, shirt, extra = "") => `<circle cx="0" cy="-10" r="48" fill="${C.skin}"/>${hair}
    <circle cx="-17" cy="-12" r="13" fill="#fff"/><circle cx="17" cy="-12" r="13" fill="#fff"/><circle cx="-17" cy="-10" r="6" fill="${C.navy}"/><circle cx="17" cy="-10" r="6" fill="${C.navy}"/>
    <path d="M-44,90 Q-44,40 0,40 Q44,40 44,90Z" fill="${shirt}"/>${extra}`;
  return {
    granny: face(`<ellipse cx="0" cy="-52" rx="46" ry="22" fill="#e9e9f0"/><circle cx="-30" cy="-46" r="16" fill="#e9e9f0"/><circle cx="30" cy="-46" r="16" fill="#e9e9f0"/>`, "#8f5fb0", `<ellipse cx="0" cy="18" rx="7" ry="9" fill="#8c1d2a"/>`),
    chef: face(`<rect x="-40" y="-66" width="80" height="26" rx="12" fill="${C.navy}"/>`, "#2f4a8f", `<path d="M-14,16 h28" stroke="#5a2430" stroke-width="6"/><rect x="52" y="10" width="40" height="30" fill="#e04a3a"/><path d="M60,10 q-6,-50 4,-80 M72,10 q-6,-50 4,-80 M84,10 q-6,-50 4,-80" stroke="#f3e4c0" stroke-width="5" fill="none"/>`),
    kid: face(`<path d="M-46,-24 Q-40,-70 0,-66 Q40,-70 46,-24 Q0,-54 -46,-24Z" fill="#f2c94c"/>`, "#f0623f", `<path d="M-16,12 Q0,26 16,12" stroke="#5a2430" stroke-width="6" fill="none"/><rect x="40" y="-30" width="22" height="70" rx="11" fill="#f0623f" transform="rotate(-20 50 40)"/>`),
    cat: `<g><path d="M-44,-20 L-36,-64 L-12,-40Z M44,-20 L36,-64 L12,-40Z" fill="#f4a24a"/><circle cx="0" cy="-6" r="48" fill="#f4a24a"/>
      <circle cx="-16" cy="-10" r="12" fill="#fff"/><circle cx="16" cy="-10" r="12" fill="#fff"/><circle cx="-16" cy="-8" r="6" fill="${C.navy}"/><circle cx="16" cy="-8" r="6" fill="${C.navy}"/>
      <path d="M-8,14 q8,8 16,0 M-30,8 h-34 M30,8 h34 M-30,16 l-30,8 M30,16 l30,8" stroke="#fff" stroke-width="3" fill="none"/></g>`
  }[kind] || "";
}

// ---------------- scena: ulica i zgrada ----------------
function building(ep, t) {
  const b = ep.building, floors = b.floors || 6, fh = 520, x0 = b.x ?? 560, gy = ep.groundY;
  let out = `<rect x="${x0}" y="${gy - 300 - floors * fh - 40}" width="${W - x0 + 40}" height="${floors * fh + 340}" fill="${C.brick}"/>
    <rect x="${x0}" y="${gy - 300 - floors * fh - 40}" width="26" height="${floors * fh + 340}" fill="${C.brickDark}"/>`;
  for (let i = 0; i < 60; i++) { const bx = x0 + 60 + (i * 97) % (W - x0 - 80), by = gy - 320 - ((i * 211) % (floors * fh)); out += `<rect x="${bx}" y="${by}" width="34" height="12" rx="3" fill="${C.brickDark}" opacity=".55"/>`; }
  // prizemlje: radnja s tendom
  out += `<rect x="${x0 + 40}" y="${gy - 290}" width="${W - x0}" height="290" fill="${C.trim}"/>`;
  for (let i = 0; i < 9; i++) out += `<path d="M${x0 + 40 + i * 60},${gy - 300} h60 v40 q-30,22 -60,0Z" fill="${i % 2 ? "#fff" : "#f0623f"}"/>`;
  out += `<rect x="${x0 + 80}" y="${gy - 220}" width="170" height="150" fill="${C.win3}"/><rect x="${x0 + 300}" y="${gy - 240}" width="110" height="240" fill="${C.navy}"/>`;
  const gravOff = ep.gravity ? (t >= ep.gravity.off && t < ep.gravity.on) : false;
  (b.windows || []).forEach((w, i) => {
    const fy = gy - 300 - (i + 1) * fh + 60, wx = x0 + 150, ww = 320, wh = 360;
    const bob = gravOff && w.float ? Math.sin((t - ep.gravity.off) * 2.2) * 16 - (t - ep.gravity.off) * 20 : 0;
    const flip = gravOff && w.float ? 180 * clamp((t - ep.gravity.off) / 1.5) : 0;
    out += `<rect x="${x0 + 120}" y="${fy + wh + 10}" width="${W - x0}" height="16" fill="${C.trim}"/>
      <rect x="${wx - 14}" y="${fy - 14}" width="${ww + 28}" height="${wh + 28}" rx="8" fill="${C.trim}"/>
      <rect x="${wx}" y="${fy}" width="${ww}" height="${wh}" fill="${[C.win1, C.win2, C.win3][i % 3]}"/>
      <svg x="${wx}" y="${fy}" width="${ww}" height="${wh}"><g transform="translate(${ww / 2},${wh - 110 + bob}) rotate(${flip}) scale(1.35)">${neighbor(w.who)}</g></svg>
      <rect x="${wx - 24}" y="${fy + wh}" width="${ww + 48}" height="20" rx="6" fill="${C.trim}"/>
      <circle cx="${x0 + 80}" cy="${fy + wh / 2}" r="30" fill="${C.trim}"/><text x="${x0 + 80}" y="${fy + wh / 2 + 13}" font-family="MontEB" font-size="36" fill="${C.navy}" text-anchor="middle">${i + 1}</text>`;
  });
  if (b.sign) {
    const sy = gy - 300 - floors * fh - 40;
    out += `<rect x="${x0 + 90}" y="${sy - 40}" width="10" height="60" fill="${C.navy}"/><rect x="${x0 + 360}" y="${sy - 40}" width="10" height="60" fill="${C.navy}"/>
      <rect x="${x0 + 40}" y="${sy - 230}" width="380" height="200" rx="14" fill="${C.yellow}" stroke="${C.navy}" stroke-width="10"/>
      <text x="${x0 + 230}" y="${sy - 142}" font-family="MontBlack" font-size="70" fill="#e5483a" text-anchor="middle">CHUCK</text>
      <text x="${x0 + 230}" y="${sy - 74}" font-family="MontBlack" font-size="50" fill="${C.navy}" text-anchor="middle">GOES FIRST</text>`;
  }
  return out;
}

function street(ep) {
  const gy = ep.groundY;
  let dashes = "";
  for (let x = -40; x < W; x += 170) dashes += `<rect x="${x}" y="${gy + 250}" width="90" height="16" rx="8" fill="#e9e9f5"/>`;
  return `<rect x="-20" y="${gy - 40}" width="${W + 40}" height="80" fill="${C.walk}"/><rect x="-20" y="${gy + 40}" width="${W + 40}" height="22" fill="#d6c7ad"/>
    <rect x="-20" y="${gy + 62}" width="${W + 40}" height="900" fill="${C.road}"/>${dashes}`;
}

function car(x, y) {
  return `<g transform="translate(${x},${y})"><rect x="-10" y="-120" width="330" height="90" rx="30" fill="${C.teal}"/><path d="M50,-120 Q70,-190 150,-190 L230,-190 Q280,-190 290,-120Z" fill="${C.teal}"/>
    <rect x="80" y="-176" width="80" height="50" rx="10" fill="#cdeff0"/><rect x="175" y="-176" width="90" height="50" rx="10" fill="#cdeff0"/>
    <rect x="-10" y="-58" width="330" height="26" fill="${C.tealDark}"/><circle cx="60" cy="-30" r="38" fill="${C.navy}"/><circle cx="60" cy="-30" r="16" fill="#c9cbe0"/><circle cx="250" cy="-30" r="38" fill="${C.navy}"/><circle cx="250" cy="-30" r="16" fill="#c9cbe0"/></g>`;
}

function skyline(camY) {
  const par = camY * 0.25;
  let s = "";
  [[20, 260], [110, 360], [210, 300], [300, 420], [420, 330]].forEach(([x, h], i) => { s += `<rect x="${x}" y="${1500 - h - par}" width="${80 + (i % 2) * 30}" height="${h + 600}" fill="${C.city}" opacity=".8"/>`; });
  return s;
}

function clouds(camY, t) {
  const par = camY * 0.5;
  return [[150, 300], [780, 180], [420, -400], [120, -900], [700, -1500], [300, -2100], [850, -2600]].map(([x, y], i) =>
    `<g transform="translate(${(x + t * 8 * (i % 2 ? 1 : -1)) % (W + 200)},${y - par})"><circle cx="0" cy="0" r="40" fill="#fff"/><circle cx="50" cy="-16" r="52" fill="#fff"/><circle cx="104" cy="0" r="40" fill="#fff"/><rect x="0" y="0" width="104" height="40" fill="#fff"/></g>`).join("");
}

// ---------------- tekst: brojevi i titlovi ----------------
function bigNumber(ep, t) {
  const n = (ep.numbers || []).find(n => t >= n.t0 && t < n.t1);
  if (!n) return "";
  const k = easeOut(clamp((t - n.t0) / 0.18)), s = 0.5 + 0.5 * k;
  const red = n.color === "red", len = String(n.text).length;
  const size = len <= 2 ? 200 : Math.max(96, Math.min(170, 1500 / len));
  return `<g transform="translate(70,270) scale(${s})"><text x="0" y="0" font-family="Archivo" font-size="${size}" text-anchor="start" fill="${red ? "#e5483a" : C.yellow}" stroke="${C.navy}" stroke-width="${size / 12}" paint-order="stroke" dominant-baseline="middle">${n.text}</text></g>`;
}

function caption(ep, t) {
  const c = (ep.captions || []).find(c => t >= c.t0 && t < c.t1);
  if (!c) return "";
  const k = easeOut(clamp((t - c.t0) / 0.1));
  return `<g transform="translate(${W / 2},${ep.captionY || 1570}) scale(${0.85 + 0.15 * k})"><text x="0" y="0" font-family="Archivo" font-size="${c.size || 72}" text-anchor="middle" fill="#fff" stroke="${C.navy}" stroke-width="14" paint-order="stroke">${c.text}</text></g>`;
}

// ---------------- dodatne scene ----------------
const GY = 1500;  // tlo u svim scenama (svjetski y)

function stars(camY, t, n = 90) {
  let s = "";
  for (let i = 0; i < n; i++) {
    const x = (i * 137.5) % W, y = ((i * 251) % 4200) - 2600 - camY * 0.3;
    const tw = 0.5 + 0.5 * Math.sin(t * 3 + i);
    s += `<circle cx="${x}" cy="${y}" r="${1.5 + (i % 3)}" fill="#fff" opacity="${0.4 + 0.6 * tw}"/>`;
  }
  return s;
}

const PLANETS = {
  earth: { c1: "#3d8bd9", c2: "#2b6cb0", land: "#5cb85c" }, moon: { c1: "#d8d8de", c2: "#b5b5c0", land: "#9d9daa" },
  mars: { c1: "#e07a4f", c2: "#c4573a", land: "#a8442c" }, jupiter: { c1: "#e6c08a", c2: "#c99a5c", land: "#b5733f" },
  sun: { c1: "#ffd23f", c2: "#ff9f1c", land: "#ff7b00" }
};

function spaceScene(ep, t, camY) {
  const o = ep.scene_options || {}, p = PLANETS[o.planet || "earth"] || PLANETS.earth;
  let s = `<rect x="-20" y="${-6000}" width="${W + 40}" height="${9000}" fill="#121633"/>` + stars(camY, t);
  if (o.far) s += `<circle cx="820" cy="${300 - camY * 0.1}" r="70" fill="${(PLANETS[o.far] || PLANETS.moon).c1}"/>`;
  // planet kao velika kugla na dnu (tlo = površina)
  s += `<circle cx="${W / 2}" cy="${GY + 2200}" r="2240" fill="${p.c2}"/><circle cx="${W / 2}" cy="${GY + 2210}" r="2200" fill="${p.c1}"/>`;
  for (let i = 0; i < 7; i++) s += `<ellipse cx="${(i * 173) % W}" cy="${GY + 90 + (i % 3) * 60}" rx="${90 + (i % 2) * 60}" ry="30" fill="${p.land}" opacity=".7"/>`;
  if (o.planet === "sun") s += `<circle cx="${W / 2}" cy="${GY + 2200}" r="2300" fill="none" stroke="#ffd23f" stroke-width="40" opacity=".35"/>`;
  return s;
}

function oceanScene(ep, t, camY) {
  let s = `<rect x="-20" y="${GY}" width="${W + 40}" height="4000" fill="#1f7fb8"/>
    <rect x="-20" y="${GY + 900}" width="${W + 40}" height="3000" fill="#175f91"/><rect x="-20" y="${GY + 2000}" width="${W + 40}" height="2000" fill="#0f3f66"/>`;
  let wave = `M-40,${GY}`;
  for (let x = -40; x <= W + 60; x += 60) wave += ` Q${x + 30},${GY - 18 + Math.sin(t * 2 + x * 0.02) * 6} ${x + 60},${GY}`;
  s += `<path d="${wave} L${W + 60},${GY + 60} L-40,${GY + 60}Z" fill="#2a95cf"/>`;
  for (let i = 0; i < 14; i++) s += `<path d="M${(i * 97 + t * 20) % W},${GY + 120 + (i * 83) % 700} q30,-16 60,0" stroke="#5db7e3" stroke-width="6" fill="none" opacity=".6"/>`;
  if ((ep.scene_options || {}).boat !== false) {
    s += `<g transform="translate(700,${GY + 10 + Math.sin(t * 2) * 6})"><path d="M-150,-20 L150,-20 L110,40 L-110,40Z" fill="#e5483a"/><rect x="-6" y="-220" width="12" height="200" fill="${C.navy}"/><path d="M6,-210 L120,-40 L6,-40Z" fill="#fff"/></g>`;
  }
  return s;
}

function parkScene(ep, t, camY) {
  let s = `<rect x="-20" y="${GY - 20}" width="${W + 40}" height="3000" fill="#7cc46a"/><rect x="-20" y="${GY - 20}" width="${W + 40}" height="30" fill="#6ab35a"/>`;
  s += `<rect x="780" y="${GY - 420}" width="60" height="420" fill="#8a5a3b"/><circle cx="810" cy="${GY - 480}" r="170" fill="#4fa85a"/><circle cx="700" cy="${GY - 420}" r="110" fill="#5cb85c"/><circle cx="920" cy="${GY - 410}" r="110" fill="#5cb85c"/>`;
  s += `<rect x="120" y="${GY - 110}" width="260" height="20" rx="8" fill="#b5733f"/><rect x="140" y="${GY - 90}" width="14" height="90" fill="#8a5a3b"/><rect x="346" y="${GY - 90}" width="14" height="90" fill="#8a5a3b"/>`;
  return s;
}

function signBoard(x, y) {
  return `<g transform="translate(${x},${y})"><rect x="-4" y="0" width="8" height="120" fill="${C.navy}"/><rect x="-190" y="-170" width="380" height="180" rx="14" fill="${C.yellow}" stroke="${C.navy}" stroke-width="10"/>
    <text x="0" y="-90" font-family="MontBlack" font-size="66" fill="#e5483a" text-anchor="middle">CHUCK</text><text x="0" y="-28" font-family="MontBlack" font-size="46" fill="${C.navy}" text-anchor="middle">GOES FIRST</text></g>`;
}

// ---------------- poze ----------------
const POSES = {
  idle: { armL: 15, armR: -25, legs: 0, mouth: "smile", eyes: "normal" },
  talk: { armL: 35, armR: -55, legs: 0.1, mouth: "grin", eyes: "normal" },
  grin: { armL: 20, armR: -30, legs: 0.1, mouth: "grin", eyes: "normal" },
  shocked: { armL: 40, armR: -40, legs: 0.2, mouth: "o", eyes: "wide" },
  scared: { armL: 150, armR: -150, legs: 0.4, mouth: "scream", eyes: "wide" },
  jump: { armL: 150, armR: -150, legs: 0.5, mouth: "grin", eyes: "normal" },
  float: { armL: 120, armR: -120, legs: 0.4, mouth: "smile", eyes: "normal", bob: 1 },
  flail: { armL: 120, armR: -120, legs: 0.5, mouth: "o", eyes: "wide", flail: 1, bob: 1 },
  freeze: { armL: 100, armR: -100, legs: 0.5, mouth: "gulp", eyes: "wide", eyesDown: true },
  lookdown: { armL: 30, armR: -30, legs: 0.2, mouth: "gulp", eyes: "wide", eyesDown: true },
  run: { armL: 60, armR: -60, legs: 0.6, mouth: "grin", eyes: "normal", run: 1 },
  wave: { armL: 15, armR: -160, legs: 0, mouth: "grin", eyes: "normal", wave: 1 },
  proud: { armL: -20, armR: 20, legs: 0.3, mouth: "grin", eyes: "closed" },
  dizzy: { armL: 60, armR: -70, legs: 0.3, mouth: "flat", eyes: "closed", bob: 1 }
};
const DOG_POSES = { sit: { legs: 0 }, run: { legs: 22, run: 1 }, float: { legs: 18, bob: 1 }, scared: { legs: 25, bob: 1 } };

// ---------------- priprema epizode ----------------
function prep(ep) {
  ep.groundY = GY;
  const fps = 30, n = Math.ceil(ep.duration * fps) + 2;
  const chuckA = ep.actors.find(a => a.type === "chuck");
  ep._cam = [];
  let cy = null;
  for (let i = 0; i < n; i++) {
    const t = i / fps, s = track(chuckA.track, t);
    const target = s.y < GY - 250 ? s.y - 1150 : (s.y > GY + 250 ? s.y - 900 : 0);
    cy = cy === null ? target : cy + (target - cy) * 0.08;
    ep._cam.push(cy);
  }
}

window.seek = function (t) {
  const ep = window.EP;
  if (!ep._cam) prep(ep);
  const camY = ep._cam[Math.min(ep._cam.length - 1, Math.round(t * 30))];
  const sh = (ep.shake || []).find(s => t >= s.t0 && t < s.t1);
  const shake = sh ? Math.sin(t * 70) * 14 : 0;
  const scene = ep.scene || "street";
  let bg = "", world = `<g transform="translate(${shake},${-camY})">`;
  if (scene === "space") world += spaceScene(ep, t, camY);
  else if (scene === "ocean") world += oceanScene(ep, t, camY);
  else if (scene === "park") world += parkScene(ep, t, camY);
  else { world += skyline(camY) + building(ep, t) + street(ep); (ep.props || []).forEach(p => { if (p.type === "car") world += car(p.x, p.y ?? GY - 10); }); }
  if (ep.sign) world += signBoard(ep.sign.x, ep.sign.y);
  // kafa iz šoljice kad nema gravitacije
  const chuckA = ep.actors.find(a => a.type === "chuck");
  if (ep.gravity && t > ep.gravity.off && ep.cup !== false) {
    const a = track(chuckA.track, t);
    for (let i = 0; i < 6; i++) {
      const tt = Math.min(t, ep.gravity.on) - ep.gravity.off - i * 0.35; if (tt < 0) continue;
      world += `<circle cx="${a.x + 90 + Math.sin(i * 2 + tt * 2) * 30 + tt * 14}" cy="${a.y - 120 - tt * 60 - i * 8}" r="${12 - i}" fill="#6b3b1f"/>`;
    }
  }
  for (const a of ep.actors) {
    const s = track(a.track, t);
    const base = a.type === "chuck" ? (POSES[s.pose] || POSES.idle) : (DOG_POSES[s.pose] || DOG_POSES.sit);
    const pose = Object.assign({}, base, s);
    const bob = base.bob ? Math.sin(t * 3 + (a.type === "dog" ? 1.3 : 0)) * 10 : 0;
    if (a.type === "chuck") {
      if (base.flail) { const f = Math.sin(t * 9); pose.armL = base.armL + f * 25; pose.armR = base.armR - f * 25; pose.legs = base.legs + Math.abs(f) * 0.4; }
      if (base.run) { const f = Math.sin(t * 14); pose.armL = 40 + f * 40; pose.armR = -40 + f * 40; pose.legs = Math.abs(f) * 0.9; }
      if (base.wave) pose.armR = -160 + Math.sin(t * 10) * 20;
      pose.shadow = clamp(1 - Math.abs(GY - s.y) / 200);
      pose.cup = ep.cup !== false;
    } else {
      pose.legs = (base.legs || 0) * Math.sin(t * 14); pose.wag = Math.sin(t * 12) * 20;
      pose.shadow = clamp(1 - Math.abs(GY + 30 - s.y) / 200);
    }
    if (a.type === "chuck" && (ep.scene === "space" || (ep.scene === "ocean" && s.y > GY + 60)) && ep.helmet !== false) pose.helmet = true;
    let body = a.type === "chuck" ? chuck(pose) : dog(pose);
    if (pose.helmet && a.type === "chuck") body += `<circle cx="0" cy="-290" r="128" fill="rgba(200,235,255,.25)" stroke="#fff" stroke-width="8"/><path d="M-60,-370 q20,-30 50,-34" stroke="#fff" stroke-width="10" fill="none" stroke-linecap="round" opacity=".8"/>`;
    const sc = (s.scale ?? 1) * (a.type === "chuck" ? 1.15 : 1.0);
    world += `<g transform="translate(${s.x},${s.y + bob}) rotate(${s.rot ?? 0}) scale(${(s.flip ? -1 : 1) * sc},${sc})">${body}</g>`;
    // mjehurići pod vodom
    if (ep.scene === "ocean" && s.y > GY + 60 && a.type === "chuck")
      for (let i = 0; i < 5; i++) { const k = ((t * 0.8 + i * 0.2) % 1); world += `<circle cx="${s.x + 40 + Math.sin(i + t * 3) * 20}" cy="${s.y - 380 - k * 500}" r="${8 + i * 2}" fill="none" stroke="#bfe6ff" stroke-width="4" opacity="${1 - k}"/>`; }
  }
  world += `</g>`;
  if (scene === "space") bg = `<rect width="${W}" height="${H}" fill="#121633"/>`;
  else bg = `<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${C.sky1}"/><stop offset="1" stop-color="${C.sky2}"/></linearGradient></defs><rect width="${W}" height="${H}" fill="url(#sky)"/>
    <circle cx="160" cy="${560 - camY * 0.2}" r="80" fill="#fbf1d2"/><g>${clouds(camY, t)}</g>`;
  const flash = (ep.flash || []).find(f => t >= f.t0 && t < f.t1);
  const fl = flash ? `<rect width="${W}" height="${H}" fill="#fff" opacity="${1 - (t - flash.t0) / (flash.t1 - flash.t0)}"/>` : "";
  document.getElementById("stage").innerHTML = bg + world + fl + bigNumber(ep, t) + caption(ep, t);
  return true;
};
window.__errors = [];
window.addEventListener("error", e => window.__errors.push(String(e.message)));
