// Efeitos da página inicial: topo ao rolar, rolagem até a agenda e animações de entrada.
(function () {
  "use strict";
  var topo = document.querySelector(".topo");
  var agenda = document.getElementById("agendar");
  var flutuante = document.querySelector(".flutuante");

  function aoRolar() { topo.classList.toggle("rolou", window.scrollY > 40); }
  window.addEventListener("scroll", aoRolar, { passive: true });
  aoRolar();

  // O script da agenda volta ao topo ao trocar de tela; aqui levamos a pessoa até a agenda.
  document.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-ir]");
    if (!b || !agenda) return;
    setTimeout(function () { agenda.scrollIntoView({ behavior: "smooth", block: "start" }); }, 30);
  });

  if (!("IntersectionObserver" in window)) return;

  // O botão flutuante some quando a agenda já está na tela.
  if (agenda && flutuante) {
    var agendaNaTela = false;
    var atualizar = function () { flutuante.classList.toggle("escondido", agendaNaTela || window.scrollY < 200); };
    new IntersectionObserver(function (entradas) {
      agendaNaTela = entradas[0].isIntersecting;
      atualizar();
    }, { threshold: 0.08 }).observe(agenda);
    window.addEventListener("scroll", atualizar, { passive: true });
    atualizar();
  }

  var alvos = document.querySelectorAll(".sobre .etiqueta, .sobre h2, .diferenciais article, .agenda > .etiqueta, .agenda > h2");
  var observador = new IntersectionObserver(function (entradas) {
    entradas.forEach(function (e) {
      if (e.isIntersecting) { e.target.classList.add("visivel"); observador.unobserve(e.target); }
    });
  }, { threshold: 0.15 });
  alvos.forEach(function (el, i) {
    el.classList.add("revelar");
    el.style.transitionDelay = (i % 3) * 0.12 + "s";
    observador.observe(el);
  });
})();
