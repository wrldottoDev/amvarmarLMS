"""El reporte en Excel (.xlsx).

Pensado para trabajarlo, no solo para mirarlo: encabezado fijo, filtro
automático, números y fechas como números y fechas (se pueden ordenar y sumar),
y totales con SUBTOTAL, que se recalculan solos al filtrar.
"""

import re
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.worksheet.worksheet import Worksheet

from app.modules.reportes.armado import GrupoReporte, Reporte

LOGO = Path(__file__).parent / "recursos" / "amvarmar-isotipo.png"

# Los colores de la marca (frontend `globals.css`: --mar, --mar-tenue, --borde).
MAR = "053D4E"
MAR_TENUE = "E7EEF1"
CEBRA = "F6F8FA"
BORDE = "D5DCE1"
TEXTO_SECUNDARIO = "5F6B76"

_FUENTE = "Calibri"
_LINEA = Side(style="thin", color=BORDE)
_BORDE_CELDA = Border(bottom=_LINEA)
_FORMATOS = {"entero": "#,##0", "decimal": "#,##0.00", "fecha": "DD/MM/YYYY"}

_FILA_ENCABEZADO = 4
# Lo que se escribe en una celda: los valores del reporte y textos propios.
Contenido = str | int | Decimal | date | None
_INVALIDOS_HOJA = re.compile(r"[\[\]:*?/\\]")
# Excel reserva "History" y "repara" el libro si una hoja se llama así.
_RESERVADOS_HOJA = {"history"}


def _celda(hoja: Worksheet, fila: int, columna: int, contenido: Contenido = None) -> Cell:
    """Toda celda pasa por acá. Un texto que empieza con `=` se guarda como
    texto, no como fórmula: el proveedor o la factura los escribe gente, y un
    `=HYPERLINK(...)` en un reporte de varias empresas podría mandar filas
    ajenas afuera al abrirlo. Y sin caracteres de control, que Excel rechaza."""
    if isinstance(contenido, str):
        contenido = ILLEGAL_CHARACTERS_RE.sub("", contenido)
    celda = hoja.cell(fila, columna, contenido)
    if isinstance(contenido, str) and contenido.startswith("="):
        celda.data_type = "s"
    return celda


def nombre_de_hoja(nombre: str, usados: set[str]) -> str:
    """Excel limita el nombre a 31 caracteres, sin `[]:*?/\\`, sin comillas
    simples en los bordes y sin repetir."""
    base = _INVALIDOS_HOJA.sub(" ", nombre).strip().strip("'").strip()[:31] or "Hoja"
    candidato, numero = base, 2
    while candidato.casefold() in {u.casefold() for u in usados} | _RESERVADOS_HOJA:
        sufijo = f" ({numero})"
        candidato = base[: 31 - len(sufijo)] + sufijo
        numero += 1
    usados.add(candidato)
    return candidato


def _ancho(hoja: Worksheet, columna: int, caracteres: int) -> None:
    hoja.column_dimensions[get_column_letter(columna)].width = caracteres


def _portada(hoja: Worksheet, reporte: Reporte) -> None:
    hoja.sheet_view.showGridLines = False
    _ancho(hoja, 1, 3)
    _ancho(hoja, 2, 30)
    _ancho(hoja, 3, 44)

    if LOGO.exists():
        logo = Image(str(LOGO))
        logo.height, logo.width = 70, 48
        hoja.add_image(logo, "B2")
    hoja.row_dimensions[2].height = 28

    _celda(hoja, 2, 3, reporte.titulo).font = Font(name=_FUENTE, size=18, bold=True, color=MAR)
    _celda(hoja, 3, 3, "AMVARMAR · Reporte de cargas").font = Font(
        name=_FUENTE, size=11, color=TEXTO_SECUNDARIO
    )

    fila = 7
    datos = [
        ("Generado", reporte.generado_en.strftime("%d/%m/%Y %H:%M")),
        ("Generado por", reporte.generado_por),
        *reporte.criterios,
        ("Total de cargas", f"{reporte.total:,}"),
    ]
    fila = _tabla_portada(hoja, fila, "Detalle del reporte", datos)

    if reporte.truncado:
        _celda(
            hoja,
            fila,
            2,
            "El reporte llegó al máximo de filas: acote los filtros para verlo completo.",
        ).font = Font(name=_FUENTE, bold=True, color="B42318")
        fila += 2

    if reporte.por_estado:
        fila = _tabla_portada(
            hoja, fila, "Cargas por estado", [(e, f"{n:,}") for e, n in reporte.por_estado]
        )
    if reporte.por_empresa:
        _tabla_portada(
            hoja, fila, "Cargas por empresa", [(e, f"{n:,}") for e, n in reporte.por_empresa]
        )


