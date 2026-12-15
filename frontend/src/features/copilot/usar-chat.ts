"use client";

import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import type { ReportePreparado } from "@/features/reportes/reportes";
import { api, exigirDatos, fetchAutenticado } from "@/lib/api/client";

// `openapi-fetch` no transmite un cuerpo en streaming (ADR-0012); este hook
// habla SSE directo contra el mismo backend que usa el resto de la API.
const baseUrl = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/$/, "");

export interface MensajeConversacion {
  rol: "user" | "assistant";
  contenido: string;
  /** Guardado en el historial: con el id se puede calificar (👍/👎). */
  id?: string;
  feedback?: number | null;
}

/** El backend acepta hasta 20 mensajes por turno: una conversación retomada
 * larga manda solo lo último, que es lo que el modelo necesita para seguir. */
const MAXIMO_MENSAJES_POR_TURNO = 20;

export interface EstadoHerramienta {
  nombre: string;
  estado: "ejecutando" | "completada";
}

export interface ErrorAsistente {
  code: string;
  message: string;
}

/** Un archivo que la persona suelta en el chat para que AMVI lo lea.
 *
 * No se guarda: viaja en la petición del turno, el backend lo lee una vez y
 * lo descarta (ADR-0017). Para archivar la factura está el expediente de la
 * carga, que valida bytes, tipo real y hash. */
export interface AdjuntoChat {
  nombre: string;
  media_type: string;
  contenido_base64: string;
}

export const MEDIA_TYPES_ADJUNTO = [
  "application/pdf",
  "image/jpeg",
  "image/png",
  "image/webp",
] as const;

/** ~7.5 MB de archivo real: base64 infla cerca de un tercio y el backend
 * corta en 10 MB de texto codificado. */
export const LIMITE_ADJUNTO_BYTES = 7_500_000;

export async function leerComoAdjunto(archivo: File): Promise<AdjuntoChat> {
  const buffer = await archivo.arrayBuffer();
  // Se arma por trozos: `String.fromCharCode(...bytes)` con un archivo de
  // varios MB revienta la pila de argumentos.
  const bytes = new Uint8Array(buffer);
  let binario = "";
  for (let i = 0; i < bytes.length; i += 8192) {
    binario += String.fromCharCode(...bytes.subarray(i, i + 8192));
  }
  return {
    nombre: archivo.name,
    media_type: archivo.type,
    contenido_base64: btoa(binario),
  };
}

/** Espejo de `CampoPropuesto` (backend, ADR-0012): un campo que AMVI extrajo
 * o infirió, con qué tan seguro está. */
export interface CampoPropuesto {
  nombre: string;
  etiqueta: string;
  valor: string | number | null;
  confianza: number;
  editable: boolean;
}

/** Espejo de `PropuestaAccion` (backend): lo que devuelve una herramienta de
 * escritura. Nunca tocó la base — la persona la revisa y confirma aparte. */
export interface PropuestaAccion {
  id: string;
  action_code: string;
  titulo: string;
  resumen_efecto: string;
  expira_en: string;
  campos: CampoPropuesto[];
  advertencias: string[];
}

/** Una propuesta anclada a la posición del mensaje del usuario que la
 * originó, para poder dibujarla en el lugar correcto de la conversación. */
export interface PropuestaEnConversacion {
  posicion: number;
  propuesta: PropuestaAccion;
}

/** Un reporte que AMVI preparó, anclado al mensaje que lo pidió. */
export interface ReporteEnConversacion {
  posicion: number;
  reporte: ReportePreparado;
}

export function leerCampoSSE(
  bloque: string,
): { evento: string; datos: Record<string, unknown> } | null {
  let evento = "message";
  let datosCrudos = "";
  for (const linea of bloque.split("\n")) {
    if (linea.startsWith("event: ")) evento = linea.slice("event: ".length);
    else if (linea.startsWith("data: ")) datosCrudos += linea.slice("data: ".length);
  }
  if (!datosCrudos) return null;
  return { evento, datos: JSON.parse(datosCrudos) as Record<string, unknown> };
}

/**
 * Cada turno reenvía la conversación completa porque el proveedor no la
 * retiene (`store=false`). El backend sí la guarda (ADR-0012, enmienda
 * 2026-10-08): se puede retomar con `retomar()` y calificar cada respuesta.
 */
