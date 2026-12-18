// Painel do administrador: agenda do dia, folgas, serviços e equipe.
(function () {
  "use strict";
  var A = window.App, Api = A.Api, fmt = A.fmt, esc = A.esc;
  var $ = function (id) { return document.getElementById(id); };
  var DIAS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"];
  var estado = { dia: fmt.diaISO(0), profissionais: [], aba: "agenda" };

  // ---------- login ----------
  function mostrarPainel(sim) {
    $("tela-login").classList.toggle("oculto", sim);
    $("tela-painel").classList.toggle("oculto", !sim);
    $("btn-sair").classList.toggle("oculto", !sim);
  }

  function iniciar() {
    var u = A.Sessao.usuario();
    if (u && u.papel === "admin") {
      mostrarPainel(true);
      carregarProfissionais().then(function () { abrirAba(estado.aba); });
    } else {
      mostrarPainel(false);
    }
  }

  $("form-login").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var b = $("btn-login");
    A.ocupado(b, true);
    Api.login($("l-email").value.trim(), $("l-senha").value).then(function (r) {
      A.ocupado(b, false);
      if (r.usuario.papel !== "admin") throw new Error("Esta conta não é de administrador.");
      A.Sessao.salvar(r);
      $("l-senha").value = "";
      iniciar();
    }).catch(function (e) {
      A.ocupado(b, false);
      $("erro-login").textContent = e.message;
      $("erro-login").classList.remove("oculto");
    });
  });

  $("btn-sair").addEventListener("click", function () { A.Sessao.sair(); iniciar(); });
  document.addEventListener("sessao-expirada", function () { iniciar(); A.toast("Sessão expirada. Entre novamente.", true); });

  // ---------- abas ----------
  function abrirAba(aba) {
    estado.aba = aba;
    document.querySelectorAll(".aba").forEach(function (b) { b.classList.toggle("ativa", b.dataset.aba === aba); });
    ["agenda", "folgas", "servicos", "equipe"].forEach(function (a) { $("aba-" + a).classList.toggle("oculto", a !== aba); });
    ({ agenda: carregarAgenda, folgas: carregarFolgas, servicos: carregarServicos, equipe: desenharEquipe })[aba]();
  }

  function carregarProfissionais() {
    return Api.get("/profissionais", { incluir_inativos: true }).then(function (lista) {
      estado.profissionais = lista;
      var opcoes = lista.map(function (p) { return '<option value="' + p.id + '">' + esc(p.nome) + (p.ativo ? "" : " (inativo)") + "</option>"; }).join("");
      $("filtro-prof").innerHTML = '<option value="">Todos</option>' + opcoes;
      $("f-prof").innerHTML = opcoes;
    }).catch(function (e) { A.toast(e.message, true); });
  }

  // ---------- agenda ----------
  function mudarDia(delta) {
    var d = new Date(estado.dia + "T12:00:00-03:00");
    d = new Date(d.getTime() + delta * 86400000);
    estado.dia = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(d);
    carregarAgenda();
  }

  function carregarAgenda() {
    $("dia").value = estado.dia;
    var info = fmt.infoDia(estado.dia);
    $("titulo-dia").textContent = (estado.dia === fmt.diaISO(0) ? "Hoje, " : "") + DIAS[info.diaSemana] + " " + info.dia + "/" + estado.dia.slice(5, 7);
    var alvo = $("lista-agenda");
    alvo.innerHTML = '<p class="carregando">Carregando agenda…</p>';
    Promise.all([
      Api.get("/admin/agenda", { data: estado.dia, profissional_id: $("filtro-prof").value, incluir_cancelados: $("ver-cancelados").checked }),
      Api.get("/admin/resumo", { data: estado.dia }),
    ]).then(function (r) {
      var lista = r[0], res = r[1];
      $("numeros").innerHTML =
        numero("Agendados", res.confirmados + res.concluidos + res.faltas) +
        numero("Atendidos", res.concluidos) +
        numero("Faltas", res.faltas) +
        numero("Previsto", fmt.dinheiro(res.faturamento_previsto_centavos)) +
        numero("Recebido", fmt.dinheiro(res.faturamento_realizado_centavos));
      if (!lista.length) { alvo.innerHTML = '<div class="vazio">Nenhum horário marcado neste dia.</div>'; return; }
      var agora = Date.now();
      alvo.innerHTML = lista.map(function (a) {
        var jaComecou = new Date(a.inicio).getTime() <= agora, acoes = "";
        if (a.status === "confirmado") {
          if (jaComecou) {
            acoes = '<button class="btn btn-peq" data-status="concluido" data-id="' + a.id + '">✔ Atendido</button>' +
              '<button class="btn btn-peq btn-perigo" data-status="faltou" data-id="' + a.id + '">Faltou</button>';
          } else {
            acoes = '<button class="btn btn-peq btn-perigo" data-cancelar="' + a.id + '">Cancelar</button>';
          }
        }
        var tel = a.cliente.telefone ? ' · <a href="https://wa.me/55' + esc(a.cliente.telefone) + '" target="_blank" rel="noopener">WhatsApp</a>' : "";
        return '<div class="item"><div class="quando"><strong>' + fmt.hora(a.inicio) + "</strong><small>até " + fmt.hora(a.fim) + "</small></div>" +
          '<div class="info"><strong>' + esc(a.cliente.nome) + "</strong> " + A.selo(a.status) +
          "<small>" + esc(a.servico.nome) + " · " + esc(a.profissional.nome) + " · " + fmt.dinheiro(a.preco_centavos) + tel + "</small>" +
          (a.observacao ? "<small>Obs.: " + esc(a.observacao) + "</small>" : "") + "</div>" +
          '<div class="acoes-item">' + acoes + "</div></div>";
      }).join("");
    }).catch(function (e) { alvo.innerHTML = '<div class="aviso">' + esc(e.message) + "</div>"; });
  }

  function numero(rotulo, valor) { return '<div class="numero"><span>' + rotulo + "</span><strong>" + valor + "</strong></div>"; }

  $("dia-ant").addEventListener("click", function () { mudarDia(-1); });
  $("dia-prox").addEventListener("click", function () { mudarDia(1); });
  $("dia-hoje").addEventListener("click", function () { estado.dia = fmt.diaISO(0); carregarAgenda(); });
  $("dia").addEventListener("change", function () { if (this.value) { estado.dia = this.value; carregarAgenda(); } });
  $("filtro-prof").addEventListener("change", carregarAgenda);
  $("ver-cancelados").addEventListener("change", carregarAgenda);

  // ---------- folgas ----------
  function carregarFolgas() {
    var alvo = $("lista-folgas");
    alvo.innerHTML = '<p class="carregando">Carregando…</p>';
    Promise.all(estado.profissionais.map(function (p) {
      return Api.get("/profissionais/" + p.id + "/bloqueios").then(function (l) {
        return l.map(function (b) { b.nome = p.nome; return b; });
      });
    })).then(function (listas) {
      var todas = [].concat.apply([], listas).sort(function (a, b) { return a.inicio < b.inicio ? -1 : 1; });
      if (!todas.length) { alvo.innerHTML = '<div class="vazio">Nenhum bloqueio programado.</div>'; return; }
      alvo.innerHTML = todas.map(function (b) {
        return '<div class="item"><div class="quando"><strong>' + fmt.dataCurta(b.inicio) + "</strong><small>" + fmt.hora(b.inicio) + "</small></div>" +
          '<div class="info"><strong>' + esc(b.nome) + "</strong><small>até " + fmt.dataCurta(b.fim) + " " + fmt.hora(b.fim) +
          (b.motivo ? " · " + esc(b.motivo) : "") + "</small></div>" +
          '<div class="acoes-item"><button class="btn btn-peq btn-perigo" data-remover-folga="' + b.id + '">Remover</button></div></div>';
      }).join("");
    }).catch(function (e) { alvo.innerHTML = '<div class="aviso">' + esc(e.message) + "</div>"; });
  }

  $("form-folga").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var ini = $("f-inicio").value, fim = $("f-fim").value;
    if (!ini || !fim) { A.toast("Preencha início e fim.", true); return; }
    Api.post("/profissionais/" + $("f-prof").value + "/bloqueios", {
      inicio: ini + ":00-03:00", fim: fim + ":00-03:00", motivo: $("f-motivo").value.trim() || null,
    }).then(function () {
      A.toast("Período bloqueado.");
      $("form-folga").reset();
      carregarFolgas();
    }).catch(function (e) { A.toast(e.message, true); });
  });

  // ---------- serviços ----------
  function carregarServicos() {
    Api.get("/servicos", { incluir_inativos: true }).then(function (lista) {
      $("tabela-servicos").innerHTML = lista.map(function (s) {
        return '<tr data-sid="' + s.id + '"><td><input value="' + esc(s.nome) + '" data-campo="nome"></td>' +
          '<td><input type="number" min="5" step="5" value="' + s.duracao_min + '" data-campo="duracao_min" style="width:90px"></td>' +
          '<td><input type="number" min="0" step="0.01" value="' + (s.preco_centavos / 100).toFixed(2) + '" data-campo="preco" style="width:110px"></td>' +
          '<td><input type="checkbox" ' + (s.ativo ? "checked" : "") + ' data-campo="ativo" style="width:auto"></td>' +
          '<td><button class="btn btn-peq" data-salvar-servico="' + s.id + '">Salvar</button></td></tr>';
      }).join("") || '<tr><td colspan="5" class="muted">Nenhum serviço ainda.</td></tr>';
    }).catch(function (e) { A.toast(e.message, true); });
  }

  function salvarServico(id) {
    var linha = document.querySelector('tr[data-sid="' + id + '"]');
    var campo = function (n) { return linha.querySelector('[data-campo="' + n + '"]'); };
    Api.patch("/servicos/" + id, {
      nome: campo("nome").value.trim(),
      duracao_min: Number(campo("duracao_min").value),
      preco_centavos: Math.round(Number(campo("preco").value) * 100),
      ativo: campo("ativo").checked,
    }).then(function () { A.toast("Serviço atualizado."); carregarServicos(); })
      .catch(function (e) { A.toast(e.message, true); });
  }

  $("form-servico").addEventListener("submit", function (ev) {
    ev.preventDefault();
    Api.post("/servicos", {
      nome: $("s-nome").value.trim(),
      duracao_min: Number($("s-duracao").value),
      preco_centavos: Math.round(Number($("s-preco").value) * 100),
    }).then(function () { A.toast("Serviço criado."); $("form-servico").reset(); carregarServicos(); })
      .catch(function (e) { A.toast(e.message, true); });
  });

  // ---------- equipe e expediente ----------
  function desenharEquipe() {
    $("lista-equipe").innerHTML = estado.profissionais.map(function (p) {
      var porDia = {};
      p.horarios.forEach(function (h) { (porDia[h.dia_semana] = porDia[h.dia_semana] || []).push(h); });
      var linhas = DIAS.map(function (nome, d) {
        var faixas = porDia[d] || [];
        return '<div class="exp-dia" data-dia="' + d + '"><strong>' + nome.slice(0, 3) + '</strong><div class="exp-faixas">' +
          faixas.map(faixaHtml).join("") + '<button type="button" class="btn btn-peq" data-add-faixa>+ faixa</button></div></div>';
      }).join("");
      return '<div class="cartao" data-pid="' + p.id + '" style="background:var(--card2)"><div class="titulo-secao"><h3>' + esc(p.nome) +
        (p.ativo ? "" : ' <span class="selo cancelado">inativo</span>') + '</h3><div class="acoes" style="margin:0">' +
        '<button class="btn btn-peq" data-ativo="' + (p.ativo ? "0" : "1") + '">' + (p.ativo ? "Desativar" : "Reativar") + "</button>" +
        '<button class="btn btn-peq btn-ouro" data-salvar-exp>Salvar expediente</button></div></div><div class="expediente">' + linhas + "</div></div>";
    }).join("") || '<div class="vazio">Nenhum barbeiro cadastrado.</div>';
  }

  function faixaHtml(h) {
    h = h || { inicio: "09:00", fim: "18:00" };
    return '<span class="exp-faixa"><input type="time" value="' + h.inicio.slice(0, 5) + '" data-ini> – <input type="time" value="' + h.fim.slice(0, 5) +
      '" data-fim><button type="button" class="btn btn-peq btn-fantasma" data-rem-faixa aria-label="Remover faixa">✕</button></span>';
  }

  function salvarExpediente(cartao) {
    var faixas = [];
    cartao.querySelectorAll(".exp-dia").forEach(function (linha) {
      linha.querySelectorAll(".exp-faixa").forEach(function (f) {
        faixas.push({ dia_semana: Number(linha.dataset.dia), inicio: f.querySelector("[data-ini]").value, fim: f.querySelector("[data-fim]").value });
      });
    });
    Api.put("/profissionais/" + cartao.dataset.pid + "/expediente", { faixas: faixas })
      .then(function () { A.toast("Expediente salvo."); return carregarProfissionais(); })
      .then(desenharEquipe)
      .catch(function (e) { A.toast(e.message, true); });
  }

  $("form-prof").addEventListener("submit", function (ev) {
    ev.preventDefault();
    Api.post("/profissionais", { nome: $("pr-nome").value.trim(), bio: $("pr-bio").value.trim() || null })
      .then(function () { A.toast("Barbeiro adicionado. Agora defina o expediente."); $("form-prof").reset(); return carregarProfissionais(); })
      .then(desenharEquipe)
      .catch(function (e) { A.toast(e.message, true); });
  });

  // ---------- cliques ----------
  document.addEventListener("click", function (ev) {
    var b = ev.target.closest("button");
    if (!b) return;
    if (b.dataset.aba) abrirAba(b.dataset.aba);
    else if (b.dataset.status) {
      Api.patch("/admin/agendamentos/" + b.dataset.id + "/status", { status: b.dataset.status })
        .then(function () { A.toast("Atualizado."); carregarAgenda(); })
        .catch(function (e) { A.toast(e.message, true); });
    } else if (b.dataset.cancelar) {
      if (b.dataset.confirmar !== "1") { b.dataset.confirmar = "1"; b.textContent = "Confirmar?"; return; }
      Api.post("/agendamentos/" + b.dataset.cancelar + "/cancelar")
        .then(function () { A.toast("Cancelado."); carregarAgenda(); })
        .catch(function (e) { A.toast(e.message, true); });
    } else if (b.dataset.removerFolga) {
      Api.del("/bloqueios/" + b.dataset.removerFolga).then(function () { A.toast("Bloqueio removido."); carregarFolgas(); })
        .catch(function (e) { A.toast(e.message, true); });
    } else if (b.dataset.salvarServico) salvarServico(b.dataset.salvarServico);
    else if (b.hasAttribute("data-add-faixa")) b.insertAdjacentHTML("beforebegin", faixaHtml());
    else if (b.hasAttribute("data-rem-faixa")) b.closest(".exp-faixa").remove();
    else if (b.hasAttribute("data-salvar-exp")) salvarExpediente(b.closest("[data-pid]"));
    else if (b.dataset.ativo) {
      var pid = b.closest("[data-pid]").dataset.pid;
      Api.patch("/profissionais/" + pid, { ativo: b.dataset.ativo === "1" })
        .then(carregarProfissionais).then(desenharEquipe)
        .catch(function (e) { A.toast(e.message, true); });
    }
  });

  iniciar();
})();
