# Working on Journal Utilities source

Read the [root instructions](../AGENTS.md) for publication and corpus ownership. The [source map](README.md) and [package guide](journal_utilities/AGENTS.md) identify the relevant pipeline. Check the closest module instructions before changing code.

## Follow the input to its consumer

1. Trace the command from [run.py](../run.py) into the module. Keep paths and runtime options in the existing configuration. Preserve the distinction between inspecting inputs and applying changes.
2. Check whether the input is a repository file, a release asset or a generated journal layer. Follow the [release asset contract](../docs/pipeline/release-assets.md) for missing data. Preserve published inventories, checksums and historical evidence.
3. Add a focused regression under [tests](../tests/) and update the matching [pipeline or operations guide](../docs/README.md). Use temporary output locations for examples. Keep credentials, downloads and generated corpora out of source changes.

## Check before submission

Run from the repository root with the [gate environment](../docs/RUN_GUIDE.md).

```sh
uv run --frozen python run.py gate docs
uv run --frozen python run.py gate
```

The first command checks documentation and shared publication records. The full gate also checks lint, formatting, types, the CI test selection and pinned GNN conformance. Report any unmeasured arm separately. Leave live downloads and publication commands for an explicitly scoped data run.
