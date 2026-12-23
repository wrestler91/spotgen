// Создание узлов только через textContent: данные не попадают в разметку строкой.
export function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) {
    node.className = className;
  }
  if (text !== undefined) {
    node.textContent = text;
  }
  return node;
}

export function button(text, onClick, className = "btn", key = "") {
  const node = el("button", className, text);
  node.type = "button";
  if (key) {
    node.dataset.key = key;
  }
  node.addEventListener("click", onClick);
  return node;
}

export function iconButton(label, onClick, key) {
  const node = button("×", onClick, "btn btn-icon", key);
  node.setAttribute("aria-label", label);
  node.title = label;
  return node;
}

// options: [{value, label}]; значение select — строка, наружу уходит строка.
export function select(options, value, onChange, key) {
  const node = el("select", "control");
  node.dataset.key = key;
  for (const item of options) {
    const option = el("option", "", item.label);
    option.value = String(item.value);
    node.append(option);
  }
  node.value = value === null || value === undefined ? "" : String(value);
  node.addEventListener("change", () => onChange(node.value));
  return node;
}

export function seatSelect(seats, value, blankLabel, onChange, key) {
  const options = [{ value: "", label: blankLabel }, ...seats.map((s) => ({ value: s, label: String(s) }))];
  return select(options, value, (raw) => onChange(raw === "" ? null : Number(raw)), key);
}

export function checkbox(label, checked, onChange, key) {
  const wrap = el("label", "check");
  const input = el("input", "check-input");
  input.type = "checkbox";
  input.checked = checked;
  input.dataset.key = key;
  input.addEventListener("change", () => onChange(input.checked));
  wrap.append(input, el("span", "check-label", label));
  return wrap;
}

export function radio(name, label, checked, onChange, key) {
  const wrap = el("label", "check");
  const input = el("input", "check-input");
  input.type = "radio";
  input.name = name;
  input.checked = checked;
  input.dataset.key = key;
  input.addEventListener("change", () => input.checked && onChange());
  wrap.append(input, el("span", "check-label", label));
  return wrap;
}

export function textArea(value, placeholder, onChange, key, rows = 3) {
  const node = el("textarea", "control control-text");
  node.rows = rows;
  node.value = value ?? "";
  node.placeholder = placeholder;
  node.dataset.key = key;
  node.addEventListener("change", () => onChange(node.value));
  return node;
}

export function textInput(value, placeholder, onChange, key) {
  const node = el("input", "control");
  node.type = "text";
  node.value = value ?? "";
  node.placeholder = placeholder;
  node.dataset.key = key;
  node.addEventListener("change", () => onChange(node.value));
  return node;
}

// Подпись + элемент; обязательные поля помечены.
export function labelled(text, control, { required = false, hint = "" } = {}) {
  const wrap = el("label", "field");
  const caption = el("span", "field-caption", text);
  if (required) {
    caption.append(el("span", "req", " *"));
  }
  wrap.append(caption, control);
  if (hint) {
    wrap.append(el("span", "field-hint", hint));
  }
  return wrap;
}

export function block(legend, field, { required = false, note = "" } = {}) {
  const set = el("fieldset", "block");
  set.dataset.field = field;
  const caption = el("legend", "block-legend", legend);
  if (required) {
    caption.append(el("span", "req", " *"));
  }
  set.append(caption);
  if (note) {
    set.append(el("p", "block-note", note));
  }
  return set;
}

export function removeAt(items, index) {
  return items.filter((_, i) => i !== index);
}

export function replaceAt(items, index, value) {
  return items.map((item, i) => (i === index ? value : item));
}
