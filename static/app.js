document.addEventListener("submit", (event) => {
  const form = event.target.closest(".js-delete-form");
  if (!form) return;
  if (!window.confirm("Подтвердить удаление?")) {
    event.preventDefault();
  }
});

// Зависимый фильтр в каталоге: смена города подтягивает приюты только этого города
const catalogCity = document.getElementById("filter-city");
const catalogBranch = document.getElementById("filter-branch");

if (catalogCity && catalogBranch) {
  catalogCity.addEventListener("change", async () => {
    const city = catalogCity.value;
    const res = await fetch(`/api/branches?city=${encodeURIComponent(city)}`);
    const data = await res.json();
    catalogBranch.innerHTML = '<option value="">Все приюты</option>';
    for (const b of data) {
      const opt = document.createElement("option");
      opt.value = b.id;
      opt.textContent = `${b.name} (${b.city})`;
      catalogBranch.appendChild(opt);
    }
  });
}

// Зависимый фильтр в админке при добавлении животного
const adminCity = document.getElementById("admin-city-filter");
const adminBranch = document.getElementById("admin-branch-select");

if (adminCity && adminBranch) {
  const allOptions = Array.from(adminBranch.options).map((o) => ({
    value: o.value,
    text: o.textContent,
    city: o.dataset.city,
  }));

  adminCity.addEventListener("change", () => {
    const city = adminCity.value;
    adminBranch.innerHTML = "";
    const filtered = city ? allOptions.filter((o) => o.city === city) : allOptions;
    for (const o of filtered) {
      const opt = document.createElement("option");
      opt.value = o.value;
      opt.textContent = o.text;
      adminBranch.appendChild(opt);
    }
  });
}