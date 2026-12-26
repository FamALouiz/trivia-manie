export const esc = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
export const button = (label, attrs, style = "") =>
  `<button class="button ${style}" ${attrs}>${label}</button>`;
export const action = (label, name, extra = "", style = "") =>
  button(label, `data-do="${name}" ${extra}`, style);

export function heading(name, title) {
  return `<p class="kicker">${esc(name)}</p><h1>${esc(title)}</h1>`;
}
