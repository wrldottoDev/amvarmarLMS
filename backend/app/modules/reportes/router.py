"""Reportes de cargas en Excel o PDF.

Mismo permiso y mismo alcance que el listado de cargas (`shipments.read`): un
reporte es el listado puesto en un archivo, no una forma nueva de ver datos.
"""

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.database import get_session
from app.core.redis import get_redis
from app.modules.audit.service import registrar
from app.modules.auth.dependencies import Actor, actor_actual
from app.modules.rbac.service import obtener_permisos_efectivos
from app.modules.reportes import service
from app.modules.reportes.columnas import columnas_del_reporte
from app.modules.reportes.especificacion import ALCANCES, LIMITE_FILAS, EspecificacionReporte
from app.modules.shipments.queries import alcance_de_lectura
from app.modules.users import columnas as catalogo

router = APIRouter(prefix="/api/v1/reportes", tags=["reportes"])

SesionDb = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]
ActorDep = Annotated[Actor, Depends(actor_actual)]

# Armar un archivo de miles de filas cuesta; 30 por hora alcanzan para trabajar
# y frenan un script que los pida en bucle.
LIMITE_REPORTES = rate_limit.Limite(intentos=30, ventana_segundos=3600)
# La vista previa se pide a cada cambio del formulario: generoso, pero con techo.
LIMITE_VISTA_PREVIA = rate_limit.Limite(intentos=120, ventana_segundos=60)


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


class OpcionAlcance(BaseModel):
    clave: str
    etiqueta: str
    descripcion: str


class OpcionColumna(BaseModel):
    clave: str
    etiqueta: str
    fija: bool


class OpcionesReporteResponse(BaseModel):
    alcances: list[OpcionAlcance]
    columnas: list[OpcionColumna]
    puede_elegir_empresas: bool
    limite_filas: int


class EmpresaConteo(BaseModel):
    empresa: str
    cargas: int


class VistaPreviaResponse(BaseModel):
    total: int
    truncado: bool
    por_empresa: list[EmpresaConteo]


@router.get("/opciones", response_model=OpcionesReporteResponse)
async def opciones(actor: ActorDep, db: SesionDb, redis: RedisDep) -> OpcionesReporteResponse:
    """Qué se puede pedir. Las columnas son las del listado que esta persona ve."""
    permisos = await obtener_permisos_efectivos(db, redis, actor.user_id)
    cliente = service.es_cliente(permisos)
    visibles = {c.clave for c in columnas_del_reporte(None, es_cliente=cliente)}
    return OpcionesReporteResponse(
        alcances=[
            OpcionAlcance(clave=clave.value, etiqueta=d.etiqueta, descripcion=d.descripcion)
            for clave, d in ALCANCES.items()
        ],
        # El catálogo del listado, no el del reporte: el peso es UNA opción
        # aunque en el archivo salga en kg y en lb.
        columnas=[
            OpcionColumna(clave=c.clave, etiqueta=c.etiqueta, fija=c.fija)
            for c in catalogo.COLUMNAS_CARGAS
            if c.clave in visibles or (c.clave == "peso" and "peso_kg" in visibles)
        ],
        puede_elegir_empresas=not cliente,
        limite_filas=LIMITE_FILAS,
    )


@router.post("/vista-previa", response_model=VistaPreviaResponse)
async def vista_previa(
    spec: EspecificacionReporte, actor: ActorDep, db: SesionDb, redis: RedisDep
) -> VistaPreviaResponse:
    """Cuántas cargas saldrían, antes de armar el archivo."""
    await rate_limit.consumir(
        redis, clave=f"reportes-vista-previa:{actor.user_id}", limite=LIMITE_VISTA_PREVIA
    )
    permisos = await obtener_permisos_efectivos(db, redis, actor.user_id)
    conteo = await service.contar(db, permisos, spec)
    return VistaPreviaResponse(
        total=conteo.total,
        truncado=conteo.truncado,
        por_empresa=[EmpresaConteo(empresa=e, cargas=n) for e, n in conteo.por_empresa],
    )


@router.post(
    "",
    responses={
        200: {
            "content": {
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {},
                "application/pdf": {},
            },
            "description": "El archivo del reporte.",
        }
    },
)
async def generar(
    spec: EspecificacionReporte,
    request: Request,
    actor: ActorDep,
    db: SesionDb,
    redis: RedisDep,
) -> Response:
    await rate_limit.consumir(redis, clave=f"reportes:{actor.user_id}", limite=LIMITE_REPORTES)
    permisos = await obtener_permisos_efectivos(db, redis, actor.user_id)
    archivo = await service.generar(db, permisos, actor_user_id=actor.user_id, spec=spec)

    # Quién sacó qué datos: un reporte es una copia del expediente fuera del
    # sistema. Las cargas elegidas se cuentan, no se listan: hasta 5000 UUID
    # por fila de auditoría no ayudan a investigar nada.
    alcance = alcance_de_lectura(permisos)
    await registrar(
        db,
        action="report.generated",
        resource_type="report",
        actor_user_id=actor.user_id,
        company_id=alcance.company_ids[0] if len(alcance.company_ids) == 1 else None,
        ip_address=_ip(request),
        after_data={
            **spec.model_dump(mode="json", exclude={"shipment_ids"}),
            "cargas_elegidas": len(spec.shipment_ids),
            "total": archivo.total,
        },
    )
    await db.commit()

    return Response(
        content=archivo.contenido,
        media_type=archivo.media_type,
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{archivo.nombre}\"; filename*=UTF-8''{quote(archivo.nombre)}"
            ),
            # El navegador necesita leerlo para ofrecer el nombre al descargar.
            "Access-Control-Expose-Headers": "Content-Disposition",
            "Cache-Control": "no-store",
        },
    )
