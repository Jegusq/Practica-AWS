"""Cuadro de mando de KID de fondos (Streamlit). Consume la API HTTP; no accede a la base de datos."""

from __future__ import annotations

import html
import math
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from api_client import ApiError, KidApi

st.set_page_config(page_title="KID de fondos", page_icon="📊", layout="wide")

ESCENARIOS_ORDEN = ["tension", "desfavorable", "moderado", "favorable"]
ESCENARIOS_NOMBRE = {
    "tension": "Tensión",
    "desfavorable": "Desfavorable",
    "moderado": "Moderado",
    "favorable": "Favorable",
}

# ---- Paleta (la misma en CSS y en los gráficos) ----------------------------------------------------
TINTA = "#16181B"
TINTA_SECUNDARIA = "#6B7078"
LIMA = "#D4EF2E"
AZUL = "#8FAEF8"
GRAFITO = "#2B2E33"
GRIS = "#C9CDD3"
REJILLA = "#EEF0F3"

# Un color fijo por gestora en TODOS los gráficos (el color sigue a la gestora, no a su posición).
GESTORAS_CORTAS = {"azvalor": "Azvalor", "bestinver": "Bestinver", "cobas": "Cobas"}
GESTORA_DOMINIO = ["Azvalor", "Bestinver", "Cobas"]
GESTORA_COLORES = [AZUL, LIMA, GRAFITO]
GESTORA_COLOR = dict(zip(GESTORA_DOMINIO, GESTORA_COLORES, strict=True))
COLOR_GESTORA = alt.Scale(domain=GESTORA_DOMINIO, range=GESTORA_COLORES)
SERIE_COLORES = [LIMA, AZUL, GRAFITO, GRIS, "#F2A65A", "#7FD1AE"]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

# ---- Iconos (SVG de trazo, sin dependencias) -------------------------------------------------------
_SVG = (
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{}</svg>'
)
ICONOS = {
    "doc": _SVG.format(
        '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5"/><path d="M10 13h6M10 17h4"/>'
    ),
    "check": _SVG.format('<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16 10"/>'),
    "banco": _SVG.format(
        '<path d="M3 10l9-6 9 6"/><path d="M5 10v8M9.7 10v8M14.3 10v8M19 10v8"/><path d="M3 21h18"/>'
    ),
    "pct": _SVG.format(
        '<path d="M19 5L5 19"/><circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/>'
    ),
    "riesgo": _SVG.format('<path d="M4 17a8 8 0 1 1 16 0"/><path d="M12 17l4-5"/>'),
    "barras": _SVG.format('<path d="M5 20V10M10 20V4M15 20v-7M20 20v-4"/>'),
    "puntos": _SVG.format(
        '<circle cx="7" cy="15" r="2"/><circle cx="12" cy="9" r="2"/><circle cx="17" cy="13" r="2"/>'
        '<path d="M3 21h18"/>'
    ),
    "burbujas": _SVG.format('<circle cx="9" cy="10" r="5"/><circle cx="16.5" cy="14.5" r="3.5"/>'),
    "nube": _SVG.format('<path d="M7 18a4 4 0 0 1-.6-7.96A6 6 0 0 1 18 9a4.5 4.5 0 0 1-.5 9z"/>'),
    "flecha": _SVG.format('<path d="M7 17L17 7"/><path d="M8 7h9v9"/>'),
    "web": _SVG.format(
        '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a14 14 0 0 1 0 18"/>'
        '<path d="M12 3a14 14 0 0 0 0 18"/>'
    ),
    "cubo": _SVG.format('<path d="M4 7l8-4 8 4v10l-8 4-8-4z"/><path d="M4 7l8 4 8-4M12 11v10"/>'),
    "ia": _SVG.format(
        '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 16v4M17 18h4"/>'
    ),
    "bd": _SVG.format(
        '<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/>'
        '<path d="M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3"/>'
    ),
    "api": _SVG.format(
        '<path d="M8 5l-5 7 5 7"/><path d="M16 5l5 7-5 7"/><path d="M13.5 4l-3 16"/>'
    ),
    "pantalla": _SVG.format(
        '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>'
    ),
    "siguiente": _SVG.format('<path d="M5 12h14"/><path d="M13 6l6 6-6 6"/>'),
}

