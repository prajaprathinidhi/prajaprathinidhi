// Linked selects: a select with data-parent refills from data-url when its parent changes.
for (const select of document.querySelectorAll("select[data-parent]")) {
  const parent = document.getElementById(select.dataset.parent);
  const placeholder = select.options[0].textContent;
  let latest = 0;

  const refill = async (selected = "") => {
    const request = ++latest;
    select.replaceChildren(new Option(placeholder, ""));
    select.disabled = true;
    if (parent.value) {
      try {
        const response = await fetch(select.dataset.url + encodeURIComponent(parent.value));
        if (!response.ok) throw new Error(response.status);
        const places = await response.json();
        if (request !== latest) return; // the parent changed again meanwhile
        for (const place of places) select.add(new Option(place.name, place.id));
        select.disabled = false;
        select.value = selected;
        if (select.selectedIndex < 0) select.value = "";
      } catch {
        if (request !== latest) return;
        select.options[0].textContent = "Could not load. Reload the page.";
      }
    }
    select.dispatchEvent(new Event("change"));
  };

  let first = select.dataset.selected || "";
  parent.addEventListener("change", () => {
    refill(first);
    if (parent.value) first = ""; // the saved value applies to the first load only
  });
}
for (const id of ["pick-district", "f-district"]) {
  document.getElementById(id)?.dispatchEvent(new Event("change"));
}

// Admin form: show only the location fields the chosen position needs.
const role = document.getElementById("role");
if (role) {
  const update = () => {
    const scope = role.selectedOptions[0]?.dataset.scope;
    for (const field of document.querySelectorAll("[data-scopes]")) {
      field.hidden = !field.dataset.scopes.split(" ").includes(scope);
    }
  };
  role.addEventListener("change", update);
  update();
}

for (const form of document.querySelectorAll("form[data-confirm]")) {
  form.addEventListener("submit", (event) => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  });
}
