"""Cuadro de mando de KID de fondos (Streamlit). Consume la API HTTP; no accede a la base de datos."""

from __future__ import annotations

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
SRI_COLORES = {1: "🟢", 2: "🟢", 3: "🟡", 4: "🟡", 5: "🟠", 6: "🔴", 7: "🔴"}

# Un color fijo por gestora en TODOS los gráficos (el color sigue a la gestora, no a su posición).
# Son los tres primeros colores de una paleta categórica validada para daltonismo (todas las parejas).
GESTORAS_CORTAS = {"azvalor": "Azvalor", "bestinver": "Bestinver", "cobas": "Cobas"}
GESTORA_DOMINIO = ["Azvalor", "Bestinver", "Cobas"]
GESTORA_COLORES = ["#2a78d6", "#eb6834", "#1baf7a"]
COLOR_GESTORA = alt.Scale(domain=GESTORA_DOMINIO, range=GESTORA_COLORES)
TINTA_SECUNDARIA = "#52514e"
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

st.markdown(
    """
    <style>
      [data-testid="stMetricValue"] { font-size: 2rem; font-weight: 600; }
      [data-testid="stMetricLabel"] p { color: #52514e; }
      h2, h3 { letter-spacing: -0.01em; }
      .block-container { padding-top: 2.5rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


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


# ------------------------------------------------------------------------------------------ páginas
def barras_por_gestora(df: pd.DataFrame, campo: str, etiqueta: str) -> alt.LayerChart:
    """Barras horizontales, una por gestora, con su color fijo y el valor escrito al final."""
    base = alt.Chart(df).encode(
        y=alt.Y(
            "gestora_corta:N",
            sort=df.sort_values(campo, ascending=False)["gestora_corta"].tolist(),
            title=None,
            axis=alt.Axis(labelFontSize=13, ticks=False, domain=False),
        ),
        x=alt.X(f"{campo}:Q", title=None, axis=None, scale=alt.Scale(nice=False)),
        tooltip=[
            alt.Tooltip("nombre:N", title="Gestora"),
            alt.Tooltip("n_kids:Q", title="KID vigentes"),
            alt.Tooltip("gastos_medio_pct:Q", title="Gastos corrientes medios (%)", format=".2f"),
            alt.Tooltip("sri_medio:Q", title="SRI medio", format=".1f"),
        ],
    )
    barras = base.mark_bar(cornerRadiusEnd=4, height=22).encode(
        color=alt.Color("gestora_corta:N", scale=COLOR_GESTORA, legend=None)
    )
    texto = base.mark_text(align="left", dx=6, fontSize=13, color=TINTA_SECUNDARIA).encode(
        text=f"{etiqueta}:N"
    )
    return (barras + texto).properties(height=150)


def page_resumen() -> None:
    st.header("Resumen")
    stats = fetch("/stats")
    if not stats["kids_vigentes"]:
        st.info("Todavía no hay datos cargados. Ejecuta el pipeline (scrape → extract → load).")
        return
    st.caption(
        f"{stats['kids_vigentes']} KID de {stats['gestoras']} gestoras, extraídos con IA de los PDF "
        f"públicos de cada web · última descarga: {fecha_local(stats.get('ultima_descarga'))}"
    )
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Documentos descargados", stats["documentos"])
    c2.metric("KID vigentes", stats["kids_vigentes"], help="Última versión de cada ISIN")
    c3.metric("Gestoras", stats["gestoras"])
    c4.metric(
        "Gastos corrientes medios",
        fmt(stats["gastos_medio_pct"], " %"),
        help="Comisión de gestión y otros costes recurrentes, en % anual",
    )
    c5.metric(
        "Riesgo medio (SRI)",
        f"{fmt(stats['sri_medio'], '', 1)} / 7",
        help="Indicador resumido de riesgo: 1 = menor, 7 = mayor",
    )

    por_gestora = pd.DataFrame(stats["por_gestora"])
    por_gestora["gestora_corta"] = por_gestora["nombre"].map(gestora_corta)
    por_gestora["n_txt"] = por_gestora["n_kids"].map(lambda n: f"{n} KID")
    por_gestora["gastos_txt"] = por_gestora["gastos_medio_pct"].map(lambda v: fmt(v, " %"))

    st.write("")
    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("KID por gestora")
        st.altair_chart(barras_por_gestora(por_gestora, "n_kids", "n_txt"), width="stretch")
    with right:
        st.subheader("Gastos corrientes medios")
        st.altair_chart(
            barras_por_gestora(
                por_gestora.dropna(subset=["gastos_medio_pct"]), "gastos_medio_pct", "gastos_txt"
            ),
            width="stretch",
        )

    df = kids_frame(fetch("/kids", limit=200, sort="gastos")["items"])
    if df.empty:
        return
    df = df.dropna(subset=["sri"]).astype({"sri": int})

    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("Distribución por riesgo (SRI)")
        conteo = df.groupby(["sri", "gestora_corta"]).size().reset_index(name="n")
        st.altair_chart(
            alt.Chart(conteo)
            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, stroke="white", strokeWidth=2)
            .encode(
                x=alt.X(
                    "sri:O",
                    title="SRI (1 = menor riesgo · 7 = mayor)",
                    scale=alt.Scale(domain=list(range(1, 8))),
                    axis=alt.Axis(labelAngle=0, labelFontSize=13),
                ),
                y=alt.Y("sum(n):Q", title="Número de KID", axis=alt.Axis(tickMinStep=1)),
                color=alt.Color(
                    "gestora_corta:N",
                    scale=COLOR_GESTORA,
                    legend=alt.Legend(title=None, orient="top"),
                ),
                order=alt.Order("gestora_corta:N"),
                tooltip=[
                    alt.Tooltip("sri:O", title="SRI"),
                    alt.Tooltip("gestora_corta:N", title="Gestora"),
                    alt.Tooltip("n:Q", title="KID"),
                ],
            )
            .properties(height=340),
            width="stretch",
        )
    with right:
        st.subheader("Coste frente a riesgo")
        puntos = df.dropna(subset=["gastos_corrientes_pct"]).copy()
        # Desplazamiento horizontal pequeño y estable (no aleatorio) para que no se tapen los puntos del mismo SRI.
        puntos["sri_x"] = puntos["sri"] + ((puntos["id"] * 37) % 11 - 5) / 24
        st.altair_chart(
            alt.Chart(puntos)
            .mark_circle(size=90, opacity=0.9, stroke="white", strokeWidth=1)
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
                    legend=alt.Legend(title=None, orient="top"),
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
            .properties(height=340),
            width="stretch",
        )
        st.caption(
            "Cada punto es una clase de un fondo. Pasa el ratón por encima para ver cuál es."
        )


def show_detail(kid_id: int) -> None:
    kid = fetch(f"/kids/{kid_id}")
    st.divider()
    clase = f" · {kid['nombre_clase']}" if kid.get("nombre_clase") else ""
    st.subheader(f"{kid.get('nombre_producto') or kid.get('fondo_nombre')}{clase}")
    st.caption(
        f"{kid.get('gestora') or '—'} · ISIN {kid.get('isin') or '—'} · documento de {kid.get('fecha_documento') or 'fecha no indicada'}"
    )

    m = st.columns(6)
    sri = kid.get("sri")
    m[0].metric("Riesgo (SRI)", f"{SRI_COLORES.get(sri, '')} {sri} / 7" if sri else "—")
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
            esc = pd.DataFrame(kid["escenarios"])
            esc["escenario"] = esc["escenario"].map(lambda e: ESCENARIOS_NOMBRE.get(e, e))
            st.altair_chart(
                alt.Chart(esc)
                .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                .encode(
                    x=alt.X(
                        "escenario:N",
                        sort=[ESCENARIOS_NOMBRE[e] for e in ESCENARIOS_ORDEN],
                        title=None,
                        axis=alt.Axis(labelAngle=0),
                    ),
                    xOffset="periodo:N",
                    y=alt.Y("valor_final_eur:Q", title="€"),
                    color=alt.Color("periodo:N", title="Horizonte"),
                    tooltip=["escenario", "periodo", "valor_final_eur", "rentabilidad_anual_pct"],
                ),
                width="stretch",
            )
        else:
            st.caption("El documento no incluye escenarios (o no se pudieron extraer).")
    with right:
        if kid["distribucion_activos"]:
            st.markdown("**Distribución de activos** (solo si el KID la indica)")
            dist = pd.DataFrame(kid["distribucion_activos"])
            st.altair_chart(
                alt.Chart(dist)
                .mark_arc(innerRadius=50)
                .encode(
                    theta="porcentaje:Q",
                    color=alt.Color("categoria:N", title=None),
                    tooltip=["categoria", "porcentaje"],
                ),
                width="stretch",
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
        with st.expander(f"⚠️ {len(kid['avisos'])} incidencia(s) de validación de la extracción"):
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
    st.header("Explorador de KID")
    gestoras = fetch("/gestoras")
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
        "Ordenar por", ["gestora", "nombre", "isin", "sri", "gastos", "fecha", "periodo"], index=0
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
    page = st.number_input(f"Página (de {pages})", 1, pages, 1) if pages > 1 else 1
    data = (
        first
        if page == 1
        else fetch("/kids", **params, limit=page_size, offset=(page - 1) * page_size)
    )
    st.caption(f"{total} resultado(s)")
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
    if rows:
        show_detail(int(df.iloc[rows[0]]["id"]))
    else:
        st.caption("Selecciona una fila para ver la ficha completa del fondo.")


def page_comparador() -> None:
    st.header("Comparador")
    df = kids_frame(fetch("/kids", limit=200, sort="nombre")["items"])
    if df.empty:
        st.info("Sin datos.")
        return
    chosen = st.multiselect(
        "Elige de 2 a 6 clases/fondos para comparar",
        options=df["id"].tolist(),
        format_func=lambda i: df.loc[df["id"] == i, "etiqueta"].iloc[0],
        max_selections=6,
    )
    if len(chosen) < 2:
        st.caption("Selecciona al menos dos.")
        return
    sel = df[df["id"].isin(chosen)]
    table = sel.set_index("etiqueta")[
        [
            "gestora",
            "sri",
            "periodo_mantenimiento_anios",
            "gastos_corrientes_pct",
            "costes_entrada_pct",
            "costes_salida_pct",
            "comision_exito_pct",
            "divisa",
        ]
    ].T
    table.index = [
        "Gestora",
        "SRI",
        "Periodo (años)",
        "Gastos corrientes %",
        "Costes entrada %",
        "Costes salida %",
        "Comisión éxito %",
        "Divisa",
    ]
    st.dataframe(table.astype(str), width="stretch")
    long = sel.melt(
        id_vars="etiqueta",
        value_vars=["gastos_corrientes_pct", "costes_entrada_pct", "costes_salida_pct"],
        var_name="concepto",
        value_name="pct",
    )
    long["concepto"] = long["concepto"].map(
        {
            "gastos_corrientes_pct": "Gastos corrientes",
            "costes_entrada_pct": "Entrada",
            "costes_salida_pct": "Salida",
        }
    )
    st.altair_chart(
        alt.Chart(long.dropna())
        .mark_bar()
        .encode(
            x=alt.X("etiqueta:N", title=None, axis=alt.Axis(labelAngle=-20, labelLimit=220)),
            y=alt.Y("pct:Q", title="%"),
            color="concepto:N",
            xOffset="concepto:N",
            tooltip=["etiqueta", "concepto", "pct"],
        ),
        width="stretch",
    )


def page_trazabilidad() -> None:
    st.header("Trazabilidad de los documentos")
    st.caption(
        "Cada dato procede de un PDF público de la web de una gestora. Aquí se ve de dónde y cuándo se descargó."
    )
    docs = pd.DataFrame(fetch("/documentos", limit=500))
    if docs.empty:
        st.info("Sin documentos.")
        return
    c1, c2 = st.columns(2)
    c1.metric("PDFs", len(docs))
    c2.metric("Fuentes", docs["fuente"].nunique())
    docs["descargado_en"] = pd.to_datetime(docs["descargado_en"], errors="coerce")
    docs["clase_etiqueta"] = docs["clase_etiqueta"].fillna("—")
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
            "url_pagina": st.column_config.LinkColumn("Ficha", display_text="ficha"),
            "url_pdf": st.column_config.LinkColumn("PDF original", display_text="pdf"),
            "descargado_en": st.column_config.DatetimeColumn(
                "Descargado", format="DD/MM/YYYY HH:mm"
            ),
            "tamano_bytes": st.column_config.NumberColumn("Bytes"),
        },
    )


PAGES = {
    "📈 Resumen": page_resumen,
    "🔎 Explorador": page_explorador,
    "⚖️ Comparador": page_comparador,
    "🧾 Trazabilidad": page_trazabilidad,
}


def main() -> None:
    st.sidebar.title("📊 KID de fondos")
    st.sidebar.caption(
        "Del KID al dashboard: datos de documentos de datos fundamentales extraídos con IA (Amazon Bedrock)."
    )
    choice = st.sidebar.radio("Sección", list(PAGES), label_visibility="collapsed")
    try:
        api = get_api()
    except ApiError as exc:
        st.error(str(exc))
        return
    st.sidebar.divider()
    if st.sidebar.button("Refrescar datos", width="stretch"):
        st.cache_data.clear()
    st.sidebar.caption(
        f"Datos servidos por la [API]({api.base_url.rstrip('/')}/docs) · "
        "fuentes: Bestinver, Azvalor y Cobas AM."
    )
    try:
        PAGES[choice]()
    except ApiError as exc:
        st.error(f"No se pudo obtener la información: {exc}")
        st.caption(
            "Si la base de datos estaba en pausa, espera unos segundos y pulsa «Refrescar datos»."
        )


main()
