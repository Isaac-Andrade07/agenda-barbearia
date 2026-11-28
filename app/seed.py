"""Cria o primeiro administrador e (opcionalmente) dados de demonstração."""

from datetime import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings
from .models import HorarioTrabalho, Papel, Profissional, Servico, Usuario
from .security import gerar_hash

SERVICOS_DEMO = [
    ("Corte de cabelo", 30, 4000),
    ("Barba", 30, 3000),
    ("Corte + barba", 60, 6500),
    ("Sobrancelha", 15, 1500),
    ("Pigmentação", 45, 5000),
]

PROFISSIONAIS_DEMO = [
    ("Rafael Lima", "Especialista em degradê e cortes clássicos."),
    ("Bruno Costa", "Barba desenhada e toalha quente."),
]

# Terça a sábado, com pausa para almoço.
EXPEDIENTE_DEMO = [(dia, time(9), time(12)) for dia in range(1, 6)] + [(dia, time(13), time(19)) for dia in range(1, 6)]


def garantir_admin(db: Session, s: Settings) -> None:
    if not (s.admin_email and s.admin_senha):
        return
    email = s.admin_email.strip().lower()
    if db.scalar(select(Usuario).where(Usuario.email == email)):
        return
    db.add(Usuario(nome="Administrador", email=email, senha_hash=gerar_hash(s.admin_senha), papel=Papel.ADMIN))
    db.commit()


def criar_dados_demo(db: Session) -> None:
    if db.scalar(select(Servico.id).limit(1)) or db.scalar(select(Profissional.id).limit(1)):
        return  # já tem dados: não mexe
    for nome, dur, preco in SERVICOS_DEMO:
        db.add(Servico(nome=nome, duracao_min=dur, preco_centavos=preco))
    for nome, bio in PROFISSIONAIS_DEMO:
        p = Profissional(nome=nome, bio=bio)
        p.horarios = [HorarioTrabalho(dia_semana=d, inicio=i, fim=f) for d, i, f in EXPEDIENTE_DEMO]
        db.add(p)
    db.commit()
