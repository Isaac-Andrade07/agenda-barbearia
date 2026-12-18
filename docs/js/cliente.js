// Site do cliente: escolher serviço → barbeiro → horário → confirmar.
(function () {
  "use strict";
  var A = window.App, Api = A.Api, fmt = A.fmt, esc = A.esc;
  var DIAS_VISIVEIS = 14;

  var estado = { servicos: [], profissionais: [], servico: null, prof: null, dia: null, horario: null, aba: "proximos" };
  var $ = function (id) { return document.getElementById(id); };

  // ---------- navegação entre telas ----------
  function irPara(tela) {
    $("tela-agendar").classList.toggle("oculto", tela !== "agendar");
    $("tela-meus").classList.toggle("oculto", tela !== "meus");
    if (tela === "meus") {
      if (!A.Sessao.usuario()) { abrirConta("entrar", function () { irPara("meus"); }); irPara("agendar"); return; }
      carregarMeus();
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function etapa(n) {
    ["1", "2", "3", "4", "ok"].forEach(function (e) { $("etapa-" + e).classList.toggle("oculto", String(n) !== e); });
    document.querySelectorAll(".passo").forEach(function (p) {
      var k = Number(p.dataset.passo);
      p.classList.toggle("ativo", k === n);
      p.classList.toggle("feito", n === "ok" || k < n);
    });
    $("p1").textContent = estado.servico ? estado.servico.nome : "Escolha";
    $("p2").textContent = estado.prof ? estado.prof.nome.split(" ")[0] : "—";
    $("p3").textContent = estado.horario ? fmt.dataCurta(estado.horario) + " " + fmt.hora(estado.horario) : "—";
  }

  // ---------- etapa 1: serviços ----------
  function carregarCatalogo() {
    Promise.all([Api.get("/servicos"), Api.get("/profissionais")])
      .then(function (r) {
        estado.servicos = r[0];
        estado.profissionais = r[1];
        desenharServicos();
      })
      .catch(function (e) {
        $("lista-servicos").innerHTML = "";
        var aviso = $("aviso-api");
        aviso.textContent = e.message;
        aviso.classList.remove("oculto");
      });
  }

  function desenharServicos() {
    if (!estado.servicos.length) { $("lista-servicos").innerHTML = '<p class="vazio">Nenhum serviço cadastrado ainda.</p>'; return; }
    $("lista-servicos").innerHTML = estado.servicos.map(function (s) {
      return '<button class="opcao' + (estado.servico && estado.servico.id === s.id ? " sel" : "") + '" data-servico="' + s.id + '">' +
        "<h3>" + esc(s.nome) + '</h3><div class="meta">Duração: ' + fmt.duracao(s.duracao_min) + "</div>" +
        '<div class="preco">' + fmt.dinheiro(s.preco_centavos) + "</div></button>";
    }).join("");
  }

  // ---------- etapa 2: profissionais ----------
  function desenharProfissionais() {
    var lista = estado.profissionais.filter(function (p) { return p.horarios.length; });
    if (!lista.length) { $("lista-profissionais").innerHTML = '<p class="vazio">Nenhum barbeiro com agenda aberta.</p>'; return; }
    $("lista-profissionais").innerHTML = lista.map(function (p) {
      return '<button class="opcao' + (estado.prof && estado.prof.id === p.id ? " sel" : "") + '" data-prof="' + p.id + '">' +
        '<div class="avatar">' + esc(A.iniciais(p.nome)) + "</div><h3>" + esc(p.nome) + "</h3>" +
        '<div class="meta">' + esc(p.bio || "") + "</div></button>";
    }).join("");
  }

  // ---------- etapa 3: dias e horários ----------
  function desenharDias() {
    var trabalha = {};
    estado.prof.horarios.forEach(function (h) { trabalha[h.dia_semana] = true; });
    var html = "";
    for (var i = 0; i < DIAS_VISIVEIS; i++) {
      var dia = fmt.diaISO(i), info = fmt.infoDia(dia), aberto = !!trabalha[info.diaSemana];
      html += '<button class="dia' + (dia === estado.dia ? " sel" : "") + '" data-dia="' + dia + '"' + (aberto ? "" : " disabled") +
        ' aria-label="' + info.semana + " " + info.dia + " de " + info.mes + '"><small>' + (i === 0 ? "hoje" : info.semana) +
        "</small><strong>" + info.dia + "</strong><small>" + info.mes + "</small></button>";
    }
    $("lista-dias").innerHTML = html;
    if (!estado.dia) {
      var primeiro = $("lista-dias").querySelector(".dia:not([disabled])");
      if (primeiro) escolherDia(primeiro.dataset.dia);
      else $("lista-horarios").innerHTML = '<p class="vazio">Sem agenda aberta nos próximos dias.</p>';
    }
  }

  function escolherDia(dia) {
    estado.dia = dia;
    document.querySelectorAll(".dia").forEach(function (b) { b.classList.toggle("sel", b.dataset.dia === dia); });
    var alvo = $("lista-horarios");
    alvo.innerHTML = '<p class="carregando">Buscando horários livres…</p>';
    Api.get("/disponibilidade", { servico_id: estado.servico.id, profissional_id: estado.prof.id, data: dia })
      .then(function (r) {
        if (estado.dia !== dia) return; // usuário já trocou de dia
        if (!r.horarios.length) { alvo.innerHTML = '<p class="vazio">Sem horários livres neste dia. Tente outro.</p>'; return; }
        var grupos = { "Manhã": [], "Tarde": [], "Noite": [] };
        r.horarios.forEach(function (h) {
          var hr = fmt.horaLocal(h);
          grupos[hr < 12 ? "Manhã" : hr < 18 ? "Tarde" : "Noite"].push(h);
        });
        alvo.innerHTML = Object.keys(grupos).filter(function (g) { return grupos[g].length; }).map(function (g) {
          return '<div class="periodo">' + g + '</div><div class="horarios">' + grupos[g].map(function (h) {
            return '<button class="hora" data-horario="' + h + '">' + fmt.hora(h) + "</button>";
          }).join("") + "</div>";
        }).join("");
      })
      .catch(function (e) { alvo.innerHTML = '<div class="aviso">' + esc(e.message) + "</div>"; });
  }

  // ---------- etapa 4: confirmar ----------
  function desenharResumo() {
    var s = estado.servico;
    $("resumo-reserva").innerHTML =
      "<div><span>Serviço</span><strong>" + esc(s.nome) + "</strong></div>" +
      "<div><span>Barbeiro</span><strong>" + esc(estado.prof.nome) + "</strong></div>" +
      "<div><span>Quando</span><strong>" + esc(fmt.dataLonga(estado.horario)) + ", " + fmt.hora(estado.horario) + "</strong></div>" +
      "<div><span>Duração</span><strong>" + fmt.duracao(s.duracao_min) + "</strong></div>" +
      "<div><span>Valor</span><strong>" + fmt.dinheiro(s.preco_centavos) + "</strong></div>";
    $("erro-reserva").classList.add("oculto");
    $("btn-confirmar").textContent = A.Sessao.usuario() ? "Confirmar agendamento" : "Entrar e confirmar";
  }

  function confirmar() {
    if (!A.Sessao.usuario()) { abrirConta("registrar", confirmar); return; }
    var botao = $("btn-confirmar");
    A.ocupado(botao, true, "Confirmando…");
    Api.post("/agendamentos", {
      servico_id: estado.servico.id,
      profissional_id: estado.prof.id,
      inicio: estado.horario,
      observacao: $("observacao").value.trim() || null,
    }).then(function (ag) {
      A.ocupado(botao, false);
      $("texto-ok").textContent = ag.servico.nome + " com " + ag.profissional.nome + " — " + fmt.dataLonga(ag.inicio) + ", às " + fmt.hora(ag.inicio) + ".";
      $("observacao").value = "";
      etapa("ok");
    }).catch(function (e) {
      A.ocupado(botao, false);
      var erro = $("erro-reserva");
      erro.textContent = e.message;
      erro.classList.remove("oculto");
      if (e.status === 409 && /horário não está mais disponível/.test(e.message)) {
        estado.horario = null;
        setTimeout(function () { etapa(3); escolherDia(estado.dia); }, 1800);
      }
    });
  }

  // ---------- meus horários ----------
  function carregarMeus() {
    var alvo = $("lista-meus");
    alvo.innerHTML = '<p class="carregando">Carregando…</p>';
    Api.get("/agendamentos/meus", { passados: estado.aba === "passados" })
      .then(function (lista) {
        if (!lista.length) {
          alvo.innerHTML = '<div class="vazio">' + (estado.aba === "passados" ? "Nada por aqui ainda." : 'Nenhum horário marcado. <button class="btn-link" data-ir="agendar">Agendar agora</button>') + "</div>";
          return;
        }
        alvo.innerHTML = lista.map(function (a) {
          return '<div class="item"><div class="quando"><strong>' + fmt.hora(a.inicio) + "</strong><small>" + fmt.dataCurta(a.inicio) + "</small></div>" +
            '<div class="info"><strong>' + esc(a.servico.nome) + "</strong> " + A.selo(a.status) +
            "<small>com " + esc(a.profissional.nome) + " · " + fmt.dinheiro(a.preco_centavos) + "</small></div>" +
            '<div class="acoes-item">' + (a.pode_cancelar ? '<button class="btn btn-peq btn-perigo" data-cancelar="' + a.id + '">Cancelar</button>' :
              a.status === "confirmado" ? '<small class="muted">Para cancelar, fale com a barbearia</small>' : "") + "</div></div>";
        }).join("");
      })
      .catch(function (e) { alvo.innerHTML = '<div class="aviso">' + esc(e.message) + "</div>"; });
  }

  function cancelar(id, botao) {
    if (botao.dataset.confirmar !== "1") {
      botao.dataset.confirmar = "1";
      botao.textContent = "Tem certeza?";
      setTimeout(function () { botao.dataset.confirmar = ""; botao.textContent = "Cancelar"; }, 3500);
      return;
    }
    A.ocupado(botao, true, "Cancelando…");
    Api.post("/agendamentos/" + id + "/cancelar").then(function () {
      A.toast("Horário cancelado.");
      carregarMeus();
    }).catch(function (e) { A.ocupado(botao, false); A.toast(e.message, true); });
  }

  // ---------- conta ----------
  var modoConta = "entrar", depoisDeEntrar = null;

  function abrirConta(modo, depois) {
    modoConta = modo;
    depoisDeEntrar = depois || null;
    ajustarModo();
    $("erro-conta").classList.add("oculto");
    $("modal-conta").classList.remove("oculto");
    setTimeout(function () { (modo === "registrar" ? $("c-nome") : $("c-email")).focus(); }, 30);
  }

  function fecharConta() { $("modal-conta").classList.add("oculto"); }

  function ajustarModo() {
    var reg = modoConta === "registrar";
    $("titulo-conta").textContent = reg ? "Criar conta" : "Entrar";
    $("sub-conta").textContent = reg ? "Leva 20 segundos. Assim você acompanha e cancela seus horários." : "Bem-vindo de volta!";
    $("campos-registro").classList.toggle("oculto", !reg);
    $("dica-senha").classList.toggle("oculto", !reg);
    $("c-senha").autocomplete = reg ? "new-password" : "current-password";
    $("btn-enviar-conta").textContent = reg ? "Criar conta" : "Entrar";
    $("trocar-modo").textContent = reg ? "Já tenho conta" : "Não tem conta? Criar agora";
  }

  function enviarConta(ev) {
    ev.preventDefault();
    var email = $("c-email").value.trim(), senha = $("c-senha").value, botao = $("btn-enviar-conta");
    var pedido = modoConta === "registrar"
      ? Api.post("/auth/registrar", { nome: $("c-nome").value.trim(), email: email, telefone: $("c-telefone").value.trim() || null, senha: senha })
      : Api.login(email, senha);
    A.ocupado(botao, true);
    pedido.then(function (r) {
      A.ocupado(botao, false);
      A.Sessao.salvar(r);
      atualizarConta();
      fecharConta();
      $("c-senha").value = "";
      A.toast("Olá, " + r.usuario.nome.split(" ")[0] + "!");
      if (depoisDeEntrar) { var f = depoisDeEntrar; depoisDeEntrar = null; f(); }
      else if (estado.horario) desenharResumo();
    }).catch(function (e) {
      A.ocupado(botao, false);
      $("erro-conta").textContent = e.message;
      $("erro-conta").classList.remove("oculto");
    });
  }

  function atualizarConta() {
    var u = A.Sessao.usuario();
    $("btn-conta").textContent = u ? "Sair (" + u.nome.split(" ")[0] + ")" : "Entrar";
  }

  // ---------- eventos ----------
  document.addEventListener("click", function (ev) {
    var b = ev.target.closest("button");
    if (!b) return;
    if (b.dataset.ir) irPara(b.dataset.ir);
    else if (b.dataset.servico) {
      estado.servico = estado.servicos.find(function (s) { return s.id === Number(b.dataset.servico); });
      estado.horario = null; estado.dia = null;
      desenharServicos(); desenharProfissionais(); etapa(2);
    } else if (b.dataset.prof) {
      estado.prof = estado.profissionais.find(function (p) { return p.id === Number(b.dataset.prof); });
      estado.horario = null; estado.dia = null;
      desenharProfissionais(); etapa(3); desenharDias();
    } else if (b.dataset.dia) escolherDia(b.dataset.dia);
    else if (b.dataset.horario) {
      estado.horario = b.dataset.horario;
      etapa(4); desenharResumo();
    } else if (b.dataset.voltar) {
      var n = Number(b.dataset.voltar);
      etapa(n);
      if (n === 3) escolherDia(estado.dia);
    } else if (b.dataset.cancelar) cancelar(b.dataset.cancelar, b);
    else if (b.dataset.aba) {
      estado.aba = b.dataset.aba;
      document.querySelectorAll(".aba").forEach(function (x) { x.classList.toggle("ativa", x === b); });
      carregarMeus();
    } else if (b.hasAttribute("data-fechar")) fecharConta();
  });

  $("btn-confirmar").addEventListener("click", confirmar);
  $("btn-novo").addEventListener("click", function () {
    estado.servico = estado.prof = estado.horario = estado.dia = null;
    desenharServicos(); etapa(1);
  });
  $("btn-conta").addEventListener("click", function () {
    if (A.Sessao.usuario()) { A.Sessao.sair(); atualizarConta(); irPara("agendar"); A.toast("Você saiu da sua conta."); }
    else abrirConta("entrar");
  });
  $("trocar-modo").addEventListener("click", function () { modoConta = modoConta === "entrar" ? "registrar" : "entrar"; ajustarModo(); });
  $("form-conta").addEventListener("submit", enviarConta);
  $("modal-conta").addEventListener("click", function (ev) { if (ev.target === ev.currentTarget) fecharConta(); });
  document.addEventListener("keydown", function (ev) { if (ev.key === "Escape") fecharConta(); });
  document.addEventListener("sessao-expirada", function () { atualizarConta(); A.toast("Sua sessão expirou. Entre novamente.", true); });

  atualizarConta();
  etapa(1);
  carregarCatalogo();
})();
