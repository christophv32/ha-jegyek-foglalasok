/* Jegyek és foglalások – Lovelace card. Bundled with the integration, no resource setup needed. */
const PLATFORM = "jegyek_foglalasok";
const KIND = {
  repulo: ["mdi:airplane", "#2f6fed", "#6a4be0", "Repülő"], vonat: ["mdi:train", "#0f9d8a", "#0b6fa8", "Vonat"],
  busz: ["mdi:bus", "#f08a24", "#d9532c", "Busz"], hajo: ["mdi:ferry", "#1aa0c8", "#1f5fb0", "Hajó"],
  szallas: ["mdi:bed", "#b0508f", "#6b3fa0", "Szállás"], esemeny: ["mdi:drama-masks", "#e2476b", "#a62a7a", "Esemény"],
  etterem: ["mdi:silverware-fork-knife", "#c8782a", "#9c3f2e", "Étterem"], idopont: ["mdi:calendar-clock", "#3aa66a", "#1d7f7a", "Időpont"],
  auto: ["mdi:car", "#4d8f3a", "#2c6b52", "Autó"],
  egyeb: ["mdi:ticket-confirmation", "#6b63d8", "#4a3fa8", "Foglalás"],
};
const MONTHS = ["jan.", "febr.", "márc.", "ápr.", "máj.", "jún.", "júl.", "aug.", "szept.", "okt.", "nov.", "dec."];
const DAYS = ["vasárnap", "hétfő", "kedd", "szerda", "csütörtök", "péntek", "szombat"];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
// The clock on the ticket is the one at the place: it is read from the text, not converted.
const clock = (iso) => iso.slice(11, 16);
const day = (iso) => new Date(`${iso.slice(0, 10)}T12:00`);

class JegyekFoglalasokCard extends HTMLElement {
  static getStubConfig() { return {}; }

