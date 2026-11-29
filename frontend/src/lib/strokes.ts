import type { CharDataLoaderFn } from "hanzi-writer";

/** Datos de trazos servidos desde la propia app (R-CON-12), no desde jsDelivr. */
export const strokeDataUrl = (char: string) => `/strokes/${encodeURIComponent(char)}.json`;

/**
 * Cargador para la opción `charDataLoader` de Hanzi Writer. Si el archivo no
 * existe, Hanzi Writer llama a `onError` y el componente muestra su aviso.
 */
export const loadStrokeData: CharDataLoaderFn = (char, onLoad, onError) => {
  fetch(strokeDataUrl(char))
    .then((response) => {
      if (!response.ok) throw new Error(`No se pudieron cargar los trazos de ${char} (${response.status}).`);
      return response.json();
    })
    .then(onLoad)
    .catch(onError);
};
