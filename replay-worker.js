const runtimeUrl = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/";
let loading;

async function loadEngine() {
  importScripts(runtimeUrl + "pyodide.js");
  const [python, response] = await Promise.all([
    loadPyodide({ indexURL: runtimeUrl }),
    fetch("assets/replay.zip"),
  ]);
  if (!response.ok) throw new Error("The replay bundle could not be downloaded.");
  await Promise.all([
    python.loadPackage("pillow"),
    response.arrayBuffer().then((data) => python.unpackArchive(data, "zip", { extractDir: "/demo" })),
  ]);
  python.runPython('import sys, json\nsys.path.insert(0, "/demo")\nimport engine');
  return python;
}

self.onmessage = async ({ data: { request, kind, receipt } }) => {
  try {
    loading ??= loadEngine();
    const python = await loading;
    python.globals.set("receipt_id", receipt ?? "");
    const operation = kind === "study" ? "engine.run_study()" : "engine.run_receipt(receipt_id)";
    const result = JSON.parse(python.runPython("json.dumps(" + operation + ", default=str)"));
    self.postMessage({ request, result });
  } catch (error) {
    self.postMessage({ request, error: String(error) });
  }
};