CSS = f"""
<style>
  /* ---- lienzo ---- */
  .block-container {{ padding-bottom: 3rem; max-width: 1500px; }}
  h1, h2, h3 {{ letter-spacing: -0.02em; }}

  /* ---- tarjetas: cualquier st.container(key="card_...") ---- */
  [class*="st-key-card"] {{
    background: #FFFFFF; border-radius: 28px; padding: 22px 24px 18px;
    box-shadow: 0 1px 2px rgba(16, 24, 40, .04);
  }}
  /* tarjetas de una misma fila con la misma altura */
  [data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"]:has(> [class*="st-key-card"]) {{
    flex: 1 1 auto;
  }}
  [data-testid="stColumn"] [class*="st-key-card"] {{ height: 100%; }}
  [class*="st-key-card"] [data-testid="stMetric"] {{ background: #F4F5F7; box-shadow: none; }}

  /* st.metric suelto (ficha, trazabilidad) también como tarjeta */
  [data-testid="stMetric"] {{
    background: #FFFFFF; border-radius: 22px; padding: 14px 18px;
    box-shadow: 0 1px 2px rgba(16, 24, 40, .04);
  }}
  [data-testid="stMetricValue"] {{ font-size: 1.7rem; font-weight: 600; letter-spacing: -0.02em; }}
  [data-testid="stMetricLabel"] p {{ color: {TINTA_SECUNDARIA}; }}

  /* ---- cabecera de página ---- */
  .ph {{ display: flex; align-items: center; gap: 14px; margin-bottom: 2px; }}
  .ph h1 {{ font-size: 2.1rem; font-weight: 700; margin: 0; padding: 0; color: {TINTA}; }}
  .ph-sub {{ color: {TINTA_SECUNDARIA}; font-size: .92rem; margin: 2px 0 18px; }}
  .pill {{
    display: inline-block; padding: 5px 13px; border-radius: 999px; font-size: .8rem;
    font-weight: 600; background: {AZUL}; color: #10193A; white-space: nowrap;
  }}
  .pill-gris {{ background: #F1F2F4; color: {TINTA}; font-weight: 500; }}

  /* ---- KPI ---- */
  .kpi {{
    background: #FFFFFF; border-radius: 28px; padding: 18px 20px 20px; height: 100%;
    min-height: 168px; display: flex; flex-direction: column; justify-content: space-between;
    box-shadow: 0 1px 2px rgba(16, 24, 40, .04);
  }}
  .kpi-hl {{ background: linear-gradient(140deg, #F6FC6A 0%, {LIMA} 55%, #C6E51B 100%); }}
  .kpi-top {{ display: flex; justify-content: space-between; align-items: center; }}
  .kpi-ico {{
    width: 38px; height: 38px; border-radius: 12px; background: #F1F2F4; color: {TINTA};
    display: inline-flex; align-items: center; justify-content: center;
  }}
  .kpi-hl .kpi-ico {{ background: rgba(255,255,255,.55); }}
  .kpi-arrow {{
    width: 38px; height: 38px; border-radius: 999px; border: 1.5px solid {TINTA}; color: {TINTA};
    display: inline-flex; align-items: center; justify-content: center; cursor: help;
  }}
  .kpi-val {{ font-size: 2.3rem; font-weight: 700; letter-spacing: -0.03em; color: {TINTA};
             line-height: 1.05; margin-top: 18px; }}
  .kpi-unit {{ font-size: 1rem; font-weight: 500; color: {TINTA_SECUNDARIA}; margin-left: 4px; }}
  .kpi-hl .kpi-unit {{ color: #4A5214; }}
  .kpi-lab {{ color: {TINTA_SECUNDARIA}; font-size: .85rem; margin-top: 4px; }}
  .kpi-hl .kpi-lab {{ color: #3F4612; }}

  /* ---- cabecera de tarjeta ---- */
  .ch {{ display: flex; align-items: center; gap: 12px; margin-bottom: 6px; }}
  .ch-ico {{
    width: 36px; height: 36px; border-radius: 11px; background: #F1F2F4; color: {TINTA};
    display: inline-flex; align-items: center; justify-content: center;
  }}
  .ch-t {{ font-size: 1.08rem; font-weight: 600; color: {TINTA}; flex: 1; }}
  .ch-sub {{ color: {TINTA_SECUNDARIA}; font-size: .82rem; margin: -2px 0 8px 48px; }}

  /* ---- burbujas y barras de progreso ---- */
  .bubbles {{ display: block; width: 100%; height: auto; margin: 10px auto 8px; }}
  .prog {{ margin-top: 12px; }}
  .prog-row {{ display: flex; justify-content: space-between; font-size: .84rem; color: {TINTA}; }}
  .prog-row span:last-child {{ font-weight: 600; }}
  .prog-bar {{ height: 6px; border-radius: 999px; background: #EEF0F3; margin-top: 6px; overflow: hidden; }}
  .prog-bar > div {{ height: 100%; border-radius: 999px; }}

  /* ---- fondo: manchas muy suaves de lima y azul, fijas detrás de las tarjetas ---- */
  .stApp {{
    background:
      radial-gradient(38rem 30rem at 8% 6%, rgba(212, 239, 46, .30), transparent 70%),
      radial-gradient(42rem 34rem at 96% 14%, rgba(143, 174, 248, .32), transparent 70%),
      radial-gradient(36rem 30rem at 72% 96%, rgba(212, 239, 46, .18), transparent 70%),
      radial-gradient(34rem 28rem at 4% 88%, rgba(143, 174, 248, .20), transparent 70%),
      #ECEEF1;
    background-attachment: fixed;
  }}

  /* ---- barra superior: píldora blanca flotante (logo · secciones · acciones) ---- */
  [data-testid="stHeader"] {{
    top: 14px; left: 50%; transform: translateX(-50%);
    /* mismo ancho que el contenido (1500 px menos 5rem de margen a cada lado) */
    width: calc(min(1500px, 100%) - 160px); height: 64px; border-radius: 999px;
    background: rgba(255, 255, 255, .92); backdrop-filter: blur(14px);
    box-shadow: 0 8px 28px rgba(16, 24, 40, .08), 0 1px 2px rgba(16, 24, 40, .05);
  }}
  [data-testid="stToolbar"] {{ height: 64px; padding: 0 316px 0 12px; }}
  [data-testid="stHeaderLogo"] {{ height: 40px; width: 40px; margin: 0 8px 0 0; }}
  [data-testid="stTopNav"] {{ gap: 4px; }}
  [data-testid="stTopNavLink"] {{
    border-radius: 999px; padding: 8px 16px; transition: background .15s ease;
  }}
  [data-testid="stTopNavLink"]:hover {{ background: #F1F2F4; }}
  [data-testid="stTopNavLink"] p {{ font-size: .93rem; font-weight: 500; color: {TINTA}; }}
  [data-testid="stTopNavLink"][aria-current="page"] {{ background: {TINTA}; }}
  [data-testid="stTopNavLink"][aria-current="page"] p,
  [data-testid="stTopNavLink"][aria-current="page"] [data-testid="stIconMaterial"] {{
    color: {LIMA} !important; font-weight: 600;
  }}
  [data-testid="stAppDeployButton"], [data-testid="stMainMenu"] {{ display: none; }}
  /* sin menú ni Deploy, ese hueco (200 px fijos) solo quitaba sitio a las secciones */
  [data-testid="stTopNav"] + div {{ min-width: 0; }}

  /* las acciones se pintan en la página y se fijan dentro de la píldora, a la derecha */
  .st-key-acciones {{
    /* mismo z-index que la cabecera (queda encima por orden) y por debajo del menú lateral del móvil */
    position: fixed; z-index: 999990; top: 26px;
    right: calc(max(80px, (100% - 1340px) / 2) + 12px); gap: 8px;
    width: max-content !important; flex-wrap: nowrap;  /* si no, ocupa todo el ancho y tapa los enlaces */
  }}
  .st-key-acciones button, .st-key-acciones a {{
    border-radius: 999px; min-height: 40px; padding: 0 16px; white-space: nowrap;
  }}
  .st-key-acciones [data-testid="stLinkButton"] a {{ background: {TINTA}; border-color: {TINTA}; }}
  .st-key-acciones [data-testid="stLinkButton"] a p,
  .st-key-acciones [data-testid="stLinkButton"] a [data-testid="stIconMaterial"] {{ color: #FFFFFF; }}
  .block-container {{ padding-top: 7.2rem; }}

  /* ---- diagrama del pipeline ---- */
  .flujo {{ display: flex; align-items: stretch; gap: 6px; margin-top: 6px; }}
  .paso {{
    flex: 1 1 0; min-width: 0; background: #F4F5F7; border-radius: 20px; padding: 14px 12px;
    display: flex; flex-direction: column; align-items: center; text-align: center; gap: 6px;
  }}
  .paso-ico {{
    width: 42px; height: 42px; border-radius: 999px; background: #FFFFFF; color: {TINTA};
    display: inline-flex; align-items: center; justify-content: center;
  }}
  .paso-ico.lima {{ background: {LIMA}; }}
  .paso-ico.azul {{ background: {AZUL}; }}
  .paso b {{ font-size: .9rem; color: {TINTA}; font-weight: 600; }}
  .paso span {{ font-size: .76rem; color: {TINTA_SECUNDARIA}; line-height: 1.35; }}
  .flecha {{ display: flex; align-items: center; color: {GRIS}; flex: 0 0 auto; }}

  /* ---- micro-interacciones ----
     Las tarjetas de Streamlit no llevan transform ni animación: un transform convierte la tarjeta en
     la referencia de los elementos position:fixed que contiene (gráfico ampliado, menús de las tablas)
     y, al activarse y desactivarse el hover, todo parpadeaba. La tarjeta solo cambia de sombra y el
     fundido se hace una vez sobre la página, solo con opacidad. */
  @keyframes aparecer {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
  [data-testid="stMainBlockContainer"] {{ animation: aparecer .35s ease-out; }}
  [class*="st-key-card"] {{ transition: box-shadow .2s ease; }}
  [class*="st-key-card"]:hover, .kpi:hover {{
    box-shadow: 0 14px 30px rgba(16, 24, 40, .08), 0 2px 4px rgba(16, 24, 40, .04);
  }}
  /* los KPI son HTML propio, sin nada fijo dentro: aquí sí se pueden elevar */
  .kpi {{ transition: transform .2s ease, box-shadow .2s ease; }}
  .kpi:hover {{ transform: translateY(-3px); }}
  @media (prefers-reduced-motion: reduce) {{
    [data-testid="stMainBlockContainer"] {{ animation: none; }}
    [class*="st-key-card"], .kpi, [data-testid="stTopNavLink"] {{ transition: none; }}
    .kpi:hover {{ transform: none; }}
  }}

  /* ---- ventanas estrechas ---- */
  /* filas de KPI y de tarjetas: pasan a la línea siguiente en vez de estrecharse hasta cortar el texto */
  .st-key-kpis [data-testid="stHorizontalBlock"],
  [class*="st-key-fila"] [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; }}
  .st-key-kpis [data-testid="stColumn"] {{ flex: 1 1 180px !important; min-width: 180px; }}
  [class*="st-key-fila"] [data-testid="stColumn"] {{ min-width: min(100%, 380px); }}
  @media (max-width: 1100px) {{
    [data-testid="stHeader"] {{ width: calc(100% - 32px); }}
    .st-key-acciones {{ right: 28px; }}
    [data-testid="stToolbar"] {{ padding-right: 120px; }}
    /* solo el icono; el texto sigue ahí para lectores de pantalla */
    .st-key-acciones [data-testid="stMarkdownContainer"] {{
      position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0);
    }}
    .st-key-acciones button, .st-key-acciones a {{ padding: 0 12px; }}
    .flujo {{ flex-wrap: wrap; }}
    .paso {{ flex: 1 1 140px; }}
    .flecha {{ display: none; }}
  }}
  @media (max-width: 640px) {{
    [data-testid="stHeader"] {{ top: 8px; width: calc(100% - 16px); }}
    .st-key-acciones {{ top: 20px; right: 20px; }}
    /* secciones solo con icono, para que quepan las cuatro sin el menú desplegable */
    [data-testid="stTopNavLink"] {{ padding: 8px 11px; }}
    [data-testid="stTopNavLink"] [data-testid="stMarkdownContainer"] {{
      position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0);
    }}
    [data-testid="stHeaderLogo"] {{ margin-right: 2px; }}
    .st-key-kpis [data-testid="stColumn"] {{ flex: 1 1 140px !important; min-width: 140px !important; }}
    .block-container {{ padding-top: 6rem; }}
    .ph h1 {{ font-size: 1.7rem; }}
    .kpi {{ min-height: 140px; }}
    .kpi-val {{ font-size: 1.8rem; }}
    .kpi {{ padding: 14px 16px 16px; border-radius: 24px; }}
  }}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ------------------------------------------------------------------------------------------ datos
@st.cache_resource
def get_api() -> KidApi:
    return KidApi()


@st.cache_data(ttl=300, show_spinner=False)
def _cached_get(path: str, params: tuple[tuple[str, Any], ...]) -> Any:
    return get_api().get(path, **dict(params))


def fetch(path: str, **params: Any) -> Any:
    with st.spinner(
        "Consultando la API… (si la base de datos estaba en pausa, puede tardar ~15 s)"
    ):
        return _cached_get(path, tuple(sorted(params.items())))


def fmt(value: Any, suffix: str = "", digits: int = 2) -> str:
    """Número con formato español (coma decimal)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "—"
    if isinstance(value, float | int):
        return f"{value:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".") + suffix
    return f"{value}{suffix}"


