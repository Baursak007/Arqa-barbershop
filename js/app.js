"use strict";

const $ = (selector) => document.querySelector(selector);
const dialog = $("#booking-dialog");
const form = $("#booking-form");
const manage = $("#manage-form");
const fields = form.elements;
const result = $("#booking-result");
const controls = [...form.querySelectorAll("fieldset")];
const slots = $("#slot-list");
const feedback = $("#dialog-message");
const next = $("#booking-next");
const back = $("#booking-back");
const cancel = $("#cancel-booking");
const cancelCheck = $("#confirm-cancel");
const currency = new Intl.NumberFormat("ru-KZ");
const dateFormat = new Intl.DateTimeFormat("ru-KZ", {dateStyle: "long", timeZone: "UTC"});
const shopToday = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Asia/Almaty", year: "numeric", month: "2-digit", day: "2-digit",
});

let catalog = {branches: [], services: [], barbers: []};
let online = false;
let step = 0;
let sending = false;
let accessCode = "";
let slotRequest;
let openingControl;

class ApiError extends Error {
  constructor(payload) {
    super(payload.message || "Сервис временно недоступен.");
    this.code = payload.error;
  }
}

async function api(route, data, signal) {
  const response = await fetch(new URL(`api/${route}`, document.baseURI), {
    signal,
    ...(data ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)} : {}),
  });
  if (!response.headers.get("content-type")?.startsWith("application/json")) {
    throw new Error("API unavailable");
  }
  const payload = await response.json();
  if (!response.ok || !payload.success) throw new ApiError(payload);
  return payload;
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function action(text, detail) {
  const link = element("a", "↗", "row-action");
  link.href = "#booking";
  link.dataset.book = "";
  Object.assign(link.dataset, detail);
  link.setAttribute("aria-label", text);
  return link;
}

function serviceAction(service) {
  const link = action(`Записаться: ${service.name}`, {service: service.id});
  if (service.id === "srv-father-son") {
    delete link.dataset.book;
    link.href = "https://wa.me/77064212067?text=" + encodeURIComponent("Здравствуйте! Хочу записаться на «Папа + сын».");
    link.setAttribute("aria-label", `Записаться через WhatsApp: ${service.name}`);
  }
  return link;
}

function row(title, subtitle, link, price) {
  const article = element("article", "", "list-row");
  const description = element("div");
  description.append(element("h3", title), element("p", subtitle));
  article.append(description);
  if (price) article.append(element("span", price, "list-price"));
  article.append(link);
  return article;
}

function filters(target, options, initial, select) {
  const buttons = options.map((label) => {
    const button = element("button", label);
    button.type = "button";
    button.setAttribute("aria-pressed", String(label === initial));
    button.addEventListener("click", () => {
      buttons.forEach((item) => item.setAttribute("aria-pressed", String(item === button)));
      select(label);
    });
    return button;
  });
  target.replaceChildren(...buttons);
  select(initial);
}

function priceText(amount) {
  return `${currency.format(amount)} ₸`;
}

function exactPrice(service, barber) {
  if (barber.tier === "Топ-барбер") return service.price_top;
  if (barber.tier === "Старший барбер") return service.price_barber;
  return service.price_junior;
}

function options(select, items, preferred, label = (item) => item.name) {
  select.replaceChildren(...items.map((item) => new Option(label(item), item.id)));
  if (items.some((item) => item.id === preferred)) select.value = preferred;
}

