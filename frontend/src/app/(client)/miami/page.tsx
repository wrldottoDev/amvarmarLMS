"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import PaginaCargas from "@/app/(client)/shipments/page";
import { PestanasVista } from "@/components/shipments/pestanas-vista";
import { CargandoPagina } from "@/components/ui/estados-pagina";
import type { EstadoCarga } from "@/lib/api/tipos";

/**
 * Miami en pestañas, en el orden en que la carga avanza.
 * Lo que viene en camino no sale en las tres primeras: aparece al llegar a la
 * bodega, como en el sistema viejo (pedido de AMVARMAR, 2026-10-08). «Todas las
 * cargas» sí lo muestra: una carga dada de alta en prealerta por descuido
 * quedaba invisible y su WR ya no se podía volver a usar. El sistema viejo
 * separaba "todo lo activo" de "lo que puedo despachar"; mezclarlo en una sola
 * lista era lo que los clientes no entendían.
 */
const PESTANAS: { clave: string; titulo: string; ayuda: string; estados?: EstadoCarga[] }[] = [
  {
    clave: "inventario",
    titulo: "Inventario en Miami",
    ayuda: "Lo que está en la bodega. Marcá las almacenadas y tocá «Solicitar despacho».",
    estados: ["RECEIVED", "STORED"],
  },
  {
    clave: "despacho",
    titulo: "En despacho",
    ayuda: "Cargas con un despacho pedido o en preparación. Lo despachado pasa a «Despachos completados».",
    estados: ["DISPATCH_REQUESTED", "PREPARING"],
  },
  {
    // Todas, también las archivadas: Historial las sigue mostrando junto a tránsito.
    clave: "completados",
    titulo: "Despachos completados",
    ayuda: "Cargas de Miami ya despachadas o entregadas.",
    estados: ["DISPATCHED", "AT_DESTINATION", "DELIVERED"],
  },
  {
    // Sin estados: todo lo de Miami, también lo que viene en camino y lo archivado.
    clave: "todas",
    titulo: "Todas las cargas",
    ayuda: "Todas las cargas de Miami, en cualquier estado, también las que vienen en camino.",
  },
];

export default function PaginaMiami() {
  return (
    <Suspense fallback={<CargandoPagina texto="Preparando Miami" />}>
      <ContenidoMiami />
    </Suspense>
  );
}

function ContenidoMiami() {
  const vista = useSearchParams().get("vista");
  const actual = PESTANAS.find((p) => p.clave === vista) ?? PESTANAS[0];

  return (
    <PaginaCargas
      // Otra pestaña es otra lista: sin la clave quedaría la selección de la anterior.
      key={actual.clave}
      tipoOrigen="MIAMI"
      estadosVista={actual.estados}
      seleccionParaDespacho={actual.clave === "inventario"}
      incluirArchivadas={actual.clave === "completados" || actual.clave === "todas"}
      encabezado={
        <PestanasVista
          ruta="/miami"
          etiqueta="Secciones de Miami"
          pestanas={PESTANAS}
          actual={actual.clave}
          ayuda={actual.ayuda}
        />
      }
    />
  );
}