def gestora_corta(nombre: Any) -> str:
    """'BESTINVER GESTION SGIIC, S.A.' / 'bestinver gestion' -> 'Bestinver'."""
    texto = str(nombre or "").lower()
    for clave, corta in GESTORAS_CORTAS.items():
        if clave in texto:
            return corta
    return str(nombre or "—").split(",")[0].title()


def fecha_local(iso: str | None) -> str:
    """Marca de tiempo UTC de la API -> '1 dic 2026, 18:26' (hora de Madrid)."""
    ts = pd.to_datetime(iso, errors="coerce", utc=True)
    if pd.isna(ts):
        return "—"
    ts = ts.tz_convert("Europe/Madrid")
    return f"{ts.day} {MESES[ts.month - 1]} {ts.year}, {ts:%H:%M}"


def kids_frame(items: list[dict[str, Any]]) -> pd.DataFrame:
    df = pd.DataFrame(items)
    if df.empty:
        return df
    df["gestora_corta"] = df["gestora"].fillna(df.get("gestora_clave")).map(gestora_corta)
    df["fecha_documento"] = pd.to_datetime(df["fecha_documento"], errors="coerce")
    df["etiqueta"] = (
        df["nombre_producto"].fillna("(sin nombre)")
        + df["nombre_clase"].map(lambda c: f" · {c}" if pd.notna(c) and c else "")
        + df["isin"].map(lambda i: f" [{i}]" if pd.notna(i) and i else "")
    )
    return df


# ------------------------------------------------------------------------------------------ piezas visuales
def esc(texto: Any) -> str:
    return html.escape(str(texto))


