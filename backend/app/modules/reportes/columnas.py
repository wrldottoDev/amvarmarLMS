"""Columnas de un reporte: las mismas del listado en pantalla.

El catálogo es `users.columnas.COLUMNAS_CARGAS`, el que también ordena la tabla
de cada persona. Un reporte agrega dos cosas que en pantalla no hacen falta:
el peso se parte en kg y lb (una celda con "10 kg · 23 lb" no se puede sumar),
y cada columna sabe de qué tipo es, para que Excel la trate como número o
fecha y no como texto.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from app.modules.reportes.especificacion import ZONA_OPERACION
from app.modules.shipments.catalog import ESTADOS
from app.modules.users import columnas as catalogo

Valor = str | int | Decimal | date | None
Tipo = Literal["texto", "entero", "decimal", "fecha"]

# Lo mismo que el listado le oculta a un cliente (frontend `ocultasCliente`):
# datos operativos internos, y la empresa porque ve una sola.
_SOLO_PERSONAL = {"empresa", "tracking", "carrier", "po", "container"}


@dataclass(frozen=True)
class ColumnaReporte:
    clave: str
    etiqueta: str
    tipo: Tipo
    # Ancho relativo: Excel lo usa en caracteres, el PDF lo reparte en la hoja.
    ancho: int
    sumable: bool = False


def identificador(fila: Any) -> str:
    """Igual que `identificadorCarga` del frontend: lo que la gente reconoce."""
    if fila.wr:
        return f"WR {fila.wr}"
    if fila.bl:
        return f"BL {fila.bl}"
    if fila.factura:
        return f"Factura {fila.factura}"
    return str(fila.shipment_number)


def _fecha(valor: datetime | None) -> date | None:
    return valor.astimezone(ZONA_OPERACION).date() if valor else None


def _estado(fila: Any) -> str:
    definicion = ESTADOS.get(fila.current_status_code)
    return definicion.label if definicion else str(fila.current_status_code)


# clave del catálogo -> columnas del reporte (el peso se parte en dos).
_DEFINICIONES: dict[str, list[ColumnaReporte]] = {
    "identificador": [ColumnaReporte("identificador", "WR / BL", "texto", 18)],
    "empresa": [ColumnaReporte("empresa", "Empresa", "texto", 26)],
    "invoice": [ColumnaReporte("invoice", "Factura", "texto", 18)],
    "bl": [ColumnaReporte("bl", "BL", "texto", 16)],
    "amvar": [ColumnaReporte("amvar", "Número AMVAR", "texto", 14)],
    "tipo_carga": [ColumnaReporte("tipo_carga", "Tipo", "texto", 7)],
    "estado": [ColumnaReporte("estado", "Estado", "texto", 18)],
    "shipper": [ColumnaReporte("shipper", "Proveedor", "texto", 22)],
    "carrier": [ColumnaReporte("carrier", "Carrier", "texto", 16)],
    "foots_cft": [ColumnaReporte("foots_cft", "CFTS", "decimal", 9, sumable=True)],
    "tracking": [ColumnaReporte("tracking", "Tracking", "texto", 20)],
    "po": [ColumnaReporte("po", "PO", "texto", 12)],
    "container": [ColumnaReporte("container", "Contenedor", "texto", 14)],
    "peso": [
        ColumnaReporte("peso_kg", "Peso (kg)", "decimal", 10, sumable=True),
        ColumnaReporte("peso_lb", "Peso (lb)", "decimal", 10, sumable=True),
    ],
    "peso_volumetrico": [
        ColumnaReporte("peso_volumetrico", "Peso vol. (kg)", "decimal", 12, sumable=True)
    ],
    "bultos": [ColumnaReporte("bultos", "Bultos", "entero", 8, sumable=True)],
    "pendientes": [ColumnaReporte("pendientes", "Pendientes", "entero", 10)],
    "fecha": [ColumnaReporte("fecha", "Fecha", "fecha", 11)],
    "eta": [ColumnaReporte("eta", "ETA", "fecha", 11)],
}

# Cómo se saca cada valor de una fila de `listar_shipments`.
_VALORES: dict[str, Callable[[Any, bool], Valor]] = {
    "identificador": lambda f, _c: identificador(f),
    "empresa": lambda f, _c: f.company_name,
    "invoice": lambda f, _c: f.factura,
    "bl": lambda f, _c: f.bl,
    "amvar": lambda f, _c: f.amvar,
    "tipo_carga": lambda f, _c: f.load_type,
    "estado": lambda f, _c: _estado(f),
    "shipper": lambda f, _c: f.shipper,
    "carrier": lambda f, _c: f.carrier,
    "foots_cft": lambda f, _c: f.foots_cft,
    "tracking": lambda f, _c: f.tracking,
    "po": lambda f, _c: f.po,
    "container": lambda f, _c: f.contenedor,
    "peso_kg": lambda f, _c: f.weight_kg,
    "peso_lb": lambda f, _c: f.weight_lb,
    "peso_volumetrico": lambda f, _c: f.volumetric_weight_kg,
    "bultos": lambda f, _c: f.package_count,
    # El cliente ve lo que le toca a él; el personal, todo lo abierto.
    "pendientes": lambda f, es_cliente: (
        f.requisitos_del_cliente if es_cliente else f.requisitos_abiertos
    ),
    "fecha": lambda f, _c: _fecha(f.created_at),
    "eta": lambda f, _c: _fecha(f.estimated_arrival_at),
}


def columnas_del_reporte(
    pedidas: list[str] | None, *, es_cliente: bool, agrupar_por_empresa: bool = False
) -> list[ColumnaReporte]:
    """Las columnas en el orden pedido, sin las que la persona no puede ver.

    Las fijas (identificador y estado) se reponen como en el listado: un
    reporte sin saber qué carga es cada fila no sirve.
    """
    claves = catalogo.normalizar(
        "shipments", pedidas if pedidas is not None else catalogo.por_defecto("shipments")
    )
    if es_cliente:
        claves = [c for c in claves if c not in _SOLO_PERSONAL]
    if agrupar_por_empresa:
        # Cada hoja ya es de una empresa: la columna repetiría su nombre.
        claves = [c for c in claves if c != "empresa"]
    # En pantalla el identificador se puede arrastrar a cualquier lugar; en un
    # reporte va primero: la fila de totales y el panel fijo de Excel lo
    # suponen, y es lo que se busca con la vista al leer.
    claves = ["identificador", *(c for c in claves if c != "identificador")]
    return [columna for clave in claves for columna in _DEFINICIONES.get(clave, [])]


# Tabulador vertical, NUL y demás controles: Excel rechaza el archivo entero
# por uno solo, y vienen de datos migrados o pegados.
_CONTROLES = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def valor(columna: ColumnaReporte, fila: Any, *, es_cliente: bool) -> Valor:
    crudo = _VALORES[columna.clave](fila, es_cliente)
    return _CONTROLES.sub("", crudo) if isinstance(crudo, str) else crudo