def _tabla_portada(hoja: Worksheet, fila: int, titulo: str, pares: list[tuple[str, str]]) -> int:
    _celda(hoja, fila, 2, titulo).font = Font(name=_FUENTE, size=12, bold=True, color=MAR)
    fila += 1
    for etiqueta, contenido in pares:
        celda_etiqueta = _celda(hoja, fila, 2, etiqueta)
        celda_etiqueta.font = Font(name=_FUENTE, color=TEXTO_SECUNDARIO)
        celda_valor = _celda(hoja, fila, 3, contenido)
        celda_valor.font = Font(name=_FUENTE, bold=True)
        celda_valor.alignment = Alignment(wrap_text=True, vertical="top")
        for celda in (celda_etiqueta, celda_valor):
            celda.border = _BORDE_CELDA
        fila += 1
    return fila + 1


def _hoja_de_grupo(hoja: Worksheet, reporte: Reporte, grupo: GrupoReporte) -> None:
    columnas = reporte.columnas
    ultima = get_column_letter(len(columnas))

    titulo = reporte.titulo if grupo.nombre == "Cargas" else f"{reporte.titulo} · {grupo.nombre}"
    _celda(hoja, 1, 1, titulo).font = Font(name=_FUENTE, size=14, bold=True, color=MAR)
    subtitulo = (
        f"{len(grupo.filas):,} cargas · generado el "
        f"{reporte.generado_en.strftime('%d/%m/%Y %H:%M')} por {reporte.generado_por}"
    )
    _celda(hoja, 2, 1, subtitulo).font = Font(name=_FUENTE, size=10, color=TEXTO_SECUNDARIO)

    for indice, columna in enumerate(columnas, start=1):
        celda = _celda(hoja, _FILA_ENCABEZADO, indice, columna.etiqueta)
        celda.font = Font(name=_FUENTE, bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor=MAR)
        celda.alignment = Alignment(
            horizontal="right" if columna.tipo in ("entero", "decimal") else "left",
            vertical="center",
        )
        _ancho(hoja, indice, columna.ancho + 2)
    hoja.row_dimensions[_FILA_ENCABEZADO].height = 22

    primera_dato = _FILA_ENCABEZADO + 1
    for desplazamiento, valores in enumerate(grupo.filas):
        numero_fila = primera_dato + desplazamiento
        cebra = PatternFill("solid", fgColor=CEBRA) if desplazamiento % 2 else None
        for indice, (columna, contenido) in enumerate(zip(columnas, valores, strict=True), start=1):
            celda = _celda(hoja, numero_fila, indice, contenido)
            celda.font = Font(name=_FUENTE, size=10)
            celda.border = _BORDE_CELDA
            if columna.tipo in _FORMATOS:
                celda.number_format = _FORMATOS[columna.tipo]
            if cebra:
                celda.fill = cebra

    if not grupo.filas:
        _celda(hoja, primera_dato, 1, "Sin cargas para estos filtros.").font = Font(
            name=_FUENTE, italic=True, color=TEXTO_SECUNDARIO
        )
        return

    ultima_dato = primera_dato + len(grupo.filas) - 1
    fila_total = ultima_dato + 1
    for indice, columna in enumerate(columnas, start=1):
        letra = get_column_letter(indice)
        contenido = (
            "Total"
            if indice == 1
            # 109 = SUMA que ignora las filas ocultas por el filtro.
            else f"=SUBTOTAL(109,{letra}{primera_dato}:{letra}{ultima_dato})"
            if columna.sumable
            else None
        )
        total = _celda(hoja, fila_total, indice, contenido)
        if columna.sumable:
            total.number_format = _FORMATOS[columna.tipo]
        total.font = Font(name=_FUENTE, bold=True, color=MAR)
        total.fill = PatternFill("solid", fgColor=MAR_TENUE)
        total.border = Border(top=Side(style="medium", color=MAR))

    hoja.freeze_panes = f"B{primera_dato}"
    hoja.auto_filter.ref = f"A{_FILA_ENCABEZADO}:{ultima}{ultima_dato}"

    # Impreso: horizontal, a lo ancho de la hoja y con el encabezado en cada página.
    hoja.page_setup.orientation = "landscape"
    hoja.page_setup.fitToWidth = 1
    hoja.page_setup.fitToHeight = 0
    hoja.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    hoja.print_title_rows = f"{_FILA_ENCABEZADO}:{_FILA_ENCABEZADO}"


def generar_xlsx(reporte: Reporte) -> bytes:
    libro = Workbook()
    portada = libro.worksheets[0]
    portada.title = "Resumen"
    _portada(portada, reporte)

    usados = {"Resumen"}
    for grupo in reporte.grupos:
        _hoja_de_grupo(libro.create_sheet(nombre_de_hoja(grupo.nombre, usados)), reporte, grupo)

    libro.properties.creator = "AMVARMAR LMS"
    libro.properties.title = reporte.titulo
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()