export function useChatAsistente() {
  const [mensajes, setMensajes] = useState<MensajeConversacion[]>([]);
  const [enviando, setEnviando] = useState(false);
  const [herramientasActivas, setHerramientasActivas] = useState<EstadoHerramienta[]>([]);
  const [propuestas, setPropuestas] = useState<PropuestaEnConversacion[]>([]);
  const [reportes, setReportes] = useState<ReporteEnConversacion[]>([]);
  const [error, setError] = useState<ErrorAsistente | null>(null);
  const controladorRef = useRef<AbortController | null>(null);
  // En qué pantalla está la persona: AMVI orienta desde ahí en vez de
  // describirle la aplicación entera (ADR-0017).
  const ruta = usePathname();
  // Opaco: solo namespacea el tope de tokens por conversación en el backend
  // (ADR-0012, enmienda 2026-09-06). Uno por pestaña de chat; se renueva en
  // `reiniciar()`, igual que se vacía `mensajes`.
  const conversacionIdRef = useRef(crypto.randomUUID());

  useEffect(() => () => controladorRef.current?.abort(), []);

  const enviar = useCallback(
    async (texto: string, adjunto?: AdjuntoChat) => {
      const historial = [...mensajes, { rol: "user" as const, contenido: texto }];
      const posicionAncla = historial.length - 1;
      setMensajes(historial);
      setError(null);
      setHerramientasActivas([]);
      setEnviando(true);

      const controlador = new AbortController();
      controladorRef.current = controlador;
      let textoRespuesta = "";
      let idGuardado: string | undefined;

      try {
        const respuesta = await fetchAutenticado(`${baseUrl}/api/v1/copilot/respond`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            // Solo rol y contenido: el id y la calificación son de la interfaz.
            mensajes: historial
              .slice(-MAXIMO_MENSAJES_POR_TURNO)
              .map(({ rol, contenido }) => ({ rol, contenido })),
            conversacion_id: conversacionIdRef.current,
            contexto_pagina: { ruta },
            ...(adjunto ? { adjunto } : {}),
          }),
          signal: controlador.signal,
        });

        if (!respuesta.ok || !respuesta.body) {
          setError({ code: "COPILOT_ERROR_RED", message: "No se pudo contactar al asistente." });
          return;
        }

        const lector = respuesta.body.getReader();
        const decodificador = new TextDecoder();
        let buffer = "";

        for (;;) {
          const { done, value } = await lector.read();
          if (done) break;
          buffer += decodificador.decode(value, { stream: true });

          let indice = buffer.indexOf("\n\n");
          while (indice !== -1) {
            const campo = leerCampoSSE(buffer.slice(0, indice));
            buffer = buffer.slice(indice + 2);
            indice = buffer.indexOf("\n\n");
            if (!campo) continue;

            if (campo.evento === "token") {
              textoRespuesta += campo.datos.texto as string;
            } else if (campo.evento === "herramienta") {
              const nombre = campo.datos.nombre as string;
              const estadoHerramienta = campo.datos.estado as EstadoHerramienta["estado"];
              setHerramientasActivas((previas) => {
                const otras = previas.filter((h) => h.nombre !== nombre);
                return estadoHerramienta === "completada"
                  ? otras
                  : [...otras, { nombre, estado: estadoHerramienta }];
              });
            } else if (campo.evento === "propuesta") {
              const propuesta = campo.datos as unknown as PropuestaAccion;
              setPropuestas((previas) => [...previas, { posicion: posicionAncla, propuesta }]);
            } else if (campo.evento === "reporte") {
              const reporte = campo.datos as unknown as ReportePreparado;
              setReportes((previos) => [...previos, { posicion: posicionAncla, reporte }]);
            } else if (campo.evento === "guardado") {
              idGuardado = campo.datos.mensaje_id as string;
            } else if (campo.evento === "error") {
              setError({ code: campo.datos.code as string, message: campo.datos.message as string });
            }
          }
        }
      } catch (excepcion) {
        if ((excepcion as Error).name !== "AbortError") {
          setError({
            code: "COPILOT_ERROR_RED",
            message: "Se perdió la conexión con el asistente.",
          });
        }
      } finally {
        setEnviando(false);
        setHerramientasActivas([]);
        controladorRef.current = null;
        if (textoRespuesta) {
          setMensajes((previos) => [
            ...previos,
            { rol: "assistant", contenido: textoRespuesta, id: idGuardado, feedback: null },
          ]);
        }
      }
    },
    [mensajes, ruta],
  );

  const cancelar = useCallback(() => controladorRef.current?.abort(), []);

  const reiniciar = useCallback(() => {
    controladorRef.current?.abort();
    setMensajes([]);
    setHerramientasActivas([]);
    setPropuestas([]);
    setReportes([]);
    setError(null);
    setEnviando(false);
    conversacionIdRef.current = crypto.randomUUID();
  }, []);

  /** Abre una conversación del historial y sigue desde ahí. */
  const retomar = useCallback(async (conversacion: { id: string; client_key: string }) => {
    controladorRef.current?.abort();
    const guardados = exigirDatos(
      await api.GET("/api/v1/copilot/conversations/{conversation_id}", {
        params: { path: { conversation_id: conversacion.id } },
      }),
    );
    setMensajes(
      guardados.map((m) => ({
        rol: m.role === "assistant" ? ("assistant" as const) : ("user" as const),
        contenido: m.content,
        id: m.id,
        feedback: m.feedback,
      })),
    );
    setPropuestas([]);
    setReportes([]);
    setError(null);
    setEnviando(false);
    conversacionIdRef.current = conversacion.client_key;
  }, []);

  const calificar = useCallback(
    async (id: string, valor: 1 | -1, comentario?: string) => {
      // Optimista: el ícono cambia al instante; si falla, vuelve.
      const anterior = mensajes.find((m) => m.id === id)?.feedback ?? null;
      setMensajes((previos) => previos.map((m) => (m.id === id ? { ...m, feedback: valor } : m)));
      const { error: fallo } = await api.POST("/api/v1/copilot/messages/{message_id}/feedback", {
        params: { path: { message_id: id } },
        body: { valor, comentario: comentario?.trim() || null },
      });
      if (fallo) {
        setMensajes((previos) =>
          previos.map((m) => (m.id === id ? { ...m, feedback: anterior } : m)),
        );
      }
    },
    [mensajes],
  );

  return {
    mensajes,
    retomar,
    calificar,
    enviando,
    herramientasActivas,
    propuestas,
    reportes,
    error,
    enviar,
    cancelar,
    reiniciar,
  };
}
