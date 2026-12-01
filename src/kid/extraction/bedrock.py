"""Extraccion con Amazon Bedrock (Converse API) usando SALIDAS ESTRUCTURADAS.

No se le pide al modelo que "devuelva JSON" para parsear texto: se envia el JSON Schema en
``outputConfig.textFormat`` y Bedrock restringe la decodificacion para que la respuesta cumpla el esquema.

Dos formas de entregar el PDF al modelo (``pdf_mode``):
  * ``document``: el PDF tal cual como bloque ``document`` (modelos que lo admiten, p. ej. Claude);
  * ``text``: se extrae antes el texto del PDF con pypdf y se envia como texto, para modelos que no admiten
    documentos pero si salidas estructuradas (p. ej. Kimi K3.1).
Por defecto (``auto``) se usa ``document`` con Claude y ``text`` con el resto.
"""

from __future__ import annotations

import io
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Literal

from .schema import KIDExtraction, bedrock_json_schema

PdfMode = Literal["auto", "document", "text"]

SYSTEM_PROMPT = """\
Eres un analista que extrae datos de Documentos de Datos Fundamentales (KID / DFI / PRIIP) de fondos \
de inversion españoles. Recibiras el documento (el PDF o su texto, con las tablas maquetadas en columnas) \
y devolveras los campos del esquema.

Reglas:
- Usa SOLO lo que figura en el documento. Si un dato no aparece, devuelve null (o lista vacia). \
No lo infieras ni lo inventes.
- Los porcentajes se devuelven como numero en porcentaje (1,52 % -> 1.52), con punto decimal, sin el simbolo %.
- Los importes en euros se devuelven como numero sin separador de miles ni simbolo (10.450 € -> 10450).
- fecha_documento en formato AAAA-MM-DD.
- El SRI es el numero de 1 a 7 del indicador resumido de riesgo.
- gastos_corrientes_pct son las comisiones de gestion y otros costes administrativos o de funcionamiento \
(porcentaje anual). No lo confundas con los costes de operacion/transaccion ni con la comision de exito.
- Si el documento dice expresamente que no cobra costes de entrada, salida o comision de exito, devuelve 0.
- Si el documento contiene varias clases, extrae la clase a la que se refiere el documento (la que \
figura en su cabecera).
"""

USER_PROMPT = "Extrae los datos de este documento de datos fundamentales."

# Limite del bloque document de Converse: 4,5 MB por documento.
MAX_PDF_BYTES = 4_500_000


class ExtractionError(RuntimeError):
    pass


@dataclass
class ExtractionResult:
    data: KIDExtraction
    model_id: str
    usage: dict[str, int] = field(default_factory=dict)
    stop_reason: str = ""
    latency_s: float = 0.0


def _document_name(label: str) -> str:
    """Bedrock solo admite alfanumericos, espacios, guiones, parentesis y corchetes en el nombre."""
    cleaned = re.sub(r"[^A-Za-z0-9 \-()\[\]]", "-", label)
    return re.sub(r"\s{2,}", " ", cleaned).strip()[:60] or "KID"


def _chars(text: str) -> int:
    return len(re.sub(r"\W", "", text))


def _page_text(page: Any) -> str:
    """El modo layout conserva las columnas de las tablas, pero pierde contenido en paginas con texto
    girado; en ese caso se usa la extraccion normal de esa pagina."""
    plain = page.extract_text() or ""
    try:
        layout = page.extract_text(extraction_mode="layout") or ""
    except Exception:
        return plain
    return layout if _chars(layout) >= 0.95 * _chars(plain) else plain


