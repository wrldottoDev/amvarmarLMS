"use client";

import { useMutation } from "@tanstack/react-query";
import { AlertTriangle, Download, FileSpreadsheet, FileText, SlidersHorizontal } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { AvisoError } from "@/components/ui/aviso-error";
import { Boton } from "@/components/ui/boton";
import {
  abrirEnReportes,
  descargarReporte,
  type ReportePreparado,
} from "@/features/reportes/reportes";

/**
 * Un reporte que AMVI preparó: qué trae, cuántas cargas y dos salidas —
 * descargarlo así o abrirlo en la pantalla de reportes para cambiar algo.
 * No escribe nada: descargar es la misma llamada que hace la pantalla.
 */
export function TarjetaReporte({ preparado }: { preparado: ReportePreparado }) {
  const router = useRouter();
  const ruta = usePathname();
  const { reporte, resumen, advertencias } = preparado;
  const descargar = useMutation({ mutationFn: () => descargarReporte(reporte) });
  const Icono = reporte.formato === "pdf" ? FileText : FileSpreadsheet;
  const vacio = resumen.total === 0;

  return (
    <div className="space-y-3 rounded-lg border border-[var(--mar)]/30 bg-[var(--mar-tenue)] p-3">
      <div className="flex items-start gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-md bg-[var(--mar)] text-white">
          <Icono className="size-4.5" aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <p className="text-sm font-semibold text-[var(--texto)]">{resumen.titulo}</p>
          <p className="text-xs text-[var(--texto-secundario)]">
            {resumen.formato} · {resumen.total.toLocaleString("es-CR")}{" "}
            {resumen.total === 1 ? "carga" : "cargas"}
            {reporte.agrupar_por_empresa ? " · una hoja por empresa" : ""}
          </p>
        </div>
      </div>

      {resumen.por_empresa.length > 1 ? (
        <ul className="grid gap-0.5 text-xs text-[var(--texto-secundario)]">
          {resumen.por_empresa.slice(0, 5).map((fila) => (
            <li key={fila.empresa} className="flex justify-between gap-2">
              <span className="truncate">{fila.empresa}</span>
              <span className="tabular-nums">{fila.cargas}</span>
            </li>
          ))}
          {resumen.por_empresa.length > 5 ? (
            <li>y {resumen.por_empresa.length - 5} empresas más</li>
          ) : null}
        </ul>
      ) : null}

      {[...advertencias, ...(resumen.truncado ? ["Llegó al máximo de filas: acotá los filtros."] : [])].map(
        (texto) => (
          <p key={texto} className="flex gap-1.5 text-xs text-[var(--advertencia)]">
            <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
            {texto}
          </p>
        ),
      )}

      {descargar.error ? <AvisoError error={descargar.error} /> : null}

      <div className="flex flex-wrap gap-2">
        <Boton
          className="min-h-9 px-3"
          cargando={descargar.isPending}
          disabled={vacio}
          onClick={() => descargar.mutate()}
        >
          <Download className="size-4" aria-hidden="true" />
          Descargar
        </Boton>
        <Boton
          variante="secundario"
          className="min-h-9 px-3"
          onClick={() => {
            abrirEnReportes(reporte);
            if (ruta !== "/reportes") router.push("/reportes");
          }}
        >
          <SlidersHorizontal className="size-4" aria-hidden="true" />
          Ajustar
        </Boton>
      </div>
    </div>
  );
}
