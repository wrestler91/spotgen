// Минимальная замена DOM: только то, что используют тестируемые модули.
export function fakeElement(tag) {
  const listeners = {};
  const attributes = {};
  const classes = new Set();
  return {
    tag, children: [], dataset: {}, value: "", textContent: "", className: "", hidden: false,
    scrollLeft: 0, clientWidth: 300, offsetWidth: 100, offsetLeft: 0,
    classList: {
      add: (name) => classes.add(name),
      toggle: (name, on) => (on ? classes.add(name) : classes.delete(name)),
      contains: (name) => classes.has(name),
    },
    append(...nodes) { this.children.push(...nodes); },
    replaceChildren(...nodes) { this.children = nodes; },
    setAttribute(name, value) { attributes[name] = String(value); },
    getAttribute: (name) => attributes[name] ?? null,
    removeAttribute(name) { delete attributes[name]; },
    addEventListener(type, fn) { listeners[type] = fn; },
    fire(type) { listeners[type]?.(); },
  };
}

export function find(node, key) {
  if (node?.dataset?.key === key) return node;
  for (const child of node?.children ?? []) {
    const found = find(child, key);
    if (found) return found;
  }
  return null;
}

export function installDom(t) {
  globalThis.document = {
    createElement: fakeElement,
    createElementNS: (_, tag) => fakeElement(tag),
    body: fakeElement("body"),
  };
  t.after(() => { delete globalThis.document; });
}
