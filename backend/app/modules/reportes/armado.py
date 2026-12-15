"""De filas del listado a un reporte listo para dibujar.

Separado de Excel y PDF a propósito: qué dice el reporte (grupos, totales,
conteos) se decide una vez y los dos formatos solo lo dibujan. Así un Excel y
un PDF del mismo pedido nunca cuentan distinto.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.modules.reportes.columnas import ColumnaReporte, Valor, columnas_del_reporte, valor
from app.modules.reportes.especificacion import (
    ALCANCES,
    ZONA_OPERACION,
    Alcance,
    EspecificacionReporte,
    FechaPor,
)
from app.modules.shipments.catalog import ESTADOS


@dataclass(frozen=True)
class GrupoReporte:
    nombre: str
    filas: list[list[Valor]]
    totales: dict[str, int | Decimal]


@dataclass(frozen=True)
class Reporte:
    titulo: str
    # Pares (etiqueta, valor) que explican qué se filtró: van en la portada.
    criterios: list[tuple[str, str]]
    generado_por: str
    generado_en: datetime
    columnas: list[ColumnaReporte]
    grupos: list[GrupoReporte]
    por_estado: list[tuple[str, int]]
    total: int
    # El tope de filas cortó el resultado: se avisa en el archivo, no se calla.
    truncado: bool = False
    # Solo con más de un grupo tiene sentido un cuadro por empresa.
    por_empresa: list[tuple[str, int]] | None = None


def _totales(
    columnas: Sequence[ColumnaReporte], filas: list[list[Valor]]
) -> dict[str, int | Decimal]:
    totales: dict[str, int | Decimal] = {}
    for indice, columna in enumerate(columnas):
        if not columna.sumable:
            continue
        numeros = [f[indice] for f in filas if isinstance(f[indice], int | Decimal)]
        totales[columna.clave] = sum(numeros, Decimal(0) if columna.tipo == "decimal" else 0)  # type: ignore[arg-type]
    return totales


_FIJAS = {"identificador", "estado"}
_EMPRESAS_EN_CRITERIOS = 8


def _sin_columnas_vacias(
    columnas: list[ColumnaReporte], filas: Sequence[Any], *, es_cliente: bool
) -> list[ColumnaReporte]:
    """Con «todas las columnas», las que no tienen ni un dato son ruido: una
    columna de BL llena de rayas en un inventario de Miami no dice nada. Si la
    persona eligió las columnas, se respetan aunque estén vacías."""
    return [
        c
        for c in columnas
        if c.clave in _FIJAS
        or any(valor(c, f, es_cliente=es_cliente) not in (None, "") for f in filas)
    ]


def _fecha_texto(valor: date) -> str:
    return valor.strftime("%d/%m/%Y")


def _criterios(
    spec: EspecificacionReporte, nombres_empresas: Sequence[str]
) -> list[tuple[str, str]]:
    criterios = [("Contenido", ALCANCES[spec.alcance].etiqueta)]
    if nombres_empresas:
        # Una lista de 200 nombres no se lee y en el PDF no cabe en una celda.
        nombres = ", ".join(nombres_empresas[:_EMPRESAS_EN_CRITERIOS])
        resto = len(nombres_empresas) - _EMPRESAS_EN_CRITERIOS
        criterios.append(("Empresas", f"{nombres} y {resto} más" if resto > 0 else nombres))
    if spec.alcance is Alcance.SELECCION:
        criterios.append(("Cargas elegidas", str(len(spec.shipment_ids))))
    if spec.desde or spec.hasta:
        desde = _fecha_texto(spec.desde) if spec.desde else "el inicio"
        hasta = _fecha_texto(spec.hasta) if spec.hasta else "hoy"
        etiqueta = "Despachadas" if spec.fecha_por is FechaPor.DESPACHO else "Creadas"
        criterios.append((etiqueta, f"desde {desde} hasta {hasta}"))
    return criterios


def armar(
    filas: Sequence[Any],
    spec: EspecificacionReporte,
    *,
    es_cliente: bool,
    generado_por: str,
    ahora: datetime,
    nombres_empresas: Sequence[str] = (),
    truncado: bool = False,
) -> Reporte:
    columnas = columnas_del_reporte(
        spec.columnas, es_cliente=es_cliente, agrupar_por_empresa=spec.agrupar_por_empresa
    )
    if spec.columnas is None:
        columnas = _sin_columnas_vacias(columnas, filas, es_cliente=es_cliente)

    def a_valores(fila: Any) -> list[Valor]:
        return [valor(c, fila, es_cliente=es_cliente) for c in columnas]

    if spec.agrupar_por_empresa:
        por_nombre: dict[str, list[Any]] = {}
        for fila in filas:
            por_nombre.setdefault(fila.company_name, []).append(fila)
        bloques = sorted(por_nombre.items(), key=lambda par: par[0].casefold())
    else:
        bloques = [("Cargas", list(filas))]

    grupos = []
    for nombre, del_grupo in bloques:
        valores = [a_valores(f) for f in del_grupo]
        grupos.append(GrupoReporte(nombre, valores, _totales(columnas, valores)))

    # En el orden del recorrido de la carga, no alfabético ni por cantidad.
    conteo = Counter(f.current_status_code for f in filas)
    por_estado = [
        (definicion.label, conteo[codigo])
        for codigo, definicion in sorted(ESTADOS.items(), key=lambda par: par[1].sort_order)
        if conteo[codigo]
    ]

    por_empresa = None
    if not es_cliente:
        empresas = Counter(f.company_name for f in filas)
        if len(empresas) > 1:
            por_empresa = sorted(empresas.items(), key=lambda par: par[0].casefold())

    return Reporte(
        titulo=spec.titulo or ALCANCES[spec.alcance].etiqueta,
        criterios=_criterios(spec, nombres_empresas),
        generado_por=generado_por,
        generado_en=ahora.astimezone(ZONA_OPERACION),
        columnas=columnas,
        grupos=grupos,
        por_estado=por_estado,
        total=len(filas),
        truncado=truncado,
        por_empresa=por_empresa,
    )
