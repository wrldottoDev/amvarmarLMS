"""El reporte en PDF: para mandar o imprimir, con la cara de AMVARMAR.

Hoja horizontal (las cargas tienen muchas columnas), encabezado con logo en
cada página, numeración "Página X de Y" y la tabla repitiendo sus títulos
cuando cambia de página.
"""

from datetime import date
from decimal import Decimal
from html import escape as _escape_html
from io import BytesIO
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    KeepTogether,
    LongTable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.flowables import Flowable

from app.modules.reportes.armado import GrupoReporte, Reporte
from app.modules.reportes.columnas import ColumnaReporte, Valor

LOGO = Path(__file__).parent / "recursos" / "amvarmar-isotipo.png"

MAR = colors.HexColor("#053D4E")
MAR_TENUE = colors.HexColor("#E7EEF1")
CEBRA = colors.HexColor("#F6F8FA")
BORDE = colors.HexColor("#D5DCE1")
TEXTO = colors.HexColor("#32363B")
TEXTO_SECUNDARIO = colors.HexColor("#5F6B76")
PELIGRO = colors.HexColor("#B42318")

PAGINA = landscape(letter)
MARGEN = 14 * mm
ALTO_ENCABEZADO = 20 * mm

_RELLENO_CELDA = 4  # puntos a cada lado
_TOPE_PALABRA = 38 * mm
# Con muchas columnas la letra se achica antes de partir números a la mitad.
_TAMANOS_LETRA = (7.5, 7.0, 6.5, 6.0)
_SECCION = ParagraphStyle(
    "seccion", fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=MAR, spaceAfter=6
)
_SUBSECCION = ParagraphStyle(
    "subseccion", fontName="Helvetica-Bold", fontSize=10, leading=13, textColor=MAR, spaceAfter=4
)
_ETIQUETA = ParagraphStyle(
    "etiqueta", fontName="Helvetica", fontSize=9, leading=12, textColor=TEXTO_SECUNDARIO
)
_DATO = ParagraphStyle("dato", fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=TEXTO)
_AVISO = ParagraphStyle("aviso", parent=_DATO, textColor=PELIGRO)


def escape(texto: str) -> str:
    """Los párrafos de reportlab interpretan `<b>` y `&`: el texto de una
    carga (lo escribe un cliente) se escapa para que no se lea como marcado."""
    return _escape_html(texto, quote=False)


def _texto(columna: ColumnaReporte, contenido: Valor) -> str:
    if contenido is None or contenido == "":
        return "—"
    if isinstance(contenido, date):
        return contenido.strftime("%d/%m/%Y")
    if columna.tipo == "decimal" and isinstance(contenido, int | Decimal):
        return f"{contenido:,.2f}"
    if columna.tipo == "entero" and isinstance(contenido, int | Decimal):
        return f"{contenido:,}"
    return str(contenido)


def _es_numero(columna: ColumnaReporte) -> bool:
    return columna.tipo in ("entero", "decimal")


class _CanvasNumerado(Canvas):
    """Dos pasadas: la numeración "de Y" necesita saber cuántas páginas hay."""

    def __init__(self, *args: Any, reporte: Reporte, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._reporte = reporte
        self._paginas: list[dict[str, Any]] = []

    def showPage(self) -> None:  # noqa: N802 -- nombre de la API de reportlab
        self._paginas.append(dict(self.__dict__))
        self._startPage()  # type: ignore[attr-defined]  # interno de reportlab, sin stub

    def save(self) -> None:
        total = len(self._paginas)
        for estado in self._paginas:
            self.__dict__.update(estado)
            self._decorar(total)
            super().showPage()
        super().save()

    def _decorar(self, total: int) -> None:
        ancho, alto = PAGINA
        tope = alto - MARGEN
        if LOGO.exists():
            self.drawImage(
                str(LOGO), MARGEN, tope - 12 * mm, width=8.3 * mm, height=12 * mm, mask="auto"
            )
        self.setFillColor(MAR)
        self.setFont("Helvetica-Bold", 14)
        self.drawString(MARGEN + 12 * mm, tope - 5.5 * mm, self._reporte.titulo)
        self.setFillColor(TEXTO_SECUNDARIO)
        self.setFont("Helvetica", 8.5)
        self.drawString(MARGEN + 12 * mm, tope - 10.5 * mm, "AMVARMAR · Reporte de cargas")
        self.drawRightString(
            ancho - MARGEN,
            tope - 5.5 * mm,
            f"Generado el {self._reporte.generado_en.strftime('%d/%m/%Y %H:%M')}",
        )
        self.drawRightString(ancho - MARGEN, tope - 10.5 * mm, self._reporte.generado_por)
        self.setStrokeColor(MAR)
        self.setLineWidth(1.2)
        self.line(MARGEN, tope - 14 * mm, ancho - MARGEN, tope - 14 * mm)

        self.setStrokeColor(BORDE)
        self.setLineWidth(0.5)
        self.line(MARGEN, MARGEN - 2 * mm, ancho - MARGEN, MARGEN - 2 * mm)
        self.setFont("Helvetica", 8)
        self.drawString(MARGEN, MARGEN - 6 * mm, "AMVARMAR · Documento generado desde el LMS")
        self.drawRightString(
            ancho - MARGEN, MARGEN - 6 * mm, f"Página {self.getPageNumber()} de {total}"
        )


def _tabla_de_pares(pares: list[tuple[str, str]], ancho: float) -> Table:
    filas = [[Paragraph(escape(e), _ETIQUETA), Paragraph(escape(v), _DATO)] for e, v in pares]
    tabla = Table(filas, colWidths=[ancho * 0.38, ancho * 0.62], hAlign="LEFT")
    tabla.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, -1), 0.5, BORDE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tabla


