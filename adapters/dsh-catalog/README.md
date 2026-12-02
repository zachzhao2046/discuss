# Discuss DSH live model catalog

This Host-only bundle adds `discuss_model_catalog`. It reads the public live LLM registry using the same `listProviders`, `listModels`, and `resolveModelInfo` services as the official model picker. No browser login workaround, static vendor-catalog scraping, inference request, authorization mutation, or credential inspection is used.

## Install

Use the DSH plugin manager to install this directory as a local bundle. It must remain at this path while linked. The plugin targets DSH 0.2.2-rc.5; revalidate public APIs before upgrading. A new tool may require a new agent/session if an existing agent's tool restrictions exclude it.

## Use in discuss

1. Call `discuss_model_catalog` immediately before selecting models.
2. Require `complete:true`, no `failures`, and inspect `counts`. Every currently registered provider is included, even those advertising zero models. The directory is independent of subagent authorization.
3. Separately query every provider from `list_subagent_models` for current-session authorization. Never infer authorization from directory membership.
4. To use the portable wizard's validation, write the returned JSON into a temporary catalog file (optionally attach the separately verified `sessionRoutes`) and pass it to `discuss.py config --catalog-file PATH`. Do not reuse an old snapshot as a fresh live read. The tool itself writes no files.
5. Re-read before saving; on provider/model or permission changes, regenerate the selection preview and reconfirm.

`profileRoutes` and `profileEnabled` appear only when the effective supported Settings projection is available. Missing fields mean unknown. There is no current-session authorization in the Host catalog output.

## Scope and failures

“All models” means every model advertised by every provider **registered in this running Host**, not all built-in dormant vendors, all models sold by vendors, or arbitrary unadvertised IDs accepted by an endpoint. Metadata listing may contact provider model-listing APIs as the official UI does; it does not request model inference.

A provider read/resolve failure, duplicate model ID, timeout, or observed directory change prevents `complete:true`. Failed providers remain listed with an empty models array plus a failure entry, which must never be interpreted as a valid empty list. Error output contains codes only, not raw adapter errors or secrets. A provider operation is given a 30-second wait budget; APIs without cancellation support may settle in the background after timeout, but their late result is not used. No automatic retries or polling occur.

## Development

Run `node --test tests/catalog.test.mjs` from the skill root. Tests use mocks only. Inspect the live tool to verify actual installation; unit tests cannot prove registration or real provider connectivity.
