# Support Guide Route

Pick an applicable guide for a fictional industrial-software support case. Exact model and symptom alone are not enough: a guide for yesterday's runtime can be wrong at today's version boundary. This project reports a match or the missing evidence, without ingesting logs or executing a remedy.

```sh
python guide_route.py demo.json
python -m unittest -v
```

Python 3.10+, standard library only. The demo returns `current-preview` at version 2.4.0: the legacy guide's upper bound excludes it. A literal first-symptom-match baseline returns `legacy-preview`, the wrong result in this fixture. This is an intentionally simple baseline, not a comparison against a named support product.

## Input contract

`route(payload)` and the CLI accept version 1 of the JSON structure in [demo.json](demo.json). The CLI accepts at most 2,000,000 input bytes and rejects duplicate JSON keys. The router accepts at most 5,000 visible guides.

- `query`: `model`, `symptom`, `audience` (`public` or `staff`), `evidence` (distinct codes), and optionally `runtime_version`. Omit a missing runtime; do not send null or infer it. A typed runtime automatically satisfies the `runtime_version` evidence code.
- `guides`: objects with exact `id`, `audience`, `model`, `symptom`, `min_version`, `max_version`, and `requires`. Intervals are **lower-inclusive, upper-exclusive**. Versions are canonical numeric `MAJOR.MINOR.PATCH` with up to six digits per component; no suffixes, shortcuts or wildcards. IDs must be unique in the visible catalog. Model and symptom match exact lowercase tokens, never guessed aliases.
- Allowed evidence codes: `reference_change`, `component_flags`, `runtime_version`. A trusted caller supplies presence, not the content. There are no command strings, links, log bodies or repair actions in the schema.

| Status | Meaning |
|---|---|
| `MATCH` | Exactly one active visible guide matches, and all its evidence is present. The response includes `guide_id`. |
| `NEEDS_EVIDENCE` | A model/symptom is known but runtime is missing, or one applicable guide needs more evidence. Only missing code names are returned. |
| `NO_MATCH` | No visible, applicable guide. No inactive guide or hidden match is named. |
| `AMBIGUOUS` | Multiple visible guides are active. Evidence and list order do not break the tie; review the catalog. |

CLI: exit 0 for a match, 1 for any other valid response, 2 on invalid input (stderr only).

## Visibility boundary

A public query filters out staff-tagged guide bodies **before** validating visible guide IDs, version windows, or requirements. A staff query sees both classes; an actual overlap is ambiguous, not a silent override. Tests check that public CLI stdout and library response do not change when adding/removing the fictional staff guide, including when it might otherwise be a sole match or create an overlap. This is **output isolation on valid within-limit data**, not authentication, storage isolation, or timing/size-side-channel protection. Do not pass a catalog containing staff data into a public-facing client; project it out in trusted storage first. Populate the request audience based on authorization outside the router. Do not grant staff scope merely because a requester asks for it.

This tool does not verify evidence correctness, search guide contents, diagnose defects, or apply fixes. The included metadata is synthetic and independent of real product internals. MIT · walker512 · not a contest entry.
