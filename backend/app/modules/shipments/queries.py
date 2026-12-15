"""Consultas de lectura: listados, detalle, timeline y dashboard.

El aislamiento por empresa se resuelve aquí, en el WHERE, no filtrando después
en Python: una consulta que trae filas ajenas y las descarta al final ya las
expuso al proceso, y un `LIMIT` mal puesto las devolvería.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import RecursoNoEncontrado
from app.core.pagination import Cursor, Pagina, armar_pagina
from app.modules.rbac.catalog import Perm
from app.modules.rbac.models import ScopeType
from app.modules.rbac.service import PermisosEfectivos


@dataclass(frozen=True)
class AlcanceDeLectura:
    """Qué cargas puede ver el actor.

    `company_ids is None` significa alcance global. Una lista vacía significa
    que no puede ver nada — distinto de global, y por eso no se usa `None` para
    ambos casos.
    """

    global_: bool
    company_ids: list[UUID]

    @property
    def no_ve_nada(self) -> bool:
        return not self.global_ and not self.company_ids


def alcance_de_lectura(permisos: PermisosEfectivos) -> AlcanceDeLectura:
    empresas: list[UUID] = []
    for permiso in permisos.permisos:
        if permiso.code != Perm.SHIPMENTS_READ:
            continue
        if permiso.scope_type == ScopeType.GLOBAL:
            return AlcanceDeLectura(global_=True, company_ids=[])
        if permiso.scope_type == ScopeType.ORGANIZATION and permiso.company_id:
            empresas.append(permiso.company_id)

    return AlcanceDeLectura(global_=False, company_ids=empresas)


@dataclass(frozen=True)
class FiltrosListado:
    estados: list[str] | None = None
    company_id: UUID | None = None
    eta_desde: datetime | None = None
    eta_hasta: datetime | None = None
    # Búsqueda global (OR) y filtros de campo (AND entre sí).
    texto: str | None = None
    shipment_number: str | None = None
    wr: str | None = None
    shipper: str | None = None
    carrier: str | None = None
    reference: str | None = None
    reference_type: str | None = None
    incluir_archivadas: bool = False
    # Historial de despachos: NO mezcla archivadas con activas, muestra SOLO
    # las archivadas. Distinto de `incluir_archivadas`, que las suma al resto
    # (así ve todo Inventario).
    solo_archivadas: bool = False
    # El "eliminar" del sistema viejo. Por defecto no se listan; Operaciones
    # puede pedirlas para revisarlas o recuperarlas.
    incluir_ocultas: bool = False
    # Miami se define por la regla de negocio de la bodega que emite WR, no
    # por comparar códigos de ciudad (ADR-0005). Tránsito es su complemento.
    tipo_origen: Literal["MIAMI", "TRANSIT"] | None = None
    modos_transporte: list[str] | None = None
    pais_origen: str | None = None
    # Reportes: varias empresas a la vez, cargas elegidas una por una y rango
    # de fechas (`fecha_antes_de` es exclusivo) sobre la creación o el despacho.
    empresas: list[UUID] | None = None
    ids: list[UUID] | None = None
    fecha_por: Literal["created_at", "dispatched_at"] = "created_at"
    fecha_desde: datetime | None = None
    fecha_antes_de: datetime | None = None


_COLUMNAS_FECHA = {"created_at": "s.created_at", "dispatched_at": "s.dispatched_at"}

# Columnas del listado. Explícitas y no `SELECT *`: agregar una columna a
# `shipments` no debe filtrarla sin querer a la respuesta.
_COLUMNAS_LISTADO = """
    s.id,
    s.shipment_number,
    s.company_id,
    c.legal_name AS company_name,
    s.current_status_code,
    s.transport_mode,
    s.estimated_arrival_at,
    s.current_location,
    s.tariff_code,
    s.load_type,
    s.package_count,
    s.weight_kg,
    s.weight_lb,
    s.weight_source_unit,
    s.volumetric_weight_kg,
    s.row_version,
    s.foots_cft,
    s.volume_m3,
    s.shipper,
    s.carrier,
    s.hidden_at,
    s.archived_at,
    s.permit_review_required,
    s.legacy_review_required,
    s.created_at,
    s.updated_at,
    s.origin_location_id AS origen_id,
    s.destination_location_id AS destino_id,
    origen.location_code AS origen_codigo,
    origen.name AS origen_nombre,
    origen.country_code AS origen_pais,
    destino.location_code AS destino_codigo,
    destino.name AS destino_nombre,
    destino.country_code AS destino_pais,
    CASE WHEN EXISTS (
        SELECT 1 FROM facilities tipo_origen
        WHERE tipo_origen.id = s.origin_facility_id
          AND tipo_origen.uses_warehouse_receipt
    ) THEN 'MIAMI' ELSE 'TRANSIT' END AS origin_kind,
    (
        SELECT r.value FROM shipment_references r
        WHERE r.shipment_id = s.id AND r.reference_type = 'INVOICE'
        ORDER BY r.is_primary DESC, r.created_at
        LIMIT 1
    ) AS factura,
    -- Tracking, PO y contenedor salen de las referencias, igual que la factura:
    -- una carga puede tener varias, y el sistema viejo las metía separadas por
    -- comas en un solo campo de texto.
    (
        SELECT r.value FROM shipment_references r
        WHERE r.shipment_id = s.id AND r.reference_type = 'TRACKING'
        ORDER BY r.is_primary DESC, r.created_at LIMIT 1
    ) AS tracking,
    (
        SELECT r.value FROM shipment_references r
        WHERE r.shipment_id = s.id AND r.reference_type = 'PO'
        ORDER BY r.is_primary DESC, r.created_at LIMIT 1
    ) AS po,
    (
        SELECT r.value FROM shipment_references r
        WHERE r.shipment_id = s.id AND r.reference_type = 'CONTAINER'
        ORDER BY r.is_primary DESC, r.created_at LIMIT 1
    ) AS contenedor,
    (
        SELECT r.value FROM shipment_references r
        WHERE r.shipment_id = s.id AND r.reference_type = 'WR'
        ORDER BY r.is_primary DESC, r.created_at LIMIT 1
    ) AS wr,
    (
        SELECT r.value FROM shipment_references r
        WHERE r.shipment_id = s.id AND r.reference_type = 'BL'
        ORDER BY r.is_primary DESC, r.created_at LIMIT 1
    ) AS bl,
    (
        SELECT r.value FROM shipment_references r
        WHERE r.shipment_id = s.id AND r.reference_type = 'AMVAR'
        ORDER BY r.is_primary DESC, r.created_at LIMIT 1
    ) AS amvar,
    (
        SELECT count(*) FROM shipment_requirements q
        WHERE q.shipment_id = s.id
          AND q.status IN ('OPEN', 'PENDING', 'UPLOADED', 'REJECTED')
    ) AS requisitos_abiertos,
    (
        SELECT count(*) FROM shipment_requirements q
        WHERE q.shipment_id = s.id
          AND q.required_from = 'CLIENT'
          AND q.status IN ('OPEN', 'PENDING', 'REJECTED')
    ) AS requisitos_del_cliente
