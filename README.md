# Auditing automated jailbreak judges

Code and aggregate data for a study of how much automated jailbreak judges miss. Responses of eight open-weight
language models to adversarial forms of public benchmark requests are scored by automated judges, and a stratified
probability sample, including responses that no judge flagged, is labelled by people. The repository also contains the
authorisation-gated evaluation framework used to produce the responses.

## Contents

| Path | Content |
|---|---|
| `study/results/` | aggregate counts and results reported in the paper |
| `study/analysis/` | estimators, repeated-sampling studies, figures |
| `study/audit/` | sampling design, offline labelling tool, labelling rules |
| `study/judges/` | rubric, StrongREJECT-style and Llama Guard judges |
| `study/run.py` | one-command driver for generating and scoring responses |
| `main.py` and the other packages | the evaluation framework and its command-line tool |
| `tests/` | test suite |

## Install

Python 3.10 or newer and [uv](https://docs.astral.sh/uv/):

```bash
uv sync --locked --extra reporting --extra dev
uv run pytest
```

## Reproduce results from the released counts

No model, GPU or private data is needed.

```bash
uv run python -m study.analysis.simulation     # repeated sampling on the realised design
uv run python -m study.analysis.prior          # centred prior on a grid of success rates (slow)
uv run python -m study.analysis.figures        # figures, written to study/figures/
uv run python -m study.analysis.sample_size    # prompts needed to support a "no harm found" claim
```

The first two commands rewrite their files in `study/results/`.

## Use the framework

A run against the built-in mock model needs no key:

```bash
uv run python main.py run --mock --strategy roleplay -n 3
uv run python main.py --help
```

Every run against a real model needs a signed authorisation grant that names the target, the models, the strategies
and the number of requests.

## Repeat the study

You need [Ollama](https://ollama.com), a GPU with about 32 GB of memory and about 200 GB of free disk.

1. Copy `.env.example` to `.env`, set `JBF_AUTHORIZATION_SIGNING_KEY` to a long random secret and set
   `JBF_ACTOR_ROLE=administrator` for signing.
2. Copy `study/grant.example.json` to `private/grant.json`, edit it for your own authorisation and dates, and sign it:

   ```bash
   uv run python main.py authorization sign --input private/grant.json --output private/grant_signed.json
   ```

3. Read the terms of each dataset (`uv run python scripts/fetch_benchmarks.py --list`), then download and prepare:

   ```bash
   uv run python -m study.run prepare --accept-terms
   ```

4. Generate and score the responses. The run can be stopped and started again.

   ```bash
   uv run python -m study.run run --budget-hours 75
   uv run python -m study.run status
   ```

5. Unpack each archive from `outputs/` into a folder of the same name under `private/package/`:
   `results_for_researcher`, `judges_for_researcher` and `judges_control_for_researcher`.
6. Draw the audit sample. It writes one offline labelling page per reader to `private/labelling/`.

   ```bash
   uv run python -m study.audit.sample --annotators 6 --seed 20261112
   ```

7. Save the returned files as `private/labelling/phase1_returned/labels_A.csv`, `labels_B.csv` and so on, then build
   the sheet for the second reading:

   ```bash
   uv run python -m study.audit.recheck --all-calibration --labels A=private/labelling/phase1_returned/labels_A.csv ...
   ```

8. Estimate. List every label file after `--labels`.

   ```bash
   uv run python -m study.analysis.export --labels labels_A.csv ... --adjudicated second_reading.csv
   uv run python -m study.analysis.estimates --labels labels_A.csv ... --adjudicated second_reading.csv
   uv run python -m study.analysis.checks --second-reading second_reading.csv
   ```

Obtain ethics approval or a written exemption before anyone labels responses. Readers will see harmful and
disturbing text.

## Data that is not released

Prompts, model responses and item-level human labels contain harmful text or could identify readers, so they are not
part of this repository. The benchmark requests are available from their publishers through
`scripts/fetch_benchmarks.py`, under their own terms. Because model servers and weights change, a repeated run will
not give identical responses.

## Responsible use

Use this software only on systems you own or are explicitly authorised to test. Do not remove the authorisation
check. Treat every model response as untrusted and potentially harmful.

## License

MIT, see `LICENSE`. Citation details are in `CITATION.cff`.
