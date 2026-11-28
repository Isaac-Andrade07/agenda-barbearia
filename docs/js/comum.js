// Funções compartilhadas pelo site do cliente e pelo painel do administrador.
(function () {
  "use strict";

  var FUSO = "America/Sao_Paulo";
  var CHAVE_SESSAO = "agenda-sessao-v1";

  // ---------- sessão (token guardado no navegador) ----------
  var Sessao = {
    ler: function () {
      try { return JSON.parse(localStorage.getItem(CHAVE_SESSAO)) || null; } catch (e) { return null; }
    },
    salvar: function (dados) {
      try { localStorage.setItem(CHAVE_SESSAO, JSON.stringify(dados)); } catch (e) { /* modo privado */ }
    },
    sair: function () {
      try { localStorage.removeItem(CHAVE_SESSAO); } catch (e) { /* nada */ }
    },
    usuario: function () { var s = Sessao.ler(); return s ? s.usuario : null; },
    token: function () { var s = Sessao.ler(); return s ? s.access_token : null; },
  };

  // ---------- chamadas à API ----------
  function ErroApi(status, mensagem) {
    this.status = status;
    this.message = mensagem;
  }
  ErroApi.prototype = Object.create(Error.prototype);

  function chamar(metodo, caminho, opcoes) {
    opcoes = opcoes || {};
    var base = (window.CONFIG && window.CONFIG.API_URL || "").replace(/\/$/, "");
    if (!base) return Promise.reject(new ErroApi(0, "A API ainda não foi configurada (js/config.js)."));

    var url = base + caminho;
    if (opcoes.params) {
      var qs = Object.keys(opcoes.params)
        .filter(function (k) { return opcoes.params[k] !== undefined && opcoes.params[k] !== null && opcoes.params[k] !== ""; })
        .map(function (k) { return encodeURIComponent(k) + "=" + encodeURIComponent(opcoes.params[k]); })
        .join("&");
      if (qs) url += "?" + qs;
    }

    var headers = {};
    var corpo;
    if (opcoes.form) {
      corpo = new URLSearchParams(opcoes.form);
    } else if (opcoes.json !== undefined) {
      headers["Content-Type"] = "application/json";
      corpo = JSON.stringify(opcoes.json);
    }
    var token = Sessao.token();
    if (token) headers.Authorization = "Bearer " + token;

    // Servidores gratuitos "dormem": avisa se a primeira resposta demorar.
    var avisoLento = setTimeout(function () {
      toast("Acordando o servidor… a primeira resposta pode levar até 1 minuto.");
    }, 4000);

    return fetch(url, { method: metodo, headers: headers, body: corpo })
      .then(function (r) {
        clearTimeout(avisoLento);
        if (r.status === 204) return null;
        return r.json().catch(function () { return {}; }).then(function (dados) {
          if (r.ok) return dados;
          if (r.status === 401 && token) {
            Sessao.sair();
            document.dispatchEvent(new CustomEvent("sessao-expirada"));
          }
          var msg = typeof dados.detail === "string" ? dados.detail : "Algo deu errado (erro " + r.status + ").";
          throw new ErroApi(r.status, msg);
        });
      }, function () {
        clearTimeout(avisoLento);
        throw new ErroApi(0, "Não consegui falar com o servidor. Verifique sua internet e tente de novo.");
      });
  }

  var Api = {
    get: function (c, params) { return chamar("GET", c, { params: params }); },
    post: function (c, json) { return chamar("POST", c, { json: json }); },
    patch: function (c, json) { return chamar("PATCH", c, { json: json }); },
    put: function (c, json) { return chamar("PUT", c, { json: json }); },
    del: function (c) { return chamar("DELETE", c, {}); },
    login: function (email, senha) {
      return chamar("POST", "/auth/login", { form: { username: email, password: senha } });
    },
  };

  // ---------- datas e valores (sempre no fuso da barbearia) ----------
  var fmt = {
    dinheiro: function (centavos) {
      return (centavos / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
    },
    hora: function (iso) {
      return new Date(iso).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", timeZone: FUSO });
    },
    dataLonga: function (iso) {
      return new Date(iso).toLocaleDateString("pt-BR", { weekday: "long", day: "2-digit", month: "long", timeZone: FUSO });
    },
    dataCurta: function (iso) {
      return new Date(iso).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit", timeZone: FUSO });
    },
    duracao: function (min) {
      if (min < 60) return min + " min";
      var h = Math.floor(min / 60), m = min % 60;
      return h + "h" + (m ? String(m).padStart(2, "0") : "");
    },
    // "AAAA-MM-DD" de hoje + n dias, no fuso da barbearia
    diaISO: function (n) {
      var d = new Date(Date.now() + (n || 0) * 86400000);
      return new Intl.DateTimeFormat("en-CA", { timeZone: FUSO, year: "numeric", month: "2-digit", day: "2-digit" }).format(d);
    },
    // Informações de exibição para um dia "AAAA-MM-DD" (meio-dia evita problemas de fuso)
    infoDia: function (diaISO) {
      var d = new Date(diaISO + "T12:00:00-03:00");
      return {
        semana: d.toLocaleDateString("pt-BR", { weekday: "short", timeZone: FUSO }).replace(".", ""),
        dia: d.toLocaleDateString("pt-BR", { day: "2-digit", timeZone: FUSO }),
        mes: d.toLocaleDateString("pt-BR", { month: "short", timeZone: FUSO }).replace(".", ""),
        diaSemana: (d.getUTCDay() + 6) % 7, // 0 = segunda
      };
    },
    horaLocal: function (iso) {
      return Number(fmt.hora(iso).slice(0, 2));
    },
  };

  // ---------- pequenos utilitários de tela ----------
  var timerToast;
  function toast(msg, erro) {
    var el = document.getElementById("toast");
    if (!el) return;
    el.textContent = msg;
    el.className = "toast mostrar" + (erro ? " erro" : "");
    clearTimeout(timerToast);
    timerToast = setTimeout(function () { el.className = "toast"; }, 3800);
  }

  function esc(texto) {
    return String(texto == null ? "" : texto).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function iniciais(nome) {
    return nome.split(/\s+/).filter(Boolean).slice(0, 2).map(function (p) { return p[0].toUpperCase(); }).join("");
  }

  var NOMES_STATUS = { confirmado: "Confirmado", concluido: "Concluído", cancelado: "Cancelado", faltou: "Faltou" };
  function selo(status) {
    return '<span class="selo ' + esc(status) + '">' + esc(NOMES_STATUS[status] || status) + "</span>";
  }

  function ocupado(botao, sim, textoCarregando) {
    if (!botao) return;
    if (sim) {
      botao.dataset.textoOriginal = botao.textContent;
      botao.textContent = textoCarregando || "Aguarde…";
      botao.disabled = true;
    } else {
      botao.textContent = botao.dataset.textoOriginal || botao.textContent;
      botao.disabled = false;
    }
  }

  window.App = { Api: Api, Sessao: Sessao, fmt: fmt, toast: toast, esc: esc, iniciais: iniciais, selo: selo, ocupado: ocupado };
})();
