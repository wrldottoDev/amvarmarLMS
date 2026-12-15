"use client";

import { Check, FileSpreadsheet, FileText, Search } from "lucide-react";
import { useState } from "react";
import type { AlcanceReporte, FormatoReporte } from "@/features/reportes/reportes";
import { clases } from "@/lib/utilidades";

export function Seccion({
  titulo,
  ayuda,
  children,
}: {
  titulo: string;
  ayuda?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="space-y-3 rounded-lg border bg-[var(--superficie)] p-5">
      <div>
        <h2 className="text-sm font-bold text-[var(--texto)]">{titulo}</h2>
        {ayuda ? <p className="mt-0.5 text-sm text-[var(--texto-secundario)]">{ayuda}</p> : null}
      </div>
      {children}
    </section>
  );
}

/** Tarjetas de opción única: más fáciles de leer que un desplegable cuando
 * cada opción necesita su explicación. */
export function SelectorAlcance({
  alcances,
  valor,
  cambiar,
  seleccionadas,
}: {
  alcances: { clave: string; etiqueta: string; descripcion: string }[];
  valor: AlcanceReporte;
  cambiar: (alcance: AlcanceReporte) => void;
  /** Sin cargas elegidas, «Cargas seleccionadas» no tiene nada que mostrar. */
  seleccionadas: number;
}) {
  const visibles = alcances.filter((a) => a.clave !== "seleccion" || seleccionadas > 0);
  return (
    <div role="radiogroup" aria-label="Qué cargas" className="grid gap-2 sm:grid-cols-2">
      {visibles.map((alcance) => {
        const activo = alcance.clave === valor;
        return (
          <button
            key={alcance.clave}
            type="button"
            role="radio"
            aria-checked={activo}
            onClick={() => cambiar(alcance.clave as AlcanceReporte)}
            className={clases(
              "flex items-start gap-3 rounded-md border px-3 py-2.5 text-left transition-colors",
              activo
                ? "border-[var(--mar)] bg-[var(--mar-tenue)]"
                : "hover:border-[var(--mar)]/40 hover:bg-[var(--hover)]",
            )}
          >
            <span
              className={clases(
                "mt-0.5 grid size-4 shrink-0 place-items-center rounded-full border",
                activo ? "border-[var(--mar)] bg-[var(--mar)]" : "border-[var(--borde)]",
              )}
              aria-hidden="true"
            >
              {activo ? <span className="size-1.5 rounded-full bg-white" /> : null}
            </span>
            <span>
              <span className="block text-sm font-semibold">
                {alcance.clave === "seleccion"
                  ? `${alcance.etiqueta} (${seleccionadas})`
                  : alcance.etiqueta}
              </span>
              <span className="block text-xs text-[var(--texto-secundario)]">{alcance.descripcion}</span>
            </span>
          </button>
        );
      })}
    </div>
  );
}

export function SelectorEmpresas({
  empresas,
  elegidas,
  cambiar,
}: {
  empresas: { id: string; legal_name: string }[];
  elegidas: string[];
  cambiar: (ids: string[]) => void;
}) {
  const [filtro, setFiltro] = useState("");
  const marcadas = new Set(elegidas);
  const visibles = empresas.filter((e) =>
    e.legal_name.toLocaleLowerCase("es").includes(filtro.trim().toLocaleLowerCase("es")),
  );

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <label className="relative min-w-56 flex-1">
          <span className="sr-only">Buscar empresa</span>
          <Search
            className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-[var(--texto-secundario)]"
            aria-hidden="true"
          />
          <input
            className="h-10 w-full rounded-md border bg-[var(--superficie)] pl-9 pr-3 text-sm"
            placeholder="Buscar empresa"
            value={filtro}
            onChange={(evento) => setFiltro(evento.target.value)}
          />
        </label>
        <span className="text-sm text-[var(--texto-secundario)]">
          {elegidas.length ? `${elegidas.length} elegidas` : "Todas las empresas"}
        </span>
        {elegidas.length ? (
          <button
            type="button"
            className="text-sm font-medium text-[var(--mar)] hover:underline"
            onClick={() => cambiar([])}
          >
            Quitar filtro
          </button>
        ) : null}
      </div>
      <ul className="grid max-h-56 gap-0.5 overflow-y-auto rounded-md border p-1 sm:grid-cols-2">
        {visibles.map((empresa) => (
          <li key={empresa.id}>
            <label className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-sm hover:bg-[var(--hover)]">
              <input
                type="checkbox"
                className="size-4 accent-[var(--mar)]"
                checked={marcadas.has(empresa.id)}
                onChange={() =>
                  cambiar(
                    marcadas.has(empresa.id)
                      ? elegidas.filter((id) => id !== empresa.id)
                      : [...elegidas, empresa.id],
                  )
                }
              />
              <span className="truncate">{empresa.legal_name}</span>
            </label>
          </li>
        ))}
        {visibles.length === 0 ? (
          <li className="px-2 py-1.5 text-sm text-[var(--texto-secundario)]">Ninguna coincide.</li>
        ) : null}
      </ul>
    </div>
  );
}

