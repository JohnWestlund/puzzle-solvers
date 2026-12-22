// Runs the puzzlesolvers library in Pyodide, away from the page's own thread.
import { loadPyodide } from "./vendor/pyodide/pyodide.mjs";

// The two large files are shipped compressed, so the download is small on any
// host. Pyodide asks for the plain names; this hands it the unpacked bytes.
const SQUEEZED = {
  "pyodide.asm.wasm": "application/wasm",
  "python_stdlib.zip": "application/zip",
};
const plainFetch = self.fetch.bind(self);
self.fetch = async (input, init) => {
  const url = typeof input === "string" ? input : input.url ?? String(input);
  const type = SQUEEZED[url.slice(url.lastIndexOf("/") + 1)];
  if (!type) return plainFetch(input, init);
  const response = await plainFetch(`${url}.gz`, init);
  if (!response.ok) return response;
  let bytes = new Uint8Array(await response.arrayBuffer());
  if (bytes[0] === 0x1f && bytes[1] === 0x8b) {     // some servers unpack it for us
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    bytes = new Uint8Array(await new Response(stream).arrayBuffer());
  }
  return new Response(bytes, { headers: { "Content-Type": type } });
};

async function get(path) {
  const response = await plainFetch(path);
  if (!response.ok) throw new Error(`could not load ${path} (${response.status})`);
  return response;
}

async function start() {
  const config = await (await get("config.json")).json();
  const python = await loadPyodide({ indexURL: new URL("vendor/pyodide/", location.href).href });
  for (const wheel of config.wheels) {
    await python.loadPackage(new URL(wheel, location.href).href, { messageCallback: () => {} });
  }
  const library = await (await get("py/puzzlesolvers.zip")).arrayBuffer();
  python.FS.writeFile("/puzzlesolvers.zip", new Uint8Array(library));
  python.runPython("import sys; sys.path.insert(0, '/puzzlesolvers.zip')");
  return python.pyimport("puzzlesolvers.webapi").handle;
}

const started = start();
started.then(
  () => postMessage({ type: "ready" }),
  (error) => postMessage({ type: "failed", error: String(error.message ?? error) }),
);

onmessage = async ({ data }) => {
  let handle;
  try {
    handle = await started;
  } catch {
    return;                       // "failed" has been sent
  }
  try {
    postMessage({ type: "reply", id: data.id, reply: handle(data.request) });
  } catch {
    postMessage({ type: "crashed" });     // out of memory or stack: start afresh
  }
};
