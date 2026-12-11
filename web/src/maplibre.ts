// MapLibre v6 ships its worker as a separate ES module; point the library at the bundled copy.
import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";

maplibregl.setWorkerUrl(workerUrl);

export default maplibregl;
export * from "maplibre-gl";