  static getConfigForm() {
    const labels = { title: "Cím", max: "Legfeljebb ennyi foglalás", hide_empty: "Elrejtés, ha nincs foglalás",
      design: "Megjelenés", types: "Csak ezek a típusok (üresen: mind)" };
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "design", selector: { select: { mode: "dropdown", options: [
          { value: "szines", label: "Színes" }, { value: "tema", label: "A felület témája szerint" }] } } },
        { name: "hide_empty", selector: { boolean: {} } },
        { name: "types", selector: { select: { multiple: true, mode: "dropdown", options: Object.entries(KIND).map(([value, k]) => ({ value, label: k[3] })) } } },
        { name: "max", selector: { number: { min: 1, max: 20, mode: "box" } } },
      ],
      computeLabel: (s) => labels[s.name],
    };
  }

  setConfig(config) {
    this._config = { title: "Jegyek és foglalások", max: 6, design: "szines", ...config };
    this._key = ""; if (this._hass) this.hass = this._hass;
  }
  getCardSize() { return 6; }
  connectedCallback() { this._timer = setInterval(() => { this._key = ""; if (this._hass) this.hass = this._hass; }, 60000); }
  disconnectedCallback() { clearInterval(this._timer); }

  set hass(hass) {
    this._hass = hass;
    const id = this._config.entity || Object.values(hass.entities || {})
      .find((e) => e.platform === PLATFORM && e.translation_key === "bookings")?.entity_id;
    const state = id && hass.states[id];
    const key = JSON.stringify([id, state?.last_updated, this._config]);
    if (key === this._key || this._adding) return; // do not redraw under the user's hands
    this._key = key;
    this._render(state);
  }

  _render(state) {
    const root = this.shadowRoot || this.attachShadow({ mode: "open" });
    const c = this._config;
    const items = (state?.attributes.foglalasok || []).filter((i) => (!c.types?.length || c.types.includes(i.tipus)));
    this.style.display = c.hide_empty && !items.length ? "none" : "";
    const open = new Set([...root.querySelectorAll(".code.open")].map((b) => b.dataset.id));
    const next = items[0];
    root.innerHTML = `<style>${CSS}</style><ha-card class="${esc(c.design)}">
      ${state ? `<button class="plus" title="Foglalás hozzáadása"><ha-icon icon="mdi:plus"></ha-icon></button>` : ""}
      ${next ? this._hero(next) : `<div class="hero none"><div class="t">${esc(c.title)}</div><div class="big">${state ? "Nincs közelgő foglalás" : "Nincs beállítva a Jegyek és foglalások"}</div></div>`}
      <form class="add" hidden></form><div class="list">${items.slice(0, c.max).map((i) => this._ticket(i, open.has(i.id))).join("")}
      ${items.length > c.max ? `<div class="more">és még ${items.length - c.max}</div>` : ""}</div></ha-card>`;
    root.querySelector(".plus")?.addEventListener("click", () => this._form(root));
    root.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", () => {
      // two taps: a ticket is easy to lose with one
      if (!b.classList.contains("sure")) { b.classList.add("sure"); b.title = "Biztos? Koppints még egyszer"; setTimeout(() => b.classList.remove("sure"), 3000); return; }
      b.disabled = true; this._hass.callService(PLATFORM, "torles", { id: b.dataset.del });
    }));
    root.querySelectorAll(".code").forEach((b) => b.addEventListener("click", () => b.classList.toggle("open")));
  }

  _form(root) {
    const form = root.querySelector(".add");
    if (this._adding) { this._adding = false; form.hidden = true; root.querySelector(".plus").classList.remove("on"); return; }
    this._adding = true; root.querySelector(".plus").classList.add("on"); form.hidden = false;
    const now = new Date(), today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
    form.innerHTML = `<label class="w">Mi ez?<input name="cim" required maxlength="120" placeholder="pl. Koncert, fogorvos, szállás neve"></label>
      <label>Típus<select name="tipus">${Object.entries(KIND).map(([v, k]) => `<option value="${v}"${v === "esemeny" ? " selected" : ""}>${k[3]}</option>`).join("")}</select></label>
      <label>Nap<input name="nap" type="date" required value="${today}"></label>
      <label>Kezdés <small>(üresen: egész nap)</small><input name="ora" type="time"></label>
      <label>Utolsó nap <small>(ha több napos)</small><input name="vege" type="date"></label>
      <label class="w">Helyszín<input name="hely" maxlength="200"></label>
      <label>Ülőhely<input name="ulohely" maxlength="80"></label><label>Foglalási kód<input name="kod" maxlength="40" autocomplete="off"></label>
      <div class="err w" hidden></div><div class="btns w"><button type="button" class="no">Mégse</button><button type="submit" class="ok">Hozzáadás</button></div>`;
    form.querySelector(".no").addEventListener("click", () => this._form(root));
    form.onsubmit = async (ev) => {
      ev.preventDefault();
      const v = Object.fromEntries(new FormData(form)), err = form.querySelector(".err");
      const data = { cim: v.cim.trim(), tipus: v.tipus, kezd: `${v.nap} ${v.ora || "00:00"}:00`, egesz_nap: !v.ora };
      if (v.vege && v.vege > v.nap) data.vege = `${v.vege} ${v.ora ? "12:00" : "23:59"}:00`;
      for (const k of ["hely", "ulohely", "kod"]) if (v[k].trim()) data[k] = v[k].trim();
      form.querySelector(".ok").disabled = true;
      try {
        await this._hass.callService(PLATFORM, "hozzaadas", data);
        this._adding = false; this._key = ""; this.hass = this._hass;
      } catch (e) { err.hidden = false; err.textContent = e?.message || "Nem sikerült a mentés."; form.querySelector(".ok").disabled = false; }
    };
    form.querySelector("input").focus();
  }

  _hero(i) {
    const [icon, a, b] = KIND[i.tipus] || KIND.egyeb;
    const [num, unit] = this._left(i);
    return `<div class="hero" style="--a:${a};--b:${b}"><ha-icon class="ghost" icon="${icon}"></ha-icon>
      <div class="t">${esc(this._config.title)}</div>
      <div class="cd">${num === "" ? "" : `<span class="num">${num}</span>`}<span class="unit">${unit}</span></div>
      <div class="big">${esc(i.cim)}</div><div class="s">${this._when(i)}${i.hely ? ` · ${esc(i.hely)}` : ""}</div></div>`;
  }

  _left(i) {
    const now = new Date(), start = new Date(i.kezd);
    if (start <= now) {
      return ["", i.tipus === "repulo" ? "Úton vagy" : "Most tart"];
    }
    const d = this._days(i.kezd), m = Math.round((start - now) / 60000);
    if (i.egesz_nap) return d === 0 ? ["", "Ma"] : d === 1 ? ["", "Holnap"] : [d, "nap múlva"];
    if (m < 60) return [m, "perc múlva"];
    if (m < 24 * 60) return [Math.floor(m / 60), `óra${m % 60 ? ` ${m % 60} perc` : ""} múlva`];
    return d === 1 ? ["", "Holnap"] : [d, "nap múlva"];
  }

  _days(iso) { const n = new Date(); n.setHours(12, 0, 0, 0); return Math.round((day(iso) - n) / 864e5); }
  _date(iso) { const d = day(iso), y = d.getFullYear() !== new Date().getFullYear(); return `${y ? `${d.getFullYear()}. ` : ""}${MONTHS[d.getMonth()]} ${d.getDate()}.`; }

  _when(i) {
    if (i.tipus === "szallas" && i.vege) return `${this._date(i.kezd)} – ${this._date(i.vege)}`;
    return `${this._date(i.kezd)} ${DAYS[day(i.kezd).getDay()]}${i.egesz_nap ? "" : ` ${clock(i.kezd)}`}`;
  }

  _ticket(i, open) {
    const [icon, a, b, name] = KIND[i.tipus] || KIND.egyeb;
    const d = day(i.kezd), [num, unit] = this._left(i);
    const stub = `<ha-icon icon="${icon}"></ha-icon><b>${d.getDate()}</b><span>${MONTHS[d.getMonth()].replace(".", "")}</span>`;
    const chips = [];
    if (i.jovahagyasra_var) chips.push(["warn", "mdi:timer-sand", "jóváhagyásra vár"]);
    if (i.checkin_nyitva) chips.push(["go", "mdi:cellphone-check", "nyitva a check-in"]);
    if (i.checkin) chips.push(["go", "mdi:check-decagram", "becsekkolva"]);
    if (i.kapu) chips.push(["key", "mdi:gate", `kapu: ${i.kapu}`]);
    if (i.beszallas) chips.push(["", "mdi:clock-outline", `beszállás ${i.beszallas}`]);
    if (i.terminal) chips.push(["", "mdi:office-building", `terminál ${i.terminal}`]);
    if (i.ulohely) chips.push(["", "mdi:seat", i.ulohely]);
    const next = i.vege && i.vege.slice(0, 10) > i.kezd.slice(0, 10) ? "<sup>+1</sup>" : "";
    const body = i.tipus === "repulo" && i.honnan && i.hova
      ? `<div class="fly"><div><b>${esc(i.honnan)}</b><span>${clock(i.kezd)}</span></div>
          <div class="line"><i></i><ha-icon icon="mdi:airplane"></ha-icon><i></i><em>${esc(i.jarat || (i.utvonal && !i.kozvetlen ? "átszállással" : ""))}</em></div>
          <div><b>${esc(i.hova)}</b><span>${i.vege ? clock(i.vege) + next : ""}</span></div></div>`
      : `<div class="n">${esc(i.cim)}</div><div class="d">${this._detail(i, name)}</div>`;
    return `<div class="tk ${i.tipus}" style="--a:${a};--b:${b}"><div class="stub">${stub}</div>
      <div class="body"><div class="top"><span class="left">${num === "" ? unit : `${num} ${unit}`}</span><span class="act">
        ${i.hely ? `<a href="https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(i.hely)}" target="_blank" rel="noreferrer" title="Térkép"><ha-icon icon="mdi:map-marker-outline"></ha-icon></a>` : ""}
        <button data-del="${esc(i.id)}" title="Levétel a listáról"><ha-icon icon="mdi:close"></ha-icon></button></span></div>
      ${body}
      ${chips.length ? `<div class="chips">${chips.map(([k, ic, t]) => `<span class="${k}"><ha-icon icon="${ic}"></ha-icon>${esc(t)}</span>`).join("")}</div>` : ""}
      ${i.kod ? `<button class="code${open ? " open" : ""}" data-id="${esc(i.id)}"><ha-icon icon="mdi:lock-outline"></ha-icon><span class="hid">Foglalási kód</span><span class="val">${esc(i.kod)}</span></button>` : ""}</div></div>`;
  }

  _detail(i, name) {
    const time = i.egesz_nap ? "" : clock(i.kezd) + (i.vege && i.vege.slice(0, 10) === i.kezd.slice(0, 10) ? `–${clock(i.vege)}` : "");
    const parts = [i.tipus === "szallas" && i.vege ? this._when(i) : `${DAYS[day(i.kezd).getDay()]}${time ? ` ${time}` : ""}`, i.jarat, i.hely || i.szolgaltato || name];
    return parts.filter(Boolean).map(esc).join(" · ");
  }
}

