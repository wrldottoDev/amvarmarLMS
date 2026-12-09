"use client";

import { ArrowRight, EyeOff } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { BadgeEstado, BadgePendientes } from "./badges-carga";
import { EncabezadoEditable } from "./encabezado-editable";
import { TransicionCarga } from "./transicion-carga";
import {
  columnasParaListado,
  columnasNumericas,
  contenidoColumna,
  esFijaEnVista,
  etiquetaColumna,
  reordenar,
  useGuardarColumnas,
  usePreferenciaColumnas,
} from "@/features/shipments/columnas";
import type { CargaResumen } from "@/lib/api/tipos";
import { clases, formatearFecha } from "@/lib/utilidades";
import { identificadorCarga, identificadorConFactura } from "@/features/shipments/identificador";
import { ubicacionParaCliente } from "@/features/shipments/vocabulario";

/**
 * Cómo se identifica una carga en pantalla.
 *
 * Lo de Miami lleva Warehouse Receipt; tránsito va por BL. Ese es el orden
 * en que la gente la busca, así que ese es el orden en que se muestra. El
 * El número interno no se muestra: no corresponde a ningún papel comercial.
 */
function referencia(carga: CargaResumen) {
  return identificadorCarga(carga);
}

function cantidadPendiente(carga: CargaResumen, esCliente: boolean) {
  return esCliente ? carga.client_action_required_count : carga.open_requirements_count;
}