def pdf_to_text(pdf: bytes) -> str:
    """Texto del PDF conservando la disposicion (las tablas de costes y escenarios mantienen sus columnas)."""
    import logging

    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(
        logging.ERROR
    )  # avisos de texto girado: ya se tratan arriba
    try:
        reader = PdfReader(io.BytesIO(pdf))
        pages = [_page_text(p) for p in reader.pages]
    except Exception as exc:  # PDF corrupto o cifrado
        raise ExtractionError(f"no se pudo leer el PDF: {exc}") from exc
    text = "\n\n".join(f"--- pagina {i} ---\n{t.strip()}" for i, t in enumerate(pages, 1))
    # Los espacios de alineacion del modo layout se compactan para no gastar tokens.
    text = re.sub(r"[ \t]{3,}", "   ", text)
    if _chars(text) < 200:
        raise ExtractionError("el PDF no tiene texto extraible (posible escaneado)")
    return text


def resolve_pdf_mode(model_id: str, pdf_mode: PdfMode = "auto") -> Literal["document", "text"]:
    if pdf_mode != "auto":
        return pdf_mode
    return "document" if "anthropic." in model_id else "text"


class BedrockExtractor:
    def __init__(
        self,
        model_id: str,
        region: str | None = None,
        client: Any = None,
        pdf_mode: PdfMode = "auto",
    ):
        self.model_id = model_id
        self.pdf_mode = resolve_pdf_mode(model_id, pdf_mode)
        if client is None:
            import boto3
            from botocore.config import Config

            # La primera peticion con un esquema nuevo compila la gramatica (hasta ~90 s): timeout holgado.
            client = boto3.client(
                "bedrock-runtime",
                region_name=region,
                config=Config(read_timeout=300, retries={"max_attempts": 5, "mode": "adaptive"}),
            )
        self._client = client
        self._schema_json = json.dumps(bedrock_json_schema(), ensure_ascii=False)

    def _pdf_block(self, pdf: bytes, doc_label: str) -> dict[str, Any]:
        if self.pdf_mode == "document":
            return {
                "document": {
                    "name": _document_name(doc_label),
                    "format": "pdf",
                    "source": {"bytes": pdf},
                }
            }
        return {
            "text": f'<documento nombre="{_document_name(doc_label)}">\n'
            f"{pdf_to_text(pdf)}\n</documento>"
        }

    def build_request(self, pdf: bytes, doc_label: str) -> dict[str, Any]:
        return {
            "modelId": self.model_id,
            "system": [{"text": SYSTEM_PROMPT}],
            "messages": [
                {
                    "role": "user",
                    "content": [self._pdf_block(pdf, doc_label), {"text": USER_PROMPT}],
                }
            ],
            "inferenceConfig": {"maxTokens": 8192},
            "outputConfig": {
                "textFormat": {
                    "type": "json_schema",
                    "structure": {
                        "jsonSchema": {
                            "schema": self._schema_json,
                            "name": "kid_extraction",
                            "description": "Datos estructurados de un KID de fondo de inversion",
                        }
                    },
                }
            },
        }

    def extract(self, pdf: bytes, doc_label: str = "KID") -> ExtractionResult:
        if self.pdf_mode == "document" and len(pdf) > MAX_PDF_BYTES:
            raise ExtractionError(f"PDF de {len(pdf)} bytes: supera el limite de Converse (4,5 MB)")
        started = time.monotonic()
        response = self._client.converse(**self.build_request(pdf, doc_label))
        latency = time.monotonic() - started

        stop_reason = response.get("stopReason", "")
        if stop_reason == "max_tokens":
            raise ExtractionError("la respuesta se corto por maxTokens: el JSON esta incompleto")

        blocks = response["output"]["message"]["content"]
        text = next((b["text"] for b in blocks if "text" in b), None)
        if text is None:
            raise ExtractionError(f"la respuesta no contiene texto (stopReason={stop_reason})")

        try:
            data = KIDExtraction.model_validate_json(text)
        except (
            ValueError
        ) as exc:  # no deberia ocurrir con salidas estructuradas; se registra si pasa
            raise ExtractionError(f"respuesta que no cumple el esquema: {exc}") from exc

        usage = {
            k: int(v) for k, v in response.get("usage", {}).items() if isinstance(v, int | float)
        }
        return ExtractionResult(
            data=data,
            model_id=self.model_id,
            usage=usage,
            stop_reason=stop_reason,
            latency_s=round(latency, 2),
        )
