"""Proveedor de IA determinístico, solo para Playwright (ADR-0012, Fase 3).

Nunca llama a la API real. `_fabrica_proveedor` (`copilot/router.py`) lo usa en
vez de `ProveedorOpenAI` cuando `settings.copilot_proveedor_falso` está
activo — y `Settings` (`app/core/config.py`) rechaza esa combinación fuera de
`environment=local`, así que no hay forma de que esto llegue a producción por
una variable de entorno olvidada.

No "entiende" nada: mira el último mensaje del actor con una regla fija (¿trae
un código de carga SHP-YYYY-NNNNNN?) para que un test de Playwright pueda
predecir la respuesta sin control sobre un modelo real. Sin estado propio:
todo lo que necesita sale de `entrada`, igual que el proveedor real con
`store=false` (ver `provider.py`).
"""

from __future__ import annotations

import json
import re
from typing import Any
from uuid import uuid4

from app.modules.copilot.provider import DescripcionFactura, LlamadaHerramienta, RespuestaProveedor

_PATRON_CARGA = re.compile(r"\bSHP-\d{4}-\d{6}\b")

_TEXTO_SIN_CODIGO = (
    "Soy AMVI de pruebas (proveedor falso, sin IA real). "
    "Preguntame por un código de carga (SHP-2026-000123) para buscarlo."
)


def _id_falso(prefijo: str) -> str:
    return f"{prefijo}_falso_{uuid4().hex[:8]}"


def _respuesta_de_texto(texto: str) -> RespuestaProveedor:
    return RespuestaProveedor(
        id=_id_falso("resp"),
        texto=texto,
        llamadas_herramientas=(),
        items_salida=(),
        tokens_entrada=0,
        tokens_salida=0,
    )


def _ultimo_mensaje_de_usuario(entrada: list[dict[str, Any]]) -> str:
    for item in reversed(entrada):
        if item.get("role") == "user":
            return str(item.get("content") or "")
    return ""


def _ultimo_resultado_de_herramienta(entrada: list[dict[str, Any]]) -> dict[str, Any] | None:
    for item in reversed(entrada):
        if item.get("type") == "function_call_output":
            return dict(json.loads(item["output"]))
    return None


class ProveedorFalsoDeterministico:
    """Un tool call a `buscar_cargas` si el mensaje trae un código de carga,
    texto directo si no. La segunda vuelta (con el resultado ya en `entrada`)
    siempre cierra en texto — nunca entra en el bucle de tool calls."""

    async def responder(
        self, *, entrada: list[dict[str, Any]], herramientas: list[dict[str, Any]]
    ) -> RespuestaProveedor:
        resultado_previo = _ultimo_resultado_de_herramienta(entrada)
        if resultado_previo is not None:
            return _respuesta_de_texto(_texto_desde_resultado(resultado_previo))

        mensaje = _ultimo_mensaje_de_usuario(entrada)
        ofrecidas = {h.get("name") for h in herramientas}
        if "reporte" in mensaje.lower() and "preparar_reporte" in ofrecidas:
            return _llamada("preparar_reporte", _argumentos_de_reporte(mensaje))

        coincidencia = _PATRON_CARGA.search(mensaje)
        if coincidencia and "buscar_cargas" in ofrecidas:
            return _llamada("buscar_cargas", {"q": coincidencia.group(0)})

        return _respuesta_de_texto(_TEXTO_SIN_CODIGO)

    async def describir_factura(
        self, *, media_type: str, contenido_base64: str
    ) -> DescripcionFactura:
        """Determinístico: siempre el mismo resultado, sin mirar el archivo —
        Playwright no necesita variar esto, solo que el flujo completo
        (preview → propuesta → confirmar) corra sin tocar la API real."""
        return DescripcionFactura(
            numero_guia="INV-FALSA-0001",
            proveedor="Proveedor de pruebas",
            monto=100.0,
            moneda="USD",
            cliente="Cliente de pruebas",
        )


def _argumentos_de_reporte(mensaje: str) -> dict[str, Any]:
    """Palabras clave fijas, no comprensión: lo justo para que un test pueda
    predecir qué reporte sale de cada frase."""
    texto = mensaje.lower()
    if "no completad" in texto or "pendiente" in texto:
        alcance = "no_completadas"
    elif "completad" in texto or "despachad" in texto:
        alcance = "despachos_completados"
    elif "tránsito" in texto or "transito" in texto:
        alcance = "transito_en_camino"
    elif "inventario" in texto:
        alcance = "inventario_miami"
    else:
        alcance = "todas"
    return {
        "alcance": alcance,
        "formato": "pdf" if "pdf" in texto else "xlsx",
        "empresas": [],
        "referencias": [],
        "columnas": [],
        "agrupar_por_empresa": "por empresa" in texto,
        "fecha_por": "despacho" if "despachad" in texto else "creacion",
        "desde": None,
        "hasta": None,
        "titulo": None,
    }


def _llamada(nombre: str, argumentos: dict[str, Any]) -> RespuestaProveedor:
    call_id = _id_falso("call")
    argumentos_json = json.dumps(argumentos)
    item_salida = {
        "type": "function_call",
        "call_id": call_id,
        "name": nombre,
        "arguments": argumentos_json,
    }
    return RespuestaProveedor(
        id=_id_falso("resp"),
        texto=None,
        llamadas_herramientas=(
            LlamadaHerramienta(call_id=call_id, nombre=nombre, argumentos_json=argumentos_json),
        ),
        items_salida=(item_salida,),
        tokens_entrada=0,
        tokens_salida=0,
    )


def _texto_desde_resultado(resultado: dict[str, Any]) -> str:
    if "error" in resultado:
        return f"No pude consultar eso: {resultado['error']}"

    if "reporte" in resultado:
        resumen = resultado["resumen"]
        return (
            f"Preparé «{resumen['titulo']}» en {resumen['formato']}: "
            f"{resumen['total']} cargas. Podés descargarlo o ajustarlo."
        )

    resultados = resultado.get("resultados") or []
    if not resultados:
        return "No encontré ninguna carga con ese código."

    primera = resultados[0]
    return f"La carga {primera['shipment_number']} está en estado {primera['estado']}."