export function ListadoCargas({
  cargas,
  esCliente,
  empresaVisible = false,
  soloLectura = false,
  seleccionadas,
  alternarSeleccion,
  alternarTodas,
  esSeleccionable = () => true,
  tipoOrigen,
  editandoColumnas = false,
}: {
  cargas: CargaResumen[];
  esCliente: boolean;
  empresaVisible?: boolean;
  /** Historial de despachos (ADR-0007): una carga archivada no admite cambios
   * de estado, así que el badge de estado no abre el modal de transición. */
  soloLectura?: boolean;
  seleccionadas?: ReadonlySet<string>;
  alternarSeleccion?: (carga: CargaResumen) => void;
  alternarTodas?: () => void;
  /** Filas que no se pueden marcar (en el inventario, lo que no está almacenado). */
  esSeleccionable?: (carga: CargaResumen) => boolean;
  tipoOrigen?: "MIAMI" | "TRANSIT";
  /** Modo edición: los encabezados se arrastran, se mueven y se ocultan. */
  editandoColumnas?: boolean;
}) {
  const { data: preferencia } = usePreferenciaColumnas();
  const guardarColumnas = useGuardarColumnas();
  const [arrastrada, setArrastrada] = useState<string | null>(null);
  const [sobre, setSobre] = useState<string | null>(null);

  // Mientras carga la preferencia se usan las columnas mínimas, para que la
  // tabla no salte de ancho al llegar la respuesta.
  const visibles = preferencia?.visibles ?? ["identificador", "estado", "pendientes"];
  const definiciones = new Map(preferencia?.disponibles.map((c) => [c.clave, c]) ?? []);

  // Un cliente ve una sola empresa: la columna sería la misma en cada fila.
  const columnas = columnasParaListado(
    visibles.filter((c) => c !== "empresa" || (empresaVisible && !esCliente)),
    esCliente,
    tipoOrigen,
  );
  const etiqueta = (clave: string) =>
    etiquetaColumna(clave, definiciones.get(clave)?.etiqueta ?? clave, tipoOrigen);
  const mover = (clave: string, destino: number) =>
    guardarColumnas.mutate(reordenar(visibles, columnas, clave, destino));
  const terminarArrastre = () => {
    setArrastrada(null);
    setSobre(null);
  };
  const seleccionHabilitada = Boolean(seleccionadas && alternarSeleccion && alternarTodas);
  const marcables = cargas.filter(esSeleccionable);
  const todasSeleccionadas =
    marcables.length > 0 && marcables.every((carga) => seleccionadas?.has(carga.id));

  return (
    <>
      <div className="hidden overflow-hidden rounded-lg border bg-[var(--superficie)] md:block">
        <div className="relative overflow-x-auto">
          <table className="w-full border-collapse text-left">
            <thead className="border-b bg-[var(--hover)] text-xs font-bold uppercase text-[var(--texto-secundario)]">
              <tr>
                {seleccionHabilitada ? (
                  <th className="w-12 px-4 py-3">
                    <input type="checkbox" className="size-4 accent-[var(--mar)]" checked={todasSeleccionadas} onChange={alternarTodas} aria-label="Seleccionar todas las cargas visibles" />
                  </th>
                ) : null}
                {columnas.map((clave, posicion) =>
                  editandoColumnas ? (
                    <EncabezadoEditable
                      key={clave}
                      clave={clave}
                      etiqueta={etiqueta(clave)}
                      posicion={posicion}
                      total={columnas.length}
                      fija={esFijaEnVista(
                        definiciones.get(clave) ?? { clave, fija: false },
                        esCliente,
                        tipoOrigen,
                      )}
                      numerica={columnasNumericas.has(clave)}
                      arrastrada={arrastrada === clave}
                      indicador={
                        arrastrada && sobre === clave && arrastrada !== clave
                          ? columnas.indexOf(arrastrada) < posicion
                            ? "derecha"
                            : "izquierda"
                          : null
                      }
                      empezar={() => setArrastrada(clave)}
                      pasar={() => setSobre(clave)}
                      soltar={() => {
                        if (arrastrada && arrastrada !== clave) mover(arrastrada, posicion);
                        terminarArrastre();
                      }}
                      terminar={terminarArrastre}
                      mover={(destino) => mover(clave, destino)}
                      ocultar={() => guardarColumnas.mutate(visibles.filter((c) => c !== clave))}
                    />
                  ) : (
                    <th
                      key={clave}
                      className={clases(
                        "whitespace-nowrap px-4 py-3",
                        columnasNumericas.has(clave) && "text-right",
                      )}
                    >
                      {etiqueta(clave)}
                    </th>
                  ),
                )}
                <th className="w-12 px-3 py-3">
                  <span className="sr-only">Ver</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {cargas.map((carga) => (
                <tr
                  key={carga.id}
                  className={clases("group hover:bg-[var(--hover)]", carga.hidden_at && "opacity-55")}
                >
                  {seleccionHabilitada ? (
                    <td className="px-4 py-3.5">
                      <input type="checkbox" className="size-4 accent-[var(--mar)] disabled:opacity-30" disabled={!esSeleccionable(carga)} checked={seleccionadas?.has(carga.id) ?? false} onChange={() => alternarSeleccion?.(carga)} aria-label={`Seleccionar carga ${referencia(carga)}`} />
                    </td>
                  ) : null}
                  {columnas.map((clave) => (
                    <td
                      key={clave}
                      className={clases(
                        "px-4 py-3.5 text-sm",
                        columnasNumericas.has(clave) && "text-right tabular-nums",
                      )}
                    >
                      <Celda clave={clave} carga={carga} esCliente={esCliente} soloLectura={soloLectura} tipoOrigen={tipoOrigen} />
                    </td>
                  ))}
                  <td className="px-3 py-3.5">
                    <Link
                      href={`/shipments/${carga.id}`}
                      className="grid size-9 place-items-center rounded-md text-[var(--mar)] opacity-60 hover:bg-[var(--marca-tenue)] group-hover:opacity-100"
                      title="Ver carga"
                      aria-label={`Ver carga ${referencia(carga)}`}
                    >
                      <ArrowRight className="size-4" />
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* En móvil una tabla de trece columnas es inusable: se muestra lo que
          identifica la carga y su estado, que es con lo que se decide si abrirla. */}
      <ul className="grid gap-2 md:hidden">
        {cargas.map((carga) => (
          <li key={carga.id}>
            <div
              className={clases(
                "flex items-center gap-3 rounded-lg border bg-[var(--superficie)] px-4 py-3.5",
                carga.hidden_at && "opacity-55",
              )}
            >
              {seleccionHabilitada ? (
                <input type="checkbox" className="size-4 shrink-0 accent-[var(--mar)] disabled:opacity-30" disabled={!esSeleccionable(carga)} checked={seleccionadas?.has(carga.id) ?? false} onChange={() => alternarSeleccion?.(carga)} aria-label={`Seleccionar carga ${referencia(carga)}`} />
              ) : null}
              <Link href={`/shipments/${carga.id}`} className="min-w-0 flex-1">
                <strong className="block text-sm">{identificadorConFactura(carga)}</strong>
                <span className="block text-xs text-[var(--texto-secundario)]">
                  {tipoOrigen === "TRANSIT"
                    ? `${carga.shipper || "Proveedor sin indicar"} · ETA ${formatearFecha(carga.estimated_arrival_at)}`
                    : `${carga.origin.location_code} → ${carga.destination.location_code} · ${formatearFecha(carga.created_at)}`}
                </span>
              </Link>
              {esCliente ? (
                <BadgeEstado estado={carga.status} ubicacion={ubicacionParaCliente(carga)} />
              ) : soloLectura ? (
                <BadgeEstado estado={carga.status} />
              ) : (
                <TransicionCarga
                  cargaId={carga.id}
                  estado={carga.status}
                  rowVersion={carga.row_version}
                  modo="badge"
                />
              )}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}

function Celda({
  clave,
  carga,
  esCliente,
  soloLectura,
  tipoOrigen,
}: {
  clave: string;
  carga: CargaResumen;
  esCliente: boolean;
  soloLectura: boolean;
  tipoOrigen?: "MIAMI" | "TRANSIT";
}) {
  if (clave === "identificador") {
    return (
      <span className="flex items-center gap-1.5">
        {carga.hidden_at ? (
          <EyeOff
            className="size-3.5 shrink-0 text-[var(--texto-secundario)]"
            aria-label="Oculta"
          />
        ) : null}
        <Link
          href={`/shipments/${carga.id}`}
          className="font-semibold text-[var(--mar)] hover:underline"
        >
          {referencia(carga)}
        </Link>
      </span>
    );
  }

  if (clave === "estado") {
    if (esCliente) {
      return <BadgeEstado estado={carga.status} ubicacion={ubicacionParaCliente(carga)} />;
    }
    return soloLectura ? (
      <BadgeEstado estado={carga.status} />
    ) : (
      <TransicionCarga
        cargaId={carga.id}
        estado={carga.status}
        rowVersion={carga.row_version}
        modo="badge"
      />
    );
  }
  if (clave === "pendientes")
    return (
      <BadgePendientes
        cantidad={cantidadPendiente(carga, esCliente)}
        etiqueta={esCliente && tipoOrigen !== "TRANSIT" ? "sugerido" : "pendiente"}
      />
    );

  if (clave === "foots_cft" && tipoOrigen === "TRANSIT") {
    return <span>{carga.volume_m3 != null ? `${carga.volume_m3} m³` : "—"}</span>;
  }

  const valor = contenidoColumna[clave]?.(carga) ?? "—";
  return <span className={valor === "—" ? "text-[var(--texto-secundario)]" : ""}>{valor}</span>;
}
