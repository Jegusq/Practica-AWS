"""Configuracion leida de variables de entorno (sin credenciales en el codigo)."""

from __future__ import annotations

import os
from dataclasses import dataclass

# Kimi K3.1 (perfil global): admite salidas estructuradas y no necesita suscripcion de AWS Marketplace, que
# las cuentas del master (miembros de una organizacion pagada con creditos) no pueden contratar; por eso no se
# usa Claude. No admite PDF como documento: se le envia el texto (ver extraction/bedrock.py).
# Se puede cambiar con BEDROCK_MODEL_ID o --model (p. ej. eu.anthropic.claude-haiku-5-5 si la cuenta lo permite).
DEFAULT_MODEL_ID = "global.moonshotai.kimi-k3.1"


@dataclass(frozen=True)
class Settings:
    region: str
    bucket: str | None
    model_id: str
    db_cluster_arn: str | None
    db_secret_arn: str | None
    db_name: str
    db_dsn: str | None  # solo desarrollo local/tests: PostgreSQL directo en vez de Data API
    contact: str

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            region=os.environ.get("AWS_REGION")
            or os.environ.get("AWS_DEFAULT_REGION")
            or "eu-west-3",
            bucket=os.environ.get("KID_BUCKET") or None,
            model_id=os.environ.get("BEDROCK_MODEL_ID") or DEFAULT_MODEL_ID,
            db_cluster_arn=os.environ.get("DB_CLUSTER_ARN") or None,
            db_secret_arn=os.environ.get("DB_SECRET_ARN") or None,
            db_name=os.environ.get("DB_NAME") or "kid",
            db_dsn=os.environ.get("KID_DB_DSN") or None,
            contact=os.environ.get("KID_CONTACT") or "sin-contacto-configurado",
        )


def model_slug(model_id: str) -> str:
    """Nombre de carpeta seguro para un id de modelo (p. ej. 'eu.anthropic.claude-haiku-5-5')."""
    return "".join(c if c.isalnum() or c in "-_." else "-" for c in model_id).strip("-.")
