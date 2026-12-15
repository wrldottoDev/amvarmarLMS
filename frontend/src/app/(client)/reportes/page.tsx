"use client";

import { useMutation } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Download, FileBarChart } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { PanelAmviReporte } from "@/components/reportes/panel-amvi-reporte";
import {
  ColumnasDelReporte,
  type ModoColumnas,
  Seccion,
  SelectorAlcance,
  SelectorEmpresas,
  SelectorFormato,
} from "@/components/reportes/secciones-reporte";
import { AvisoError } from "@/components/ui/aviso-error";
import { Boton } from "@/components/ui/boton";
import { CargandoPagina } from "@/components/ui/estados-pagina";
import { useEmpresas } from "@/features/admin/consultas";
import {
  descargarReporte,
  EVENTO_REPORTE,
  type EspecificacionReporte,
  especificacionPorDefecto,
  leerPendiente,
  olvidarPendiente,
  useOpcionesReporte,
  useVistaPrevia,
} from "@/features/reportes/reportes";
import { usePreferenciaColumnas } from "@/features/shipments/columnas";

/** Un pedido que nombra columnas se muestra como «Elegir»; uno que no, como
 * «Todas»; sin pedido, las de la pantalla de cada persona. */
function modoDe(pedido: EspecificacionReporte | null): ModoColumnas {
  if (!pedido) return "pantalla";
  return pedido.columnas?.length ? "elegir" : "todas";
}

/**
 * Reportes de cargas en Excel o PDF.
 *
 * Todo lo que se elige acá es lo mismo que AMVI puede preparar: el panel de
 * la derecha vuelca su pedido en este formulario, y desde una pestaña o las
 * cargas seleccionadas se llega con el pedido ya armado.
 */