def _resumen(reporte: Reporte, ancho_util: float) -> list[Flowable]:
    """Detalle y estados lado a lado (los dos son cortos: los criterios se
    acotan y los estados son doce como mucho); las empresas abajo, en su
    propia tabla. Una fila de tabla no se parte entre páginas: con cuarenta
    empresas dentro de la misma celda, el PDF no se podía armar."""
    ancho_bloque = (ancho_util - 10 * mm) / 2
    detalle = [
        Paragraph("Detalle del reporte", _SUBSECCION),
        _tabla_de_pares(
            [*reporte.criterios, ("Total de cargas", f"{reporte.total:,}")], ancho_bloque
        ),
    ]
    estados: list[Flowable] = []
    if reporte.por_estado:
        estados = [
            Paragraph("Cargas por estado", _SUBSECCION),
            _tabla_de_pares([(e, f"{n:,}") for e, n in reporte.por_estado], ancho_bloque),
        ]

    lado_a_lado = Table(
        [[detalle, estados]], colWidths=[ancho_bloque + 10 * mm, ancho_bloque], hAlign="LEFT"
    )
    lado_a_lado.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    bloques: list[Flowable] = [lado_a_lado]
    if reporte.por_empresa:
        bloques += [
            Spacer(1, 6 * mm),
            Paragraph("Cargas por empresa", _SUBSECCION),
            _tabla_de_pares([(e, f"{n:,}") for e, n in reporte.por_empresa], ancho_bloque),
        ]
    if reporte.truncado:
        bloques += [
            Spacer(1, 4 * mm),
            Paragraph(
                "El reporte llegó al máximo de filas: acote los filtros para verlo completo.",
                _AVISO,
            ),
        ]
    return bloques


def _minimo(columna: ColumnaReporte, textos: list[str], letra: float) -> float:
    """Lo que la columna necesita para no partir lo que no se debe partir:
    cada palabra del título, el valor entero en números y fechas, y la palabra
    más larga en los textos («EXTREME», «1Z9012378464», «PO-4471»)."""
    palabras = columna.etiqueta.split() or [""]
    necesario = max(stringWidth(p, "Helvetica-Bold", letra) for p in palabras)
    # El identificador es como un número: «WR 3809» partido en dos ya no se lee.
    if columna.tipo != "texto" or columna.clave == "identificador":
        necesario = max(necesario, *(stringWidth(t, "Helvetica-Bold", letra) for t in textos))
    else:
        mas_larga = max(
            (stringWidth(w, "Helvetica", letra) for t in textos for w in t.split()), default=0
        )
        # Un texto sin espacios larguísimo se parte; no se come la tabla.
        necesario = max(necesario, min(mas_larga, _TOPE_PALABRA))
    return necesario + 2 * _RELLENO_CELDA + 1


def _anchos(
    columnas: list[ColumnaReporte], textos: list[list[str]], ancho_util: float
) -> tuple[list[float], float]:
    """Anchos de columna y tamaño de letra.

    Primero el mínimo de cada columna; lo que sobra se reparte entre las de
    texto según su peso (un proveedor necesita más que un BL). Si ni los
    mínimos caben, se prueba con letra más chica.
    """
    for letra in _TAMANOS_LETRA:
        minimos = [_minimo(c, [f[i] for f in textos], letra) for i, c in enumerate(columnas)]
        sobra = ancho_util - sum(minimos)
        if sobra >= 0:
            break
    if sobra < 0:
        # ponytail: ni con la letra más chica entra todo; se escala y algún
        # número se parte. Con 19 columnas en carta horizontal no pasa.
        return [m * ancho_util / sum(minimos) for m in minimos], letra
    pesos = [c.ancho if c.tipo == "texto" else 0 for c in columnas]
    total_pesos = sum(pesos) or 1
    return [m + sobra * p / total_pesos for m, p in zip(minimos, pesos, strict=True)], letra