def page_header(titulo: str, subtitulo: str = "", badge: str | None = None) -> None:
    pill = f'<span class="pill">{esc(badge)}</span>' if badge else ""
    sub = (
        f'<div class="ph-sub">{esc(subtitulo)}</div>' if subtitulo else '<div class="ph-sub"></div>'
    )
    st.markdown(f'<div class="ph"><h1>{esc(titulo)}</h1>{pill}</div>{sub}', unsafe_allow_html=True)


def card_header(titulo: str, icono: str, pill: str | None = None, sub: str | None = None) -> None:
    p = f'<span class="pill pill-gris">{esc(pill)}</span>' if pill else ""
    s = f'<div class="ch-sub">{esc(sub)}</div>' if sub else ""
    st.markdown(
        f'<div class="ch"><span class="ch-ico">{ICONOS[icono]}</span>'
        f'<span class="ch-t">{esc(titulo)}</span>{p}</div>{s}',
        unsafe_allow_html=True,
    )


def kpi(
    valor: str,
    etiqueta: str,
    icono: str,
    unidad: str = "",
    ayuda: str = "",
    destacado: bool = False,
) -> str:
    clase = "kpi kpi-hl" if destacado else "kpi"
    u = f'<span class="kpi-unit">{esc(unidad)}</span>' if unidad else ""
    return (
        f'<div class="{clase}"><div class="kpi-top"><span class="kpi-ico">{ICONOS[icono]}</span>'
        f'<span class="kpi-arrow" title="{esc(ayuda or etiqueta)}">{ICONOS["flecha"]}</span></div>'
        f'<div><div class="kpi-val">{esc(valor)}{u}</div><div class="kpi-lab">{esc(etiqueta)}</div></div></div>'
    )


def estilo(chart: alt.TopLevelMixin) -> alt.TopLevelMixin:
    """Aspecto común de todos los gráficos: sin bordes, rejilla suave y texto gris."""
    return (
        chart.configure(background="transparent", font="Inter, system-ui, sans-serif")
        .configure_view(strokeWidth=0)
        .configure_axis(
            labelColor=TINTA_SECUNDARIA,
            titleColor=TINTA_SECUNDARIA,
            labelFontSize=12,
            titleFontSize=12,
            titleFontWeight="normal",
            gridColor=REJILLA,
            domain=False,
            ticks=False,
            labelPadding=8,
            titlePadding=10,
        )
        .configure_legend(
            labelColor=TINTA, labelFontSize=12, symbolType="circle", symbolSize=110, padding=0
        )
        .configure_range(category=SERIE_COLORES)
    )


def grafico(chart: alt.TopLevelMixin) -> None:
    st.altair_chart(estilo(chart), width="stretch", theme=None)


def burbujas(por_gestora: pd.DataFrame) -> str:
    """Tres burbujas solapadas (tamaño ~ número de KID). SVG con viewBox para que se adapte al ancho."""
    filas = por_gestora.sort_values("n_kids", ascending=False).head(3).to_dict("records")
    if not filas:
        return ""
    maximo = max(f["n_kids"] for f in filas) or 1
    diametros = [int(70 + 110 * math.sqrt(f["n_kids"] / maximo)) for f in filas]
    if len(diametros) == 3:
        diametros[2] = min(diametros[2], 105)
    d1 = diametros[0]
    # La mayor a la izquierda, la segunda a su derecha y la tercera (más pequeña y por encima) abajo.
    posiciones = [(0, 0), (int(d1 * 0.72), int(d1 * 0.18)), (int(d1 * 0.50), int(d1 * 0.78))]
    partes = []
    for i, f in enumerate(filas):
        d = diametros[i]
        x, y = posiciones[i]
        cx, cy, r = x + d / 2, y + d / 2, d / 2
        color = GESTORA_COLOR.get(f["gestora_corta"], GRIS)
        texto = "#FFFFFF" if color == GRAFITO else TINTA
        partes.append(
            f'<circle cx="{cx}" cy="{cy}" r="{r - 2}" fill="{color}" stroke="#FFFFFF" stroke-width="4"/>'
            f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" fill="{texto}" font-size="28" '
            f'font-weight="700" letter-spacing="-0.8">{f["n_kids"]}</text>'
            f'<text x="{cx}" y="{cy + 22}" text-anchor="middle" fill="{texto}" fill-opacity=".8" '
            f'font-size="12.5">{esc(f["gestora_corta"])}</text>'
        )
    ancho = max(x + d for (x, _), d in zip(posiciones, diametros, strict=False))
    alto = max(y + d for (_, y), d in zip(posiciones, diametros, strict=False))
    return (
        f'<svg class="bubbles" viewBox="-2 -2 {ancho + 4} {alto + 4}" role="img" '
        f'aria-label="KID por gestora" style="max-width:{ancho + 4}px">{"".join(partes)}</svg>'
    )


PIPELINE = [
    ("web", "", "Webs de gestoras", "Bestinver, Azvalor y Cobas AM"),
    ("cubo", "", "Amazon S3", "PDF originales y extracciones"),
    ("ia", "lima", "Amazon Bedrock", "Kimi K3.1 con salida estructurada"),
    ("bd", "", "Aurora PostgreSQL", "Datos limpios y versionados"),
    ("api", "", "API en Lambda", "HTTP con FastAPI"),
    ("pantalla", "azul", "Esta app en ECS", "Streamlit con ECS Express Mode"),
]


def flujo_pipeline() -> str:
    """Diagrama horizontal del pipeline: un paso por servicio, con flechas entre ellos."""
    flecha = f'<div class="flecha" aria-hidden="true">{ICONOS["siguiente"]}</div>'
    pasos = [
        f'<div class="paso"><span class="paso-ico {tono}">{ICONOS[icono]}</span>'
        f"<b>{esc(titulo)}</b><span>{esc(detalle)}</span></div>"
        for icono, tono, titulo, detalle in PIPELINE
    ]
    return f'<div class="flujo">{flecha.join(pasos)}</div>'


def barras_progreso(filas: list[tuple[str, float]]) -> str:
    # Un solo color neutro: los de las gestoras (azul, lima, grafito) significarían otra cosa aquí.
    color = TINTA_SECUNDARIA
    partes = []
    for etiqueta, pct in filas:
        partes.append(
            f'<div class="prog"><div class="prog-row"><span>{esc(etiqueta)}</span>'
            f"<span>{pct:.0f} %</span></div>"
            f'<div class="prog-bar"><div style="width:{pct:.1f}%;background:{color}"></div></div></div>'
        )
    return "".join(partes)


