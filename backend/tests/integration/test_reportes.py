"""Reportes contra una base real: alcance por empresa y lo que arma AMVI.

Lo que importa probar acá es lo que un test unitario no puede: que el reporte
sale del mismo `listar_shipments` y por eso respeta el alcance del JWT, sin
importar qué empresas o cargas se pidan.
"""

from io import BytesIO

import pytest
from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import SinPermiso
from app.modules.copilot.executor_reportes import preparar_reporte
from app.modules.reportes import service
from app.modules.reportes.especificacion import Alcance, EspecificacionReporte
from tests.integration.test_listados_dashboard import _carga, _entorno, _permisos

# Importar la fixture la registra en este módulo; pytest la usa por su nombre, `entorno`.
from tests.integration.test_shipments_http import (
    _autenticar,
    entorno,  # noqa: F401
)

pytestmark = pytest.mark.integration


def _hojas(contenido: bytes) -> list[str]:
    return load_workbook(BytesIO(contenido)).sheetnames


def _argumentos(**cambios: object) -> dict[str, object]:
    return {
        "alcance": "todas",
        "formato": "xlsx",
        "empresas": [],
        "referencias": [],
        "columnas": [],
        "agrupar_por_empresa": False,
        "fecha_por": "creacion",
        "desde": None,
        "hasta": None,
        "titulo": None,
        **cambios,
    }


async def _referencia(session: AsyncSession, carga: object, tipo: str, valor: str) -> None:
    await session.execute(
        text("""
            INSERT INTO shipment_references (shipment_id, reference_type, value)
            VALUES (:s, :t, :v)
        """),
        {"s": carga, "t": tipo, "v": valor},
    )


async def _numero(session: AsyncSession, carga: object) -> str:
    return (
        await session.execute(
            text("SELECT shipment_number FROM shipments WHERE id = :id"), {"id": carga}
        )
    ).scalar_one()


class TestAlcance:
    async def test_un_cliente_que_pide_otra_empresa_solo_recibe_la_suya(
        self, session: AsyncSession, redis
    ) -> None:
        ctx = await _entorno(session)
        await _carga(session, ctx, empresa="empresa_a")
        await _carga(session, ctx, empresa="empresa_b")
        permisos = await _permisos(session, redis, ctx["cliente_a"])

        pidiendo_otra = EspecificacionReporte(empresa_ids=[ctx["empresa_b"]])
        assert (await service.contar(session, permisos, pidiendo_otra)).total == 0

        propio = await service.contar(session, permisos, EspecificacionReporte())
        assert propio.total == 1
        assert propio.por_empresa == [("Empresa A S.A.", 1)]

    async def test_una_seleccion_de_cargas_ajenas_sale_vacia(
        self, session: AsyncSession, redis
    ) -> None:
        ctx = await _entorno(session)
        ajena = await _carga(session, ctx, empresa="empresa_b")
        permisos = await _permisos(session, redis, ctx["cliente_a"])

        spec = EspecificacionReporte(alcance=Alcance.SELECCION, shipment_ids=[ajena])
        assert (await service.contar(session, permisos, spec)).total == 0

    async def test_el_personal_recibe_una_hoja_por_empresa(
        self, session: AsyncSession, redis
    ) -> None:
        ctx = await _entorno(session)
        await _carga(session, ctx, empresa="empresa_a")
        await _carga(session, ctx, empresa="empresa_b")
        permisos = await _permisos(session, redis, ctx["operaciones"])

        archivo = await service.generar(
            session,
            permisos,
            actor_user_id=ctx["operaciones"],
            spec=EspecificacionReporte(agrupar_por_empresa=True),
        )

        assert archivo.total == 2
        assert archivo.nombre.endswith(".xlsx")
        assert _hojas(archivo.contenido) == ["Resumen", "Empresa A S.A.", "Empresa B S.A."]

    async def test_la_vista_previa_cuenta_lo_mismo_que_trae_el_archivo(
        self, session: AsyncSession, redis
    ) -> None:
        ctx = await _entorno(session)
        for empresa in ("empresa_a", "empresa_a", "empresa_b"):
            await _carga(session, ctx, empresa=empresa)
        permisos = await _permisos(session, redis, ctx["operaciones"])
        spec = EspecificacionReporte(alcance=Alcance.NO_COMPLETADAS)

        conteo = await service.contar(session, permisos, spec)
        archivo = await service.generar(
            session, permisos, actor_user_id=ctx["operaciones"], spec=spec
        )

        assert conteo.total == archivo.total == 3
        assert conteo.por_empresa == [("Empresa A S.A.", 2), ("Empresa B S.A.", 1)]

    async def test_sin_permiso_de_lectura_no_hay_reporte(
        self, session: AsyncSession, redis
    ) -> None:
        ctx = await _entorno(session)
        permisos = await _permisos(session, redis, ctx["sin_rol"])

        with pytest.raises(SinPermiso):
            await service.contar(session, permisos, EspecificacionReporte())


