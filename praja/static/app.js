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

// Share: phones open their own share sheet; other devices get the menu in the page.
const share = document.querySelector("details.share");
if (share) {
  const { title, url } = share.dataset;
  if (navigator.share && matchMedia("(pointer: coarse)").matches) {
    share.querySelector("summary").addEventListener("click", (event) => {
      event.preventDefault();
      navigator.share({ title, text: title, url }).catch((error) => {
        if (error.name !== "AbortError") share.open = true; // closing the sheet is not a failure
      });
    });
  }
  const copy = share.querySelector("button");
  copy.hidden = false;
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(url);
      copy.textContent = copy.dataset.copied;
    } catch {
      prompt(copy.textContent, url);
    }
  });
  document.addEventListener("click", (event) => {
    if (!share.contains(event.target)) share.open = false;
  });
  share.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    share.open = false;
    share.querySelector("summary").focus();
  });
}

for (const form of document.querySelectorAll("form[data-confirm]")) {
  form.addEventListener("submit", (event) => {
    if (!confirm(form.dataset.confirm)) event.preventDefault();
  });
}
