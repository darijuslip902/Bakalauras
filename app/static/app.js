/* 6D: minimalūs sąsajos patobulinimai (be priklausomybių). Svetainė veikia ir be JavaScript. */
(function () {
  "use strict";

  // Mobilioji šoninė navigacija
  var toggle = document.querySelector("[data-nav-toggle]");
  function setNav(open) {
    document.body.classList.toggle("nav-open", open);
    if (toggle) {
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.setAttribute("aria-label", open ? "Uždaryti meniu" : "Atidaryti meniu");
    }
    if (open) {
      var first = document.querySelector("#sidebar a");
      if (first) first.focus();
    }
  }
  if (toggle) {
    toggle.addEventListener("click", function () { setNav(!document.body.classList.contains("nav-open")); });
    document.querySelectorAll("[data-nav-close]").forEach(function (el) {
      el.addEventListener("click", function () { setNav(false); });
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && document.body.classList.contains("nav-open")) {
        setNav(false);
        toggle.focus();
      }
    });
  }

  // Slaptažodžio rodymas / slėpimas
  document.querySelectorAll("[data-password-toggle]").forEach(function (button) {
    var input = document.getElementById(button.getAttribute("aria-controls"));
    if (!input) return;
    button.hidden = false;
    button.addEventListener("click", function () {
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      button.textContent = show ? "Slėpti" : "Rodyti";
      button.setAttribute("aria-pressed", show ? "true" : "false");
    });
  });

  // Simbolių skaitiklis teksto laukams su maxlength
  document.querySelectorAll("[data-counter]").forEach(function (field) {
    var output = document.getElementById(field.getAttribute("data-counter"));
    var max = parseInt(field.getAttribute("maxlength"), 10);
    if (!output || !max) return;
    function update() { output.textContent = field.value.length + " / " + max; }
    field.addEventListener("input", update);
    update();
  });
})();