class TestPrepararReporteDeAmvi:
    async def test_resuelve_empresas_por_nombre_y_avisa_lo_que_no_encuentra(
        self, session: AsyncSession, redis
    ) -> None:
        ctx = await _entorno(session)
        await _carga(session, ctx, empresa="empresa_a")
        await _carga(session, ctx, empresa="empresa_b")
        permisos = await _permisos(session, redis, ctx["operaciones"])

        resultado = await preparar_reporte(
            session,
            permisos,
            ctx["operaciones"],
            None,
            _argumentos(empresas=["Empresa B S.A.", "Inexistente"], formato="pdf"),
        )

        assert resultado["reporte"]["empresa_ids"] == [str(ctx["empresa_b"])]
        assert resultado["reporte"]["formato"] == "pdf"
        assert resultado["resumen"]["total"] == 1
        assert any("Inexistente" in a for a in resultado["advertencias"])

    async def test_un_cliente_no_puede_elegir_empresas(self, session: AsyncSession, redis) -> None:
        ctx = await _entorno(session)
        await _carga(session, ctx, empresa="empresa_a")
        await _carga(session, ctx, empresa="empresa_b")
        permisos = await _permisos(session, redis, ctx["cliente_a"])

        resultado = await preparar_reporte(
            session,
            permisos,
            ctx["cliente_a"],
            ctx["empresa_a"],
            _argumentos(empresas=["Empresa B S.A."], agrupar_por_empresa=True),
        )

        assert resultado["reporte"]["empresa_ids"] == []
        assert resultado["reporte"]["agrupar_por_empresa"] is False
        assert resultado["resumen"]["total"] == 1
        assert resultado["advertencias"]

    async def test_una_seleccion_por_numero_de_carga(self, session: AsyncSession, redis) -> None:
        ctx = await _entorno(session)
        elegida = await _carga(session, ctx, empresa="empresa_a")
        await _carga(session, ctx, empresa="empresa_a")
        permisos = await _permisos(session, redis, ctx["operaciones"])

        resultado = await preparar_reporte(
            session,
            permisos,
            ctx["operaciones"],
            None,
            _argumentos(
                alcance="seleccion",
                referencias=[await _numero(session, elegida), "SHP-1999-000001"],
                columnas=["peso", "no_existe"],
            ),
        )

        assert resultado["reporte"]["shipment_ids"] == [str(elegida)]
        assert resultado["reporte"]["columnas"] == ["peso"]
        assert resultado["resumen"]["total"] == 1
        assert len(resultado["advertencias"]) == 2

    async def test_una_referencia_de_varias_empresas_no_se_mezcla(
        self, session: AsyncSession, redis
    ) -> None:
        ctx = await _entorno(session)
        de_a = await _carga(session, ctx, empresa="empresa_a")
        de_b = await _carga(session, ctx, empresa="empresa_b")
        await _referencia(session, de_a, "INVOICE", "1001")
        await _referencia(session, de_b, "INVOICE", "1001")
        con_bl = await _carga(session, ctx, empresa="empresa_a")
        await _referencia(session, con_bl, "BL", "MSCU1234567")

        personal = await preparar_reporte(
            session,
            await _permisos(session, redis, ctx["operaciones"]),
            ctx["operaciones"],
            None,
            _argumentos(alcance="seleccion", referencias=["1001", "BL MSCU1234567"]),
        )
        # La factura repetida no entra; el BL sí, con o sin el prefijo.
        assert personal["reporte"]["shipment_ids"] == [str(con_bl)]
        assert any("varias cargas" in a for a in personal["advertencias"])

        # Para el cliente, la factura ajena no existe: no hay ambigüedad.
        cliente = await preparar_reporte(
            session,
            await _permisos(session, redis, ctx["cliente_a"]),
            ctx["cliente_a"],
            ctx["empresa_a"],
            _argumentos(alcance="seleccion", referencias=["1001"]),
        )
        assert cliente["reporte"]["shipment_ids"] == [str(de_a)]

    async def test_una_seleccion_sin_ninguna_carga_es_un_error(
        self, session: AsyncSession, redis
    ) -> None:
        ctx = await _entorno(session)
        permisos = await _permisos(session, redis, ctx["operaciones"])

        resultado = await preparar_reporte(
            session,
            permisos,
            ctx["operaciones"],
            None,
            _argumentos(alcance="seleccion", referencias=["SHP-1999-000001"]),
        )

        assert "error" in resultado


class TestHttp:
    async def test_el_cliente_descarga_solo_lo_suyo_y_queda_auditado(
        self,
        cliente: AsyncClient,
        entorno: dict,  # noqa: F811 -- la fixture importada arriba
        db_directa: AsyncSession,
    ) -> None:
        cabeceras = await _autenticar(cliente, entorno["email"])
        try:
            otra = await cliente.post(
                "/api/v1/reportes/vista-previa",
                json={"empresa_ids": [str(entorno["ajena"])]},
                headers=cabeceras,
            )
            assert otra.json()["total"] == 0

            r = await cliente.post("/api/v1/reportes", json={"formato": "xlsx"}, headers=cabeceras)

            assert r.status_code == 200
            assert r.headers["content-type"].startswith(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
            assert r.headers["content-disposition"].startswith('attachment; filename="amvarmar-')
            assert r.headers["cache-control"] == "no-store"
            hoja = load_workbook(BytesIO(r.content))["Cargas"]
            # Encabezado en la fila 4, tres cargas propias y la fila de totales.
            assert hoja.max_row == 4 + 3 + 1

            auditoria = (
                await db_directa.execute(
                    text("""
                        SELECT a.after_data, a.company_id FROM audit_logs a
                        JOIN users u ON u.id = a.actor_user_id
                        WHERE a.action = 'report.generated' AND u.email = :e
                    """),
                    {"e": entorno["email"]},
                )
            ).one()
            assert auditoria.after_data["total"] == 3
            assert auditoria.after_data["cargas_elegidas"] == 0
            assert "shipment_ids" not in auditoria.after_data
            assert auditoria.company_id == entorno["empresa"]
        finally:
            # `audit_logs` apunta a `users`: sin esto, el teardown de
            # `entorno` no puede borrar al usuario.
            await db_directa.execute(
                text("""
                    DELETE FROM audit_logs WHERE actor_user_id =
                        (SELECT id FROM users WHERE email = :e)
                """),
                {"e": entorno["email"]},
            )
            await db_directa.commit()
