const PLATES = [
  {
    id: "plate-01",
    chapter: 1,
    file: "images/plates/plate-01-thames-contoured.jpg",
    zh: "图版 I · 泰晤士河盆地等高线地形图（比例尺 1:887,040，等高距 100 英尺）",
    en: "Plate I. Contoured Map of the Thames Basin (Stanford's Geographical Establishment, 1892)"
  },
  {
    id: "plate-02",
    chapter: 1,
    file: "images/plates/plate-02-britain-river-basins.jpg",
    zh: "图版 II · 大不列颠与爱尔兰河流流域划分图",
    en: "Plate II. Map of Great Britain and Ireland Divided into River-Basins"
  },
  {
    id: "plate-03",
    chapter: 3,
    file: "images/plates/plate-03-clouds.jpg",
    zh: "图版 III · 典型云状彩色图谱（卷云、积云、层云、雨云）",
    en: "Plate III. Typical Forms of Clouds"
  },
  {
    id: "plate-04",
    chapter: 3,
    file: "images/plates/plate-04-england-rainfall.jpg",
    zh: "图版 IV · 英格兰与威尔士年降水量分布图",
    en: "Plate IV. Hyetographical or Rain Map of England and Wales"
  },
  {
    id: "plate-05",
    chapter: 17,
    file: "images/plates/plate-05-thames-geology.jpg",
    zh: "图版 V · 泰晤士河盆地地质构造图与南北剖面图",
    en: "Plate V. Geological Map and Section of the Basin of the Thames"
  }
];

let manifest = null;
let glossary = [];
let currentChapter = 0;

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function initPrefs() {
  const theme = localStorage.getItem("phys_theme") || "atlas";
  const mode = localStorage.getItem("phys_mode") || "zh";
  const font = localStorage.getItem("phys_font") || "md";
  const defaultNotes = window.innerWidth > 1180 && mode !== "bilingual" ? "open" : "closed";
  const notesState = localStorage.getItem("phys_notes") || defaultNotes;
  setTheme(theme);
  setMode(mode);
  setFont(font);
  setNotes(notesState, false);
}

function setNotes(state, persist = true) {
  document.documentElement.setAttribute("data-notes", state);
  if (persist) localStorage.setItem("phys_notes", state);
  const btn = $("#notes-toggle");
  if (btn) btn.classList.toggle("active", state === "open");
  const isOverlay = window.innerWidth <= 1180 || document.documentElement.getAttribute("data-mode") === "bilingual";
  if (isOverlay && state === "open") {
    $("#backdrop").hidden = false;
  } else if (!$("#sidebar").classList.contains("open")) {
    $("#backdrop").hidden = true;
  }
}

function setTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("phys_theme", theme);
  $("#theme-toggle").textContent = theme === "night" ? "亮色" : "暗色";
}

function setMode(mode) {
  document.documentElement.setAttribute("data-mode", mode);
  localStorage.setItem("phys_mode", mode);
  $$("[data-mode-btn]").forEach((b) => b.classList.toggle("active", b.dataset.modeBtn === mode));
  if (mode === "bilingual" && document.documentElement.getAttribute("data-notes") === "open") {
    setNotes("closed", false);
  }
}

function setFont(font) {
  document.documentElement.setAttribute("data-font", font);
  localStorage.setItem("phys_font", font);
  $$("[data-font-btn]").forEach((b) => b.classList.toggle("active", b.dataset.fontBtn === font));
}

function closeSidebar() {
  $("#sidebar").classList.remove("open");
  $("#backdrop").hidden = true;
}

function openSidebar() {
  $("#sidebar").classList.add("open");
  $("#backdrop").hidden = false;
}

function openLightbox(plate) {
  $("#lightbox-img").src = plate.file;
  $("#lightbox-img").alt = plate.zh;
  $("#lightbox-caption").textContent = `${plate.zh} — ${plate.en}`;
  $("#lightbox").hidden = false;
}

function renderSidebar() {
  const nav = $("#chapter-list");
  nav.innerHTML = manifest.chapters
    .map((ch) => {
      const label = ch.number === 0 ? "序" : String(ch.number).padStart(2, "0");
      return `<button class="ch-item" data-ch="${ch.number}" type="button">
        <span class="ch-num">${label}</span>
        <span>${ch.zh_title}</span>
      </button>`;
    })
    .join("");

  nav.addEventListener("click", (e) => {
    const btn = e.target.closest(".ch-item");
    if (!btn) return;
    loadChapter(Number(btn.dataset.ch));
    closeSidebar();
  });
}

