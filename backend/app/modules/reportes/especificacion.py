"""Qué se pide en un reporte de cargas.

Un reporte es el mismo listado de cargas que se ve en pantalla, con el mismo
alcance por empresa, puesto en un archivo. Por eso la especificación se traduce
a `FiltrosListado` y los datos salen de `listar_shipments`: dos caminos hacia
las mismas cargas solo pueden divergir con el tiempo.

Los alcances son las secciones que la gente ya conoce (las pestañas de Miami y
de Tránsito) más «todo lo no completado», «todas» y una selección puntual. AMVI
elige entre estos mismos valores: un registro cerrado, no estados sueltos que
el modelo pueda inventar.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Literal, Self
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.shipments.catalog import ESTADOS
from app.modules.shipments.models import ShipmentStatus as S
from app.modules.shipments.queries import FiltrosListado

# Un reporte más grande no se lee: se acota con filtros. Es también el tope de
# memoria de una petición que arma el archivo entero de una vez.
LIMITE_FILAS = 5000

# "Del 1 al 8 de diciembre" se cuenta en Costa Rica, no en UTC: una carga
# creada el 8 a las 20:00 hora local es del 8, aunque en UTC ya sea el 9.
ZONA_OPERACION = ZoneInfo("America/Costa_Rica")


class Alcance(StrEnum):
    INVENTARIO_MIAMI = "inventario_miami"
    EN_DESPACHO = "en_despacho"
    DESPACHOS_COMPLETADOS = "despachos_completados"
    MIAMI_TODAS = "miami_todas"
    TRANSITO_EN_CAMINO = "transito_en_camino"
    TRANSITO_COMPLETADO = "transito_completado"
    NO_COMPLETADAS = "no_completadas"
    TODAS = "todas"
    SELECCION = "seleccion"


class Formato(StrEnum):
    XLSX = "xlsx"
    PDF = "pdf"


class FechaPor(StrEnum):
    CREACION = "creacion"
    DESPACHO = "despacho"


_COLUMNA_FECHA: dict[FechaPor, Literal["created_at", "dispatched_at"]] = {
    FechaPor.CREACION: "created_at",
    FechaPor.DESPACHO: "dispatched_at",
}


@dataclass(frozen=True)
class DefinicionAlcance:
    etiqueta: str
    descripcion: str
    origen: Literal["MIAMI", "TRANSIT"] | None
    estados: tuple[str, ...] | None
    # Lo completado se archiva (ADR-0007); un reporte de completados que lo
    # dejara afuera mostraría solo lo de las últimas semanas.
    incluir_archivadas: bool


_COMPLETADAS = (S.DISPATCHED, S.AT_DESTINATION, S.DELIVERED)
_NO_COMPLETADAS = tuple(e for e in ESTADOS if e not in (*_COMPLETADAS, S.CANCELLED))

# Las mismas secciones que las pestañas de Miami y de Tránsito.
ALCANCES: dict[Alcance, DefinicionAlcance] = {
    Alcance.INVENTARIO_MIAMI: DefinicionAlcance(
        "Inventario en Miami",
        "Cargas recibidas o almacenadas en la bodega de Miami.",
        "MIAMI",
        (S.RECEIVED, S.STORED),
        incluir_archivadas=False,
    ),
    Alcance.EN_DESPACHO: DefinicionAlcance(
        "En despacho",
        "Cargas de Miami con despacho solicitado o en preparación.",
        "MIAMI",
        (S.DISPATCH_REQUESTED, S.PREPARING),
        incluir_archivadas=False,
    ),
    Alcance.DESPACHOS_COMPLETADOS: DefinicionAlcance(
        "Despachos completados",
        "Cargas de Miami ya despachadas, en destino o entregadas.",
        "MIAMI",
        _COMPLETADAS,
        incluir_archivadas=True,
    ),
    Alcance.MIAMI_TODAS: DefinicionAlcance(
        "Todo Miami",
        "Todas las cargas de Miami, en cualquier estado, también las que vienen en camino.",
        "MIAMI",
        None,
        incluir_archivadas=True,
    ),
    Alcance.TRANSITO_EN_CAMINO: DefinicionAlcance(
        "Tránsito en camino",
        "Cargas que no pasan por Miami y todavía viajan a destino.",
        "TRANSIT",
        (S.PRE_ALERT, S.BOOKING_ASSIGNED, S.IN_TRANSIT, S.TRANSSHIPMENT),
        incluir_archivadas=False,
    ),
    Alcance.TRANSITO_COMPLETADO: DefinicionAlcance(
        "Tránsito completado",
        "Cargas de tránsito que ya llegaron a Costa Rica o se entregaron.",
        "TRANSIT",
        (S.AT_DESTINATION, S.DELIVERED),
        incluir_archivadas=True,
    ),
    Alcance.NO_COMPLETADAS: DefinicionAlcance(
        "Todo lo no completado",
        "Cargas de Miami y de tránsito que todavía no terminan su recorrido.",
        None,
        _NO_COMPLETADAS,
        incluir_archivadas=False,
    ),
    Alcance.TODAS: DefinicionAlcance(
        "Todas las cargas",
        "Todo, en cualquier estado, también lo archivado.",
        None,
        None,
        incluir_archivadas=True,
    ),
    Alcance.SELECCION: DefinicionAlcance(
        "Cargas seleccionadas",
        "Solo las cargas elegidas una por una.",
        None,
        None,
        incluir_archivadas=True,
    ),
}


class EspecificacionReporte(BaseModel):
    """Lo que la persona eligió en la pantalla de reportes, o lo que AMVI armó."""

    model_config = ConfigDict(extra="forbid")

    formato: Formato = Formato.XLSX
    alcance: Alcance = Alcance.TODAS
    # Solo cuentan para el personal interno: el alcance del JWT se aplica
    # igual, así que un cliente que pida otra empresa recibe cero filas.
    empresa_ids: list[UUID] = Field(default_factory=list, max_length=200)
    shipment_ids: list[UUID] = Field(default_factory=list, max_length=LIMITE_FILAS)
    # `None` = todas las columnas que la persona puede ver. El orden importa.
    columnas: list[str] | None = Field(default=None, max_length=40)
    # Una hoja (Excel) o una sección (PDF) por empresa.
    agrupar_por_empresa: bool = False
    # El rango se aplica a la fecha de creación o a la de despacho: "lo
    # despachado en noviembre" no es "lo creado en noviembre".
    fecha_por: FechaPor = FechaPor.CREACION
    desde: date | None = None
    hasta: date | None = None
    titulo: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def _coherente(self) -> Self:
        if self.alcance is Alcance.SELECCION and not self.shipment_ids:
            raise ValueError("Elija al menos una carga para el reporte.")
        if self.desde and self.hasta and self.desde > self.hasta:
            raise ValueError("La fecha «desde» es posterior a la fecha «hasta».")
        return self


def _inicio_del_dia(dia: date) -> datetime:
    return datetime.combine(dia, time.min, tzinfo=ZONA_OPERACION)


def filtros_de(spec: EspecificacionReporte) -> FiltrosListado:
    definicion = ALCANCES[spec.alcance]
    return FiltrosListado(
        estados=list(definicion.estados) if definicion.estados else None,
        tipo_origen=definicion.origen,
        incluir_archivadas=definicion.incluir_archivadas,
        empresas=spec.empresa_ids or None,
        ids=spec.shipment_ids if spec.alcance is Alcance.SELECCION else None,
        fecha_por=_COLUMNA_FECHA[spec.fecha_por],
        fecha_desde=_inicio_del_dia(spec.desde) if spec.desde else None,
        fecha_antes_de=_inicio_del_dia(spec.hasta + timedelta(days=1)) if spec.hasta else None,
    )