export type ModoColumnas = "pantalla" | "todas" | "elegir";

export function ColumnasDelReporte({
  disponibles,
  modo,
  cambiarModo,
  elegidas,
  cambiarElegidas,
}: {
  disponibles: { clave: string; etiqueta: string; fija: boolean }[];
  modo: ModoColumnas;
  cambiarModo: (modo: ModoColumnas) => void;
  elegidas: string[];
  cambiarElegidas: (claves: string[]) => void;
}) {
  const opciones: { clave: ModoColumnas; etiqueta: string; ayuda: string }[] = [
    { clave: "pantalla", etiqueta: "Las de mi pantalla", ayuda: "Las mismas y en el mismo orden que tu listado." },
    { clave: "todas", etiqueta: "Todas", ayuda: "Todas las que tienen datos." },
    { clave: "elegir", etiqueta: "Elegir", ayuda: "Marcá las que querés." },
  ];
  const marcadas = new Set(elegidas);

  return (
    <div className="space-y-3">
      <div role="radiogroup" aria-label="Columnas" className="flex flex-wrap gap-2">
        {opciones.map((opcion) => (
          <button
            key={opcion.clave}
            type="button"
            role="radio"
            aria-checked={modo === opcion.clave}
            title={opcion.ayuda}
            onClick={() => cambiarModo(opcion.clave)}
            className={clases(
              "h-9 rounded-full border px-4 text-sm font-medium transition-colors",
              modo === opcion.clave
                ? "border-[var(--mar)] bg-[var(--mar)] text-white"
                : "hover:border-[var(--mar)]/40 hover:bg-[var(--hover)]",
            )}
          >
            {opcion.etiqueta}
          </button>
        ))}
      </div>
      {modo === "elegir" ? (
        <ul className="grid gap-1 sm:grid-cols-3">
          {disponibles.map((columna) => (
            <li key={columna.clave}>
              <label
                className={clases(
                  "flex items-center gap-2 rounded px-2 py-1.5 text-sm",
                  columna.fija ? "opacity-60" : "cursor-pointer hover:bg-[var(--hover)]",
                )}
                title={columna.fija ? "Siempre va: identifica la carga" : undefined}
              >
                <input
                  type="checkbox"
                  className="size-4 accent-[var(--mar)]"
                  checked={columna.fija || marcadas.has(columna.clave)}
                  disabled={columna.fija}
                  onChange={() =>
                    cambiarElegidas(
                      marcadas.has(columna.clave)
                        ? elegidas.filter((c) => c !== columna.clave)
                        : // En el orden del catálogo, como las ve la tabla.
                          disponibles
                            .map((c) => c.clave)
                            .filter((c) => marcadas.has(c) || c === columna.clave),
                    )
                  }
                />
                {columna.etiqueta}
              </label>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-[var(--texto-secundario)]">
          {opciones.find((o) => o.clave === modo)?.ayuda}
        </p>
      )}
    </div>
  );
}

export function SelectorFormato({
  valor,
  cambiar,
}: {
  valor: FormatoReporte;
  cambiar: (formato: FormatoReporte) => void;
}) {
  const formatos = [
    { clave: "xlsx" as const, etiqueta: "Excel", ayuda: "Para filtrar, ordenar y sumar.", Icono: FileSpreadsheet },
    { clave: "pdf" as const, etiqueta: "PDF", ayuda: "Para mandar o imprimir.", Icono: FileText },
  ];
  return (
    <div role="radiogroup" aria-label="Formato" className="grid grid-cols-2 gap-2">
      {formatos.map(({ clave, etiqueta, ayuda, Icono }) => {
        const activo = valor === clave;
        return (
          <button
            key={clave}
            type="button"
            role="radio"
            aria-checked={activo}
            onClick={() => cambiar(clave)}
            className={clases(
              "relative flex items-center gap-3 rounded-md border px-3 py-3 text-left transition-colors",
              activo
                ? "border-[var(--mar)] bg-[var(--mar-tenue)]"
                : "hover:border-[var(--mar)]/40 hover:bg-[var(--hover)]",
            )}
          >
            <Icono className="size-6 shrink-0 text-[var(--mar)]" aria-hidden="true" />
            <span>
              <span className="block text-sm font-semibold">{etiqueta}</span>
              <span className="block text-xs text-[var(--texto-secundario)]">{ayuda}</span>
            </span>
            {activo ? (
              <Check className="absolute right-2 top-2 size-4 text-[var(--mar)]" aria-hidden="true" />
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