# ------------------------------------------------------------------------------------------ páginas
def barras_por_gestora(df: pd.DataFrame, campo: str, etiqueta: str) -> alt.LayerChart:
    """Barras horizontales, una por gestora, con su color fijo y el valor escrito al final."""
    base = alt.Chart(df).encode(
        y=alt.Y(
            "gestora_corta:N",
            sort=df.sort_values(campo, ascending=False)["gestora_corta"].tolist(),
            title=None,
            axis=alt.Axis(labelFontSize=13, labelColor=TINTA),
        ),
        x=alt.X(f"{campo}:Q", title=None, axis=None, scale=alt.Scale(nice=False)),
        tooltip=[
            alt.Tooltip("nombre:N", title="Gestora"),
            alt.Tooltip("n_kids:Q", title="KID vigentes"),
            alt.Tooltip("gastos_medio_pct:Q", title="Gastos corrientes medios (%)", format=".2f"),
            alt.Tooltip("sri_medio:Q", title="SRI medio", format=".1f"),
        ],
    )
    barras = base.mark_bar(cornerRadius=12, height=24).encode(
        color=alt.Color("gestora_corta:N", scale=COLOR_GESTORA, legend=None)
    )
    texto = base.mark_text(align="left", dx=8, fontSize=13, fontWeight=600, color=TINTA).encode(
        text=f"{etiqueta}:N"
    )
    return (barras + texto).properties(height=170)


COMPLETITUD = [
    ("ISIN", "isin"),
    ("Indicador de riesgo (SRI)", "sri"),
    ("Gastos corrientes", "gastos_corrientes_pct"),
    ("Periodo recomendado", "periodo_mantenimiento_anios"),
    ("Fecha del documento", "fecha_documento"),
]


def page_resumen() -> None:
    stats = fetch("/stats")
    page_header(
        "Resumen",
        f"KID extraídos con IA de los PDF públicos de cada gestora · última descarga: "
        f"{fecha_local(stats.get('ultima_descarga'))}",
        badge=f"{stats['kids_vigentes']} KID" if stats["kids_vigentes"] else None,
    )
    if not stats["kids_vigentes"]:
        st.info("Todavía no hay datos cargados. Ejecuta el pipeline (scrape → extract → load).")
        return

    tarjetas = [
        kpi(fmt(stats["documentos"], digits=0), "Documentos descargados", "doc",
            ayuda="PDF descargados de las webs de las gestoras", destacado=True),
        kpi(fmt(stats["kids_vigentes"], digits=0), "KID vigentes", "check",
            ayuda="Última versión de cada ISIN"),
        kpi(fmt(stats["gestoras"], digits=0), "Gestoras", "banco",
            ayuda="Sociedades gestoras distintas"),
        kpi(fmt(stats["gastos_medio_pct"]), "Gastos corrientes medios", "pct", unidad="%",
            ayuda="Comisión de gestión y otros costes recurrentes, en % anual"),
        kpi(fmt(stats["sri_medio"], digits=1), "Riesgo medio (SRI)", "riesgo", unidad="/ 7",
            ayuda="Indicador resumido de riesgo: 1 = menor, 7 = mayor"),
    ]  # fmt: skip
    with st.container(key="kpis"):
        for col, tarjeta in zip(st.columns(5, gap="small"), tarjetas, strict=True):
            col.markdown(tarjeta, unsafe_allow_html=True)
    st.write("")

    por_gestora = pd.DataFrame(stats["por_gestora"])
    por_gestora["gestora_corta"] = por_gestora["nombre"].map(gestora_corta)
    por_gestora["gastos_txt"] = por_gestora["gastos_medio_pct"].map(lambda v: fmt(v, " %"))

    df = kids_frame(fetch("/kids", limit=200, sort="gastos")["items"])
    if df.empty:
        return
    df_sri = df.dropna(subset=["sri"]).astype({"sri": int})

    izq, der = st.container(key="fila_1").columns([1.75, 1], gap="small")
    with izq, st.container(key="card_sri"):
        card_header("Distribución por riesgo (SRI)", "barras", pill="1 = menor · 7 = mayor")
        conteo = df_sri.groupby(["sri", "gestora_corta"]).size().reset_index(name="n")
        base_sri = alt.Chart(conteo).encode(
            x=alt.X(
                "sri:O",
                title=None,
                scale=alt.Scale(domain=list(range(1, 8)), paddingInner=0.35),
                axis=alt.Axis(labelAngle=0, labelFontSize=13, labelExpr="'SRI ' + datum.label"),
            ),
            xOffset=alt.XOffset("gestora_corta:N", scale=alt.Scale(domain=GESTORA_DOMINIO)),
            y=alt.Y("n:Q", title="Número de KID", axis=alt.Axis(tickMinStep=1)),
        )
        # El número encima de cada barra: el lima apenas contrasta con el blanco del fondo.
        valores = base_sri.mark_text(dy=-8, fontSize=11, fontWeight=600, color=TINTA).encode(
            text="n:Q"
        )
        grafico(
            (
                base_sri.mark_bar(cornerRadius=7, width=alt.RelativeBandSize(0.9)).encode(
                    color=alt.Color(
                        "gestora_corta:N",
                        scale=COLOR_GESTORA,
                        legend=alt.Legend(title=None, orient="top", direction="horizontal"),
                    ),
                    tooltip=[
                        alt.Tooltip("sri:O", title="SRI"),
                        alt.Tooltip("gestora_corta:N", title="Gestora"),
                        alt.Tooltip("n:Q", title="KID"),
                    ],
                )
                + valores
            ).properties(height=470)
        )
    with der, st.container(key="card_gestoras"):
        card_header("KID por gestora", "burbujas", pill=f"{len(por_gestora)} gestoras")
        st.markdown(burbujas(por_gestora), unsafe_allow_html=True)
        filas = [
            (nombre, 100 * df[campo].notna().mean())
            for nombre, campo in COMPLETITUD
            if campo in df.columns
        ]
        st.markdown(
            '<div class="ch-t" style="font-size:.9rem;margin-top:6px">Calidad de la extracción</div>'
            f'<div style="color:{TINTA_SECUNDARIA};font-size:.78rem">% de KID en los que la IA '
            "encontró cada campo</div>" + barras_progreso(filas),
            unsafe_allow_html=True,
        )

    izq, der = st.container(key="fila_2").columns([1.75, 1], gap="small")
    with izq, st.container(key="card_coste"):
        card_header(
            "Coste frente a riesgo",
            "puntos",
            sub="Cada punto es una clase de un fondo. Pasa el ratón por encima para ver cuál es.",
        )
        puntos = df_sri.dropna(subset=["gastos_corrientes_pct"]).copy()
        # Desplazamiento horizontal pequeño y estable (no aleatorio) para que no se tapen los puntos del mismo SRI.
        puntos["sri_x"] = puntos["sri"] + ((puntos["id"] * 37) % 11 - 5) / 24
        grafico(
            alt.Chart(puntos)
            .mark_circle(size=130, opacity=0.95, stroke=TINTA, strokeWidth=0.6)
            .encode(
                x=alt.X(
                    "sri_x:Q",
                    title="SRI (1 = menor riesgo · 7 = mayor)",
                    scale=alt.Scale(domain=[0.5, 7.5], nice=False),
                    axis=alt.Axis(
                        values=list(range(1, 8)), format="d", labelFontSize=13, grid=False
                    ),
                ),
                y=alt.Y("gastos_corrientes_pct:Q", title="Gastos corrientes (% anual)"),
                color=alt.Color(
                    "gestora_corta:N",
                    scale=COLOR_GESTORA,
                    legend=alt.Legend(title=None, orient="top", direction="horizontal"),
                ),
                tooltip=[
                    alt.Tooltip("etiqueta:N", title="Fondo"),
                    alt.Tooltip("gestora_corta:N", title="Gestora"),
                    alt.Tooltip("sri:Q", title="SRI"),
                    alt.Tooltip(
                        "gastos_corrientes_pct:Q", title="Gastos corrientes (%)", format=".2f"
                    ),
                    alt.Tooltip("periodo_mantenimiento_anios:Q", title="Periodo (años)"),
                ],
            )
            .properties(height=330)
        )
    with der, st.container(key="card_gastos"):
        card_header("Gastos corrientes medios", "pct", pill="% anual")
        grafico(
            barras_por_gestora(
                por_gestora.dropna(subset=["gastos_medio_pct"]), "gastos_medio_pct", "gastos_txt"
            )
        )
        st.caption(
            "Media de la comisión de gestión y otros costes recurrentes de las clases vigentes de cada gestora."
        )

    with st.container(key="card_pipeline"):
        card_header(
            "Pipeline en AWS",
            "nube",
            pill="de la web a esta app",
            sub="Cada KID recorre estos pasos; todo se despliega con Terraform desde GitHub Actions.",
        )
        st.markdown(flujo_pipeline(), unsafe_allow_html=True)


