"""Armar un reporte con el alcance de quien lo pide.

Las cargas salen de `listar_shipments` con los permisos del actor: un cliente
que pida otra empresa recibe un reporte vacío, igual que en el listado. Ni la
pantalla ni AMVI pueden ampliar lo que la persona ya veía.
"""

import asyncio
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import SinPermiso
from app.modules.rbac.catalog import Perm
from app.modules.rbac.service import PermisosEfectivos
from app.modules.reportes.armado import armar
from app.modules.reportes.especificacion import (
    LIMITE_FILAS,
    ZONA_OPERACION,
    EspecificacionReporte,
    Formato,
    filtros_de,
)
from app.modules.reportes.excel import generar_xlsx
from app.modules.reportes.pdf import generar_pdf
from app.modules.shipments.queries import (
    alcance_de_lectura,
    contar_por_empresa,
    listar_shipments,
)

_MEDIA_TYPES = {
    Formato.XLSX: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    Formato.PDF: "application/pdf",
}


@dataclass(frozen=True)
class ArchivoReporte:
    nombre: str
    media_type: str
    contenido: bytes
    total: int


@dataclass(frozen=True)
class Conteo:
    total: int
    truncado: bool
    por_empresa: list[tuple[str, int]]


# Armar el archivo es CPU pura (5000 filas: ~2 s en Excel, ~6 s y ~200 MB en
# PDF) y corre en un hilo para no congelar al resto de los usuarios. Dos a la
# vez acotan la memoria.
# ponytail: tope por proceso; si los reportes crecen, pasarlos a una tarea de Celery.
_GENERANDO = asyncio.Semaphore(2)


def es_cliente(permisos: PermisosEfectivos) -> bool:
    """Quien no ve todas las empresas es un cliente: ve las suyas.

    Además de leer cargas hay que poder exportarlas (`reports.export`) en todo
    lo que se ve: un reporte es una copia que sale del sistema.
    """
    alcance = alcance_de_lectura(permisos)
    if alcance.no_ve_nada:
        raise SinPermiso(Perm.SHIPMENTS_READ)
    puede_exportar = (
        permisos.permite(Perm.REPORTS_EXPORT)
        if alcance.global_
        else all(permisos.permite(Perm.REPORTS_EXPORT, company_id=c) for c in alcance.company_ids)
    )
    if not puede_exportar:
        raise SinPermiso(Perm.REPORTS_EXPORT)
    return not alcance.global_


async def _filas(
    session: AsyncSession, permisos: PermisosEfectivos, spec: EspecificacionReporte
) -> tuple[list[Any], bool]:
    pagina = await listar_shipments(
        session, permisos=permisos, filtros=filtros_de(spec), limite=LIMITE_FILAS
    )
    return pagina.items, pagina.has_more


async def contar(
    session: AsyncSession, permisos: PermisosEfectivos, spec: EspecificacionReporte
) -> Conteo:
    """Un COUNT con el mismo WHERE del listado: la vista previa se pide a
    cada cambio del formulario y no tiene por qué traer las filas."""
    es_cliente(permisos)
    por_empresa = await contar_por_empresa(session, permisos=permisos, filtros=filtros_de(spec))
    total = sum(n for _, n in por_empresa)
    return Conteo(total=total, truncado=total > LIMITE_FILAS, por_empresa=por_empresa)


async def _nombre_de(session: AsyncSession, user_id: UUID) -> str:
    fila = (
        await session.execute(
            text("SELECT first_name, last_name, email FROM users WHERE id = :u"), {"u": user_id}
        )
    ).one_or_none()
    if fila is None:
        return "AMVARMAR"
    nombre = f"{fila.first_name or ''} {fila.last_name or ''}".strip()
    return nombre or str(fila.email)


async def _nombres_de_empresas(session: AsyncSession, ids: list[UUID]) -> list[str]:
    if not ids:
        return []
    filas = await session.execute(
        text("SELECT legal_name FROM companies WHERE id = ANY(:ids) ORDER BY legal_name"),
        {"ids": ids},
    )
    return [f.legal_name for f in filas]


def _nombre_de_archivo(titulo: str, ahora: datetime, formato: Formato) -> str:
    """ASCII y sin espacios: sobrevive a cualquier correo y sistema de archivos."""
    plano = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", plano.lower()).strip("-") or "reporte"
    return f"amvarmar-{slug}-{ahora.astimezone(ZONA_OPERACION):%Y%m%d-%H%M}.{formato.value}"


async def generar(
    session: AsyncSession,
    permisos: PermisosEfectivos,
    *,
    actor_user_id: UUID,
    spec: EspecificacionReporte,
    ahora: datetime | None = None,
) -> ArchivoReporte:
    cliente = es_cliente(permisos)
    filas, truncado = await _filas(session, permisos, spec)
    momento = ahora or datetime.now(UTC)

    reporte = armar(
        filas,
        spec,
        es_cliente=cliente,
        generado_por=await _nombre_de(session, actor_user_id),
        ahora=momento,
        # Un cliente no elige empresas: no hace falta nombrar la suya.
        nombres_empresas=[] if cliente else await _nombres_de_empresas(session, spec.empresa_ids),
        truncado=truncado,
    )
    generador = generar_xlsx if spec.formato is Formato.XLSX else generar_pdf
    async with _GENERANDO:
        contenido = await asyncio.to_thread(generador, reporte)
    return ArchivoReporte(
        nombre=_nombre_de_archivo(reporte.titulo, momento, spec.formato),
        media_type=_MEDIA_TYPES[spec.formato],
        contenido=contenido,
        total=reporte.total,
    )
