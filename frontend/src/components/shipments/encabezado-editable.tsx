"use client";

import { ChevronLeft, ChevronRight, GripVertical, X } from "lucide-react";
import { clases } from "@/lib/utilidades";

/**
 * Encabezado de columna en el modo edición: se arrastra para cambiarlo de
 * lugar. Las flechas hacen lo mismo con teclado o pantalla táctil, donde
 * arrastrar no funciona.
 */
export function EncabezadoEditable({
  clave,
  etiqueta,
  posicion,
  total,
  fija,
  arrastrada,
  indicador,
  numerica,
  empezar,
  pasar,
  soltar,
  terminar,
  mover,
  ocultar,
}: {
  clave: string;
  etiqueta: string;
  posicion: number;
  total: number;
  fija: boolean;
  arrastrada: boolean;
  /** De qué lado caería la columna arrastrada si se suelta acá. */
  indicador: "izquierda" | "derecha" | null;
  numerica: boolean;
  empezar: () => void;
  pasar: () => void;
  soltar: () => void;
  terminar: () => void;
  mover: (destino: number) => void;
  ocultar: () => void;
}) {
  const boton =
    "grid size-6 place-items-center rounded hover:bg-[var(--hover)] disabled:opacity-25 disabled:hover:bg-transparent";

  return (
    <th
      draggable
      onDragStart={(evento) => {
        evento.dataTransfer.effectAllowed = "move";
        // Firefox no empieza a arrastrar sin datos.
        evento.dataTransfer.setData("text/plain", clave);
        empezar();
      }}
      onDragOver={(evento) => {
        evento.preventDefault();
        pasar();
      }}
      onDrop={(evento) => {
        evento.preventDefault();
        soltar();
      }}
      onDragEnd={terminar}
      className={clases(
        "cursor-grab select-none whitespace-nowrap px-2 py-2 active:cursor-grabbing",
        arrastrada && "opacity-40",
        indicador === "izquierda" && "shadow-[inset_3px_0_0_var(--mar)]",
        indicador === "derecha" && "shadow-[inset_-3px_0_0_var(--mar)]",
      )}
    >
      <div
        className={clases(
          "flex items-center gap-1 rounded-md border border-dashed border-[var(--mar)] bg-[var(--superficie)] py-1 pl-1.5 pr-1",
          numerica && "justify-end",
        )}
      >
        <GripVertical className="size-3.5 shrink-0" aria-hidden="true" />
        <span className="mr-1">{etiqueta}</span>
        <button
          type="button"
          className={boton}
          disabled={posicion === 0}
          onClick={() => mover(posicion - 1)}
          aria-label={`Mover ${etiqueta} a la izquierda`}
        >
          <ChevronLeft className="size-3.5" aria-hidden="true" />
        </button>
        <button
          type="button"
          className={boton}
          disabled={posicion === total - 1}
          onClick={() => mover(posicion + 1)}
          aria-label={`Mover ${etiqueta} a la derecha`}
        >
          <ChevronRight className="size-3.5" aria-hidden="true" />
        </button>
        {fija ? null : (
          <button
            type="button"
            className={clases(boton, "hover:text-[var(--peligro)]")}
            onClick={ocultar}
            aria-label={`Ocultar ${etiqueta}`}
            title="Ocultar"
          >
            <X className="size-3.5" aria-hidden="true" />
          </button>
        )}
      </div>
    </th>
  );
}