def show_detail(kid_id: int) -> None:
    kid = fetch(f"/kids/{kid_id}")
    with st.container(key="card_ficha"):
        clase = f" · {kid['nombre_clase']}" if kid.get("nombre_clase") else ""
        sri = kid.get("sri")
        card_header(
            f"{kid.get('nombre_producto') or kid.get('fondo_nombre')}{clase}",
            "doc",
            pill=f"SRI {sri} / 7" if sri else None,
            sub=f"{kid.get('gestora') or '—'} · ISIN {kid.get('isin') or '—'} · documento de "
            f"{kid.get('fecha_documento') or 'fecha no indicada'}",
        )
        # Dos filas de tres: en una sola fila de seis las etiquetas y los valores se cortaban.
        m = st.columns(3) + st.columns(3)
        m[0].metric("Riesgo (SRI)", f"{sri} / 7" if sri else "—")
        m[1].metric("Periodo recomendado", fmt(kid.get("periodo_mantenimiento_anios"), " años", 1))
        m[2].metric("Gastos corrientes", fmt(kid.get("gastos_corrientes_pct"), " %"))
        m[3].metric("Costes de entrada", fmt(kid.get("costes_entrada_pct"), " %"))
        m[4].metric("Costes de salida", fmt(kid.get("costes_salida_pct"), " %"))
        m[5].metric("Comisión de éxito", fmt(kid.get("comision_exito_pct"), " %"))
        if kid.get("objetivo_inversion"):
            st.write(f"**Objetivo de inversión:** {kid['objetivo_inversion']}")

        left, right = st.columns(2)
        with left:
            if kid["escenarios"]:
                st.markdown("**Escenarios de rentabilidad** (valor final de 10.000 €)")
                esc_df = pd.DataFrame(kid["escenarios"])
                esc_df["escenario"] = esc_df["escenario"].map(lambda e: ESCENARIOS_NOMBRE.get(e, e))
                grafico(
                    alt.Chart(esc_df)
                    .mark_bar(cornerRadius=6)
                    .encode(
                        x=alt.X(
                            "escenario:N",
                            sort=[ESCENARIOS_NOMBRE[e] for e in ESCENARIOS_ORDEN],
                            title=None,
                            axis=alt.Axis(labelAngle=0, labelColor=TINTA),
                        ),
                        xOffset="periodo:N",
                        y=alt.Y(
                            "valor_final_eur:Q",
                            title="Valor final (€)",
                            # Miles con punto, como en el resto de la app.
                            axis=alt.Axis(
                                labelExpr="replace(format(datum.value, ',.0f'), /,/g, '.')"
                            ),
                        ),
                        color=alt.Color(
                            "periodo:N",
                            title=None,
                            legend=alt.Legend(orient="top", direction="horizontal"),
                        ),
                        tooltip=[
                            alt.Tooltip("escenario:N", title="Escenario"),
                            alt.Tooltip("periodo:N", title="Periodo"),
                            alt.Tooltip(
                                "valor_final_eur:Q", title="Valor final (€)", format=",.0f"
                            ),
                            alt.Tooltip(
                                "rentabilidad_anual_pct:Q",
                                title="Rentabilidad anual (%)",
                                format=".1f",
                            ),
                        ],
                    )
                    .properties(height=280)
                )
            else:
                st.caption("El documento no incluye escenarios (o no se pudieron extraer).")
        with right:
            if kid["distribucion_activos"]:
                st.markdown("**Distribución de activos** (solo si el KID la indica)")
                dist = pd.DataFrame(kid["distribucion_activos"])
                grafico(
                    alt.Chart(dist)
                    .mark_arc(innerRadius=60, cornerRadius=6, padAngle=0.02)
                    .encode(
                        theta="porcentaje:Q",
                        color=alt.Color("categoria:N", title=None),
                        tooltip=["categoria", "porcentaje"],
                    )
                    .properties(height=280)
                )
            else:
                st.caption("El KID no detalla la distribución de activos.")

        with st.expander("Trazabilidad del dato"):
            st.write(
                f"- **Fuente:** {kid['fuente']} — [ficha de la gestora]({kid['url_pagina']})\n"
                f"- **PDF original:** {kid['url_pdf']}\n"
                f"- **Descargado:** {kid.get('descargado_en')} · SHA-256 `{(kid.get('sha256') or '')[:16]}…`\n"
                f"- **Modelo de extracción:** `{kid.get('modelo_id')}` · extraído {kid.get('extraido_en')}"
            )
            if st.button("Obtener enlace temporal al PDF guardado en S3", key=f"pdf-{kid_id}"):
                link = get_api().pdf_link(kid_id)
                if link:
                    st.link_button("Abrir PDF", link)
                else:
                    st.warning("El PDF no está disponible en S3 para este registro.")
        if kid["avisos"]:
            with st.expander(
                f"⚠️ {len(kid['avisos'])} incidencia(s) de validación de la extracción"
            ):
                for aviso in kid["avisos"]:
                    st.write(f"- `{aviso}`")
        if kid.get("isin"):
            versiones = fetch(f"/isin/{kid['isin']}")
            if len(versiones) > 1:
                with st.expander(f"Historial de versiones de {kid['isin']} ({len(versiones)})"):
                    st.dataframe(
                        pd.DataFrame(versiones)[
                            [
                                "fecha_documento",
                                "gastos_corrientes_pct",
                                "sri",
                                "periodo_mantenimiento_anios",
                            ]
                        ],
                        hide_index=True,
                        width="stretch",
                    )


