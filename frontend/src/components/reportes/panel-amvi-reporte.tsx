"use client";

import { AlertTriangle, Bot, Loader2, Send } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useCapacidadesAsistente } from "@/features/copilot/consultas";
import { useChatAsistente } from "@/features/copilot/usar-chat";
import type { EspecificacionReporte } from "@/features/reportes/reportes";

const EJEMPLOS = [
  "Inventario de Miami por empresa, en Excel",
  "Despachos completados de noviembre en PDF",
  "Todo lo no completado, solo WR, estado, peso y bultos",
];

/**
 * Pedirle el reporte a AMVI con palabras. Lo que AMVI prepara se vuelca en el
 * formulario de al lado: la persona ve exactamente qué va a salir y puede
 * corregirlo antes de descargar. AMVI nunca descarga nada por su cuenta.
 */
export function PanelAmviReporte({ aplicar }: { aplicar: (spec: EspecificacionReporte) => void }) {
  const capacidades = useCapacidadesAsistente();
  const { mensajes, enviando, reportes, error, enviar } = useChatAsistente();
  const [texto, setTexto] = useState("");
  const aplicados = useRef(0);

  useEffect(() => {
    if (reportes.length > aplicados.current) {
      aplicados.current = reportes.length;
      aplicar(reportes[reportes.length - 1].reporte.reporte);
    }
  }, [reportes, aplicar]);

  const disponible = capacidades.data?.disponible ?? false;
  if (capacidades.isSuccess && !disponible) return null;

  const nombre = capacidades.data?.nombre ?? "AMVI";
  const respuesta = [...mensajes].reverse().find((m) => m.rol === "assistant");
  const ultimo = reportes.at(-1)?.reporte;

  function pedir(evento?: { preventDefault(): void }, contenido = texto) {
    evento?.preventDefault();
    const limpio = contenido.trim();
    if (!limpio || enviando) return;
    setTexto("");
    // La palabra «reporte» le deja claro a AMVI qué herramienta usar.
    void enviar(/reporte/i.test(limpio) ? limpio : `Reporte: ${limpio}`);
  }

  return (
    <section className="space-y-3 rounded-lg border bg-[var(--superficie)] p-5">
      <div className="flex items-center gap-3">
        <span className="grid size-9 place-items-center rounded-full bg-[var(--mar)] text-white">
          <Bot className="size-4.5" aria-hidden="true" />
        </span>
        <div>
          <h2 className="text-sm font-bold">Pedíselo a {nombre}</h2>
          <p className="text-xs text-[var(--texto-secundario)]">
            Contale qué necesitás y llena el formulario por vos.
          </p>
        </div>
      </div>

      <form onSubmit={pedir} className="space-y-2">
        <label className="sr-only" htmlFor="pedido-amvi">
          Qué reporte necesitás
        </label>
        <textarea
          id="pedido-amvi"
          rows={3}
          maxLength={1000}
          value={texto}
          onChange={(evento) => setTexto(evento.target.value)}
          onKeyDown={(evento) => {
            if (evento.key === "Enter" && !evento.shiftKey) pedir(evento);
          }}
          placeholder="Ej.: inventario de EXTREME TECH en PDF, solo WR, peso y estado"
          className="w-full resize-none rounded-md border bg-[var(--superficie)] px-3 py-2 text-sm"
        />
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs text-[var(--texto-secundario)]">Enter para enviar</span>
          <button
            type="submit"
            disabled={!texto.trim() || enviando}
            className="flex h-9 items-center gap-2 rounded-md bg-[var(--mar)] px-3 text-sm font-semibold text-white hover:bg-[var(--mar-oscuro)] disabled:opacity-50"
          >
            {enviando ? (
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
            ) : (
              <Send className="size-4" aria-hidden="true" />
            )}
            Pedir
          </button>
        </div>
      </form>

      {mensajes.length === 0 ? (
        <div className="space-y-1.5">
          <p className="text-xs font-semibold uppercase text-[var(--texto-secundario)]">Probá con</p>
          {EJEMPLOS.map((ejemplo) => (
            <button
              key={ejemplo}
              type="button"
              onClick={() => pedir(undefined, ejemplo)}
              className="block w-full rounded-md border px-3 py-2 text-left text-xs hover:border-[var(--mar)] hover:bg-[var(--mar-tenue)] hover:text-[var(--mar)]"
            >
              {ejemplo}
            </button>
          ))}
        </div>
      ) : null}

      <div aria-live="polite" className="space-y-2">
        {respuesta && !enviando ? (
          <p className="rounded-md bg-[var(--hover)] px-3 py-2 text-sm">{respuesta.contenido}</p>
        ) : null}
        {ultimo && !enviando
          ? ultimo.advertencias.map((aviso) => (
              <p key={aviso} className="flex gap-1.5 text-xs text-[var(--advertencia)]">
                <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
                {aviso}
              </p>
            ))
          : null}
        {error ? <p className="text-sm text-[var(--peligro)]">{error.message}</p> : null}
      </div>
    </section>
  );
}