function renderCatalog() {
  const services = $("#service-list");
  const branches = $("#branch-list");
  const teamBranch = $("#team-branch");
  const initialBranch = "branch-esil";
  filters($("#service-filters"), ["Все", ...new Set(catalog.services.map((s) => s.category))], "Все", (category) => {
    const matching = catalog.services.filter((s) => category === "Все" || category === s.category);
    const primary = ["srv-haircut", "srv-beard", "srv-combo"];
    const ordered = [...matching.filter((s) => primary.includes(s.id)).sort((a, b) => primary.indexOf(a.id) - primary.indexOf(b.id)),
      ...matching.filter((s) => !primary.includes(s.id))];
    services.replaceChildren(...ordered.map((s) => row(
      s.name, `${s.category} · ${s.duration_min} мин${s.id === "srv-father-son" ? " · Запись в WhatsApp" : ""}`, serviceAction(s),
      `от ${priceText(Math.min(s.price_junior, s.price_barber, s.price_top))}`,
    )));
  });
  filters($("#branch-filters"), ["Все", ...new Set(catalog.branches.map((b) => b.district))], "Все", (district) => {
    branches.replaceChildren(...catalog.branches.filter((b) => district === "Все" || b.district === district).map((b) =>
      row(b.name, `${b.address} · ${b.hours}`, action(`Записаться в ${b.name}`, {branch: b.id})),
    ));
  });
  options(teamBranch, catalog.branches, initialBranch);
  function showTeam() {
    const people = catalog.barbers.filter((b) => b.branch_id === teamBranch.value);
    $("#team-list").replaceChildren(...people.map((b) => row(
      b.name, `${b.tier} · Опыт ${b.experience}`,
      action(`Записаться к мастеру ${b.name}`, {branch: b.branch_id, barber: b.id}),
    )));
  }
  teamBranch.addEventListener("change", showTeam);
  showTeam();
}

function message(text = "") {
  feedback.hidden = !text;
  feedback.textContent = text;
}

function dateLabel(value) {
  return dateFormat.format(new Date(`${value}T12:00:00Z`));
}

function selected() {
  return {
    branch: catalog.branches.find((item) => item.id === fields.branch_id.value),
    barber: catalog.barbers.find((item) => item.id === fields.barber_id.value),
    service: catalog.services.find((item) => item.id === fields.service_id.value),
  };
}

function refreshPrice() {
  const {barber, service} = selected();
  $("#selected-price").textContent = barber && service ? `${priceText(exactPrice(service, barber))} · ${service.duration_min} мин` : "";
}

function setBarbers(preferred) {
  options(fields.barber_id, catalog.barbers.filter((b) => b.branch_id === fields.branch_id.value), preferred,
    (b) => `${b.name} · ${b.tier}`);
  refreshPrice();
}

function showPanel(panel, title) {
  for (const id of ["booking-form", "manage-form", "booking-result", "offline-booking"]) {
    document.getElementById(id).hidden = id !== panel;
  }
  $("#dialog-title").textContent = title;
  $("#dialog-progress").hidden = panel !== "booking-form";
}

function setStep(index, refreshSlots = true) {
  step = index;
  controls.forEach((field, i) => {
    field.hidden = i !== index;
    field.disabled = i !== index;
  });
  $("#dialog-progress").textContent = `Шаг ${index + 1} из 3`;
  back.hidden = index === 0;
  next.textContent = ["Выбрать время →", "Продолжить →", "Подтвердить запись ↗"][index];
  if (index === 1 && refreshSlots) void loadSlots();
  if (index === 2) {
    const {branch, barber, service} = selected();
    $("#booking-summary").textContent = `${branch.name} · ${barber.name} · ${service.name} · ${dateLabel(fields.date.value)}, ${slots.querySelector(":checked").value} · ${priceText(exactPrice(service, barber))}`;
  }
}

