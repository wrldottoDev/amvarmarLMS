"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, exigirDatos } from "@/lib/api/client";
import type { CargaResumen, PreferenciaColumnas } from "@/lib/api/tipos";
import { formatearFecha } from "@/lib/utilidades";
import { identificadorCarga } from "./identificador";

const clave = ["preferencias", "columnas"] as const;

// Empresa también: un cliente ve una sola, la columna sería la misma en cada fila.
const ocultasCliente = new Set(["empresa", "tracking", "carrier", "po", "container"]);

export function columnaPermitida(
  columna: string,
  esCliente: boolean,
  tipoOrigen?: "MIAMI" | "TRANSIT",
) {
  if (esCliente && ocultasCliente.has(columna)) return false;
  if (esCliente && tipoOrigen === "TRANSIT" && columna === "invoice") return false;
  // BL, AMVAR y FCL/LCL son de los reportes de tránsito: en Miami solo confunden.
  if (esCliente && tipoOrigen === "MIAMI" && ["bl", "amvar", "tipo_carga"].includes(columna)) {
    return false;
  }
  if (tipoOrigen === "TRANSIT" && columna === "fecha") return false;
  if (tipoOrigen !== "TRANSIT" && columna === "eta") return false;
  return true;
}

export function columnasParaListado(
  visibles: string[],
  esCliente: boolean,
  tipoOrigen?: "MIAMI" | "TRANSIT",
) {
  const resultado = visibles.filter((columna) =>
    columnaPermitida(columna, esCliente, tipoOrigen),
  );
  if (tipoOrigen !== "TRANSIT") return resultado;

  if (esCliente && !resultado.includes("bl")) resultado.splice(1, 0, "bl");
  if (!resultado.includes("shipper")) resultado.push("shipper");
  if (!resultado.includes("tipo_carga")) resultado.push("tipo_carga");
  if (!resultado.includes("eta")) resultado.push("eta");
  return resultado;
}

/** Columnas que no se pueden ocultar: las fijas y las que la vista exige. */
export function esFijaEnVista(
  columna: { clave: string; fija: boolean },
  esCliente: boolean,
  tipoOrigen?: "MIAMI" | "TRANSIT",
) {
  return (
    columna.fija ||
    (tipoOrigen === "TRANSIT" &&
      (columna.clave === "eta" ||
        columna.clave === "shipper" ||
        (esCliente && columna.clave === "bl")))
  );
}

/**
 * Nuevo orden guardado al soltar `columna` en la posición `destino` de lo que
 * se ve.
 *
 * La preferencia es una sola para todos los listados, y cada vista muestra un
 * subconjunto: lo que esta vista no muestra (Fecha en tránsito, Empresa para
 * un cliente) queda pegado detrás de la columna que tenía antes, así reordenar
 * en tránsito no desordena Miami. Las columnas que la vista agrega por su
 * cuenta solo se guardan si son la que se movió: guardarlas todas las haría
 * aparecer en las demás vistas.
 */
export function reordenar(
  guardadas: readonly string[],
  mostradas: readonly string[],
  columna: string,
  destino: number,
): string[] {
  const nuevas = mostradas.filter((c) => c !== columna);
  nuevas.splice(destino, 0, columna);

  const ancladas = new Map<string | null, string[]>();
  let ancla: string | null = null;
  for (const c of guardadas) {
    if (mostradas.includes(c)) ancla = c;
    else ancladas.set(ancla, [...(ancladas.get(ancla) ?? []), c]);
  }

  return [
    ...(ancladas.get(null) ?? []),
    ...nuevas
      .filter((c) => c === columna || guardadas.includes(c))
      .flatMap((c) => [c, ...(ancladas.get(c) ?? [])]),
  ];
}

/** En tránsito la columna de volumen se mide en metros cúbicos, no en CFTS. */
export function etiquetaColumna(clave: string, etiqueta: string, tipoOrigen?: "MIAMI" | "TRANSIT") {
  return tipoOrigen === "TRANSIT" && clave === "foots_cft" ? "Metro cúbico (m³)" : etiqueta;
}

export function usePreferenciaColumnas() {
  return useQuery({
    queryKey: clave,
    queryFn: async () =>
      exigirDatos(await api.GET("/api/v1/shipments/preferencias/columnas", {})),
    // Es preferencia de quien mira, no dato de negocio: no hace falta
    // refrescarla al volver a la pestaña.
    staleTime: 10 * 60 * 1000,
    refetchOnWindowFocus: false,
  });
}

export function useGuardarColumnas() {
  const cliente = useQueryClient();
  return useMutation({
    mutationFn: async (visibles: string[]) =>
      exigirDatos(
        await api.PUT("/api/v1/shipments/preferencias/columnas", { body: { visibles } }),
      ),
    // Al arrastrar, la columna tiene que quedar donde se soltó en el acto, no
    // cuando responda el servidor. Si falla, se vuelve a pedir la guardada.
    onMutate: (visibles) =>
      cliente.setQueryData(clave, (anterior: PreferenciaColumnas | undefined) =>
        anterior ? { ...anterior, visibles } : anterior,
      ),
    onError: () => cliente.invalidateQueries({ queryKey: clave }),
    onSuccess: (datos) => cliente.setQueryData(clave, datos),
  });
}

/**
 * Cómo se pinta cada columna.
 *
 * Vive acá y no dentro de la tabla para que agregar una columna sea tocar un
 * solo lugar: el backend la ofrece, esto dice cómo se ve, y la tabla no
 * necesita saber cuáles existen.
 */
export const contenidoColumna: Record<string, (carga: CargaResumen) => string> = {
  identificador: identificadorCarga,
  empresa: (c) => c.company_name || "—",
  invoice: (c) => c.invoice || "—",
  bl: (c) => c.bl || "—",
  amvar: (c) => c.amvar || "—",
  tipo_carga: (c) => c.load_type || "—",
  estado: (c) => c.status,
  shipper: (c) => c.shipper || "—",
  carrier: (c) => c.carrier || "—",
  foots_cft: (c) => (c.foots_cft != null ? `${c.foots_cft}` : "—"),
  tracking: (c) => c.tracking || "—",
  po: (c) => c.po || "—",
  container: (c) => c.container || "—",
  peso: (c) => {
    const kg = c.weight_kg != null ? `${c.weight_kg} kg` : null;
    const lb = c.weight_lb != null ? `${c.weight_lb} lb` : null;
    return [kg, lb].filter(Boolean).join(" · ") || "—";
  },
  peso_volumetrico: (c) => (c.volumetric_weight_kg != null ? `${c.volumetric_weight_kg} kg` : "—"),
  bultos: (c) => `${c.package_count}`,
  pendientes: () => "",
  fecha: (c) => formatearFecha(c.created_at),
  eta: (c) => formatearFecha(c.estimated_arrival_at),
};

/** Columnas que se alinean a la derecha por ser números. */
export const columnasNumericas = new Set(["foots_cft", "peso", "peso_volumetrico", "bultos"]);
