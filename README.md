# BI Migration Intelligence Accelerator

> **From Legacy BI to Power BI, effortlessly.**

An enterprise-grade, AI-powered platform engineered to modernize legacy Business Intelligence solutions from **Tableau** (`.twb` / `.twbx`) to **Microsoft Power BI** (`.pbip` / `TMDL` / `DAX` / `Power Query M`).

---

## Architecture & Technology Stack

- **Frontend:** Pure HTML5, CSS3 Custom Properties, Vanilla JavaScript (ES6+ Modular Architecture), Chart.js 4.x, Lucide Icons.
  - *Zero React, Angular, or Vue dependencies.*
- **Backend:** Python 3.12+, FastAPI, Pydantic v2, Uvicorn.
- **Decompilation Core:** Deterministic Tableau XML parser (`xml.etree.ElementTree`), `.twbx` ZIP archive unpacker, and in-memory Abstract Syntax Tree (AST) engine.
- **Translation & Modeling Engine:**
  - **LOD Expression Engine:** Deterministic AST mapping for `{FIXED}`, `{INCLUDE}`, and `{EXCLUDE}` to `CALCULATE` with `ALLEXCEPT`, `KEEPFILTERS`, and `ALL`.
  - **Rule-based Compiler:** Over 50+ Tableau calculation functions mapped to Power BI DAX.
  - **AI Integration:** Azure OpenAI / OpenAI API integration with automated offline fallback mode.
  - **Topology Detector:** Automated Fact vs Dimension star schema classification.
  - **Power Query M Synthesizer:** Production-ready `#shared` M transformation scripts.
- **Delivery Standard:** Emits native Microsoft **Power BI Project (`.pbip`)** folder structures, **Tabular Model (`model.bim`)**, and **TMDL (`.tmdl`)** files.
- **Corporate Design System:**
  - Primary Purple: `#711B70`
  - Secondary Magenta: `#A12B91`
  - Light Pink Background: `#F8F3F8`
  - Crisp White Surfaces: `#FFFFFF`
  - Contrast Typography: `#211B27` and `#706777`
  - Status Indicators: Success (`#159B78`), Warning (`#E69A32`), Danger (`#D94B5B`)

---

## The 13 Enterprise Application Modules

| # | Module | Description |
|---|---|---|
| **1** | **Dashboard** | Executive migration analytics: Total projects, completed migrations, in-progress jobs, calculation conversion rate %, complexity distribution donut chart, visual types bar chart, and recent activity log. |
| **2** | **New Migration Project** | Project creation wizard supporting project name, source/target platform, storage mode (Import, DirectQuery, Composite), client metadata, and owner assignment. |
| **3** | **Source File Upload** | Drag-and-drop zone for `.twb` and `.twbx` workbooks with instant pre-flight decompilation summary and built-in sample workbooks. |
| **4** | **Report Analyzer** | Visual hierarchy inspector: Ingested datasources, tables, columns, worksheet mark shelves (Rows, Columns, Color, Size, Detail, Tooltip), filters, and dashboard zones. |
| **5** | **Intelligent Field Mapping** | Automated schema alignment grid with semantic column renaming, Power BI data type casting, similarity confidence scoring, and one-click "Auto-Map All Fields". |
| **6** | **DAX Conversion Studio** | Side-by-side code studio comparing original Tableau formula against generated Power BI DAX. Features LOD badge classification, AI translation (Azure OpenAI), rule engine re-compilation, and batch conversion. |
| **7** | **Semantic Model Designer** | Interactive Star Schema ERD canvas displaying tables, Fact vs Dimension badges (with toggle), and active/inactive 1-to-many relationships with cross-filtering direction. |
| **8** | **Power Query M Studio** | Automated M transformation synthesizer for each table. Step-by-step transformation inspection, copy code, script regeneration, and `.m` script download. |
| **9** | **Validation Center** | Pre-deployment verification suite checking DAX syntax, parenthesis balancing, missing model references, and visual parity with remediation advice. |
| **10** | **Migration Assessment** | Executive scorecard displaying Migration Feasibility Score (0-100%), Complexity Tier, manual vs accelerated labor hours saved, feature parity matrix, and exportable print-ready HTML dossier. |
| **11** | **Power BI Asset Generator** | One-click generator that compiles `.pbip` project directory, `.Dataset/model.bim` / TMDL tabular definition, and `.Report/report.json` visual layout, packaged as a downloadable `.zip`. |
| **12** | **Project History** | Immutable audit trail tracking deconstruction, conversion runs, overrides, and generation timestamps. |
| **13** | **Settings** | Configuration for Azure OpenAI, OpenAI API direct keys, offline deterministic mode toggle, and Power BI tenant settings. |

---

## Quick Start & Execution

### 1. Run Automated Test Suite
Verify that all 13 modules, parsers, rule engines, and API endpoints are working end-to-end:
```bash
python test_accelerator.py
```

### 2. Launch the Application
Start the unified FastAPI server and Single Page Application:
```bash
python run.py
```
Open your browser to:
- **Application UI:** [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- **Interactive Swagger API Docs:** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

---

## Opening the Migrated Output in Microsoft Power BI Desktop

1. In Module 11 (**Power BI Asset Generator**), click **Download Power BI Project (.zip)**.
2. Unzip the downloaded archive on your computer.
3. In Power BI Desktop:
   - Navigate to **File ➜ Options and Settings ➜ Options ➜ Preview Features**.
   - Ensure **Power BI Project (.pbip) save option** is checked.
4. Double-click the extracted `<ProjectName>.pbip` file. Power BI Desktop will natively load the semantic model, tables, relationships, and converted DAX measures.
