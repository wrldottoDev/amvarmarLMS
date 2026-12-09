import { describe, expect, it } from "vitest";
import { columnaPermitida, columnasParaListado, reordenar } from "./columnas";

describe("columnas de reportes de tránsito para clientes", () => {
  it.each(["carrier", "tracking", "po", "container", "invoice"])(
    "oculta %s permanentemente",
    (columna) => {
      expect(columnaPermitida(columna, true, "TRANSIT")).toBe(false);
    },
  );

  it("reemplaza Fecha por ETA y asegura BL y proveedor", () => {
    expect(
      columnasParaListado(
        ["identificador", "estado", "fecha", "carrier", "pendientes"],
        true,
        "TRANSIT",
      ),
    ).toEqual(["identificador", "bl", "estado", "pendientes", "shipper", "tipo_carga", "eta"]);
  });
});

describe("columnas de Miami para clientes", () => {
  it.each(["bl", "amvar", "tipo_carga"])("oculta %s, que es de tránsito", (columna) => {
    expect(columnaPermitida(columna, true, "MIAMI")).toBe(false);
  });

  it("muestra la factura junto al WR", () => {
    expect(columnaPermitida("invoice", true, "MIAMI")).toBe(true);
  });
});

describe("reordenar columnas arrastrando", () => {
  it("lleva la columna a la posición donde se soltó", () => {
    const todas = ["identificador", "estado", "peso", "fecha"];
    expect(reordenar(todas, todas, "fecha", 0)).toEqual(["fecha", "identificador", "estado", "peso"]);
    expect(reordenar(todas, todas, "identificador", 2)).toEqual([
      "estado",
      "peso",
      "identificador",
      "fecha",
    ]);
  });

  it("no pierde ni mueve las columnas que esta vista no muestra", () => {
    // En tránsito no se ve Fecha: queda pegada detrás de la que tenía antes.
    expect(
      reordenar(
        ["identificador", "fecha", "estado", "peso"],
        ["identificador", "estado", "peso"],
        "peso",
        0,
      ),
    ).toEqual(["peso", "identificador", "fecha", "estado"]);
  });

  it("guarda una columna obligatoria de la vista solo si es la que se movió", () => {
    const mostradas = ["identificador", "estado", "shipper", "eta"];
    expect(reordenar(["identificador", "estado"], mostradas, "estado", 0)).toEqual([
      "estado",
      "identificador",
    ]);
    expect(reordenar(["identificador", "estado"], mostradas, "eta", 0)).toEqual([
      "eta",
      "identificador",
      "estado",
    ]);
  });
});