async function loadSlots() {
  slotRequest?.abort();
  if (!fields.date.value || !fields.date.validity.valid) {
    slots.replaceChildren();
    return;
  }
  const request = new AbortController();
  slotRequest = request;
  const query = new URLSearchParams({
    barber_id: fields.barber_id.value, service_id: fields.service_id.value, date: fields.date.value,
  });
  slots.replaceChildren();
  message("Загружаем свободное время…");
  try {
    const payload = await api(`slots?${query}`, undefined, request.signal);
    if (request.signal.aborted) return;
    const times = payload.slots.filter((item) => item.is_available);
    const labels = times.map(({slot}, i) => {
      const input = element("input");
      input.type = "radio";
      input.name = "time_slot";
      input.value = slot;
      input.required = i === 0;
      const label = element("label");
      label.append(input, document.createTextNode(slot));
      return label;
    });
    slots.replaceChildren(...labels);
    message(times.length ? "" : "На эту дату нет свободных окон. Выберите другой день.");
  } catch (error) {
    if (request.signal.aborted) return;
    message(error instanceof ApiError ? error.message : "Не удалось загрузить время. Попробуйте ещё раз.");
    const retry = element("button", "Обновить время", "button button-outline");
    retry.type = "button";
    retry.addEventListener("click", loadSlots);
    slots.replaceChildren(retry);
  }
}

function showReceipt(receipt, code, existing = false) {
  const cancelled = receipt.status === "cancelled";
  const status = {confirmed: "Подтверждена", cancelled: "Отменена", completed: "Визит завершён"}[receipt.status] || "—";
  showPanel("booking-result", cancelled ? "Запись отменена" : existing ? "Ваша запись" : "Вы записаны");
  const entries = [
    ["Запись", `№${receipt.booking_id} · ${status}`],
    ["Дата и время", `${dateLabel(receipt.booking_date)}, ${receipt.time_slot}`],
    ["Филиал", `${receipt.branch_name} · ${receipt.branch_address}`],
    ["Мастер", receipt.barber_name], ["Услуга", receipt.service_name], ["Стоимость", priceText(receipt.final_price)],
  ];
  $("#receipt").replaceChildren(...entries.map(([label, value]) => {
    const entry = element("div");
    entry.append(element("dt", label), element("dd", value));
    return entry;
  }));
  $("#code-box").hidden = existing;
  $("#booking-code").value = existing ? "" : code;
  $("#cancel-box").hidden = !existing || !receipt.can_cancel;
  cancelCheck.checked = false;
  cancel.disabled = true;
  message(existing && receipt.status === "confirmed" && !receipt.can_cancel ? "Для отмены свяжитесь с администратором." : "");
  $("#dialog-title").focus();
}

function showDialog(trigger) {
  openingControl = trigger;
  dialog.showModal();
  $("#dialog-title").focus();
}

function openBooking(trigger) {
  message();
  if (!online) {
    showPanel("offline-booking", "Запись через WhatsApp");
  } else {
    form.reset();
    const {branch, service, barber} = trigger.dataset;
    options(fields.branch_id, catalog.branches, branch || "branch-esil");
    options(fields.service_id, catalog.services.filter((item) => item.id !== "srv-father-son"), service || "srv-haircut",
      (item) => `${item.name} · ${item.duration_min} мин`);
    setBarbers(barber);
    const today = shopToday.format(new Date());
    const lastDay = new Date(`${today}T12:00:00Z`);
    lastDay.setUTCDate(lastDay.getUTCDate() + catalog.booking_days - 1);
    fields.date.min = today;
    fields.date.max = lastDay.toISOString().slice(0, 10);
    fields.date.value = today;
    slots.replaceChildren();
    showPanel("booking-form", "Онлайн-запись");
    setStep(0);
  }
  showDialog(trigger);
}

