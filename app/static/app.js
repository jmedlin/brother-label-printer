(() => {
  const $ = (id) => document.getElementById(id);
  const KEY = { hw: "bl.hw", free: "bl.free", mode: "bl.mode", recent: "bl.recent" };
  const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
  const store = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} };
  const num = (v) => { const n = parseFloat(String(v ?? "").replace(",", ".")); return Number.isFinite(n) ? n : null; };
  const int = (v, lo, hi, d) => Math.min(hi, Math.max(lo, parseInt(v, 10) || d));

  let cfg = null;
  let media = null;          // loaded roll reported by the printer (or null)
  let printerOnline = false;
  let mode = load(KEY.mode, "hw");

  const hw = Object.assign({
    size: "M3", type: "SHCS", extra: "", custom: "", layout: "auto", length_mode: "fixed",
    max_length_mm: null, max_text_mm: "", separator: "x", copies: 1,
  }, load(KEY.hw, {}));
  const ff = Object.assign({
    label: "auto", lines: [{ style: "title", text: "" }], align: "center",
    border: false, wrap: true, length: "", copies: 1,
  }, load(KEY.free, {}));
  const saveHw = () => store(KEY.hw, hw);
  const saveFf = () => store(KEY.free, ff);

  // ---------------------------------------------------------------- labels
  const labelById = (id) => cfg.labels.find((l) => l.id === id);
  function hwLabel() {
    return media && media.id && media.continuous ? labelById(media.id) || cfg.default_label : cfg.default_label;
  }
  function ffLabel() {
    if (ff.label !== "auto") return labelById(ff.label) || cfg.default_label;
    return (media && media.id && labelById(media.id)) || cfg.default_label;
  }
  const typeInfo = () => cfg.types.find((t) => t.code === hw.type);
  const usesLength = () => { const t = typeInfo(); return !t || t.length; };

  // ---------------------------------------------------------------- payloads
  function hwPayload() {
    return {
      label_id: hwLabel().id,
      size: hw.size, type: hw.type,
      length: usesLength() ? $("length").value.trim() : "",
      extra: hw.extra, custom: hw.custom, layout: hw.layout, length_mode: hw.length_mode,
      max_length_mm: Math.min(300, Math.max(10, num(hw.max_length_mm) ?? cfg.max_length_mm)),
      max_text_mm: num(hw.max_text_mm) || null,
      separator: hw.separator,
      copies: int(hw.copies, 1, 20, 1),
    };
  }
  function ffPayload() {
    const lab = ffLabel();
    const len = num(ff.length);
    return {
      label_id: lab.id,
      lines: ff.lines.map((l) => ({ style: l.style, text: l.text })),
      align: ff.align, border: !!ff.border, wrap: !!ff.wrap,
      length_mm: lab.continuous && len ? Math.min(300, Math.max(10, len)) : null,
      copies: int(ff.copies, 1, 20, 1),
    };
  }
  const api = (path, body) => fetch(path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const errText = (j) => {
    const d = j && j.detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d) && d[0]) return `${(d[0].loc || []).slice(-1)[0]}: ${d[0].msg}`;
    return "Something went wrong";
  };

  // ---------------------------------------------------------------- preview
  let timer = null, seq = 0;
  function schedulePreview(delay = 80) {
    clearTimeout(timer);
    timer = setTimeout(updatePreview, delay);
  }
  async function updatePreview() {
    const my = ++seq;
    const isHw = mode === "hw";
    $("preview").parentElement.classList.add("loading");
    try {
      const r = await api(isHw ? "/api/preview" : "/api/freeform/preview", isHw ? hwPayload() : ffPayload());
      const j = await r.json();
      if (my !== seq) return;
      if (!r.ok) { showWarn(errText(j)); return; }
      $("preview").src = j.image;
      $("meta-text").textContent = j.info.text || "\u00a0";
      const lab = isHw ? hwLabel() : ffLabel();
      $("meta-len").textContent = isHw
        ? `${j.info.length_mm} mm · text ${j.info.text_height_mm} mm`
        : (lab.continuous ? `${lab.name} · ${j.info.length_mm} mm` : lab.name);
      showWarn(warnings(j.info));
    } catch {
      if (my === seq) showWarn("Preview unavailable — is the server running?");
    } finally {
      if (my === seq) $("preview").parentElement.classList.remove("loading");
    }
  }
  function warnings(info) {
    const w = [];
    if (mode === "hw") {
      if (media && media.id && !media.continuous)
        w.push(`Printer has ${media.name} loaded. Bin labels need continuous tape (${cfg.default_label.name}).`);
      if (!info.fits) w.push("Text hit the smallest size and may be cut off. Shorten it or raise the max length.");
    } else {
      const lab = ffLabel();
      if (media && media.id && media.id !== lab.id) w.push(`Printer has ${media.name} loaded, not ${lab.name}.`);
      if (!info.fits) w.push("Text doesn't fit this label. Shorten it or use a bigger label.");
    }
    return w.join(" ");
  }
  function showWarn(msg) { $("warn").hidden = !msg; $("warn").textContent = msg || ""; }

  // ---------------------------------------------------------------- print
  let printing = false;
  async function doPrint() {
    if (printing) return;
    const isHw = mode === "hw";
    const body = isHw ? hwPayload() : ffPayload();
    if (isHw && usesLength() && !body.length && !body.custom) {
      toast("Enter a length first", true);
      $("length").focus();
      return;
    }
    if (!isHw && !body.lines.some((l) => l.text.trim())) { toast("Type something first", true); return; }
    printing = true;
    const btns = document.querySelectorAll(".print-btn");
    btns.forEach((b) => { b.classList.add("busy"); b.textContent = "Printing…"; });
    try {
      const r = await api(isHw ? "/api/print" : "/api/freeform/print", body);
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(errText(j));
      toast(`Printed ${j.info.text}${j.copies > 1 ? ` ×${j.copies}` : ""}`);
      if (navigator.vibrate) navigator.vibrate(30);
      if (isHw) {
        addRecent(body, j.info.text);
        if (usesLength() && !body.custom) { $("length").value = ""; schedulePreview(0); }
      }
    } catch (e) {
      toast(e.message || "Print failed", true);
    } finally {
      printing = false;
      btns.forEach((b) => { b.classList.remove("busy"); b.textContent = "Print"; });
    }
  }

  // Tapping Print on an iPhone would normally blur the length field and drop the number pad.
  // Handle the tap on touchend (and cancel the default) so focus, and the keypad, stay put.
  function bindPrintButton(btn) {
    let sx = 0, sy = 0, moved = false;
    btn.addEventListener("touchstart", (e) => {
      const t = e.touches[0]; sx = t.clientX; sy = t.clientY; moved = false;
    }, { passive: true });
    btn.addEventListener("touchmove", (e) => {
      const t = e.touches[0];
      if (Math.abs(t.clientX - sx) > 10 || Math.abs(t.clientY - sy) > 10) moved = true;
    }, { passive: true });
    btn.addEventListener("touchend", (e) => { e.preventDefault(); if (!moved) doPrint(); });
    btn.addEventListener("mousedown", (e) => e.preventDefault());
    btn.addEventListener("click", doPrint);
  }

  // ---------------------------------------------------------------- recent (hardware)
  function addRecent(body, text) {
    const list = load(KEY.recent, []).filter((x) => x.text !== text);
    list.unshift({ text, at: Date.now(), size: body.size, type: body.type, length: body.length, extra: body.extra });
    store(KEY.recent, list.slice(0, 15));
    renderRecent();
  }
  function renderRecent() {
    const list = load(KEY.recent, []);
    $("recent-card").hidden = !list.length;
    const ul = $("recent");
    ul.replaceChildren();
    for (const it of list) {
      const li = document.createElement("li");
      const b = document.createElement("button");
      b.type = "button";
      const span = document.createElement("span");
      span.textContent = it.text;
      const time = document.createElement("time");
      time.textContent = new Date(it.at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
      b.append(span, time);
      b.onclick = () => {
        Object.assign(hw, { size: it.size, type: it.type, extra: it.extra || "", custom: "" });
        $("length").value = it.length || "";
        syncHw(); saveHw(); schedulePreview(0);
        window.scrollTo({ top: 0, behavior: "smooth" });
      };
      li.appendChild(b);
      ul.appendChild(li);
    }
  }

  // ---------------------------------------------------------------- hardware controls
  function buildChips() {
    const sizes = $("sizes");
    sizes.replaceChildren();
    for (const s of cfg.sizes) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "chip"; b.textContent = s; b.dataset.v = s;
      b.onclick = () => { hw.size = s; syncHw(); saveHw(); schedulePreview(0); };
      sizes.appendChild(b);
    }
    const other = document.createElement("input");
    Object.assign(other, { className: "chip-input", id: "size-other", placeholder: "Other", maxLength: 10, autocomplete: "off" });
    other.setAttribute("autocapitalize", "characters");
    other.oninput = () => { hw.size = other.value.trim(); syncHw(false); saveHw(); schedulePreview(); };
    sizes.appendChild(other);

    const types = $("types");
    types.replaceChildren();
    for (const t of cfg.types) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "chip"; b.dataset.v = t.code; b.title = t.name;
      const code = document.createElement("span"); code.textContent = t.code;
      const name = document.createElement("small"); name.textContent = t.name;
      b.append(code, name);
      b.onclick = () => { hw.type = t.code; syncHw(); saveHw(); schedulePreview(0); };
      types.appendChild(b);
    }
  }
  const HW_FIELDS = ["max_length_mm", "max_text_mm", "copies", "layout", "length_mode", "separator", "custom"];
  function syncHw(touchOther = true) {
    const known = cfg.sizes.includes(hw.size);
    document.querySelectorAll("#sizes .chip").forEach((b) => b.classList.toggle("sel", b.dataset.v === hw.size));
    const other = $("size-other");
    other.classList.toggle("sel", !known && !!hw.size);
    if (touchOther) other.value = known ? "" : hw.size;
    document.querySelectorAll("#types .chip").forEach((b) => b.classList.toggle("sel", b.dataset.v === hw.type));
    const len = $("length");
    len.disabled = !usesLength();
    len.placeholder = usesLength() ? "20" : "—";
    $("extra").value = hw.extra;
    for (const k of HW_FIELDS) { const el = $(k); if (document.activeElement !== el) el.value = hw[k] ?? ""; }
  }
  function bindHw() {
    for (const k of HW_FIELDS) {
      const el = $(k);
      el.addEventListener(el.tagName === "SELECT" ? "change" : "input", () => { hw[k] = el.value; saveHw(); schedulePreview(); });
    }
    $("extra").addEventListener("input", (e) => { hw.extra = e.target.value; saveHw(); schedulePreview(); });
    $("length").addEventListener("input", (e) => {
      const v = e.target.value.replace(/[^0-9.,]/g, "");
      if (v !== e.target.value) e.target.value = v;
      schedulePreview(50);
    });
    $("length").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); doPrint(); } });
    $("clear-recent").onclick = () => { localStorage.removeItem(KEY.recent); renderRecent(); };
  }

  // ---------------------------------------------------------------- freeform controls
  const STYLE_NAMES = { title: "Title", bold: "Bold", text: "Text", small: "Small" };
  function renderLines(focusIndex = null) {
    const box = $("lines");
    box.replaceChildren();
    ff.lines.forEach((ln, i) => {
      const row = document.createElement("div");
      row.className = "ff-line"; row.dataset.style = ln.style;
      const sel = document.createElement("select");
      for (const [v, n] of Object.entries(STYLE_NAMES)) sel.add(new Option(n, v, false, v === ln.style));
      sel.onchange = () => { ln.style = sel.value; row.dataset.style = sel.value; saveFf(); schedulePreview(0); };
      const inp = document.createElement("input");
      Object.assign(inp, { type: "text", value: ln.text, maxLength: 120, autocomplete: "off", placeholder: `Line ${i + 1}` });
      inp.setAttribute("enterkeyhint", "next");
      inp.oninput = () => { ln.text = inp.value; saveFf(); schedulePreview(); };
      inp.onkeydown = (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          if (ff.lines.length < 12) {
            ff.lines.splice(i + 1, 0, { style: ln.style === "title" ? "text" : ln.style, text: "" });
            saveFf(); renderLines(i + 1);
          }
        } else if (e.key === "Backspace" && !inp.value && ff.lines.length > 1) {
          e.preventDefault();
          ff.lines.splice(i, 1); saveFf(); renderLines(Math.max(0, i - 1)); schedulePreview(0);
        }
      };
      const x = document.createElement("button");
      x.type = "button"; x.className = "x"; x.textContent = "×"; x.setAttribute("aria-label", "Remove line");
      x.onclick = () => {
        if (ff.lines.length > 1) ff.lines.splice(i, 1); else ln.text = "";
        saveFf(); renderLines(); schedulePreview(0);
      };
      row.append(sel, inp, x);
      box.appendChild(row);
      // focus synchronously so iOS keeps the keyboard up (it ignores focus() outside a user gesture)
      if (focusIndex === i) inp.focus();
    });
  }
  function buildLabelSelect() {
    const sel = $("ff_label");
    sel.replaceChildren();
    const auto = media && media.id ? `Loaded roll (${media.name})` : `Loaded roll (unknown — ${cfg.default_label.name})`;
    sel.add(new Option(auto, "auto"));
    const groups = { "die-cut": "Die-cut", continuous: "Continuous", round: "Round" };
    for (const [form, title] of Object.entries(groups)) {
      const og = document.createElement("optgroup"); og.label = title;
      cfg.labels.filter((l) => l.form === form).forEach((l) => og.appendChild(new Option(l.name, l.id)));
      if (og.children.length) sel.appendChild(og);
    }
    sel.value = labelById(ff.label) ? ff.label : "auto";
  }
  function syncFf() {
    buildLabelSelect();
    document.querySelectorAll("#ff_align button").forEach((b) => b.classList.toggle("sel", b.dataset.v === ff.align));
    $("ff_border").checked = !!ff.border;
    $("ff_wrap").checked = !!ff.wrap;
    $("ff_copies").value = ff.copies;
    $("ff_length").value = ff.length || "";
    $("ff_length_wrap").hidden = !ffLabel().continuous;
  }
  function bindFf() {
    $("ff_label").onchange = (e) => { ff.label = e.target.value; saveFf(); syncFf(); schedulePreview(0); };
    document.querySelectorAll("#ff_align button").forEach((b) => {
      b.onclick = () => { ff.align = b.dataset.v; saveFf(); syncFf(); schedulePreview(0); };
    });
    $("ff_border").onchange = (e) => { ff.border = e.target.checked; saveFf(); schedulePreview(0); };
    $("ff_wrap").onchange = (e) => { ff.wrap = e.target.checked; saveFf(); schedulePreview(0); };
    $("ff_copies").oninput = (e) => { ff.copies = e.target.value; saveFf(); };
    $("ff_length").oninput = (e) => { ff.length = e.target.value; saveFf(); schedulePreview(); };
    $("add-line").onclick = () => {
      if (ff.lines.length >= 12) return;
      ff.lines.push({ style: "text", text: "" }); saveFf(); renderLines(ff.lines.length - 1);
    };
  }

  // ---------------------------------------------------------------- modes
  function setMode(m) {
    mode = m; store(KEY.mode, m);
    document.querySelectorAll(".tab").forEach((t) => {
      t.classList.toggle("sel", t.dataset.mode === m);
      t.setAttribute("aria-selected", t.dataset.mode === m);
    });
    $("mode-hw").hidden = m !== "hw";
    $("mode-free").hidden = m !== "free";
    if (m === "free") syncFf();
    schedulePreview(0);
  }

  // ---------------------------------------------------------------- status / toast
  async function pollStatus(fresh = false) {
    const pill = $("status");
    try {
      const j = await (await fetch("/api/printer" + (fresh ? "?fresh=1" : ""))).json();
      printerOnline = j.online;
      const prev = media && media.id;
      media = j.online ? j.media : null;
      pill.className = "pill " + (j.online ? "on" : "off");
      pill.lastChild.textContent = !j.configured ? "No printer set"
        : !j.online ? "Printer offline"
        : media && media.name ? media.name : "Online";
      if ((media && media.id) !== prev) { if (mode === "free") syncFf(); schedulePreview(0); }
    } catch {
      pill.className = "pill off"; pill.lastChild.textContent = "Server offline";
    }
  }
  let toastTimer = null;
  function toast(msg, err = false) {
    const t = $("toast");
    t.textContent = msg;
    t.className = "show" + (err ? " err" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (t.className = ""), err ? 4500 : 2200);
  }

  // ---------------------------------------------------------------- init
  async function init() {
    cfg = await (await fetch("/api/config")).json();
    if (hw.max_length_mm == null || hw.max_length_mm === "") hw.max_length_mm = cfg.max_length_mm;
    if (!cfg.types.some((t) => t.code === hw.type)) hw.type = cfg.types[0].code;
    if (!Array.isArray(ff.lines) || !ff.lines.length) ff.lines = [{ style: "title", text: "" }];
    buildChips(); bindHw(); syncHw(); renderRecent();
    bindFf(); renderLines();
    document.querySelectorAll(".print-btn").forEach(bindPrintButton);
    document.querySelectorAll(".tab").forEach((t) => (t.onclick = () => setMode(t.dataset.mode)));
    $("status").onclick = () => pollStatus(true);
    setMode(mode === "free" ? "free" : "hw");
    pollStatus();
    setInterval(pollStatus, 20000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) pollStatus(true); });
  }
  init();
})();
