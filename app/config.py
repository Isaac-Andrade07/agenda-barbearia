"""Configurações da aplicação, lidas de variáveis de ambiente (ou do arquivo .env)."""

from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

CHAVE_PADRAO = "chave-de-desenvolvimento-troque-em-producao-0000"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Banco de dados. Em produção: PostgreSQL. Nos testes locais: SQLite.
    database_url: str = "sqlite:///./agenda.db"

    # Segurança
    jwt_secret: str = CHAVE_PADRAO
    jwt_expira_min: int = 60 * 8
    bcrypt_custo: int = 12  # quanto maior, mais lento (e mais difícil de quebrar)
    login_max_falhas: int = 5
    login_janela_min: int = 15

    # Regras do negócio
    fuso_horario: str = "America/Sao_Paulo"
    intervalo_slots_min: int = 15
    antecedencia_min_min: int = 60  # não deixa marcar em cima da hora
    dias_max_futuro: int = 30  # até quantos dias à frente pode marcar
    cancelamento_limite_horas: int = 2  # cliente cancela até X horas antes
    max_agendamentos_ativos: int = 3  # por cliente, para evitar abuso

    # Primeiro administrador (criado na inicialização se não existir)
    admin_email: str | None = None
    admin_senha: str | None = None

    # Origens que podem chamar a API pelo navegador (separadas por vírgula)
    cors_origens: str = "http://localhost:8000,http://127.0.0.1:8000,http://localhost:5500"

    # Dados de demonstração (serviços, profissionais e horários)
    criar_dados_demo: bool = False

    @field_validator("database_url")
    @classmethod
    def normalizar_url(cls, v: str) -> str:
        # Render/Heroku entregam "postgres://"; o SQLAlchemy + psycopg 3 espera outro prefixo.
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://") :]
        if v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://") :]
        return v

    @property
    def fuso(self) -> ZoneInfo:
        return ZoneInfo(self.fuso_horario)

    @property
    def lista_cors(self) -> list[str]:
        return [o.strip() for o in self.cors_origens.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