export default function PaginaReportes() {
  const opciones = useOpcionesReporte();
  const preferencia = usePreferenciaColumnas();
  const puedeElegirEmpresas = opciones.data?.puede_elegir_empresas ?? false;
  const empresas = useEmpresas(false, puedeElegirEmpresas);

  // Un pedido que llega armado (AMVI, una pestaña, la selección) arranca el
  // formulario ya lleno.
  const [inicial] = useState(leerPendiente);
  const [spec, setSpec] = useState<EspecificacionReporte>(inicial ?? especificacionPorDefecto());
  const [modoColumnas, setModoColumnas] = useState<ModoColumnas>(() => modoDe(inicial));
  const [elegidas, setElegidas] = useState<string[]>(inicial?.columnas ?? []);

  const cambiar = (cambios: Partial<EspecificacionReporte>) =>
    setSpec((actual) => ({ ...actual, ...cambios }));

  const aplicar = useCallback((pedido: EspecificacionReporte) => {
    setSpec({ ...especificacionPorDefecto(), ...pedido });
    setModoColumnas(modoDe(pedido));
    if (pedido.columnas?.length) setElegidas(pedido.columnas);
  }, []);

  // Con la pantalla ya abierta, «Ajustar» en el chat avisa por evento.
  useEffect(() => {
    olvidarPendiente();
    const alLlegar = (evento: Event) => {
      olvidarPendiente();
      aplicar((evento as CustomEvent<EspecificacionReporte>).detail);
    };
    window.addEventListener(EVENTO_REPORTE, alLlegar);
    return () => window.removeEventListener(EVENTO_REPORTE, alLlegar);
  }, [aplicar]);

  const columnas =
    modoColumnas === "todas"
      ? null
      : modoColumnas === "pantalla"
        ? (preferencia.data?.visibles ?? null)
        : elegidas;
  const pedido: EspecificacionReporte = { ...spec, columnas };
  const vistaPrevia = useVistaPrevia(pedido);
  const descargar = useMutation({ mutationFn: () => descargarReporte(pedido) });

  if (opciones.isPending) return <CargandoPagina texto="Preparando reportes" />;
  if (opciones.error) return <AvisoError error={opciones.error} />;

  const total = vistaPrevia.data?.total ?? 0;
  const formatoPdf = spec.formato === "pdf";

  return (
    <div className="space-y-6">
      <header>
        <p className="text-xs font-bold uppercase text-[var(--marca)]">Reportes</p>
        <h1 className="mt-1 text-2xl font-bold">Reportes de cargas</h1>
        <p className="mt-1 text-sm text-[var(--texto-secundario)]">
          Elegí qué cargas, qué columnas y el formato. O pedíselo a AMVI con tus palabras.
        </p>
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="space-y-4">
          <Seccion titulo="¿Qué cargas?">
            <SelectorAlcance
              alcances={opciones.data.alcances}
              valor={spec.alcance ?? "todas"}
              cambiar={(alcance) => cambiar({ alcance })}
              seleccionadas={spec.shipment_ids?.length ?? 0}
            />
          </Seccion>

          {puedeElegirEmpresas ? (
            <Seccion titulo="Empresas" ayuda="Sin marcar ninguna, salen todas.">
              <SelectorEmpresas
                empresas={empresas.data ?? []}
                elegidas={spec.empresa_ids ?? []}
                cambiar={(empresa_ids) => cambiar({ empresa_ids })}
              />
              <label className="flex cursor-pointer items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="size-4 accent-[var(--mar)]"
                  checked={spec.agrupar_por_empresa ?? false}
                  onChange={(evento) => cambiar({ agrupar_por_empresa: evento.target.checked })}
                />
                {formatoPdf ? "Una sección por empresa en el PDF" : "Una hoja de Excel por empresa"}
              </label>
            </Seccion>
          ) : null}

          <Seccion titulo="Fechas" ayuda="Opcional. Sin fechas, salen todas.">
            <div className="flex flex-wrap items-end gap-3">
              <label className="grid gap-1.5 text-sm font-medium">
                Fecha de
                <select
                  className="h-10 rounded-md border bg-[var(--superficie)] px-3 text-sm"
                  value={spec.fecha_por ?? "creacion"}
                  onChange={(evento) =>
                    cambiar({ fecha_por: evento.target.value as "creacion" | "despacho" })
                  }
                >
                  <option value="creacion">Creación de la carga</option>
                  <option value="despacho">Despacho desde Miami</option>
                </select>
              </label>
              {(
                [
                  ["desde", "Desde"],
                  ["hasta", "Hasta"],
                ] as const
              ).map(([clave, etiqueta]) => (
                <label key={clave} className="grid gap-1.5 text-sm font-medium">
                  {etiqueta}
                  <input
                    type="date"
                    className="h-10 rounded-md border bg-[var(--superficie)] px-3 text-sm"
                    value={spec[clave] ?? ""}
                    onChange={(evento) => cambiar({ [clave]: evento.target.value || null })}
                  />
                </label>
              ))}
            </div>
          </Seccion>

          <Seccion titulo="Columnas">
            <ColumnasDelReporte
              disponibles={opciones.data.columnas}
              modo={modoColumnas}
              cambiarModo={(modo) => {
                setModoColumnas(modo);
                if (modo === "elegir" && !elegidas.length) {
                  setElegidas(preferencia.data?.visibles ?? []);
                }
              }}
              elegidas={elegidas}
              cambiarElegidas={setElegidas}
            />
          </Seccion>

          <Seccion titulo="Formato y título">
            <SelectorFormato valor={spec.formato ?? "xlsx"} cambiar={(formato) => cambiar({ formato })} />
            <label className="grid gap-1.5 text-sm font-medium">
              Título (opcional)
              <input
                className="h-10 rounded-md border bg-[var(--superficie)] px-3 text-sm"
                maxLength={120}
                placeholder="Por defecto, el nombre de lo que elegiste"
                value={spec.titulo ?? ""}
                onChange={(evento) => cambiar({ titulo: evento.target.value || null })}
              />
            </label>
          </Seccion>
        </div>

        <aside className="space-y-4 lg:sticky lg:top-[calc(var(--header-h)+1.5rem)]">
          <PanelAmviReporte aplicar={aplicar} />

          <section className="space-y-4 rounded-lg border border-[var(--mar)]/30 bg-[var(--superficie)] p-5">
            <div className="flex items-center gap-3">
              <span className="grid size-10 place-items-center rounded-md bg-[var(--mar-tenue)] text-[var(--mar)]">
                <FileBarChart className="size-5" aria-hidden="true" />
              </span>
              <div>
                <p className="text-2xl font-bold tabular-nums leading-none">
                  {total.toLocaleString("es-CR")}
                </p>
                <p className="text-sm text-[var(--texto-secundario)]">
                  {total === 1 ? "carga en el reporte" : "cargas en el reporte"}
                  {vistaPrevia.isFetching ? "…" : ""}
                </p>
              </div>
            </div>

            {vistaPrevia.data && vistaPrevia.data.por_empresa.length > 1 ? (
              <ul className="grid gap-1 text-sm">
                {vistaPrevia.data.por_empresa.slice(0, 6).map((fila) => (
                  <li key={fila.empresa} className="flex justify-between gap-2">
                    <span className="truncate text-[var(--texto-secundario)]">{fila.empresa}</span>
                    <span className="tabular-nums">{fila.cargas}</span>
                  </li>
                ))}
                {vistaPrevia.data.por_empresa.length > 6 ? (
                  <li className="text-[var(--texto-secundario)]">
                    y {vistaPrevia.data.por_empresa.length - 6} empresas más
                  </li>
                ) : null}
              </ul>
            ) : null}

            {vistaPrevia.data?.truncado ? (
              <p className="flex gap-1.5 text-sm text-[var(--advertencia)]">
                <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                Pasa de {opciones.data.limite_filas.toLocaleString("es-CR")} cargas: acotá con
                empresas o fechas.
              </p>
            ) : null}
            {vistaPrevia.error ? <AvisoError error={vistaPrevia.error} /> : null}
            {descargar.error ? <AvisoError error={descargar.error} /> : null}
            {descargar.isSuccess ? (
              <p className="flex gap-1.5 text-sm text-[var(--exito)]">
                <CheckCircle2 className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                Descargado: {descargar.data}
              </p>
            ) : null}

            <Boton
              className="w-full"
              cargando={descargar.isPending}
              disabled={total === 0 || Boolean(vistaPrevia.error)}
              onClick={() => descargar.mutate()}
            >
              <Download className="size-4" aria-hidden="true" />
              Descargar {formatoPdf ? "PDF" : "Excel"}
            </Boton>
          </section>
        </aside>
      </div>
    </div>
  );
}
