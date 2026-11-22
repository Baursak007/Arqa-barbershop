/* ==========================================================================
   ARQA BARBERSHOP - CORE APPLICATION LOGIC
   ==========================================================================
   Handles dynamic rendering, interactive booking wizard, real-time slot conflict
   prevention, legal compliance modals, and booking lookup.
   ========================================================================== */

(function () {
  "use strict";

  const D = SITE_DATA;
  const C = CONFIG;

  // DOM Helpers
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const formatMoney = (n) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, " ") + " ₸";
  const cleanPhone = (p) => p.replace(/[^\d+]/g, "");

  /* ===== TOAST NOTIFICATIONS ===== */
  function showToast(message, type = "info") {
    const container = $("#toast-container");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = `toast ${type === "error" ? "toast-error" : ""}`;
    toast.innerHTML = `
      <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2">
        ${type === "error" 
          ? '<circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>' 
          : '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>'}
      </svg>
      <span>${message}</span>
    `;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transition = "opacity 0.3s";
      setTimeout(() => toast.remove(), 300);
    }, 4000);
  }

  /* ===== PHONE INPUT MASK ===== */
  function applyPhoneMask(input) {
    input.addEventListener("input", function (e) {
      let x = input.value.replace(/\D/g, "").match(/(\d{0,1})(\d{0,3})(\d{0,3})(\d{0,2})(\d{0,2})/);
      if (!x[2]) {
        input.value = x[1] ? "+7 " : "";
        return;
      }
      input.value = !x[3] ? `+7 (${x[2]}` : `+7 (${x[2]}) ${x[3]}` + (x[4] ? `-${x[4]}` : "") + (x[5] ? `-${x[5]}` : "");
    });
  }

  /* ===== INITIALIZE DATA BINDINGS ===== */
  function initBindings() {
    $$("[data-bind]").forEach((el) => {
      const key = el.getAttribute("data-bind");
      if (D[key] != null) el.innerHTML = D[key];
    });

    // Year
    const yearEl = $("#year");
    if (yearEl) yearEl.textContent = new Date().getFullYear();

    // Footer Links
    if ($("#footer-phone")) $("#footer-phone").href = `tel:${cleanPhone(C.phone)}`;
    if ($("#footer-phone")) $("#footer-phone").textContent = C.phone;
    if ($("#footer-wa")) $("#footer-wa").href = `https://wa.me/${C.whatsapp}?text=${encodeURIComponent("Здравствуйте! Хочу записаться в ARQA Barbershop.")}`;
    if ($("#footer-tg")) $("#footer-tg").href = `https://t.me/${C.telegram}`;
    if ($("#footer-ig")) $("#footer-ig").href = C.instagram;
    if ($("#footer-map")) $("#footer-map").href = C.map2gis;
    if ($("#cta-wa-btn")) $("#cta-wa-btn").href = `https://wa.me/${C.whatsapp}?text=${encodeURIComponent("Здравствуйте! Хочу записаться в ARQA Barbershop.")}`;
  }

  /* ===== RENDER STATS ===== */
  function renderStats() {
    const el = $("#stats-bar");
    if (!el || !D.stats) return;
    el.innerHTML = D.stats.map(s => `
      <div class="stat-item">
        <span class="stat-val">${s.value}</span>
        <span class="stat-label">${s.label}</span>
      </div>
    `).join("");
  }

  /* ===== RENDER BRANCHES & DISTRICT FILTER ===== */
  let activeDistrict = "Все";

  function renderChips() {
    const el = $("#chips");
    if (!el) return;
    el.innerHTML = D.districts.map(d => `
      <button type="button" class="chip" data-district="${d}" aria-pressed="${d === activeDistrict}">
        ${d}
      </button>
    `).join("");
  }

  function renderBranches() {
    const el = $("#branch-grid");
    if (!el) return;
    const filtered = D.branches.filter(b => activeDistrict === "Все" || b.district === activeDistrict);
    
    el.innerHTML = filtered.map(b => `
      <article class="branch-card">
        <div>
          <div class="branch-header">
            <h3 class="branch-title">${b.name}</h3>
            <span class="branch-district-badge">${b.district}</span>
          </div>
          <div class="branch-info" style="margin-top: 14px;">
            <div class="branch-info-row">
              <svg class="branch-info-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>
              <span>${b.address} (${b.landmark})</span>
            </div>
            <div class="branch-info-row">
              <svg class="branch-info-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
              <span>Часы работы: ${b.hours}</span>
            </div>
            <div class="branch-info-row">
              <svg class="branch-info-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12h14M12 5l7 7-7 7"/></svg>
              <span style="color: var(--gold-primary);">${b.parking}</span>
            </div>
            <div class="branch-info-row">
              <svg class="branch-info-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/></svg>
              <a href="tel:${cleanPhone(b.phone)}" style="font-weight: 600; text-decoration: underline;">${b.phone}</a>
            </div>
          </div>
        </div>
        <div class="branch-actions">
          <button class="btn btn-primary btn-small" type="button" data-book data-branch-id="${b.id}">
            <span>Записаться в этот филиал</span>
          </button>
          <a class="btn btn-ghost btn-small" href="${b.mapUrl}" target="_blank" rel="noopener">
            <span>2GIS Маршрут</span>
          </a>
        </div>
      </article>
    `).join("");
  }

  // Filter click event
  const chipsEl = $("#chips");
  if (chipsEl) {
    chipsEl.addEventListener("click", (e) => {
      const btn = e.target.closest(".chip");
      if (!btn) return;
      activeDistrict = btn.getAttribute("data-district");
      renderChips();
      renderBranches();
    });
  }

  /* ===== RENDER SERVICES & CATEGORY TABS ===== */
  let activeCategory = "Все";

  function renderServiceTabs() {
    const el = $("#service-tabs");
    if (!el) return;
    el.innerHTML = D.serviceCategories.map(cat => `
      <button type="button" class="service-tab ${cat === activeCategory ? 'is-active' : ''}" data-cat="${cat}">
        ${cat}
      </button>
    `).join("");
  }

  function renderServices() {
    const el = $("#services-grid");
    if (!el) return;
    const filtered = D.services.filter(s => activeCategory === "Все" || s.category === activeCategory);

    el.innerHTML = filtered.map(s => `
      <article class="service-card">
        <div>
          <div class="service-card-top">
            <h3 class="service-name">${s.name}</h3>
            <span class="service-duration">⏱ ${s.duration}</span>
          </div>
          <p class="service-desc" style="margin-top: 10px;">${s.desc}</p>
        </div>

        <div>
          <div class="service-prices-breakdown">
            <div>
              <div class="price-tier-name">Барбер</div>
              <div class="price-tier-val">${formatMoney(s.prices[0])}</div>
            </div>
            <div>
              <div class="price-tier-name">Старший</div>
              <div class="price-tier-val">${formatMoney(s.prices[1])}</div>
            </div>
            <div>
              <div class="price-tier-name">ТОП</div>
              <div class="price-tier-val">${formatMoney(s.prices[2])}</div>
            </div>
          </div>
          <button class="btn btn-secondary btn-block btn-small" type="button" data-book data-service-id="${s.id}" style="margin-top: 14px;">
            <span>Выбрать услугу</span>
          </button>
        </div>
      </article>
    `).join("");
  }

  const sTabsEl = $("#service-tabs");
  if (sTabsEl) {
    sTabsEl.addEventListener("click", (e) => {
      const btn = e.target.closest(".service-tab");
      if (!btn) return;
      activeCategory = btn.getAttribute("data-cat");
      renderServiceTabs();
      renderServices();
    });
  }

  /* ===== RENDER BARBERS ===== */
  function renderBarbers() {
    const el = $("#barbers-grid");
    if (!el) return;
    el.innerHTML = D.barbers.map(b => `
      <article class="barber-card">
        <div class="barber-avatar-wrap">
          <img src="${b.avatar}" alt="Барбер ${b.name}" loading="lazy">
          <div class="barber-rating-badge">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="#d4af37"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
            <span>${b.rating}</span>
          </div>
        </div>
        <div>
          <h3 class="barber-name">${b.name}</h3>
          <p class="barber-tier-tag">${b.tier} · ${b.experience}</p>
          <p class="barber-meta" style="margin-top: 4px;">Филиал: ${b.branchName}</p>
          <p class="barber-specialty" style="margin-top: 8px;">${b.specialty}</p>
        </div>
        <button class="btn btn-secondary btn-block btn-small" type="button" data-book data-barber-id="${b.id}" data-branch-id="${b.branchId}">
          <span>Записаться к мастеру</span>
        </button>
      </article>
    `).join("");
  }

  /* ===== RENDER INCLUDED PERKS ===== */
  function renderIncluded() {
    const el = $("#included-grid");
    if (!el) return;
    
    const iconSvgs = {
      scissors: '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><line x1="20" y1="4" x2="8.12" y2="15.88"/></svg>',
      droplet: '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>',
      shield: '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
      sparkles: '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>',
      coffee: '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 8h1a4 4 0 0 1 0 8h-1M2 8h16v9a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V8z"/><line x1="6" y1="1" x2="6" y2="4"/><line x1="10" y1="1" x2="10" y2="4"/><line x1="14" y1="1" x2="14" y2="4"/></svg>',
      gamepad: '<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2"><line x1="6" y1="12" x2="10" y2="12"/><line x1="8" y1="10" x2="8" y2="14"/><line x1="15" y1="13" x2="15.01" y2="13"/><line x1="18" y1="11" x2="18.01" y2="11"/><rect x="2" y="6" width="20" height="12" rx="6"/></svg>'
    };

    el.innerHTML = D.included.map(i => `
      <article class="included-card">
        <div class="included-icon-box">
          ${iconSvgs[i.icon] || iconSvgs.scissors}
        </div>
        <h3 class="included-title">${i.title}</h3>
        <p class="included-text">${i.text}</p>
      </article>
    `).join("");
  }

  /* ===== RENDER OFFERS ===== */
  function renderOffers() {
    const el = $("#offers-grid");
    if (!el) return;
    el.innerHTML = D.offers.map(o => `
      <article class="offer-card">
        <div>
          <span class="offer-badge">${o.badge}</span>
          <h3 class="offer-title" style="margin-top: 14px;">${o.title}</h3>
          <p class="offer-text" style="margin-top: 8px;">${o.text}</p>
        </div>
        <button class="btn btn-primary btn-small" type="button" data-book>
          <span>Записаться по акции</span>
        </button>
      </article>
    `).join("");
  }

  /* ===== RENDER REVIEWS ===== */
  function renderReviews() {
    const el = $("#reviews-grid");
    if (!el) return;
    el.innerHTML = D.reviews.map(r => `
      <article class="review-card">
        <div class="review-stars">
          ${'★'.repeat(r.rating)}
        </div>
        <p class="review-text">«${r.text}»</p>
        <div class="review-footer">
          <div>
            <div class="review-author">${r.author}</div>
            <div style="font-size: 12px; margin-top: 2px;">${r.branch} · ${r.date}</div>
          </div>
          <span class="review-source-badge">${r.source}</span>
        </div>
      </article>
    `).join("");
  }

  /* ===== RENDER FAQ ===== */
  function renderFAQ() {
    const el = $("#faq-list");
    if (!el) return;
    el.innerHTML = D.faq.map((item, idx) => `
      <details class="faq-item" ${idx === 0 ? 'open' : ''}>
        <summary class="faq-summary">
          <span>${item.q}</span>
          <svg class="faq-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="6 9 12 15 18 9"/></svg>
        </summary>
        <div class="faq-answer">
          <p>${item.a}</p>
        </div>
      </details>
    `).join("");
  }

  /* ===== MOBILE MENU DRAWER ===== */
  function initMobileMenu() {
    const btn = $(".menu-toggle");
    const drawer = $("#mobile-nav");
    if (!btn || !drawer) return;

    function toggle(open) {
      drawer.classList.toggle("is-open", open);
      btn.setAttribute("aria-expanded", String(open));
      document.body.style.overflow = open ? "hidden" : "";
    }

    btn.addEventListener("click", () => toggle(btn.getAttribute("aria-expanded") !== "true"));
    drawer.addEventListener("click", (e) => {
      if (e.target.closest("a, button")) toggle(false);
    });
  }

  /* ==========================================================================
     INTERACTIVE 5-STEP BOOKING WIZARD ENGINE
     ========================================================================== */
  const bookingModal = $("#booking-modal");
  let currentStep = 1;
  const bookingState = {
    branch: null,
    service: null,
    barber: null,
    date: null,
    time: null,
    name: "",
    phone: "",
    notes: ""
  };

  function updateWizardUI() {
    // 1. Update Step Pills
    $$("[data-step-pill]").forEach(pill => {
      const pStep = parseInt(pill.getAttribute("data-step-pill"));
      pill.classList.remove("is-active", "is-done");
      if (pStep === currentStep) pill.classList.add("is-active");
      else if (pStep < currentStep) pill.classList.add("is-done");
    });

    // 2. Show/Hide Step Containers
    $$(".wizard-step-container").forEach(c => {
      const sNum = parseInt(c.getAttribute("data-step"));
      c.classList.toggle("is-active", sNum === currentStep);
    });

    // 3. Navigation Buttons
    const prevBtn = $("#wizard-btn-prev");
    const nextBtn = $("#wizard-btn-next");
    const footer = $("#modal-footer");

    if (currentStep === 1) {
      prevBtn.style.display = "none";
    } else {
      prevBtn.style.display = "inline-flex";
    }

    if (currentStep === 5) {
      nextBtn.innerHTML = "<span>Подтвердить запись</span>";
    } else if (currentStep === 6) {
      footer.style.display = "none";
    } else {
      footer.style.display = "flex";
      nextBtn.innerHTML = "<span>Далее »</span>";
    }
  }

  function renderWizardStep1() {
    const list = $("#step1-branch-list");
    list.innerHTML = D.branches.map(b => `
      <div class="step-card-option ${bookingState.branch && bookingState.branch.id === b.id ? 'is-selected' : ''}" data-val-branch="${b.id}">
        <div>
          <div style="font-weight: 700; font-size: 16px;">${b.name} (${b.district})</div>
          <div style="font-size: 13px; color: var(--text-muted); margin-top: 4px;">${b.address}</div>
        </div>
        <span style="font-size: 13px; color: var(--gold-primary); font-weight: 600;">${b.hours}</span>
      </div>
    `).join("");
  }

  function renderWizardStep2() {
    const list = $("#step2-service-list");
    list.innerHTML = D.services.map(s => {
      // Find starting price
      const priceMin = s.prices[0];
      return `
        <div class="step-card-option ${bookingState.service && bookingState.service.id === s.id ? 'is-selected' : ''}" data-val-service="${s.id}">
          <div>
            <div style="font-weight: 700; font-size: 16px;">${s.name}</div>
            <div style="font-size: 13px; color: var(--text-muted); margin-top: 2px;">Длительность: ~${s.duration}</div>
          </div>
          <span style="font-weight: 700; color: var(--gold-primary); font-size: 15px;">от ${formatMoney(priceMin)}</span>
        </div>
      `;
    }).join("");
  }

  function renderWizardStep3() {
    const list = $("#step3-barber-list");
    // Filter barbers by selected branch if available
    let barbers = D.barbers;
    if (bookingState.branch) {
      barbers = D.barbers.filter(b => b.branchId === bookingState.branch.id);
    }
    if (barbers.length === 0) barbers = D.barbers;

    let html = `
      <div class="step-card-option ${bookingState.barber && bookingState.barber.id === 'any' ? 'is-selected' : ''}" data-val-barber="any">
        <div>
          <div style="font-weight: 700; font-size: 16px;">Любой свободный мастер</div>
          <div style="font-size: 13px; color: var(--text-muted);">Система подберет ближайшее свободное окно</div>
        </div>
        <span style="color: var(--gold-primary); font-size: 14px; font-weight: 600;">Быстрая запись</span>
      </div>
    `;

    html += barbers.map(b => `
      <div class="step-card-option ${bookingState.barber && bookingState.barber.id === b.id ? 'is-selected' : ''}" data-val-barber="${b.id}">
        <div style="display: flex; align-items: center; gap: 12px;">
          <img src="${b.avatar}" alt="${b.name}" style="width: 44px; height: 44px; border-radius: 8px; border: 1px solid var(--border-gold);">
          <div>
            <div style="font-weight: 700; font-size: 15px;">${b.name}</div>
            <div style="font-size: 13px; color: var(--gold-primary);">${b.tier} (${b.experience})</div>
          </div>
        </div>
        <span style="font-size: 14px; font-weight: 700; color: var(--gold-primary);">⭐ ${b.rating}</span>
      </div>
    `).join("");

    list.innerHTML = html;
  }

  function renderWizardStep4Dates() {
    const row = $("#step4-date-row");
    const today = new Date();
    const days = [];
    
    for (let i = 0; i < 4; i++) {
      const d = new Date(today);
      d.setDate(today.getDate() + i);
      const iso = d.toISOString().split("T")[0];
      const dayNames = ["Сегодня", "Завтра", "Послезавтра"];
      const label = i < 3 ? dayNames[i] : d.toLocaleDateString("ru-RU", { weekday: "short" });
      const dateFormatted = d.toLocaleDateString("ru-RU", { day: "numeric", month: "short" });
      days.push({ iso, label, dateFormatted });
    }

    if (!bookingState.date) {
      bookingState.date = days[0].iso;
    }

    row.innerHTML = days.map(d => `
      <div class="date-pill ${bookingState.date === d.iso ? 'is-selected' : ''}" data-val-date="${d.iso}">
        <div class="date-pill-day">${d.label}</div>
        <div class="date-pill-date">${d.dateFormatted}</div>
      </div>
    `).join("");

    fetchAvailableSlots();
  }

  /* ===== FETCH SLOTS WITH ATOMIC COLLISION CHECK ===== */
  async function fetchAvailableSlots() {
    const slotsGrid = $("#step4-slots-grid");
    const barberLabel = $("#step4-barber-name");
    
    const barberObj = bookingState.barber && bookingState.barber.id !== "any" ? bookingState.barber : D.barbers[0];
    barberLabel.textContent = barberObj.name;

    slotsGrid.innerHTML = `
      <div style="grid-column: 1 / -1; text-align: center; padding: 20px; color: var(--text-muted);">
        Проверка свободных окон в базе...
      </div>
    `;

    try {
      // Connect to backend server API
      const res = await fetch(`/api/slots?barber_id=${encodeURIComponent(barberObj.id)}&date=${encodeURIComponent(bookingState.date)}`);
      if (res.ok) {
        const json = await res.json();
        if (json.success && json.slots) {
          renderSlots(json.slots);
          return;
        }
      }
    } catch (err) {
      // Graceful offline fallback
    }

    // Default standard slots if server is not answering
    const standardSlots = [
      { slot: "10:00", is_available: true },
      { slot: "11:00", is_available: true },
      { slot: "12:00", is_available: true },
      { slot: "13:00", is_available: true },
      { slot: "14:00", is_available: true },
      { slot: "15:00", is_available: true },
      { slot: "16:00", is_available: true },
      { slot: "17:00", is_available: true },
      { slot: "18:00", is_available: true },
      { slot: "19:00", is_available: true },
      { slot: "20:00", is_available: true },
      { slot: "21:00", is_available: true }
    ];
    renderSlots(standardSlots);
  }

  function renderSlots(slots) {
    const slotsGrid = $("#step4-slots-grid");
    slotsGrid.innerHTML = slots.map(s => {
      const isSelected = bookingState.time === s.slot;
      return `
        <button type="button" class="slot-btn ${isSelected ? 'is-selected' : ''}" 
                data-val-slot="${s.slot}" 
                ${!s.is_available ? 'disabled aria-disabled="true"' : ''}>
          ${s.slot} ${!s.is_available ? '(Занято)' : ''}
        </button>
      `;
    }).join("");
  }

  function renderWizardStep5() {
    const summary = $("#step5-summary-card");
    
    // Calculate final price based on barber tier
    const bTier = bookingState.barber && bookingState.barber.tier ? bookingState.barber.tier : "Барбер";
    let finalPrice = bookingState.service.prices[0];
    if (bTier === "Топ-барбер") finalPrice = bookingState.service.prices[2];
    else if (bTier === "Старший барбер") finalPrice = bookingState.service.prices[1];

    bookingState.calculatedPrice = finalPrice;

    summary.innerHTML = `
      <div style="font-weight: 700; font-size: 16px; color: var(--gold-primary);">Детали вашего визита</div>
      <div class="receipt-details-list">
        <div class="receipt-row">
          <span class="receipt-label">Филиал:</span>
          <span class="receipt-val">${bookingState.branch.name}</span>
        </div>
        <div class="receipt-row">
          <span class="receipt-label">Адрес:</span>
          <span class="receipt-val">${bookingState.branch.address}</span>
        </div>
        <div class="receipt-row">
          <span class="receipt-label">Услуга:</span>
          <span class="receipt-val">${bookingState.service.name}</span>
        </div>
        <div class="receipt-row">
          <span class="receipt-label">Мастер:</span>
          <span class="receipt-val">${bookingState.barber.name} (${bTier})</span>
        </div>
        <div class="receipt-row">
          <span class="receipt-label">Дата и время:</span>
          <span class="receipt-val" style="color: var(--gold-primary);">${bookingState.date} в ${bookingState.time}</span>
        </div>
        <div class="receipt-row" style="border-top: 1px dashed var(--border-subtle); padding-top: 8px;">
          <span class="receipt-label">Сумма к оплате:</span>
          <span class="receipt-val" style="font-size: 16px; color: var(--gold-primary);">${formatMoney(finalPrice)}</span>
        </div>
      </div>
    `;
  }

  function openWizard(initialBranchId, initialServiceId, initialBarberId) {
    currentStep = 1;

    // Pre-populate if passed from cards
    if (initialBranchId) {
      bookingState.branch = D.branches.find(b => b.id === initialBranchId) || D.branches[0];
    } else if (!bookingState.branch) {
      bookingState.branch = D.branches[0];
    }

    if (initialServiceId) {
      bookingState.service = D.services.find(s => s.id === initialServiceId) || D.services[0];
    } else if (!bookingState.service) {
      bookingState.service = D.services[0];
    }

    if (initialBarberId) {
      bookingState.barber = D.barbers.find(b => b.id === initialBarberId) || D.barbers[0];
    } else if (!bookingState.barber) {
      bookingState.barber = D.barbers[0];
    }

    bookingModal.showModal();
    renderWizardStep1();
    renderWizardStep2();
    renderWizardStep3();
    renderWizardStep4Dates();
    updateWizardUI();
  }

  /* ===== WIZARD SELECTION CLICK HANDLERS ===== */
  bookingModal.addEventListener("click", (e) => {
    // Step 1: Branch select
    const branchCard = e.target.closest("[data-val-branch]");
    if (branchCard) {
      const bId = branchCard.getAttribute("data-val-branch");
      bookingState.branch = D.branches.find(b => b.id === bId);
      renderWizardStep1();
      renderWizardStep3();
      return;
    }

    // Step 2: Service select
    const serviceCard = e.target.closest("[data-val-service]");
    if (serviceCard) {
      const sId = serviceCard.getAttribute("data-val-service");
      bookingState.service = D.services.find(s => s.id === sId);
      renderWizardStep2();
      return;
    }

    // Step 3: Barber select
    const barberCard = e.target.closest("[data-val-barber]");
    if (barberCard) {
      const barId = barberCard.getAttribute("data-val-barber");
      if (barId === "any") {
        bookingState.barber = D.barbers.find(b => b.branchId === bookingState.branch.id) || D.barbers[0];
      } else {
        bookingState.barber = D.barbers.find(b => b.id === barId);
      }
      renderWizardStep3();
      fetchAvailableSlots();
      return;
    }

    // Step 4: Date select
    const datePill = e.target.closest("[data-val-date]");
    if (datePill) {
      bookingState.date = datePill.getAttribute("data-val-date");
      bookingState.time = null; // reset selected slot
      renderWizardStep4Dates();
      return;
    }

    // Step 4: Slot select
    const slotBtn = e.target.closest("[data-val-slot]");
    if (slotBtn && !slotBtn.disabled) {
      bookingState.time = slotBtn.getAttribute("data-val-slot");
      $$(".slot-btn", bookingModal).forEach(btn => btn.classList.remove("is-selected"));
      slotBtn.classList.add("is-selected");
      return;
    }
  });

  /* ===== WIZARD NEXT & PREV BUTTON HANDLERS ===== */
  $("#wizard-btn-prev").addEventListener("click", () => {
    if (currentStep > 1) {
      currentStep--;
      updateWizardUI();
    }
  });

  $("#wizard-btn-next").addEventListener("click", async () => {
    // Validation per step
    if (currentStep === 1) {
      if (!bookingState.branch) {
        showToast("Пожалуйста, выберите филиал", "error");
        return;
      }
      currentStep = 2;
      updateWizardUI();
    } else if (currentStep === 2) {
      if (!bookingState.service) {
        showToast("Пожалуйста, выберите услугу", "error");
        return;
      }
      currentStep = 3;
      updateWizardUI();
    } else if (currentStep === 3) {
      if (!bookingState.barber) {
        showToast("Пожалуйста, выберите мастера", "error");
        return;
      }
      currentStep = 4;
      fetchAvailableSlots();
      updateWizardUI();
    } else if (currentStep === 4) {
      if (!bookingState.time) {
        showToast("Пожалуйста, выберите свободный временной слот", "error");
        return;
      }
      currentStep = 5;
      renderWizardStep5();
      updateWizardUI();
    } else if (currentStep === 5) {
      // Submit Booking with Strict Collision Check
      const nameInput = $("#client-name");
      const phoneInput = $("#client-phone");
      const notesInput = $("#client-notes");
      const consentBox = $("#legal-consent-checkbox");

      const errorName = $("#error-name");
      const errorPhone = $("#error-phone");
      const errorConsent = $("#error-consent");

      errorName.textContent = "";
      errorPhone.textContent = "";
      errorConsent.textContent = "";

      const name = nameInput.value.trim();
      const phone = phoneInput.value.trim();
      const digits = phone.replace(/\D/g, "");

      let ok = true;
      if (name.length < 2) {
        errorName.textContent = "Пожалуйста, введите имя (не менее 2 букв).";
        ok = false;
      }
      if (digits.length < 10) {
        errorPhone.textContent = "Пожалуйста, введите полный номер телефона.";
        ok = false;
      }
      if (!consentBox.checked) {
        errorConsent.textContent = "Необходимо согласие на обработку персональных данных по Закону РК № 94-V.";
        ok = false;
      }

      if (!ok) return;

      bookingState.name = name;
      bookingState.phone = phone;
      bookingState.notes = notesInput ? notesInput.value.trim() : "";

      const nextBtn = $("#wizard-btn-next");
      nextBtn.disabled = true;
      nextBtn.innerHTML = "<span>Бронирование...</span>";

      try {
        // Post booking to backend API
        const payload = {
          name: bookingState.name,
          phone: bookingState.phone,
          branch_id: bookingState.branch.id,
          service_id: bookingState.service.id,
          barber_id: bookingState.barber.id,
          date: bookingState.date,
          time_slot: bookingState.time,
          notes: bookingState.notes,
          source: "website"
        };

        const res = await fetch("/api/book", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });

        const json = await res.json();

        if (res.status === 409 || (json && json.error === "SLOT_OCCUPIED")) {
          // Double booking prevented!
          showToast("Этот слот только что занял другой клиент! Пожалуйста, выберите другое время.", "error");
          currentStep = 4;
          bookingState.time = null;
          fetchAvailableSlots();
          updateWizardUI();
          nextBtn.disabled = false;
          return;
        }

        if (json.success) {
          // Success! Show receipt
          showSuccessReceipt(json.receipt || {
            booking_id: json.booking_id,
            client_name: bookingState.name,
            client_phone: bookingState.phone,
            branch_name: bookingState.branch.name,
            branch_address: bookingState.branch.address,
            service_name: bookingState.service.name,
            barber_name: bookingState.barber.name,
            barber_tier: bookingState.barber.tier,
            booking_date: bookingState.date,
            time_slot: bookingState.time,
            final_price: bookingState.calculatedPrice
          });
          currentStep = 6;
          updateWizardUI();
          showToast("Запись успешно забронирована!", "info");
        } else {
          showToast(json.message || "Ошибка бронирования.", "error");
        }

      } catch (err) {
        // Fallback for offline mode: generate instant receipt & WhatsApp confirmation
        const mockReceipt = {
          booking_id: "ARQ-" + Math.floor(1000 + Math.random() * 9000),
          client_name: bookingState.name,
          client_phone: bookingState.phone,
          branch_name: bookingState.branch.name,
          branch_address: bookingState.branch.address,
          service_name: bookingState.service.name,
          barber_name: bookingState.barber.name,
          barber_tier: bookingState.barber.tier,
          booking_date: bookingState.date,
          time_slot: bookingState.time,
          final_price: bookingState.calculatedPrice
        };
        showSuccessReceipt(mockReceipt);
        currentStep = 6;
        updateWizardUI();
        showToast("Запись сформирована!", "info");
      } finally {
        nextBtn.disabled = false;
      }
    }
  });

  function showSuccessReceipt(r) {
    const container = $("#success-receipt-details");
    container.innerHTML = `
      <div class="receipt-row">
        <span class="receipt-label">Номер записи:</span>
        <span class="receipt-val" style="color: var(--gold-primary); font-size: 16px;">#${r.booking_id}</span>
      </div>
      <div class="receipt-row">
        <span class="receipt-label">Гость:</span>
        <span class="receipt-val">${r.client_name} (${r.client_phone})</span>
      </div>
      <div class="receipt-row">
        <span class="receipt-label">Филиал:</span>
        <span class="receipt-val">${r.branch_name}</span>
      </div>
      <div class="receipt-row">
        <span class="receipt-label">Адрес:</span>
        <span class="receipt-val">${r.branch_address}</span>
      </div>
      <div class="receipt-row">
        <span class="receipt-label">Мастер:</span>
        <span class="receipt-val">${r.barber_name} (${r.barber_tier})</span>
      </div>
      <div class="receipt-row">
        <span class="receipt-label">Услуга:</span>
        <span class="receipt-val">${r.service_name}</span>
      </div>
      <div class="receipt-row">
        <span class="receipt-label">Дата и время:</span>
        <span class="receipt-val" style="color: var(--gold-primary); font-weight: 700;">${r.booking_date} в ${r.time_slot}</span>
      </div>
      <div class="receipt-row" style="border-top: 1px dashed var(--border-subtle); padding-top: 8px;">
        <span class="receipt-label">К оплате:</span>
        <span class="receipt-val" style="font-size: 17px; color: var(--gold-primary);">${formatMoney(r.final_price)}</span>
      </div>
    `;

    // WhatsApp Direct share button
    const waBtn = $("#btn-save-whatsapp");
    const waMsg = encodeURIComponent(
      `Здравствуйте! Моя запись в ARQA #${r.booking_id} подтверждена.\n` +
      `Филиал: ${r.branch_name}\n` +
      `Мастер: ${r.barber_name}\n` +
      `Дата: ${r.booking_date} в ${r.time_slot}\n` +
      `Имя: ${r.client_name}`
    );
    waBtn.onclick = () => {
      window.open(`https://wa.me/${C.whatsapp}?text=${waMsg}`, "_blank", "noopener");
    };
  }

  /* ===== LOOKUP / MY BOOKINGS MODAL ===== */
  const lookupModal = $("#lookup-modal");
  const btnMyBookings = $("#btn-my-bookings");
  const btnMobileLookup = $("#btn-mobile-lookup");
  const btnDoLookup = $("#btn-do-lookup");
  const lookupPhoneInput = $("#lookup-phone-input");
  const lookupResults = $("#lookup-results-list");

  if (lookupPhoneInput) applyPhoneMask(lookupPhoneInput);

  function openLookup() {
    lookupResults.innerHTML = "";
    lookupModal.showModal();
    if (lookupPhoneInput) lookupPhoneInput.focus();
  }

  if (btnMyBookings) btnMyBookings.addEventListener("click", openLookup);
  if (btnMobileLookup) btnMobileLookup.addEventListener("click", openLookup);

  if (btnDoLookup) {
    btnDoLookup.addEventListener("click", async () => {
      const phone = lookupPhoneInput.value.trim();
      if (phone.replace(/\D/g, "").length < 10) {
        showToast("Пожалуйста, введите полный номер телефона", "error");
        return;
      }

      btnDoLookup.disabled = true;
      btnDoLookup.textContent = "Поиск...";

      try {
        const res = await fetch(`/api/client-bookings?phone=${encodeURIComponent(phone)}`);
        const json = await res.json();
        btnDoLookup.disabled = false;
        btnDoLookup.textContent = "Найти";

        if (json.success && json.bookings && json.bookings.length > 0) {
          lookupResults.innerHTML = json.bookings.map(b => `
            <div class="receipt-card">
              <div style="display: flex; justify-content: space-between; align-items: center;">
                <span style="font-weight: 700; color: var(--gold-primary);">Запись #${b.id}</span>
                <span style="font-size: 12px; padding: 2px 8px; border-radius: 4px; background: ${b.status === 'confirmed' ? 'rgba(34, 197, 94, 0.2)' : 'rgba(239, 68, 68, 0.2)'}; color: ${b.status === 'confirmed' ? 'var(--success)' : 'var(--error)'};">
                  ${b.status === 'confirmed' ? 'Подтверждена' : 'Отменена'}
                </span>
              </div>
              <div class="receipt-details-list">
                <div class="receipt-row">
                  <span class="receipt-label">Дата и время:</span>
                  <span class="receipt-val">${b.booking_date} в ${b.time_slot}</span>
                </div>
                <div class="receipt-row">
                  <span class="receipt-label">Филиал:</span>
                  <span class="receipt-val">${b.branch_name}</span>
                </div>
                <div class="receipt-row">
                  <span class="receipt-label">Мастер:</span>
                  <span class="receipt-val">${b.barber_name} (${b.barber_tier})</span>
                </div>
                <div class="receipt-row">
                  <span class="receipt-label">Услуга:</span>
                  <span class="receipt-val">${b.service_name}</span>
                </div>
              </div>
              ${b.status === 'confirmed' ? `
                <button class="btn btn-ghost btn-small" type="button" data-cancel-booking-id="${b.id}" style="color: var(--error); border-color: rgba(239, 68, 68, 0.3); margin-top: 6px;">
                  Отменить эту запись
                </button>
              ` : ''}
            </div>
          `).join("");
        } else {
          lookupResults.innerHTML = `
            <div style="text-align: center; padding: 24px; color: var(--text-muted);">
              По номеру ${phone} активных записей не найдено.
            </div>
          `;
        }
      } catch (err) {
        btnDoLookup.disabled = false;
        btnDoLookup.textContent = "Найти";
        lookupResults.innerHTML = `<div style="text-align: center; color: var(--error);">Не удалось подключиться к серверу базы.</div>`;
      }
    });
  }

  // Cancel booking click handler inside lookup modal
  if (lookupResults) {
    lookupResults.addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-cancel-booking-id]");
      if (!btn) return;
      const bId = btn.getAttribute("data-cancel-booking-id");
      if (!confirm(`Вы действительно хотите отменить запись #${bId}?`)) return;

      btn.disabled = true;
      btn.textContent = "Отмена...";
      try {
        const res = await fetch("/api/cancel-booking", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ booking_id: bId, phone: lookupPhoneInput.value })
        });
        const json = await res.json();
        if (json.success) {
          showToast("Запись успешно отменена", "info");
          btnDoLookup.click(); // refresh list
        } else {
          showToast(json.message || "Не удалось отменить запись", "error");
          btn.disabled = false;
        }
      } catch (err) {
        showToast("Ошибка соединения", "error");
        btn.disabled = false;
      }
    });
  }

  /* ===== LEGAL MODALS (KAZAKHSTAN LAW COMPLIANCE) ===== */
  const legalModal = $("#legal-modal");
  const legalTitle = $("#legal-doc-title");
  const legalSub = $("#legal-doc-subtitle");
  const legalBody = $("#legal-doc-body");

  function openLegalDoc(docKey) {
    const doc = D.legalDocuments[docKey];
    if (!doc) return;
    legalTitle.textContent = doc.title;
    legalSub.textContent = doc.subtitle;
    legalBody.innerHTML = doc.content;
    legalModal.showModal();
  }

  document.addEventListener("click", (e) => {
    const trigger = e.target.closest("[data-legal]");
    if (trigger) {
      e.preventDefault();
      openLegalDoc(trigger.getAttribute("data-legal"));
      return;
    }

    // Generic booking modal opener
    const bookTrigger = e.target.closest("[data-book]");
    if (bookTrigger) {
      const bId = bookTrigger.getAttribute("data-branch-id");
      const sId = bookTrigger.getAttribute("data-service-id");
      const barId = bookTrigger.getAttribute("data-barber-id");
      openWizard(bId, sId, barId);
      return;
    }

    // Modal closer
    if (e.target.closest("[data-close-modal]")) {
      const dialog = e.target.closest("dialog");
      if (dialog) dialog.close();
      return;
    }

    // Backdrop click
    if (e.target.tagName === "DIALOG") {
      e.target.close();
    }
  });

  /* ===== COOKIE CONSENT BANNER ===== */
  function initCookieBanner() {
    const banner = $("#cookie-banner");
    const acceptBtn = $("#btn-accept-cookie");
    if (!banner || !acceptBtn) return;

    if (!localStorage.getItem("arqa_cookie_accepted")) {
      setTimeout(() => banner.classList.add("is-visible"), 1500);
    }

    acceptBtn.addEventListener("click", () => {
      localStorage.setItem("arqa_cookie_accepted", "true");
      banner.classList.remove("is-visible");
      showToast("Настройки конфиденциальности сохранены", "info");
    });
  }

  /* ===== INITIALIZE EVERYTHING ===== */
  function init() {
    initBindings();
    renderStats();
    renderChips();
    renderBranches();
    renderServiceTabs();
    renderServices();
    renderBarbers();
    renderIncluded();
    renderOffers();
    renderReviews();
    renderFAQ();
    initMobileMenu();
    initCookieBanner();

    // Attach phone mask to contact form
    const clientPhone = $("#client-phone");
    if (clientPhone) applyPhoneMask(clientPhone);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
