"use client";

import { Check, Columns3, Plus, RotateCcw } from "lucide-react";
import {
  columnaPermitida,
  columnasParaListado,
  etiquetaColumna,
  useGuardarColumnas,
  usePreferenciaColumnas,
} from "@/features/shipments/columnas";
import { clases } from "@/lib/utilidades";

/**
 * Elegir qué columnas se ven y en qué orden, como en el sistema viejo.
 *
 * Con trece columnas posibles no es un lujo: quien factura mira CFTS y peso,
 * quien rastrea mira tracking y WR. Obligar a los dos a la misma vista hace que
 * ninguno la tenga cómoda. El orden se cambia arrastrando los encabezados de la
 * tabla en el modo edición (ver `EncabezadoEditable`).
 */
export function BotonEditarColumnas({
  editando,
  alternar,
}: {
  editando: boolean;
  alternar: () => void;
}) {
  return (
    // En móvil la tabla se muestra como tarjetas, sin columnas que ordenar.
    <button
      type="button"
      className={clases(
        "hidden h-10 items-center gap-2 rounded-md border px-3 text-sm font-medium md:flex",
        editando
          ? "border-[var(--mar)] bg-[var(--marca-tenue)] text-[var(--mar)]"
          : "hover:bg-[var(--hover)]",
      )}
      onClick={alternar}
      aria-pressed={editando}
    >
      <Columns3 className="size-4" aria-hidden="true" />
      Editar columnas
    </button>
  );
}

/** Lo que no cabe en los encabezados: volver a mostrar, restablecer, terminar. */
export function BarraEdicionColumnas({
  tipoOrigen,
  esCliente = false,
  terminar,
}: {
  tipoOrigen?: "MIAMI" | "TRANSIT";
  esCliente?: boolean;
  terminar: () => void;
}) {
  const { data } = usePreferenciaColumnas();
  const guardar = useGuardarColumnas();

  if (!data) return null;

  const visibles = new Set(columnasParaListado(data.visibles, esCliente, tipoOrigen));
  const ocultas = data.disponibles.filter(
    (columna) =>
      columnaPermitida(columna.clave, esCliente, tipoOrigen) && !visibles.has(columna.clave),
  );

  return (
    <div className="hidden space-y-3 rounded-lg border border-dashed border-[var(--mar)] bg-[var(--marca-tenue)] p-4 md:block">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm">
          Arrastrá los encabezados para ordenarlos; con ✕ se ocultan. Se guarda para vos, no
          cambia lo que ven los demás.
        </p>
        <div className="flex gap-2">
          <button
            type="button"
            className="flex h-9 items-center gap-2 rounded-md border bg-[var(--superficie)] px-3 text-sm hover:bg-[var(--hover)]"
            onClick={() => guardar.mutate(data.disponibles.map((c) => c.clave))}
            title="Todas las columnas, en el orden original"
          >
            <RotateCcw className="size-3.5" aria-hidden="true" />
            Restablecer
          </button>
          <button
            type="button"
            className="flex h-9 items-center gap-2 rounded-md bg-[var(--mar)] px-3 text-sm font-semibold text-white hover:opacity-90"
            onClick={terminar}
          >
            <Check className="size-4" aria-hidden="true" />
            Listo
          </button>
        </div>
      </div>

      {ocultas.length ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold uppercase text-[var(--texto-secundario)]">
            Ocultas
          </span>
          {ocultas.map((columna) => (
            <button
              key={columna.clave}
              type="button"
              className="flex h-8 items-center gap-1 rounded-full border bg-[var(--superficie)] px-3 text-sm hover:border-[var(--mar)] hover:text-[var(--mar)]"
              // Al final: con un orden propio, "la posición del catálogo" ya no
              // significa nada. Desde ahí se arrastra adonde se quiera.
              onClick={() => guardar.mutate([...data.visibles, columna.clave])}
            >
              <Plus className="size-3.5" aria-hidden="true" />
              {etiquetaColumna(columna.clave, columna.etiqueta, tipoOrigen)}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
