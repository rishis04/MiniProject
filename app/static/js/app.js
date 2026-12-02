document.addEventListener("DOMContentLoaded", () => {
  // Mobile navigation toggle
  const navToggle = document.getElementById("nav-toggle");
  const primaryNav = document.getElementById("primary-nav");
  if (navToggle && primaryNav) {
    navToggle.addEventListener("click", () => {
      const expanded = navToggle.getAttribute("aria-expanded") === "true";
      navToggle.setAttribute("aria-expanded", String(!expanded));
      primaryNav.classList.toggle("is-open", !expanded);
    });
  }

  // Dismissible flash alerts
  document.querySelectorAll(".alert-close").forEach((btn) => {
    btn.addEventListener("click", () => {
      const alert = btn.closest(".alert");
      if (alert) {
        alert.remove();
      }
    });
  });

  // Apply dynamic widths for ML prediction bar without Jinja inside style=""
  document.querySelectorAll("[data-width]").forEach((el) => {
    const val = Number(el.dataset.width);
    if (!Number.isNaN(val)) {
      el.style.width = `${Math.max(0, Math.min(100, val))}%`;
    }
  });
});