function escapeHtml(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function loadChapter(num) {
  currentChapter = num;
  localStorage.setItem("phys_ch", String(num));
  if (location.hash !== `#ch-${num}`) {
    history.replaceState(null, "", `#ch-${num}`);
  }

  $$(".ch-item").forEach((el) => el.classList.toggle("active", Number(el.dataset.ch) === num));

  const content = $("#chapter-content");
  content.innerHTML = `<div class="loading">正在载入第 ${num} 章……</div>`;

  const res = await fetch(`data/chapter-${String(num).padStart(2, "0")}.json`);
  const data = await res.json();

  const kicker = num === 0 ? "PREFACE · 1877 / 1880" : `CHAPTER ${String(num).padStart(2, "0")}`;
  $("#topbar-chapter").textContent = num === 0 ? "序言" : `第 ${num} 章 · ${data.zh_title}`;

  const chPlates = PLATES.filter((p) => p.chapter === num);
  const platesHtml = chPlates
    .map(
      (p) => `<figure class="plate-card">
        <img src="${p.file}" alt="${escapeHtml(p.zh)}" data-plate-id="${p.id}" loading="lazy" />
        <figcaption class="plate-meta">
          <span><strong>${escapeHtml(p.zh)}</strong></span>
          <span>点击放大查看</span>
        </figcaption>
      </figure>`
    )
    .join("");

  const fnList = data.footnotes || [];
  const modernList = data.notes || [];

  // Map notes by anchor_pid for inline [注N] badges
  const notesByPid = {};
  modernList.forEach((n, idx) => {
    const numId = n.num || idx + 1;
    const pid = n.anchor_pid;
    if (pid) {
      if (!notesByPid[pid]) notesByPid[pid] = [];
      notesByPid[pid].push({ num: numId, term: n.term, match: n.anchor_match || "" });
    }
  });

  function formatZhWithAnchors(pid, rawZh) {
    let htmlStr = escapeHtml(rawZh);
    // 1. Replace exact {{FN:N}} tokens with clickable sequential [原N] badges
    htmlStr = htmlStr.replace(/\{\{FN:(\d+)\}\}/g, (_, n) => {
      return `<sup class="fn-ref" data-note-target="fn-${n}" title="查看原著脚注 ${n}">原${n}</sup>`;
    });
    // 2. Inject clickable [注N] badges for bound modern/historical notes (in strict ascending order)
    const bound = notesByPid[pid] || [];
    // Group badges sharing the same match phrase so [注1][注2] always appear in ascending order
    const byMatch = new Map();
    const tailBadges = [];
    for (const b of bound) {
      const badge = `<sup class="note-ref" data-note-target="note-${b.num}" title="${escapeHtml(b.term)}">注${b.num}</sup>`;
      const escMatch = b.match ? escapeHtml(b.match) : "";
      if (escMatch && htmlStr.includes(escMatch)) {
        if (!byMatch.has(escMatch)) byMatch.set(escMatch, []);
        byMatch.get(escMatch).push(badge);
      } else {
        tailBadges.push(badge);
      }
    }
    for (const [escMatch, badges] of byMatch.entries()) {
      htmlStr = htmlStr.replace(escMatch, `${escMatch}${badges.join("")}`);
    }
    if (tailBadges.length) {
      htmlStr = `${htmlStr}${tailBadges.join("")}`;
    }
    return htmlStr;
  }

  const parasHtml = data.paragraphs
    .map((p) => {
      if (p.kind === "caption" && p.fig) {
        const cleanCapAlt = p.zh.replace(/\{\{FN:\d+\}\}/g, "");
        return `<figure class="inline-fig" id="${p.id}">
          <img src="${p.fig}" alt="${escapeHtml(cleanCapAlt)}" data-fig-src="${p.fig}" data-fig-zh="${escapeHtml(cleanCapAlt)}" data-fig-en="${escapeHtml(p.en)}" loading="lazy" />
          <figcaption>
            <span class="para-zh">${formatZhWithAnchors(p.id, p.zh)}</span>
            <span class="para-en">${escapeHtml(p.en)}</span>
          </figcaption>
        </figure>`;
      }
      return `<div class="para-block ${p.kind === "caption" ? "caption" : ""}" id="${p.id}">
        <p class="para-zh">${formatZhWithAnchors(p.id, p.zh)}</p>
        <p class="para-en">${escapeHtml(p.en)}</p>
      </div>`;
    })
    .join("");

  const totalNotes = fnList.length + modernList.length;
  const notesToggleBtn = $("#notes-toggle");
  if (notesToggleBtn) notesToggleBtn.textContent = totalNotes ? `注释 (${totalNotes})` : "注释";

  const railParts = [];
  if (fnList.length) {
    railParts.push(`<div class="rail-group orig-fn">
      <div class="rail-group-title">原著脚注（T·H·赫胥黎原注 · ${fnList.length}）</div>
      ${fnList
        .map((f, idx) => {
          const fnId = f.num || idx + 1;
          return `<div class="rail-item" id="fn-${fnId}" data-back-pid="${escapeHtml(f.anchor_pid || "")}">
            <div class="para-zh" style="text-indent:0;font-size:0.84rem;line-height:1.68"><strong>[原${fnId}]</strong> ${escapeHtml(f.zh)}</div>
            <div class="para-en" style="font-size:0.82rem;line-height:1.58"><strong>[${fnId}]</strong> ${escapeHtml(f.en)}</div>
          </div>`;
        })
        .join("")}
    </div>`);
  }
  if (modernList.length) {
    railParts.push(`<div class="rail-group">
      <div class="rail-group-title">历史地名与现代地球科学译注（${modernList.length}）</div>
      ${modernList
        .map((n, idx) => {
          const numId = n.num || idx + 1;
          return `<div class="rail-item" id="note-${numId}" data-back-pid="${escapeHtml(n.anchor_pid || "")}"><strong>[注${numId}] ${escapeHtml(n.term)}</strong>：${escapeHtml(n.note)}</div>`;
        })
        .join("")}
    </div>`);
  }
  const railBody = $("#notes-rail-body");
  if (railBody) {
    railBody.innerHTML = railParts.length
      ? railParts.join("")
      : `<div class="rail-empty">本章暂无原注与译注。</div>`;
    railBody.scrollTop = 0;

    railBody.querySelectorAll(".rail-item[data-back-pid]").forEach((card) => {
      card.addEventListener("click", () => {
        const pid = card.dataset.backPid;
        if (!pid) return;
        const target = document.getElementById(pid);
        if (target) {
          target.scrollIntoView({ behavior: "smooth", block: "center" });
          target.classList.add("flash");
          setTimeout(() => target.classList.remove("flash"), 1400);
          const isOverlay = window.innerWidth <= 1180 || document.documentElement.getAttribute("data-mode") === "bilingual";
          if (isOverlay) setNotes("closed", false);
        }
      });
    });
  }

  const prevDisabled = num <= 0 ? "disabled" : "";
  const nextDisabled = num >= manifest.chapters.length - 1 ? "disabled" : "";

  content.innerHTML = `
    <header class="chapter-header">
      <div class="chapter-kicker">${kicker}</div>
      <h2 class="chapter-title-zh">${escapeHtml(data.zh_title)}</h2>
      <div class="chapter-title-en">${escapeHtml(data.en_title)}</div>
    </header>
    ${platesHtml}
    <div class="chapter-body">${parasHtml}</div>
    <nav class="chapter-nav">
      <button id="prev-ch" class="nav-btn" type="button" ${prevDisabled}>← 上一章</button>
      <button id="next-ch" class="nav-btn" type="button" ${nextDisabled}>下一章 →</button>
    </nav>
  `;

  window.scrollTo({ top: 0, behavior: "instant" });
  updateProgress();

  content.querySelectorAll("[data-plate-id]").forEach((img) => {
    img.addEventListener("click", () => {
      const p = PLATES.find((x) => x.id === img.dataset.plateId);
      if (p) openLightbox(p);
    });
  });

  content.querySelectorAll("[data-fig-src]").forEach((img) => {
    img.addEventListener("click", () => {
      openLightbox({ file: img.dataset.figSrc, zh: img.dataset.figZh, en: img.dataset.figEn });
    });
  });

  content.querySelectorAll("[data-note-target]").forEach((ref) => {
    ref.addEventListener("click", (e) => {
      e.preventDefault();
      const targetId = ref.dataset.noteTarget;
      setNotes("open", false);
      const card = document.getElementById(targetId);
      if (card) {
        card.scrollIntoView({ behavior: "smooth", block: "center" });
        card.classList.add("flash");
        setTimeout(() => card.classList.remove("flash"), 1600);
      }
    });
  });

  $("#prev-ch").addEventListener("click", () => num > 0 && loadChapter(num - 1));
  $("#next-ch").addEventListener("click", () => num < manifest.chapters.length - 1 && loadChapter(num + 1));
}

function updateProgress() {
  const docH = document.documentElement.scrollHeight - window.innerHeight;
  const pct = docH > 0 ? Math.min(100, Math.max(0, (window.scrollY / docH) * 100)) : 0;
  $("#progress-bar").style.width = `${pct}%`;
}

function renderPlatesModal() {
  $("#plates-grid").innerHTML = PLATES.map(
    (p) => `<div class="plate-thumb" data-plate-id="${p.id}">
      <img src="${p.file}" alt="${escapeHtml(p.zh)}" loading="lazy" />
      <div class="plate-thumb-title">${escapeHtml(p.zh)}</div>
      <div class="plate-thumb-sub">${escapeHtml(p.en)}</div>
    </div>`
  ).join("");

  $("#plates-grid").addEventListener("click", (e) => {
    const card = e.target.closest(".plate-thumb");
    if (!card) return;
    const p = PLATES.find((x) => x.id === card.dataset.plateId);
    if (p) openLightbox(p);
  });
}

function renderGlossary(query = "") {
  const q = query.trim().toLowerCase();
  const rows = glossary.filter(
    (g) => !q || g.zh.toLowerCase().includes(q) || g.en.toLowerCase().includes(q) || g.desc.toLowerCase().includes(q)
  );
  $("#glossary-body").innerHTML = rows
    .map(
      (g) => `<div class="gloss-row">
        <div class="gloss-head">
          <span>${escapeHtml(g.zh)}</span>
          <span class="gloss-en">${escapeHtml(g.en)}</span>
        </div>
        <div class="gloss-desc">${escapeHtml(g.desc)}</div>
      </div>`
    )
    .join("");
}

async function boot() {
  initPrefs();

  const [mRes, gRes] = await Promise.all([fetch("data/manifest.json"), fetch("data/glossary.json")]);
  manifest = await mRes.json();
  glossary = await gRes.json();

  renderSidebar();
  renderPlatesModal();
  renderGlossary();

  $("#menu-toggle").addEventListener("click", openSidebar);
  $("#backdrop").addEventListener("click", () => {
    closeSidebar();
    const isOverlay = window.innerWidth <= 1180 || document.documentElement.getAttribute("data-mode") === "bilingual";
    if (isOverlay) setNotes("closed", false);
  });
  const notesToggleEl = $("#notes-toggle");
  if (notesToggleEl) {
    notesToggleEl.addEventListener("click", () => {
      const cur = document.documentElement.getAttribute("data-notes");
      setNotes(cur === "open" ? "closed" : "open", true);
    });
  }
  const notesCloseEl = $("#notes-close");
  if (notesCloseEl) notesCloseEl.addEventListener("click", () => setNotes("closed", true));
  $("#theme-toggle").addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme");
    setTheme(cur === "night" ? "atlas" : "night");
  });

  $$("[data-mode-btn]").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.modeBtn)));
  $$("[data-font-btn]").forEach((b) => b.addEventListener("click", () => setFont(b.dataset.fontBtn)));

  $("#open-plates-btn").addEventListener("click", () => {
    closeSidebar();
    $("#plates-modal").hidden = false;
  });
  $("#open-glossary-btn").addEventListener("click", () => {
    closeSidebar();
    $("#glossary-modal").hidden = false;
  });
  $$("[data-close-modal]").forEach((btn) =>
    btn.addEventListener("click", () => {
      $("#plates-modal").hidden = true;
      $("#glossary-modal").hidden = true;
    })
  );
  $("#glossary-search").addEventListener("input", (e) => renderGlossary(e.target.value));
  $("#lightbox-close").addEventListener("click", () => ($("#lightbox").hidden = true));
  $("#lightbox").addEventListener("click", (e) => {
    if (e.target.id === "lightbox") $("#lightbox").hidden = true;
  });

  window.addEventListener("scroll", updateProgress, { passive: true });
  window.addEventListener("hashchange", () => {
    const hm = location.hash.match(/^#ch-(\d+)$/);
    if (hm) {
      const target = Math.min(Math.max(0, Number(hm[1])), manifest.chapters.length - 1);
      if (target !== currentChapter) loadChapter(target);
    }
  });
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      $("#lightbox").hidden = true;
      $("#plates-modal").hidden = true;
      $("#glossary-modal").hidden = true;
      closeSidebar();
    }
  });

  const m = location.hash.match(/^#ch-(\d+)$/);
  const initial = m ? Number(m[1]) : Number(localStorage.getItem("phys_ch") || 0);
  await loadChapter(Math.min(Math.max(0, initial), manifest.chapters.length - 1));
}

boot();
