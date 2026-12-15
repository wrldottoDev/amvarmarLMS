"use client";

import { FileDown } from "lucide-react";
import { useRouter } from "next/navigation";
import { clases } from "@/lib/utilidades";
import { abrirEnReportes, type EspecificacionReporte } from "@/features/reportes/reportes";

/** Lleva a la pantalla de reportes con el pedido ya armado: la pestaña en la
 * que se está, o las cargas seleccionadas. */
export function BotonReporte({
  pedido,
  etiqueta = "Reporte",
  className,
}: {
  pedido: Partial<EspecificacionReporte>;
  etiqueta?: string;
  className?: string;
}) {
  const router = useRouter();
  return (
    <button
      type="button"
      className={clases(
        "flex h-10 items-center gap-2 rounded-md border bg-[var(--superficie)] px-3 text-sm font-medium hover:bg-[var(--hover)]",
        className,
      )}
      onClick={() => {
        abrirEnReportes(pedido);
        router.push("/reportes");
      }}
    >
      <FileDown className="size-4" aria-hidden="true" />
      {etiqueta}
    </button>
  );
}
