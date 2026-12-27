/* Two small helpers for building elements. Text is always set as text, never as HTML. */

export const byId = (id) => document.getElementById(id);

/** element("p", { class: "small" }, "Text", childElement) */
export function element(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}
