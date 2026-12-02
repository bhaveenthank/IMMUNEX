# Third party resources

## Data
- **Order Picking Dataset from a Warehouse of a Footwear Manufacturing Company**, Furlan de Assis, R. (2024), Mendeley Data V1, doi:10.17632/pf2w725pw3.1, CC BY 4.0. We changed it (subset, derived SKUs, dropped columns, see `data/manifests/footwear_warehouse_v1.yaml`). The authors do not endorse this project.

## Python packages (pinned in requirements.txt)
| Package | Version | License | Used for |
|---|---|---|---|
| numpy | 2.5.5 | BSD-3 | arrays, seeded randomness |
| pandas | 3.1.2 | BSD-3 | csv handling, results |
| scipy | 1.18.1 | BSD-3 | L-BFGS-B risk model fit |
| networkx | 3.7 | BSD-3 | temporal knowledge graph |
| ortools | 9.15.6755 | Apache-2.0 | CP-SAT solver for GIRA |
| pydantic | 2.14.4 | MIT | event validation |
| PyYAML | 6.0.4 | MIT | config files |
| streamlit | 1.68.0 | Apache-2.0 | web app |
| plotly | 7.2.0 | MIT | app charts |
| matplotlib | 3.11.2 | PSF-style (matplotlib license) | report figures |
| qrcode | 8.2 | BSD | shelf labels |
| pytest | 9.2.0 | MIT | tests |
| SQLite (via Python stdlib) | bundled | public domain | mock WMS + ledger |

## Services / tools
- GitHub (repo, CI), Streamlit Community Cloud (hosting), Overleaf (report), Google Drive (submission).
- No paid APIs, no LLM APIs, no GPU.

## Ideas and methods we build on (cited in the report)
Danger Model (Matzinger 2002), Dendritic Cell Algorithm (Greensmith et al.), inventory record inaccuracy studies (DeHoratius & Raman 2008, Barratt et al. 2018, Destro et al. 2023), count prioritisation (DeHoratius et al. 2023), event knowledge graphs (Esser & Fahland 2021), GS1 EPCIS (event structure reference only, no compliance claim), Google OR-Tools CP-SAT docs.