const CSS = `
ha-card{overflow:hidden;container-type:inline-size}
.hero{position:relative;overflow:hidden;padding:18px 18px 20px;color:#fff;background:linear-gradient(135deg,var(--a,#6b63d8),var(--b,#4a3fa8))}
.hero.none{padding-bottom:22px}
.tema .hero{background:none;color:var(--primary-text-color)}
.ghost{position:absolute;right:-14px;top:-8px;--mdc-icon-size:170px;opacity:.16;transform:rotate(-12deg)}
.tema .ghost{color:var(--a);opacity:.2}
.t{font-size:13px;opacity:.85;position:relative}
.cd{position:relative;display:flex;align-items:baseline;gap:8px;margin-top:4px;min-height:44px}
.num{font-size:46px;font-weight:800;line-height:1;letter-spacing:-1px}.unit{font-size:20px;font-weight:600}
.big{position:relative;font-size:19px;font-weight:700;line-height:1.25;margin-top:4px}.s{position:relative;font-size:13px;opacity:.92;margin-top:3px}
ha-card{position:relative}
.plus{position:absolute;right:12px;top:12px;z-index:2;width:36px;height:36px;border:0;border-radius:50%;display:grid;place-items:center;cursor:pointer;color:#fff;background:rgba(0,0,0,.22);--mdc-icon-size:22px;padding:0}
.plus ha-icon{transition:transform .2s}.plus.on ha-icon{transform:rotate(45deg)}.tema .plus{color:var(--primary-text-color);background:var(--secondary-background-color)}
.add{display:grid;grid-template-columns:1fr 1fr;gap:10px;padding:14px 14px 4px}.add[hidden]{display:none}.add .w{grid-column:1/-1}
.add label{display:grid;gap:4px;font-size:12px;color:var(--secondary-text-color);min-width:0;align-content:end}.add small{opacity:.8}
.add input,.add select{box-sizing:border-box;width:100%;min-width:0;height:38px;padding:0 10px;border:1px solid var(--divider-color);border-radius:10px;background:var(--secondary-background-color);color:var(--primary-text-color);font:inherit;font-size:14px;color-scheme:light dark}
.add .btns{display:flex;justify-content:flex-end;gap:8px}.add .btns button{height:38px;padding:0 16px;border:0;border-radius:10px;font:inherit;font-size:14px;font-weight:600;cursor:pointer;background:var(--secondary-background-color);color:var(--primary-text-color)}
.add .btns .ok{background:var(--primary-color);color:var(--text-primary-color,#fff)}.add .err{color:var(--error-color,#db4437);font-size:13px}
.list{padding:12px;display:grid;gap:10px}.list:not(:has(.tk)){display:none}
.tk{--bg:var(--secondary-background-color,#f2f2f2);display:flex;border-radius:14px;overflow:hidden;
 -webkit-mask:radial-gradient(circle 7px at 66px 0,#0000 98%,#000) top/100% 51% no-repeat,radial-gradient(circle 7px at 66px 100%,#0000 98%,#000) bottom/100% 51% no-repeat;
 mask:radial-gradient(circle 7px at 66px 0,#0000 98%,#000) top/100% 51% no-repeat,radial-gradient(circle 7px at 66px 100%,#0000 98%,#000) bottom/100% 51% no-repeat}
.stub{flex:none;width:66px;box-sizing:border-box;padding:12px 0;display:flex;flex-direction:column;align-items:center;justify-content:center;color:#fff;background:linear-gradient(160deg,var(--a),var(--b));--mdc-icon-size:20px}
.stub b{font-size:26px;line-height:1.1;font-weight:800;margin-top:4px}.stub span{font-size:12px;opacity:.95}
.body{flex:1;min-width:0;padding:9px 10px 12px 16px;background:var(--bg);position:relative}
.body::before{content:"";position:absolute;left:0;top:11px;bottom:11px;border-left:2px dashed var(--card-background-color,#fff)}
.top{display:flex;justify-content:space-between;align-items:center;min-height:28px}
.left{font-size:12px;font-weight:700;color:var(--a)}
.act{display:flex;gap:2px}.act a,.act button{width:28px;height:28px;border:0;border-radius:50%;background:none;display:grid;place-items:center;cursor:pointer;color:var(--secondary-text-color);--mdc-icon-size:17px;padding:0}
.act .sure{background:var(--error-color,#db4437);color:#fff}.act button:disabled{opacity:.4}
.n{font-weight:700;font-size:15.5px;line-height:1.25;color:var(--primary-text-color);overflow-wrap:anywhere}
.d{font-size:12.5px;color:var(--secondary-text-color);line-height:1.4;margin-top:2px;overflow-wrap:anywhere}
.fly{display:flex;align-items:center;gap:10px;color:var(--primary-text-color)}
.fly b{display:block;font-size:22px;line-height:1.1;letter-spacing:.5px}.fly span{font-size:13px;color:var(--secondary-text-color)}
.fly sup{font-size:9px;margin-left:2px}.fly>div:last-child{text-align:right}
.line{flex:1;display:flex;align-items:center;gap:6px;position:relative;color:var(--a);padding-bottom:12px;--mdc-icon-size:18px}
.line ha-icon{transform:rotate(45deg)}.line i{flex:1;border-top:2px dotted currentColor;opacity:.6}
.line em{position:absolute;left:0;right:0;bottom:-4px;text-align:center;font-style:normal;font-size:11.5px;color:var(--secondary-text-color)}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:9px}
.chips span{display:inline-flex;align-items:center;gap:4px;font-size:12px;padding:3px 8px;border-radius:8px;background:var(--card-background-color,#fff);color:var(--primary-text-color);--mdc-icon-size:14px}
.chips .key{background:#ffcf33;color:#2b2200;font-weight:700}.chips .go{color:#2f9e63}.chips .warn{color:#d98412}
.code{display:inline-flex;gap:6px;align-items:center;margin-top:9px;border:1px dashed var(--a);border-radius:9px;padding:5px 10px;background:none;color:var(--primary-text-color);font:inherit;font-size:13px;cursor:pointer;--mdc-icon-size:15px}
.code .val{display:none;font-weight:700;letter-spacing:1.5px;font-size:15px}.code.open .val{display:inline}.code.open .hid{display:none}
.more{text-align:center;font-size:12.5px;color:var(--secondary-text-color)}
@container (max-width:340px){.num{font-size:38px}.fly b{font-size:18px}.fly{gap:6px}.list{padding:8px}}
`;

// Home Assistant swaps the element registry while it starts, so register once more afterwards.
const register = () => { if (!customElements.get("jegyek-foglalasok-card")) customElements.define("jegyek-foglalasok-card", class extends JegyekFoglalasokCard {}); };
register();
customElements.whenDefined("home-assistant").then(register);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "jegyek-foglalasok-card")) {
  window.customCards.push({ type: "jegyek-foglalasok-card", name: "Jegyek és foglalások", description: "Repülő, vonat, színház, szállás és időpontok visszaszámlálóval.", preview: true });
}
