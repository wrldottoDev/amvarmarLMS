"""`preparar_reporte`: AMVI arma el pedido, la persona descarga.

Es de LECTURA: no escribe nada y no genera el archivo. Traduce lo que la persona
dijo (nombres de empresa, WR sueltos, "solo peso y estado") a la misma
`EspecificacionReporte` que usa la pantalla de reportes, cuenta cuántas cargas
saldrían y devuelve eso. El frontend lo muestra con «Descargar» y «Ajustar»;
el archivo lo arma después `POST /reportes`, con su permiso y su auditoría.

Las empresas se buscan por nombre solo para el personal interno; un cliente ve
la suya por el alcance del JWT, diga lo que diga el texto.
"""

import re
from datetime import date
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.copilot.executors_escritura import _empresas_por_nombre
from app.modules.rbac.service import PermisosEfectivos
from app.modules.reportes import service as reportes
from app.modules.reportes.especificacion import (
    ALCANCES,
    Alcance,
    EspecificacionReporte,
    FechaPor,
)
from app.modules.shipments.queries import alcance_de_lectura
from app.modules.users import columnas as catalogo

# "WR 3930", "wr-3930", "factura TBA337": la referencia guardada es el valor solo.
_PREFIJO = re.compile(r"^\s*(wr|bl|factura|invoice|fact\.?)[\s#:-]*", re.IGNORECASE)


def _fecha(valor: str | None, etiqueta: str, advertencias: list[str]) -> date | None:
    if not valor:
        return None
    try:
        return date.fromisoformat(valor)
    except ValueError:
        advertencias.append(f"No entendí la fecha «{valor}» ({etiqueta}); la dejé sin filtrar.")
        return None


async def _empresas(
    session: AsyncSession, nombres: list[str], advertencias: list[str]
) -> list[UUID]:
    ids: list[UUID] = []
    for nombre in nombres:
        coincidencias = await _empresas_por_nombre(session, nombre)
        exacta = [c for c in coincidencias if c.legal_name.casefold() == nombre.strip().casefold()]
        elegidas = exacta or coincidencias
        if not elegidas:
            advertencias.append(f"No encontré la empresa «{nombre}».")
        elif len(elegidas) > 1:
            # Ambiguo: decide la persona, no el modelo.
            opciones = ", ".join(c.legal_name for c in elegidas)
            advertencias.append(
                f"«{nombre}» coincide con varias empresas ({opciones}); no la incluí."
            )
        else:
            ids.append(elegidas[0].id)
    return ids


async def _coincidencias(
    session: AsyncSession, permisos: PermisosEfectivos, referencia: str
) -> list[Any]:
    """Número de carga, WR, BL o factura, exacto y DENTRO del alcance.

    El alcance va en el SQL y no después: filtrar en Python tras un LIMIT
    dejaba sin resultado a un cliente cuando seis cargas más nuevas de otras
    empresas compartían la referencia.
    """
    alcance = alcance_de_lectura(permisos)
    filtro_empresa = "" if alcance.global_ else "AND s.company_id = ANY(:empresas)"
    filas = await session.execute(
        text(f"""
            SELECT s.id, s.shipment_number, c.legal_name AS company_name
            FROM shipments s
            JOIN companies c ON c.id = s.company_id
            WHERE s.deleted_at IS NULL
              {filtro_empresa}
              AND (
                lower(s.shipment_number) = lower(:ref)
                OR EXISTS (
                    SELECT 1 FROM shipment_references r
                    WHERE r.shipment_id = s.id
                      AND r.reference_type IN ('INVOICE', 'WR', 'BL')
                      AND lower(btrim(r.value)) = lower(:ref)
                )
              )
            ORDER BY s.created_at DESC
            LIMIT 6
        """),  # noqa: S608  # nosec B608 -- el fragmento variable es una cláusula constante
        {"ref": referencia, "empresas": alcance.company_ids},
    )
    return list(filas.all())


async def _cargas(
    session: AsyncSession,
    permisos: PermisosEfectivos,
    referencias: list[str],
    advertencias: list[str],
) -> list[UUID]:
    ids: list[UUID] = []
    no_encontradas: list[str] = []
    for referencia in referencias:
        limpia = _PREFIJO.sub("", referencia).strip() or referencia.strip()
        filas = await _coincidencias(session, permisos, limpia)
        if not filas:
            no_encontradas.append(referencia)
        elif len(filas) > 1:
            # Una factura "1001" puede existir en varias empresas: mezclarlas en
            # un reporte que después se le manda a un cliente es justo el error
            # que no se puede cometer. Decide la persona.
            cuales = ", ".join(f"{f.shipment_number} ({f.company_name})" for f in filas)
            advertencias.append(
                f"«{referencia}» coincide con varias cargas ({cuales}); no la incluí."
            )
        elif filas[0].id not in ids:
            ids.append(filas[0].id)
    if no_encontradas:
        advertencias.append("No encontré: " + ", ".join(no_encontradas) + ".")
    return ids


async def preparar_reporte(
    session: AsyncSession,
    permisos: PermisosEfectivos,
    actor_user_id: UUID,
    company_id: UUID | None,
    argumentos: dict[str, Any],
) -> dict[str, Any]:
    advertencias: list[str] = []
    cliente = reportes.es_cliente(permisos)
    alcance = Alcance(argumentos["alcance"])

    empresa_ids: list[UUID] = []
    if argumentos.get("empresas"):
        if cliente:
            advertencias.append("El reporte incluye solo las cargas de su empresa.")
        else:
            empresa_ids = await _empresas(session, argumentos["empresas"], advertencias)

    shipment_ids: list[UUID] = []
    if alcance is Alcance.SELECCION:
        shipment_ids = await _cargas(
            session, permisos, argumentos.get("referencias") or [], advertencias
        )
        if not shipment_ids:
            return {"error": "No encontré ninguna de esas cargas.", "advertencias": advertencias}

    validas = {c.clave for c in catalogo.COLUMNAS_CARGAS}
    pedidas = argumentos.get("columnas") or []
    desconocidas = [c for c in pedidas if c not in validas]
    if desconocidas:
        advertencias.append("Columnas que no existen, las omití: " + ", ".join(desconocidas) + ".")
    columnas = [c for c in pedidas if c in validas] or None

    try:
        spec = EspecificacionReporte(
            formato=argumentos["formato"],
            alcance=alcance,
            empresa_ids=empresa_ids,
            shipment_ids=shipment_ids,
            columnas=columnas,
            agrupar_por_empresa=bool(argumentos.get("agrupar_por_empresa")) and not cliente,
            fecha_por=FechaPor(argumentos.get("fecha_por") or FechaPor.CREACION),
            desde=_fecha(argumentos.get("desde"), "desde", advertencias),
            hasta=_fecha(argumentos.get("hasta"), "hasta", advertencias),
            titulo=argumentos.get("titulo"),
        )
    except ValidationError as error:
        return {"error": error.errors()[0]["msg"], "advertencias": advertencias}

    conteo = await reportes.contar(session, permisos, spec)
    return {
        "reporte": spec.model_dump(mode="json"),
        "resumen": {
            "titulo": spec.titulo or ALCANCES[alcance].etiqueta,
            "contenido": ALCANCES[alcance].etiqueta,
            "formato": "Excel" if spec.formato.value == "xlsx" else "PDF",
            "total": conteo.total,
            "truncado": conteo.truncado,
            "por_empresa": [{"empresa": e, "cargas": n} for e, n in conteo.por_empresa[:15]],
        },
        "advertencias": advertencias,
    }