document.addEventListener("click", (event) => {
  const trigger = event.target.closest("[data-book], [data-manage]");
  if (!trigger || !dialog.showModal || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  if (trigger.matches("[data-book]")) {
    openBooking(trigger);
  } else {
    manage.reset();
    message();
    showPanel("manage-form", "Управление записью");
    showDialog(trigger);
    manage.elements.code.focus();
  }
});

$("[data-close]").addEventListener("click", () => dialog.close());
dialog.addEventListener("cancel", (event) => { if (sending) event.preventDefault(); });
dialog.addEventListener("close", () => {
  slotRequest?.abort();
  accessCode = "";
  $("#booking-code").value = "";
  manage.reset();
  form.reset();
  openingControl?.focus();
});
fields.branch_id.addEventListener("change", () => setBarbers());
fields.service_id.addEventListener("change", refreshPrice);
fields.barber_id.addEventListener("change", refreshPrice);
fields.date.addEventListener("change", loadSlots);
back.addEventListener("click", () => {
  slotRequest?.abort();
  message();
  setStep(step - 1);
  controls[step].querySelector("select, input")?.focus();
});

function setSending(value) {
  sending = value;
  next.disabled = value;
  back.disabled = value;
  $("[data-close]").disabled = value;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (sending) return;
  const checkedSlot = slots.querySelector(":checked");
  if (step === 1 && !checkedSlot) {
    message("Выберите свободное время.");
    return;
  }
  if (step < 2) {
    message();
    setStep(step + 1);
    controls[step].querySelector("select, input")?.focus();
    return;
  }
  const payload = Object.fromEntries(["branch_id", "service_id", "barber_id", "date", "name", "phone"]
    .map((key) => [key, fields[key].value]));
  payload.time_slot = checkedSlot.value;
  payload.consent = fields.consent.checked;
  setSending(true);
  message("Подтверждаем запись…");
  try {
    const response = await api("book", payload);
    showReceipt(response.receipt, response.booking_code);
    form.reset();
  } catch (error) {
    if (error.code === "SLOT_OCCUPIED" || error.code === "INVALID_DATE") {
      setStep(1, false);
      await loadSlots();
      message(error.message);
      fields.date.focus();
    } else {
      message(error instanceof ApiError ? error.message : "Не удалось получить подтверждение. Уточните статус в WhatsApp, прежде чем повторять запись.");
    }
  } finally {
    setSending(false);
  }
});

manage.addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = manage.querySelector("button");
  if (sending) return;
  accessCode = manage.elements.code.value.trim();
  submit.disabled = true;
  setSending(true);
  message("Ищем запись…");
  try {
    const response = await api("booking", {code: accessCode});
    showReceipt(response.booking, accessCode, true);
  } catch (error) {
    message(error instanceof ApiError ? error.message : "Сервис временно недоступен. Напишите нам в WhatsApp.");
  } finally {
    submit.disabled = false;
    setSending(false);
  }
});

cancelCheck.addEventListener("change", () => { cancel.disabled = !cancelCheck.checked; });
cancel.addEventListener("click", async () => {
  if (sending || !cancelCheck.checked) return;
  setSending(true);
  cancel.disabled = true;
  try {
    const response = await api("cancel-booking", {code: accessCode});
    message(response.message);
    $("#dialog-title").textContent = "Запись отменена";
    $("#receipt dd").textContent = $("#receipt dd").textContent.replace(/ · .+$/, " · Отменена");
    $("#cancel-box").hidden = true;
    $("#dialog-title").focus();
  } catch (error) {
    message(error instanceof ApiError ? error.message : "Не удалось отменить запись. Попробуйте ещё раз или напишите в WhatsApp.");
    cancel.disabled = false;
  } finally {
    setSending(false);
  }
});

$("#copy-code").addEventListener("click", async () => {
  const input = $("#booking-code");
  try {
    await navigator.clipboard.writeText(input.value);
    message("Код скопирован.");
  } catch {
    input.focus();
    input.select();
    message("Код выделен. Скопируйте его.");
  }
});

async function init() {
  try {
    if (location.hostname.endsWith(".github.io")) throw new Error("Static site");
    catalog = await api("catalog", undefined, AbortSignal.timeout(2200));
    online = true;
  } catch {
    try {
      const response = await fetch("assets/catalog.json");
      if (!response.ok) throw new Error("Catalog unavailable");
      catalog = await response.json();
    } catch {
      for (const selector of ["#service-list", "#branch-list", "#team-list"]) {
        $(selector).textContent = "Каталог временно недоступен. Уточните детали в WhatsApp.";
      }
      return;
    }
  }
  renderCatalog();
  $("[data-manage]").hidden = !online;
}
void init();
