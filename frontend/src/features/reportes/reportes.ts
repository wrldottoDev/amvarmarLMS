"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, exigirDatos } from "@/lib/api/client";
import type { components } from "@/lib/api/generated";

export type EspecificacionReporte = components["schemas"]["EspecificacionReporte"];
export type AlcanceReporte = NonNullable<EspecificacionReporte["alcance"]>;
export type FormatoReporte = NonNullable<EspecificacionReporte["formato"]>;

/** Lo que devuelve `preparar_reporte` de AMVI: el pedido ya armado y cuántas
 * cargas saldrían. Espejo del ejecutor `copilot/executor_reportes.py`. */
export interface ReportePreparado {
  reporte: EspecificacionReporte;
  resumen: {
    titulo: string;
    contenido: string;
    formato: string;
    total: number;
    truncado: boolean;
    por_empresa: { empresa: string; cargas: number }[];
  };
  advertencias: string[];
}

export function especificacionPorDefecto(): EspecificacionReporte {
  return {
    formato: "xlsx",
    alcance: "todas",
    empresa_ids: [],
    shipment_ids: [],
    columnas: null,
    agrupar_por_empresa: false,
    fecha_por: "creacion",
    desde: null,
    hasta: null,
    titulo: null,
  };
}

/** El reporte que corresponde a la pestaña desde la que se pide. */
export function alcanceDeVista(
  tipoOrigen: "MIAMI" | "TRANSIT" | undefined,
  vista: string | null,
): AlcanceReporte {
  if (tipoOrigen === "MIAMI") {
    const porVista: Record<string, AlcanceReporte> = {
      despacho: "en_despacho",
      completados: "despachos_completados",
      todas: "miami_todas",
    };
    return porVista[vista ?? ""] ?? "inventario_miami";
  }
  if (tipoOrigen === "TRANSIT") {
    // Las claves de las pestañas de `/transito`: `camino` y `destino`.
    return vista === "destino" ? "transito_completado" : "transito_en_camino";
  }
  return "todas";
}

export function useOpcionesReporte() {
  return useQuery({
    queryKey: ["reportes", "opciones"],
    queryFn: async () => exigirDatos(await api.GET("/api/v1/reportes/opciones", {})),
    staleTime: 10 * 60 * 1000,
  });
}

/** Lo único que cambia cuántas cargas salen. El formato, el título o las
 * columnas no: escribir el título no debe disparar un conteo por tecla. */
export function claveDeConteo(spec: EspecificacionReporte): Partial<EspecificacionReporte> {
  return {
    alcance: spec.alcance,
    empresa_ids: spec.empresa_ids,
    shipment_ids: spec.shipment_ids,
    fecha_por: spec.fecha_por,
    desde: spec.desde,
    hasta: spec.hasta,
  };
}

function useDemorado<T>(valor: T, milisegundos: number): T {
  const [demorado, setDemorado] = useState(valor);
  useEffect(() => {
    const temporizador = setTimeout(() => setDemorado(valor), milisegundos);
    return () => clearTimeout(temporizador);
  }, [valor, milisegundos]);
  return demorado;
}

/** Cuántas cargas saldrían. Mientras se recalcula se sigue mostrando el número
 * anterior: que el contador parpadee a cero en cada clic distrae. */
export function useVistaPrevia(spec: EspecificacionReporte) {
  const clave = useDemorado(JSON.stringify(claveDeConteo(spec)), 400);
  return useQuery({
    queryKey: ["reportes", "vista-previa", clave],
    queryFn: async () =>
      exigirDatos(
        await api.POST("/api/v1/reportes/vista-previa", {
          body: JSON.parse(clave) as EspecificacionReporte,
        }),
      ),
    placeholderData: keepPreviousData,
  });
}

export function nombreDeArchivo(disposicion: string | null, respaldo: string): string {
  const utf8 = disposicion?.match(/filename\*=UTF-8''([^;]+)/i);
  if (utf8) return decodeURIComponent(utf8[1]);
  const simple = disposicion?.match(/filename="([^"]+)"/i);
  return simple ? simple[1] : respaldo;
}

/** Arma el archivo en el servidor y lo descarga con el nombre que eligió él. */
export async function descargarReporte(spec: EspecificacionReporte): Promise<string> {
  const resultado = await api.POST("/api/v1/reportes", { body: spec, parseAs: "blob" });
  const archivo = exigirDatos(resultado) as Blob;
  const nombre = nombreDeArchivo(
    resultado.response.headers.get("Content-Disposition"),
    `reporte.${spec.formato ?? "xlsx"}`,
  );

  const url = URL.createObjectURL(archivo);
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = nombre;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  // El navegador ya copió el blob a la descarga: liberar la memoria.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return nombre;
}

const CLAVE_PENDIENTE = "amvarmar:reporte-pendiente";
export const EVENTO_REPORTE = "amvarmar:reporte";

/** Deja un pedido para que la pantalla de reportes lo cargue: desde AMVI
 * («Ajustar»), desde una pestaña o desde las cargas seleccionadas. Si la
 * pantalla ya está abierta, el evento le avisa sin recargar. */
export function abrirEnReportes(spec: Partial<EspecificacionReporte>) {
  const completa = { ...especificacionPorDefecto(), ...spec };
  sessionStorage.setItem(CLAVE_PENDIENTE, JSON.stringify(completa));
  window.dispatchEvent(new CustomEvent(EVENTO_REPORTE, { detail: completa }));
}

/** Solo lee: en modo estricto React llama dos veces al inicializador del
 * estado, y si leer borrara, la segunda vuelta no encontraría nada. */
export function leerPendiente(): EspecificacionReporte | null {
  if (typeof window === "undefined") return null;
  const guardado = sessionStorage.getItem(CLAVE_PENDIENTE);
  if (!guardado) return null;
  try {
    return { ...especificacionPorDefecto(), ...(JSON.parse(guardado) as EspecificacionReporte) };
  } catch {
    return null;
  }
}

export function olvidarPendiente() {
  sessionStorage.removeItem(CLAVE_PENDIENTE);
}