def _estilos(letra: float) -> dict[str, ParagraphStyle]:
    celda = ParagraphStyle(
        "celda", fontName="Helvetica", fontSize=letra, leading=letra + 1.6, textColor=TEXTO
    )
    titulo = ParagraphStyle(
        "titulo_columna", parent=celda, fontName="Helvetica-Bold", textColor=colors.white
    )
    return {
        "texto": celda,
        "numero": ParagraphStyle("numero", parent=celda, alignment=2),
        "titulo": titulo,
        "titulo_numero": ParagraphStyle("titulo_numero", parent=titulo, alignment=2),
    }


def _tabla_de_grupo(reporte: Reporte, grupo: GrupoReporte, ancho_util: float) -> LongTable:
    columnas = reporte.columnas
    textos = [[_texto(c, v) for c, v in zip(columnas, fila, strict=True)] for fila in grupo.filas]
    totales = [
        "Total"
        if i == 0
        else (_texto(c, grupo.totales[c.clave]) if c.clave in grupo.totales else "")
        for i, c in enumerate(columnas)
    ]
    anchos, letra = _anchos(columnas, [*textos, totales], ancho_util)
    estilos = _estilos(letra)

    def estilo(columna: ColumnaReporte, titulo: bool = False) -> ParagraphStyle:
        numero = _es_numero(columna)
        if titulo:
            return estilos["titulo_numero" if numero else "titulo"]
        return estilos["numero" if numero else "texto"]

    encabezado = [Paragraph(escape(c.etiqueta), estilo(c, titulo=True)) for c in columnas]
    cuerpo = [
        [Paragraph(escape(t), estilo(c)) for c, t in zip(columnas, fila, strict=True)]
        for fila in textos
    ]
    total = [
        Paragraph(f"<b>{escape(t)}</b>" if t else "", estilo(c))
        for c, t in zip(columnas, totales, strict=True)
    ]

    tabla = LongTable([encabezado, *cuerpo, total], colWidths=anchos, repeatRows=1)
    reglas: list[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), MAR),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LEFTPADDING", (0, 0), (-1, -1), _RELLENO_CELDA),
        ("RIGHTPADDING", (0, 0), (-1, -1), _RELLENO_CELDA),
        ("LINEBELOW", (0, 1), (-1, -2), 0.4, BORDE),
        ("BACKGROUND", (0, -1), (-1, -1), MAR_TENUE),
        ("LINEABOVE", (0, -1), (-1, -1), 1.2, MAR),
    ]
    reglas += [("BACKGROUND", (0, i), (-1, i), CEBRA) for i in range(2, len(cuerpo) + 1, 2)]
    tabla.setStyle(TableStyle(reglas))
    return tabla


def generar_pdf(reporte: Reporte) -> bytes:
    salida = BytesIO()
    ancho, _alto = PAGINA
    ancho_util = ancho - 2 * MARGEN
    documento = SimpleDocTemplate(
        salida,
        pagesize=PAGINA,
        leftMargin=MARGEN,
        rightMargin=MARGEN,
        topMargin=MARGEN + ALTO_ENCABEZADO,
        bottomMargin=MARGEN + 2 * mm,
        title=reporte.titulo,
        author="AMVARMAR",
        creator="AMVARMAR LMS",
    )

    historia: list[Flowable] = _resumen(reporte, ancho_util)
    varios = len(reporte.grupos) > 1
    for indice, grupo in enumerate(reporte.grupos):
        if varios or indice == 0:
            # Cada empresa arranca en su página: se puede separar y mandar sola.
            historia.append(PageBreak() if varios else Spacer(1, 8 * mm))
        cantidad = f"{len(grupo.filas):,} carga{'s' if len(grupo.filas) != 1 else ''}"
        titulo = grupo.nombre if varios else "Detalle de cargas"
        historia.append(KeepTogether([Paragraph(f"{escape(titulo)} · {cantidad}", _SECCION)]))
        if grupo.filas:
            historia.append(_tabla_de_grupo(reporte, grupo, ancho_util))
        else:
            historia.append(Paragraph("Sin cargas para estos filtros.", _ETIQUETA))

    documento.build(
        historia,
        canvasmaker=lambda *a, **k: _CanvasNumerado(*a, reporte=reporte, **k),
    )
    return salida.getvalue()