"""


# Las mismas uniones para listar y para contar: un filtro por país de origen
# necesita `origen` aunque solo se cuente.
_DESDE_LISTADO = """
    FROM shipments s
    JOIN companies c ON c.id = s.company_id
    JOIN locations origen ON origen.id = s.origin_location_id
    JOIN locations destino ON destino.id = s.destination_location_id
"""


def _condiciones(
    filtros: FiltrosListado, alcance: AlcanceDeLectura
) -> tuple[list[str], dict[str, Any]]:
    """El WHERE del listado, con el alcance del actor siempre incluido.

    Lo usan el listado y el conteo de los reportes: contar con otro WHERE
    sería una segunda definición de "qué cargas ve esta persona".
    """
    condiciones = ["s.deleted_at IS NULL"]
    if not filtros.incluir_ocultas:
        condiciones.append("s.hidden_at IS NULL")
    parametros: dict[str, Any] = {}

    if filtros.solo_archivadas:
        condiciones.append("s.archived_at IS NOT NULL")
    elif not filtros.incluir_archivadas:
        # ADR-0007: lo archivado sale del flujo operativo y solo aparece en
        # `Historial de despachos`.
        condiciones.append("s.archived_at IS NULL")

    if not alcance.global_:
        condiciones.append("s.company_id = ANY(:empresas)")
        parametros["empresas"] = alcance.company_ids

    if filtros.company_id is not None:
        # Filtro adicional del usuario. NO reemplaza al de alcance: se suman,
        # así un cliente que pida otra empresa no obtiene nada en vez de todo.
        condiciones.append("s.company_id = :company_id")
        parametros["company_id"] = filtros.company_id

    if filtros.empresas:
        condiciones.append("s.company_id = ANY(:empresas_pedidas)")
        parametros["empresas_pedidas"] = filtros.empresas

    if filtros.ids is not None:
        condiciones.append("s.id = ANY(:ids)")
        parametros["ids"] = filtros.ids

    # `fecha_por` es un Literal cerrado: el nombre de columna nunca viene del
    # cliente como texto libre.
    columna_fecha = _COLUMNAS_FECHA[filtros.fecha_por]
    if filtros.fecha_desde is not None:
        condiciones.append(f"{columna_fecha} >= :fecha_desde")
        parametros["fecha_desde"] = filtros.fecha_desde

    if filtros.fecha_antes_de is not None:
        condiciones.append(f"{columna_fecha} < :fecha_antes_de")
        parametros["fecha_antes_de"] = filtros.fecha_antes_de

    if filtros.estados:
        condiciones.append("s.current_status_code = ANY(:estados)")
        parametros["estados"] = filtros.estados

    if filtros.tipo_origen == "MIAMI":
        condiciones.append("""EXISTS (
            SELECT 1 FROM facilities f
            WHERE f.id = s.origin_facility_id AND f.uses_warehouse_receipt
        )""")
    elif filtros.tipo_origen == "TRANSIT":
        condiciones.append("""NOT EXISTS (
            SELECT 1 FROM facilities f
            WHERE f.id = s.origin_facility_id AND f.uses_warehouse_receipt
        )""")

    if filtros.modos_transporte:
        condiciones.append("s.transport_mode = ANY(:modos_transporte)")
        parametros["modos_transporte"] = filtros.modos_transporte

    if filtros.pais_origen:
        condiciones.append("origen.country_code = :pais_origen")
        parametros["pais_origen"] = filtros.pais_origen

    if filtros.eta_desde is not None:
        condiciones.append("s.estimated_arrival_at >= :eta_desde")
        parametros["eta_desde"] = filtros.eta_desde

    if filtros.eta_hasta is not None:
        condiciones.append("s.estimated_arrival_at <= :eta_hasta")
        parametros["eta_hasta"] = filtros.eta_hasta

    if filtros.texto:
        condiciones.append("""(
            s.shipment_number ILIKE :texto
            OR s.shipper ILIKE :texto
            OR s.carrier ILIKE :texto
            OR EXISTS (
                SELECT 1 FROM shipment_references r
                WHERE r.shipment_id = s.id AND r.value ILIKE :texto
            )
        )""")
        parametros["texto"] = f"%{filtros.texto}%"

    if filtros.shipment_number:
        condiciones.append("s.shipment_number ILIKE :shipment_number")
        parametros["shipment_number"] = f"%{filtros.shipment_number}%"

    if filtros.wr:
        condiciones.append("""EXISTS (
            SELECT 1 FROM shipment_references wr
            WHERE wr.shipment_id = s.id AND wr.reference_type = 'WR'
              AND wr.value ILIKE :wr
        )""")
        parametros["wr"] = f"%{filtros.wr}%"

    if filtros.shipper:
        condiciones.append("s.shipper ILIKE :shipper")
        parametros["shipper"] = f"%{filtros.shipper}%"

    if filtros.carrier:
        condiciones.append("s.carrier ILIKE :carrier")
        parametros["carrier"] = f"%{filtros.carrier}%"

    if filtros.reference:
        tipo_referencia = ""
        if filtros.reference_type:
            tipo_referencia = "AND ref.reference_type = :reference_type"
            parametros["reference_type"] = filtros.reference_type
        condiciones.append(f"""EXISTS (
            SELECT 1 FROM shipment_references ref
            WHERE ref.shipment_id = s.id AND ref.value ILIKE :reference
              {tipo_referencia}
        )""")  # noqa: S608 -- el fragmento variable es una cláusula constante  # nosec B608
        parametros["reference"] = f"%{filtros.reference}%"

    return condiciones, parametros


async def listar_shipments(
    session: AsyncSession,
    *,
    permisos: PermisosEfectivos,
    filtros: FiltrosListado,
    limite: int,
    cursor: Cursor | None = None,
) -> Pagina[Any]:
    alcance = alcance_de_lectura(permisos)
    if alcance.no_ve_nada:
        return Pagina(items=[], next_cursor=None, has_more=False)

    condiciones, parametros = _condiciones(filtros, alcance)
    parametros["limite"] = limite + 1

    if cursor is not None:
        # Keyset: la comparación de tuplas es lo que hace la paginación estable
        # aunque se inserten filas mientras se recorre.
        condiciones.append("(s.created_at, s.id) < (:cursor_fecha, :cursor_id)")
        parametros["cursor_fecha"] = cursor.created_at
        parametros["cursor_id"] = cursor.id

    consulta = f"""
        SELECT {_COLUMNAS_LISTADO}
        {_DESDE_LISTADO}
        WHERE {" AND ".join(condiciones)}
        ORDER BY s.created_at DESC, s.id DESC
        LIMIT :limite
    """  # nosec B608

    filas = list((await session.execute(text(consulta), parametros)).all())

    return armar_pagina(
        filas,
        limite=limite,
        cursor_de=lambda fila: Cursor(created_at=fila.created_at, id=fila.id),
    )


async def contar_por_empresa(
    session: AsyncSession, *, permisos: PermisosEfectivos, filtros: FiltrosListado
) -> list[tuple[str, int]]:
    """Cuántas cargas del listado hay por empresa, sin traerlas."""
    alcance = alcance_de_lectura(permisos)
    if alcance.no_ve_nada:
        return []
    condiciones, parametros = _condiciones(filtros, alcance)
    filas = await session.execute(
        text(f"""
            SELECT c.legal_name AS empresa, count(*) AS cargas
            {_DESDE_LISTADO}
            WHERE {" AND ".join(condiciones)}
            GROUP BY c.legal_name
            ORDER BY lower(c.legal_name)
        """),  # nosec B608
        parametros,
    )
    return [(f.empresa, f.cargas) for f in filas]


async def obtener_shipment(
    session: AsyncSession, *, shipment_id: UUID, permisos: PermisosEfectivos
) -> Any:
    """Detalle de una carga. `404` si no existe o si es de otra empresa."""
    alcance = alcance_de_lectura(permisos)
    if alcance.no_ve_nada:
        raise RecursoNoEncontrado("Carga no encontrada.")

    condiciones = ["s.id = :shipment_id", "s.deleted_at IS NULL"]
    parametros: dict[str, Any] = {"shipment_id": shipment_id}

    if not alcance.global_:
        condiciones.append("s.company_id = ANY(:empresas)")
        parametros["empresas"] = alcance.company_ids

    # Las condiciones salen de literales de este módulo, nunca de entrada
    # externa; los valores sí van parametrizados.
    consulta = f"""
        SELECT {_COLUMNAS_LISTADO},
               s.row_version,
               s.description,
               s.received_at, s.stored_at, s.dispatched_at, s.delivered_at,
               s.destination_address
        FROM shipments s
        JOIN companies c ON c.id = s.company_id
        JOIN locations origen ON origen.id = s.origin_location_id
        JOIN locations destino ON destino.id = s.destination_location_id
        WHERE {" AND ".join(condiciones)}
    """  # noqa: S608  # nosec B608

    fila = (await session.execute(text(consulta), parametros)).one_or_none()

    if fila is None:
        # Ajeno e inexistente son indistinguibles desde afuera.
        raise RecursoNoEncontrado("Carga no encontrada.")

    return fila


async def timeline(
    session: AsyncSession,
    *,
    shipment_id: UUID,
    permisos: PermisosEfectivos,
    limite: int,
    cursor: Cursor | None = None,
) -> Pagina[Any]:
    # Verifica acceso antes de leer la historia: sin esto, el timeline sería
    # una vía lateral para ver cargas ajenas.
    await obtener_shipment(session, shipment_id=shipment_id, permisos=permisos)

    condiciones = ["e.shipment_id = :shipment_id"]
    parametros: dict[str, Any] = {"shipment_id": shipment_id, "limite": limite + 1}

    if cursor is not None:
        condiciones.append("(e.occurred_at, e.id) < (:cursor_fecha, :cursor_id)")
        parametros["cursor_fecha"] = cursor.created_at
        parametros["cursor_id"] = cursor.id

    consulta = f"""
        SELECT e.id, e.event_type, e.from_status_code, e.to_status_code,
               e.title, e.description, e.location, e.occurred_at,
               e.recorded_at, e.actor_user_id,
               u.first_name, u.last_name
        FROM shipment_events e
        LEFT JOIN users u ON u.id = e.actor_user_id
        WHERE {" AND ".join(condiciones)}
        ORDER BY e.occurred_at DESC, e.id DESC
        LIMIT :limite
    """  # noqa: S608  # nosec B608

    filas = list((await session.execute(text(consulta), parametros)).all())

    return armar_pagina(
        filas,
        limite=limite,
        cursor_de=lambda fila: Cursor(created_at=fila.occurred_at, id=fila.id),
    )


@dataclass(frozen=True)
class TarjetasDashboard:
    """Una tarjeta por sección del menú (rediseño del 2026-10-08): el cliente
    ve cuánto hay en cada lugar y entra desde la tarjeta."""

    inventario_miami: int
    en_despacho: int
    transito_activo: int
    completadas_este_mes: int
    requieren_accion: int


# Zona horaria de la operación: "este mes" se cuenta en Costa Rica, no en UTC.
# Una entrega del 31 a las 20:00 hora local es del mes que cierra, no del
# siguiente (sección 6 del documento de arquitectura).
ZONA_OPERACION = "America/Costa_Rica"


async def tarjetas_dashboard(
    session: AsyncSession, *, permisos: PermisosEfectivos, solo_del_cliente: bool
) -> TarjetasDashboard:
    """Las 5 tarjetas de la sección 6.

    `solo_del_cliente` cambia qué cuenta "requieren acción": el cliente ve lo
    que le toca a él; Operaciones, todo lo pendiente.
    """
    alcance = alcance_de_lectura(permisos)
    if alcance.no_ve_nada:
        return TarjetasDashboard(0, 0, 0, 0, 0)

    filtro_empresa = "" if alcance.global_ else "AND s.company_id = ANY(:empresas)"
    parametros: dict[str, Any] = {"zona": ZONA_OPERACION}
    if not alcance.global_:
        parametros["empresas"] = alcance.company_ids

    filtro_requisito = "AND q.required_from = 'CLIENT'" if solo_del_cliente else ""
    estados_requisito = (
        "('OPEN', 'PENDING', 'REJECTED')"
        if solo_del_cliente
        else "('OPEN', 'PENDING', 'UPLOADED', 'REJECTED')"
    )

    fila = (
        await session.execute(
            text(f"""
                SELECT
                    count(*) FILTER (
                        WHERE es_miami AND s.current_status_code IN ('RECEIVED', 'STORED')
                    ) AS inventario_miami,
                    count(*) FILTER (
                        WHERE s.current_status_code IN ('DISPATCH_REQUESTED', 'PREPARING')
                    ) AS en_despacho,
                    count(*) FILTER (
                        WHERE NOT es_miami AND s.current_status_code IN
                            ('PRE_ALERT', 'BOOKING_ASSIGNED', 'IN_TRANSIT', 'TRANSSHIPMENT')
                    ) AS transito_activo,
                    count(*) FILTER (
                        WHERE (
                            s.current_status_code = 'DELIVERED'
                            AND date_trunc('month', s.delivered_at AT TIME ZONE :zona)
                                = date_trunc('month', now() AT TIME ZONE :zona)
                        ) OR (
                            s.current_status_code = 'AT_DESTINATION'
                            AND date_trunc('month', s.actual_arrival_at AT TIME ZONE :zona)
                                = date_trunc('month', now() AT TIME ZONE :zona)
                        )
                    ) AS completadas_este_mes,
                    count(*) FILTER (
                        WHERE EXISTS (
                            SELECT 1 FROM shipment_requirements q
                            WHERE q.shipment_id = s.id
                              AND q.status IN {estados_requisito}
                              {filtro_requisito}
                        )
                    ) AS requieren_accion
                FROM (
                    SELECT s.*, COALESCE(f.uses_warehouse_receipt, false) AS es_miami
                    FROM shipments s
                    LEFT JOIN facilities f ON f.id = s.origin_facility_id
                ) s
                WHERE s.deleted_at IS NULL
                  AND s.archived_at IS NULL
                  {filtro_empresa}
            """),  # noqa: S608  # nosec B608
            parametros,
        )
    ).one()

    return TarjetasDashboard(
        inventario_miami=fila.inventario_miami,
        en_despacho=fila.en_despacho,
        transito_activo=fila.transito_activo,
        completadas_este_mes=fila.completadas_este_mes,
        requieren_accion=fila.requieren_accion,
    )


async def proximos_movimientos(
    session: AsyncSession, *, permisos: PermisosEfectivos, limite: int = 10
) -> list[Any]:
    """Cargas con ETA cercana, ordenadas por llegada.

    Sin las de Miami que todavía no llegan a la bodega: se muestran recién al
    llegar (pedido de AMVARMAR, 2026-10-08).

    Devuelve `status` y el conteo de pendientes como campos SEPARADOS: "faltan
    documentos" nunca reemplaza al estado logístico en la interfaz.
    """
    alcance = alcance_de_lectura(permisos)
    if alcance.no_ve_nada:
        return []

    condiciones = [
        "s.deleted_at IS NULL",
        "s.archived_at IS NULL",
        "st.is_terminal = false",
        "s.estimated_arrival_at IS NOT NULL",
        """NOT (
            s.current_status_code IN
                ('PRE_ALERT', 'BOOKING_ASSIGNED', 'IN_TRANSIT', 'TRANSSHIPMENT')
            AND EXISTS (
                SELECT 1 FROM facilities f
                WHERE f.id = s.origin_facility_id AND f.uses_warehouse_receipt
            )
        )""",
    ]
    parametros: dict[str, Any] = {"limite": limite}

    if not alcance.global_:
        condiciones.append("s.company_id = ANY(:empresas)")
        parametros["empresas"] = alcance.company_ids

    return list(
        (
            await session.execute(
                text(f"""
                    SELECT {_COLUMNAS_LISTADO}
                    FROM shipments s
                    JOIN companies c ON c.id = s.company_id
                    JOIN shipment_statuses st ON st.code = s.current_status_code
                    JOIN locations origen ON origen.id = s.origin_location_id
                    JOIN locations destino ON destino.id = s.destination_location_id
                    WHERE {" AND ".join(condiciones)}
                    ORDER BY s.estimated_arrival_at, s.id
                    LIMIT :limite
                """),  # noqa: S608  # nosec B608
                parametros,
            )
        ).all()
    )


async def bultos(session: AsyncSession, shipment_id: UUID) -> list[Any]:
    """Las piezas declaradas de una carga.

    Consulta aparte y no un JOIN en el detalle: son varias filas por carga y
    traerlas mezcladas obligaría a desduplicar el resto de las columnas.
    El permiso ya se comprobó al leer la carga.
    """
    return list(
        (
            await session.execute(
                text("""
                    SELECT id, package_type, quantity, description, weight_kg,
                           length_cm, width_cm, height_cm
                    FROM shipment_packages
                    WHERE shipment_id = :s
                    ORDER BY created_at, id
                """),
                {"s": shipment_id},
            )
        ).all()
    )


async def listar_ubicaciones(session: AsyncSession) -> list[Any]:
    """Catálogo de puertos y ciudades activos, para los selectores del alta.

    Extraída del router (Fase 4, ADR-0012): `copilot/executors_escritura.py`
    necesita la misma consulta para resolver el código legible que trae un
    borrador de prealerta — dos copias de este SQL solo pueden divergir.
    """
    return list(
        (
            await session.execute(
                text("""
                    SELECT id, location_code, name, country_code
                    FROM locations WHERE is_active ORDER BY country_code, name
                """)
            )
        ).all()
    )


async def ubicacion_por_codigo(session: AsyncSession, codigo: str) -> Any | None:
    """Resuelve un código legible (`US-MIA`) a la fila real. El modelo del
    asistente nunca recibe ni inventa un UUID de ubicación — siempre pasa por
    acá, igual que el `<select>` del formulario de alta pasa por
    `listar_ubicaciones`."""
    return (
        await session.execute(
            text("""
                SELECT id, location_code, name, country_code
                FROM locations WHERE location_code = :codigo AND is_active
            """),
            {"codigo": codigo},
        )
    ).one_or_none()
