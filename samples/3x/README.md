# RE:Flow 3x Sample Dataset (EV Powertrain & Electronics)

Scaled **3x** supply-chain dataset (**57 nodes / 75 edges** vs baseline **19 nodes / 21 edges**): **6 suppliers**, **15 BOM parts**, **6 finished assemblies**, and **30 customer orders** connected via **18 BOM links** and **27 supplier-part links**.

---

## Upload Options

1. **Full 57-Node Replacement in One Upload (Recommended):**
   - Upload **`supply_chain_3x.xlsx`** on `/import`.
   - Select **Replace Scope** -> **Confirm Replace** to replace the graph cleanly (`57 nodes · 75 edges`).
2. **Single CSV onto Existing Baseline Graph:**
   - Upload **`orders_3x_standalone.csv`** (`UPDATE` mode) to add **30 orders (`ORD-101`–`ORD-130`)** directly onto baseline `PROD-01` and `PROD-02`.
3. **Sequential Multi-CSV Suite (`csv/01` through `csv/06`):**
   - Upload `01_suppliers_3x.csv` -> `02_parts_3x.csv` -> `03_products_3x.csv` -> `04_bom_3x.csv` -> `05_supplies_3x.csv` -> `06_orders_3x.csv` in order using **Update / Merge** mode.

---

## Scenarios to Test After Uploading `supply_chain_3x.xlsx`

| Scenario | Supplier ID | Delay | Expected Behavior |
|---|---|---|---|
| **Tight Semiconductor Bottleneck** | `SUP-01` (`Apex Semiconductor Foundry`) | `12h` | `PART-01` hits stockout at `6.0h`, `FEASIBLE` intervention, **5 feasible Cost/Speed recovery options** (`SUP-03`, `SUP-06`). |
| **Wiring Harness Dual-Source** | `SUP-06` (`Guadalajara Harness Works`) | `8h` | `PART-05` hits stockout at `8.0h`, **4 feasible options** across `SUP-01` & `SUP-04`. |
| **Single-Source Structural Fault** | `SUP-05` (`Stuttgart Die-Cast Forge`) | `14h` | Sole-sourced `PART-11` hits stockout at `6.0h`, `BREACHED` intervention, `INSUFFICIENT_DATA` / zero backup suppliers. |
| **Buffered Pack Resilience** | `SUP-02` (`Horizon Energy Cells`) | `8h` | `0` stockouts and `0` breached orders in the `72h` window. |
