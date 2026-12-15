import { describe, expect, it } from "vitest";
import {
  alcanceDeVista,
  claveDeConteo,
  especificacionPorDefecto,
  nombreDeArchivo,
} from "./reportes";

describe("nombre del archivo descargado", () => {
  it("prefiere el nombre UTF-8 del encabezado", () => {
    expect(
      nombreDeArchivo(
        "attachment; filename=\"amvarmar-inventario.xlsx\"; filename*=UTF-8''amvarmar-inventario%C3%B1.xlsx",
        "reporte.xlsx",
      ),
    ).toBe("amvarmar-inventarioñ.xlsx");
  });

  it("usa el nombre simple o el de respaldo", () => {
    expect(nombreDeArchivo('attachment; filename="r.pdf"', "x.pdf")).toBe("r.pdf");
    expect(nombreDeArchivo(null, "reporte.pdf")).toBe("reporte.pdf");
  });
});

describe("reporte desde la pestaña donde se está", () => {
  it("lleva cada pestaña de Miami a su alcance", () => {
    expect(alcanceDeVista("MIAMI", null)).toBe("inventario_miami");
    expect(alcanceDeVista("MIAMI", "despacho")).toBe("en_despacho");
    expect(alcanceDeVista("MIAMI", "completados")).toBe("despachos_completados");
    // «Todas las cargas» de Miami es todo Miami, no también tránsito.
    expect(alcanceDeVista("MIAMI", "todas")).toBe("miami_todas");
  });

  it("lleva tránsito e inventario general a su alcance", () => {
    expect(alcanceDeVista("TRANSIT", null)).toBe("transito_en_camino");
    // La pestaña «En Costa Rica» de Reportes de tránsito se llama `destino`.
    expect(alcanceDeVista("TRANSIT", "destino")).toBe("transito_completado");
    expect(alcanceDeVista("TRANSIT", "camino")).toBe("transito_en_camino");
    expect(alcanceDeVista(undefined, null)).toBe("todas");
  });
});

it("la vista previa solo depende de lo que cambia cuántas cargas salen", () => {
  const base = especificacionPorDefecto();
  expect(claveDeConteo({ ...base, formato: "pdf", titulo: "Otro", columnas: ["peso"] })).toEqual(
    claveDeConteo(base),
  );
  expect(claveDeConteo({ ...base, alcance: "inventario_miami" })).not.toEqual(claveDeConteo(base));
});

it("por defecto es un Excel de todas las cargas con todas las columnas", () => {
  expect(especificacionPorDefecto()).toMatchObject({
    formato: "xlsx",
    alcance: "todas",
    columnas: null,
    agrupar_por_empresa: false,
  });
});
