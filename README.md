# ExpoFlow

**A cross-agent robot-expo planning workflow — one Python core, six agents**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Status](https://img.shields.io/badge/status-alpha-orange.svg)](CHANGELOG.md)

English | [中文](README.zh-CN.md)

> **This is an Alpha release (v0.3.0-alpha).** The core pipeline is tested and works.
> Of six agents, only DSH has been verified end to end. Honestly marked in the matrix below —
> no blanket "supported" claims.

---

## What it does, in one minute

Give it a city and a mall. ExpoFlow runs 14 fixed stages and produces a full expo plan:

```
city research → mall & trade area → competitors → audience → footfall model
              → creative plan → human approval → documents → QA → archive
```

Output is three deliverable files: **Word research report**, **Excel financial model**, **PPT pitch deck**.

What makes it different from "ask an AI to write a deck":

- every data point must carry an `http(s)` source URL, otherwise it is **rejected**
- missing data stays empty and is listed in `missing.json` — **never filled with 0**
- all numbers are computed in Python; the Excel file holds 66 real formulas, edit an input and it recalculates

---

## Four steps

### Step 1 · Get it

```bash
git clone https://github.com/VOLTAXR/ExpoFlow.git
cd ExpoFlow
```

### Step 2 · Install

```bash
# create a virtualenv (don't install into system Python)
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# core + Word/Excel/PPT generation
pip install -e ".[office]"

# install the 12 Skills into whichever agents you have
python scripts/install.py --yes
```

![Install and check](docs/assets/step1.png)

<sub>Fig 1: `install.py` installs Skills, `doctor` verifies. ① install ② done ③ check ④ pass</sub>

### Step 3 · Start an expo task

Replace city and mall with your own. This is a ready-to-copy example:

```bash
expoflow new Suzhou Longhu-Xinghu-Tianjie --seq T01
expoflow auto Suzhou-Longhu-Xinghu-Tianjie-T01
```

The run stops at the **human approval** gate by design — no external documents without sign-off:

```bash
expoflow approve Suzhou-Longhu-Xinghu-Tianjie-T01 --note "direction and budget approved"
expoflow auto Suzhou-Longhu-Xinghu-Tianjie-T01 --stages human_confirm,deliver,quality_audit,archive
```

![Input and run](docs/assets/step2.png)

<sub>Fig 2: ① create project ② run ③ stops at approval ④ approve ⑤ 14/14 done</sub>

### Step 4 · Get the deliverables

Files land in `projects/<project-id>/07-交付文件/`:

| File | Contents |
|---|---|
| `...市场调研与分析报告.docx` | city & mall analysis, audience, model conclusions, source appendix |
| `...商业测算模型.xlsx` | inputs / three scenarios / sensitivity / data sources — all formulas |
| `...策划方案.pptx` | positioning, highlights, zones, visitor journey, scenario chart, risks |

![Deliverables](docs/assets/step3.png)

<sub>Fig 3: ① folder ② Word ③ Excel ④ PPT</sub>

> Screenshots are rendered from real terminal output by `scripts/terminal_shot.py`, not mockups.

---

## Installing Skills per agent

A Skill is just a directory with `SKILL.md`. Copy it into the agent's skills folder.

| Agent | Command | Skills directory | Verified |
|---|---|---|---|
| **DSH** | `expoflow agents install --agent dsh` | `~/.dsh/skills/` | ✅ **verified** — full 14-stage run |
| Pi (WSL) | `cp -r skills/* ~/.pi/agent/skills/` | `~/.pi/agent/skills/` | ⚪ adapted — not run end to end |
| Codex | `expoflow agents install --agent codex` | `~/.codex/skills/` | ⚪ adapted — not run end to end |
| Qoder | `expoflow agents install --agent qoder` | `~/.qoder/skills/` | ⚪ adapted — not run end to end |
| AGY | `expoflow agents install --agent agy` | `~/.gemini/config/skills/` | ⚪ adapted — not run end to end |
| WorkBuddy | `expoflow agents install --agent workbuddy` | `~/.workbuddy/skills/` | ⚪ adapted — not run end to end |

**What the labels mean:**

- `verified` — the whole pipeline was really executed inside that agent (DSH, this release)
- `adapted` — install path and CLI confirmed, **but no end-to-end run has been done**

Not tested means not tested. If you get it running in another agent, an issue updating the
matrix is welcome.

Or install once into the shared path and let multiple agents read it:

```bash
expoflow agents shared
```

---

## Ego Lite is optional

Ego Lite is only an **optional** browser-rendering backend for JS-heavy pages.

- without it: `basic` mode fetches with the standard library, covering most government and media pages
- with it: adds JS rendering and logged-in sessions

```bash
expoflow research probe     # show what actually works right now
```

Mode is detected automatically, and can be forced:

| Mode | Condition |
|---|---|
| `offline` | local documents only, no network |
| `basic` | HTTP fetching available (default, no Ego Lite needed) |
| `enhanced` | Ego Lite available |

This project never installs a browser for you and never calls a paid service on its own.

---

## Problems it solves

| Common failure | ExpoFlow's rule |
|---|---|
| Numbers with no source | every datum needs a source URL, or it is rejected |
| Missing data silently estimated | stays empty, recorded in `missing.json`, never 0 |
| Invented mall sales/rent figures | hard-forbidden; only the mall can provide them |
| Assuming you own a specific robot | without a device list it writes capability needs, never model names |
| Someone hand-waves the ROI | all numbers computed in Python, then independently re-checked |
| Forecasts quoted as history | separated by data class, `model_estimate` never enters history |
| Plan turns out infeasible | capacity and break-even constraints checked up front |

---

## Documentation

- [Usage manual — commands, data contract, config, cross-platform](docs/usage.md)
- [Independent verification report — what was tested and the results](docs/verification-report.md)
- [Agent compatibility matrix](docs/agent-matrix.md) · [Agent facts](docs/agent-facts.md)
- [Architecture](docs/architecture.md) · [Ego Lite integration](docs/ego-lite.md)
- [Third-party dependencies and licenses](docs/third-party.md)
- [Security policy](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

---

## Tests

```bash
python tests/run_all.py        # full regression: 47 checks
python tests/test_e2e_cli.py   # real CLI end to end (no stubs)
```

Current status: **47 / 47 passing**. Details in the [verification report](docs/verification-report.md).

---

## Supported cities

Built-in data sources (every URL verified by actually fetching it):

| City | City-level source | Province fallback | Indicators actually extractable |
|---|---|---|---|
| Suzhou | Suzhou Statistics Bureau, 2025 bulletin | — | GDP, population, per-capita GDP, retail, tourism, industry |
| Beijing | Beijing Statistics Bureau, 2025 bulletin | — (municipality) | GDP, population, per-capita GDP, retail, income |
| Shanghai | Shanghai Statistics Bureau, 2025 bulletin | — (municipality) | GDP, population, retail, tourism, exhibition count |
| Guangzhou | Guangzhou Statistics Bureau, 2025 bulletin | Guangdong | GDP, population, per-capita GDP, retail, hotel/catering retail, tourism |
| Shenzhen | Shenzhen Statistics Bureau, 2025 bulletin | Guangdong | GDP, population, per-capita GDP, retail, hotel/catering value added |
| Hangzhou | Hangzhou Statistics Bureau, 2025 bulletin | Zhejiang | GDP, population, per-capita GDP, retail, income, hotel/catering value added |
| Wuhan | Wuhan Statistics Bureau, 2025 bulletin | Hubei | GDP, population, retail, income |
| Chengdu | Chengdu Statistics Bureau, 2025 bulletin | Sichuan | ⚠️ not obtainable yet (see below) |

Cities publish different indicators. Anything not published stays **empty and is listed in
`missing.json`** — no estimation. For example Shanghai's 2025 bulletin does not state
per-capita GDP, and Wuhan's does not either, so those indicators are recorded as missing.

**Chengdu is currently not collectable**: direct requests get HTTP 412 (anti-bot), Ego Lite
rendering yields only the column shell (the body is injected asynchronously), and the page
carries no downloadable PDF/DOCX attachment. The system reports the failure reason, records
all five indicators as missing, and the model stage refuses to fill them with defaults — it
will not produce a plausible-looking fake report.

Other cities must be registered in `core/expoflow/sources.py`; the collect stage fails
loudly rather than mixing in another city's data.

---

## Collection escalation

Collection is not a single HTTP request. For "render shell" sites it escalates on evidence:

```
1. Direct fetch (zero dependencies)
2. Judge: >= 1200 effective chars AND >= 2 parseable indicators
3. Not enough -> Ego Lite dynamic render (short, then longer wait)
4. Still not enough -> find PDF/DOCX attachments and extract text
5. Everything fails -> report failure with a per-step reason
```

Design guarantees:

- **Works without Ego Lite**: step 3 is skipped with a recorded reason; no exception, CI stays green
- **Works without pypdf**: PDF attachments are marked "pypdf not installed"; other types still work
- **No fake text from scans**: image-only PDFs have no text layer and are reported as
  "scanned document, OCR required"
- **Char count alone is not enough**: navigation shells can be thousands of chars, so the gate
  also requires parseable indicators

> Measured: the Guangdong provincial bulletin page is exactly this case — 612 chars direct,
> 375 rendered, and the attachment is a 29-page scan. The chain runs to the end and reports the
> accurate reason. Getting the data would need OCR, which this project does not pull in.

---

## Known limitations

- Eight cities are built in; others must be added in `core/expoflow/sources.py`, otherwise the
  collect stage fails loudly instead of mixing in another city's data
- Province fallback is wired, but several provincial bureaus publish bulletins as JS/attachment
  content, so it usually yields nothing parseable — the gap is recorded honestly
- Chengdu cannot be collected yet (anti-bot + async body)
- Scanned bulletins need OCR, which is not built in
- macOS / Linux are **not verified on real hardware** (path and font fallbacks are implemented)
- No built-in LLM calls: semantic work is your agent's job, the core does deterministic
  computation and document generation only
- Competitor analysis stays at `pending_evidence` when there is no real evidence; it never
  invents case studies

---

## License

MIT. Third-party licenses in [docs/third-party.md](docs/third-party.md).

## Disclaimer

This project provides a process and tooling, not business advice.
Model output is a forecast, **not** actual operating data. Review before external delivery.