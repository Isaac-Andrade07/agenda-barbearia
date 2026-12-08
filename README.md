# Agenda Barbearia: sistema de agendamento online

[![CI](https://github.com/isaac-andrade07/agenda-barbearia/actions/workflows/ci.yml/badge.svg)](https://github.com/isaac-andrade07/agenda-barbearia/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)

Sistema completo de agendamento para barbearias. O cliente escolhe serviço, barbeiro e horário pelo site,
e o dono da barbearia gerencia a agenda do dia, a equipe, os preços e as folgas por um painel.

**Site:** https://isaac-andrade07.github.io/agenda-barbearia · **Documentação da API (Swagger):** https://agenda-barbearia-api-sbep.onrender.com/docs

| Cliente agendando | Painel do barbeiro | Celular |
|---|---|---|
| ![Agendar](docs/img/agendar.jpg) | ![Painel](docs/img/painel.jpg) | ![Celular](docs/img/celular.jpg) |

> A barbearia "Navalha & Cia" e os nomes nas telas são fictícios: o projeto é de portfólio.

---

## O que ele faz

**Cliente**
- Escolhe serviço → barbeiro → dia → horário livre (de 15 em 15 min) e confirma.
- Cria conta e faz login (JWT). Vê os próximos horários e o histórico.
- Cancela pelo site até 2h antes do horário.

**Administrador (painel do barbeiro)**
- Agenda do dia com filtro por barbeiro, link de WhatsApp do cliente e observações.
- Marca **atendido** ou **faltou** e acompanha o faturamento previsto e o recebido.
- Cadastra serviços (duração e preço), barbeiros e o **expediente semanal** (com pausa de almoço).
- Bloqueia períodos (folga, consulta, férias): os horários somem do site na hora.

## Regras de negócio (todas testadas)

- O serviço inteiro precisa caber no expediente (um serviço de 1h não começa às 11h30 se o almoço é ao meio-dia).
- Nada de horário encavalado: nem com outro cliente, nem com bloqueio, nem com outro horário do mesmo cliente.
- Antecedência mínima de 1h e máxima de 30 dias. No máximo 3 horários ativos por cliente.
- O preço fica **congelado** no agendamento: se o serviço ficar mais caro, o histórico não muda.
- Datas guardadas em UTC e exibidas no fuso da barbearia (`America/Sao_Paulo`).
- A tela de horários e a confirmação usam **a mesma função** (`app/regras.py`): o que aparece é exatamente o que o servidor aceita.

## O problema mais interessante: duas pessoas no mesmo horário

Se dois clientes clicam em "confirmar" no mesmo milissegundo, os dois podem ver o horário como livre antes
de qualquer um gravar. Só checar no código não basta. A proteção tem duas camadas:

1. **Fila por barbeiro** (`pg_advisory_xact_lock`): as reservas de um mesmo barbeiro são conferidas e gravadas uma de cada vez.
2. **Restrição no próprio banco** (`EXCLUDE USING gist`): o PostgreSQL recusa dois horários ativos que se cruzam, mesmo que a camada 1 falhe.

```sql
EXCLUDE USING gist (profissional_id WITH =, tstzrange(inicio, fim, '[)') WITH &&)
WHERE (status <> 'cancelado')
```

O teste `tests/test_concorrencia.py` dispara **10 reservas simultâneas** para o mesmo horário: exatamente 1 passa e 9 recebem `409`.
Outro teste desliga a camada 1 de propósito para provar que a camada 2 segura sozinha.
Foi esse teste que revelou que, só com a restrição, o PostgreSQL às vezes respondia *deadlock* sob disputa,
e isso levou à camada 1.

## Arquitetura

```mermaid
flowchart LR
    C[Cliente / Barbeiro<br>site estático - GitHub Pages] -->|HTTPS + JWT| A[API FastAPI<br>Docker - Render]
    A -->|SQLAlchemy 2 + psycopg 3| B[(PostgreSQL<br>Neon)]
    A -.-> R[regras.py<br>funções puras]
```

```
app/
├── main.py          # cria a API, CORS, mensagens de erro em português
├── config.py        # variáveis de ambiente (pydantic-settings)
├── database.py      # conexão e tipo de data sempre em UTC
├── models.py        # tabelas + restrições (CHECK, EXCLUDE)
├── schemas.py       # validação de entrada/saída (Pydantic)
├── regras.py        # regras da agenda, sem banco e sem HTTP
├── security.py      # bcrypt, JWT e limite de tentativas de login
├── deps.py          # usuário logado, admin e "relógio" (trocável nos testes)
└── routers/         # auth, catálogo (serviços/equipe/folgas) e agenda
alembic/             # migrações do banco
docs/                # site do cliente e painel (HTML, CSS e JavaScript puro)
tests/               # 58 testes (pytest)
```

## Segurança

- Senhas com **bcrypt**. Login com **JWT**, e o papel (cliente/admin) é sempre relido do banco, nunca confiado ao token.
- Bloqueio temporário após 5 senhas erradas (por e-mail e por IP).
- O login leva o mesmo tempo para e-mail existente e inexistente (não dá para descobrir quem tem conta).
- Cliente não consegue ver nem cancelar horário de outra pessoa (recebe `404`, sem revelar que existe).
- Não dá para se registrar como admin, e a API não sobe em produção com a chave JWT padrão.
- CORS liberado só para o domínio do site. O container roda sem usuário root.

## Como rodar

**Com Docker (mais fácil)**

```bash
docker compose up --build
```
- API e documentação interativa: http://localhost:8000/docs
- Site: sirva a pasta `docs/` (ex.: `python -m http.server 5500 --directory docs`) e abra http://localhost:5500
- Painel: http://localhost:5500/admin.html (login `admin@navalha.com` / `Admin12345`)

**Sem Docker**

```bash
python -m venv .venv && source .venv/bin/activate   # no Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env            # ajuste DATABASE_URL e JWT_SECRET
alembic upgrade head            # cria as tabelas
uvicorn app.main:app --reload
```

## Testes

```bash
pytest                                                    # SQLite em memória (rápido)
TEST_DATABASE_URL=postgresql://user:senha@localhost/teste pytest   # PostgreSQL de verdade
```

O **GitHub Actions** roda a cada push: lint (ruff), testes no SQLite, testes no PostgreSQL (incluindo concorrência),
confere se as migrações batem com os modelos (`alembic check`, upgrade e downgrade) e compila a imagem Docker.

## Endpoints principais

| Método | Rota | Quem |
|---|---|---|
| `POST` | `/auth/registrar` · `/auth/login` | todos |
| `GET` | `/servicos` · `/profissionais` · `/disponibilidade` | todos |
| `POST` | `/agendamentos` · `/agendamentos/{id}/cancelar` | cliente |
| `GET` | `/agendamentos/meus` | cliente |
| `GET` | `/admin/agenda` · `/admin/resumo` | admin |
| `PATCH` | `/admin/agendamentos/{id}/status` | admin |
| `POST/PATCH` | `/servicos` · `/profissionais` · `PUT /profissionais/{id}/expediente` | admin |
| `POST/DELETE` | `/profissionais/{id}/bloqueios` · `/bloqueios/{id}` | admin |

A lista completa, com exemplos, fica em `/docs` (Swagger), gerada automaticamente pelo FastAPI.

## Deploy

- **Site:** GitHub Pages servindo a pasta `docs/`.
- **API:** Render (plano gratuito) usando o `Dockerfile` e o `render.yaml`. As migrações rodam sozinhas a cada deploy.
- **Banco:** PostgreSQL gratuito no Neon. Basta colar a URL em `DATABASE_URL`.

> No plano gratuito do Render a API "dorme" após um tempo sem uso. A primeira requisição pode levar até 1 minuto, e o site avisa quando isso acontece.

## Próximos passos

- Lembrete automático por WhatsApp/e-mail na véspera.
- Remarcar horário sem precisar cancelar.
- Limite de login guardado no Redis (hoje fica na memória, o que vale para uma instância só).

---

Feito por **Isaac Andrade**, estudante de Análise e Desenvolvimento de Sistemas.
[LinkedIn](https://www.linkedin.com/in/isaac-raphael-oliveira-andrade-784928313/) · [GitHub](https://github.com/isaac-andrade07)