def page_explorador() -> None:
    page_header("Explorador", "Busca, filtra y abre la ficha completa de cada KID")
    gestoras = fetch("/gestoras")
    with st.container(key="card_filtros"):
        card_header("Filtros", "check")
        f1, f2, f3, f4 = st.columns([2, 2, 1, 1])
        q = f1.text_input("Buscar", placeholder="nombre, clase, gestora o ISIN")
        gestora = f2.selectbox(
            "Gestora",
            options=[None, *[g["clave"] for g in gestoras]],
            format_func=lambda c: (
                "Todas" if c is None else next(g["nombre"] for g in gestoras if g["clave"] == c)
            ),
        )
        fuente = f3.selectbox(
            "Fuente",
            options=[None, "bestinver", "azvalor", "cobas"],
            format_func=lambda x: x or "Todas",
        )
        solo_vigentes = f4.checkbox(
            "Solo vigentes",
            value=True,
            help="Si se desmarca, aparecen también versiones antiguas de un mismo ISIN",
        )
        s1, s2, s3, s4 = st.columns([2, 2, 1, 1])
        sri_min, sri_max = s1.slider("SRI", 1, 7, (1, 7))
        gastos_max = s2.slider("Gastos corrientes máximos (%)", 0.0, 5.0, 5.0, 0.05)
        sort = s3.selectbox(
            "Ordenar por",
            ["gestora", "nombre", "isin", "sri", "gastos", "fecha", "periodo"],
            index=0,
        )
        desc = s4.checkbox("Descendente", value=False)

    page_size = 25
    params: dict[str, Any] = {
        "q": q or None,
        "gestora": gestora,
        "fuente": fuente,
        "sri_min": sri_min if sri_min > 1 else None,
        "sri_max": sri_max if sri_max < 7 else None,
        "gastos_max": gastos_max if gastos_max < 5.0 else None,
        "solo_vigentes": solo_vigentes,
        "sort": sort,
        "desc": desc,
    }
    first = fetch("/kids", **params, limit=page_size, offset=0)
    total = first["total"]
    pages = max(1, -(-total // page_size))

    with st.container(key="card_tabla"):
        card_header("Resultados", "doc", pill=f"{total} KID")
        page = st.number_input(f"Página (de {pages})", 1, pages, 1) if pages > 1 else 1
        data = (
            first
            if page == 1
            else fetch("/kids", **params, limit=page_size, offset=(page - 1) * page_size)
        )
        if not data["items"]:
            st.info("Ningún KID cumple los filtros.")
            return

        df = kids_frame(data["items"])
        view = df[
            ["isin", "nombre_producto", "nombre_clase", "gestora_corta", "sri", "gastos_corrientes_pct", "costes_entrada_pct", "costes_salida_pct", "periodo_mantenimiento_anios", "fecha_documento", "fuente"]
        ].rename(
            columns={
                "isin": "ISIN", "nombre_producto": "Fondo", "nombre_clase": "Clase", "gestora_corta": "Gestora", "sri": "SRI",
                "gastos_corrientes_pct": "Gastos %", "costes_entrada_pct": "Entrada %", "costes_salida_pct": "Salida %",
                "periodo_mantenimiento_anios": "Periodo (años)", "fecha_documento": "Fecha", "fuente": "Fuente",
            }
        )  # fmt: skip
        view["Clase"] = view["Clase"].fillna("—")
        event = st.dataframe(
            view,
            hide_index=True,
            width="stretch",
            on_select="rerun",
            selection_mode="single-row",
            column_config={
                "Fecha": st.column_config.DateColumn(format="DD/MM/YYYY"),
                "SRI": st.column_config.NumberColumn(format="%d / 7"),
                "Gastos %": st.column_config.NumberColumn(format="%.2f %%"),
                "Entrada %": st.column_config.NumberColumn(format="%.2f %%"),
                "Salida %": st.column_config.NumberColumn(format="%.2f %%"),
                "Periodo (años)": st.column_config.NumberColumn(format="%.0f"),
            },
        )
        rows = event.selection.rows
        if not rows:
            st.caption("Selecciona una fila para ver la ficha completa del fondo.")
    if rows:
        show_detail(int(df.iloc[rows[0]]["id"]))


def page_comparador() -> None:
    page_header("Comparador", "Compara costes y riesgo de 2 a 6 clases de fondos")
    df = kids_frame(fetch("/kids", limit=200, sort="nombre")["items"])
    if df.empty:
        st.info("Sin datos.")
        return
    with st.container(key="card_comp"):
        card_header("Selección", "barras")
        chosen = st.multiselect(
            "Elige de 2 a 6 clases/fondos para comparar",
            options=df["id"].tolist(),
            format_func=lambda i: df.loc[df["id"] == i, "etiqueta"].iloc[0],
            max_selections=6,
            placeholder="Busca por nombre de fondo o clase",
        )
        if len(chosen) < 2:
            st.caption("Selecciona al menos dos.")
            return
        sel = df[df["id"].isin(chosen)]
        # Tabla con los números ya formateados (coma decimal, unidades) en lugar de "5.0" o "1.91".
        formatos = {
            "Gestora": ("gestora", lambda v: v or "—"),
            "Riesgo (SRI)": ("sri", lambda v: f"{int(v)} / 7" if pd.notna(v) else "—"),
            "Periodo recomendado": ("periodo_mantenimiento_anios", lambda v: fmt(v, " años", 1)),
            "Gastos corrientes": ("gastos_corrientes_pct", lambda v: fmt(v, " %")),
            "Costes de entrada": ("costes_entrada_pct", lambda v: fmt(v, " %")),
            "Costes de salida": ("costes_salida_pct", lambda v: fmt(v, " %")),
            "Comisión de éxito": ("comision_exito_pct", lambda v: fmt(v, " %")),
            "Divisa": ("divisa", lambda v: v or "—"),
        }
        table = pd.DataFrame(
            {fila: sel[campo].map(f).tolist() for fila, (campo, f) in formatos.items()},
            index=sel["etiqueta"].tolist(),
        ).T
        st.dataframe(table, width="stretch")

        long = sel.melt(
            id_vars="etiqueta",
            value_vars=["gastos_corrientes_pct", "costes_entrada_pct", "costes_salida_pct"],
            var_name="concepto",
            value_name="pct",
        ).dropna()
        conceptos = {
            "gastos_corrientes_pct": "Gastos corrientes",
            "costes_entrada_pct": "Entrada",
            "costes_salida_pct": "Salida",
        }
        long["concepto"] = long["concepto"].map(conceptos)
        long["pct_txt"] = long["pct"].map(lambda v: fmt(v, " %"))
        orden = list(conceptos.values())
        # Barras horizontales: los nombres de los fondos son largos y así se leen enteros.
        base = alt.Chart(long).encode(
            y=alt.Y(
                "etiqueta:N",
                title=None,
                sort=sel["etiqueta"].tolist(),
                scale=alt.Scale(paddingInner=0.25),
                axis=alt.Axis(labelLimit=320, labelFontSize=12, labelColor=TINTA),
            ),
            yOffset=alt.YOffset(
                "concepto:N", sort=orden, scale=alt.Scale(domain=orden, paddingInner=0.1)
            ),
            x=alt.X(
                "pct:Q",
                title="% sobre la inversión",
                axis=alt.Axis(
                    grid=True,
                    tickCount=5,
                    labelExpr="replace(format(datum.value, '.1f'), '.', ',')",
                ),
            ),
            tooltip=[
                alt.Tooltip("etiqueta:N", title="Fondo"),
                alt.Tooltip("concepto:N", title="Concepto"),
                alt.Tooltip("pct_txt:N", title="Valor"),
            ],
        )
        barras = base.mark_bar(cornerRadius=4).encode(
            color=alt.Color(
                "concepto:N",
                title=None,
                sort=orden,
                scale=alt.Scale(domain=orden, range=[AZUL, LIMA, GRAFITO]),
                legend=alt.Legend(orient="top", direction="horizontal"),
            )
        )
        texto = base.mark_text(align="left", dx=5, fontSize=11, color=TINTA).encode(
            text="pct_txt:N"
        )
        grafico((barras + texto).properties(height=max(200, 84 * len(sel))))


def page_trazabilidad() -> None:
    page_header(
        "Trazabilidad",
        "Cada dato procede de un PDF público de la web de una gestora: de dónde y cuándo se descargó",
    )
    docs = pd.DataFrame(fetch("/documentos", limit=500))
    if docs.empty:
        st.info("Sin documentos.")
        return
    c1, c2, _ = st.columns([1, 1, 3])
    c1.markdown(
        kpi(str(len(docs)), "PDF descargados", "doc", destacado=True), unsafe_allow_html=True
    )
    c2.markdown(kpi(str(docs["fuente"].nunique()), "Fuentes", "nube"), unsafe_allow_html=True)
    st.write("")
    docs["descargado_en"] = pd.to_datetime(docs["descargado_en"], errors="coerce")
    docs["clase_etiqueta"] = docs["clase_etiqueta"].fillna("—")
    with st.container(key="card_docs"):
        card_header("Documentos", "doc", pill=f"{len(docs)} PDF")
        st.dataframe(
            docs[
                [
                    "fuente",
                    "fondo_slug",
                    "clase_etiqueta",
                    "isin",
                    "url_pagina",
                    "url_pdf",
                    "descargado_en",
                    "tamano_bytes",
                    "sha256",
                ]
            ],
            hide_index=True,
            width="stretch",
            column_config={
                "fuente": st.column_config.TextColumn("Fuente"),
                "fondo_slug": st.column_config.TextColumn("Fondo"),
                "clase_etiqueta": st.column_config.TextColumn("Clase"),
                "isin": st.column_config.TextColumn("ISIN"),
                "sha256": st.column_config.TextColumn("SHA-256"),
                "url_pagina": st.column_config.LinkColumn("Ficha", display_text="ficha"),
                "url_pdf": st.column_config.LinkColumn("PDF original", display_text="pdf"),
                "descargado_en": st.column_config.DatetimeColumn(
                    "Descargado", format="DD/MM/YYYY HH:mm"
                ),
                "tamano_bytes": st.column_config.NumberColumn("Bytes"),
            },
        )


LOGO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">'
    f'<circle cx="20" cy="20" r="20" fill="{TINTA}"/>'
    '<text x="20" y="26.5" text-anchor="middle" font-family="Inter, Arial, sans-serif" '
    f'font-size="18" font-weight="800" fill="{LIMA}">K</text></svg>'
)


def _con_errores(pagina: Any) -> Any:
    """Cada página, con el mismo aviso si la API falla (p. ej. la base de datos en pausa)."""

    def ejecutar() -> None:
        try:
            pagina()
        except ApiError as exc:
            st.error(f"No se pudo obtener la información: {exc}")
            st.caption(
                "Si la base de datos estaba en pausa, espera unos segundos y pulsa «Refrescar datos»."
            )

    return ejecutar


PAGINAS = [
    st.Page(_con_errores(page_resumen), title="Resumen", icon=":material/space_dashboard:",
            url_path="resumen", default=True),
    st.Page(_con_errores(page_explorador), title="Explorador", icon=":material/search:",
            url_path="explorador"),
    st.Page(_con_errores(page_comparador), title="Comparador", icon=":material/compare_arrows:",
            url_path="comparador"),
    st.Page(_con_errores(page_trazabilidad), title="Trazabilidad", icon=":material/receipt_long:",
            url_path="trazabilidad"),
]  # fmt: skip


def main() -> None:
    pagina = st.navigation(PAGINAS, position="top")
    st.logo(LOGO_SVG, size="large")
    try:
        api = get_api()
    except ApiError as exc:
        st.error(str(exc))
        return
    # Acciones de la barra superior: se dibujan aquí y el CSS las fija a la derecha de la píldora.
    with st.container(
        key="acciones", horizontal=True, horizontal_alignment="right", width="content"
    ):
        if st.button("Refrescar datos", icon=":material/refresh:", key="refrescar"):
            st.cache_data.clear()
        st.link_button(
            "Abrir la API", f"{api.base_url.rstrip('/')}/docs", icon=":material/open_in_new:"
        )
    pagina.run()


main()
