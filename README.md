# Resilient Supply Chain Control Tower

A Streamlit decision-support application for simulating a multi-supplier inventory system under uncertain demand and supply disruptions.

## What it does
- Generates monthly demand with stochastic variability, trend and seasonality.
- Models multiple suppliers with editable purchase cost, lead time, monthly capacity, sourcing share, reliability and disruption delay.
- Applies a periodic-review order-up-to replenishment policy with configurable safety stock.
- Tracks on-hand inventory, backorders, open pipeline, receipts and fulfillment.
- Simulates baseline, supplier-specific, regional and random disruption scenarios.
- Calculates procurement, inbound transport, ordering, holding and backlog penalty costs.
- Presents interactive analytics for demand, inventory, service, cost, supplier performance, disruptions and inbound pipeline.
- Exports monthly results, supplier order events and pipeline data as CSV, individually or as a ZIP bundle.

## Files
```text
resilient_supply_chain_control_tower/
├── app.py
├── requirements.txt
├── README.md
└── Resilient_Supply_Chain_App_Guide.docx
```

## Installation
Python 3.9+ (3.10+ recommended).

```bash
python -m venv .venv
```
Windows: `.venv\Scripts\activate`  
macOS/Linux: `source .venv/bin/activate`

```bash
pip install -r requirements.txt
streamlit run app.py
```
Open the local URL printed by Streamlit, usually `http://localhost:8501`.

## How to use
1. Edit the supplier table. Set each supplier's cost, lead time, capacity, sourcing share, reliability and disruption delay.
2. Configure the planning horizon, random seed, demand mean, variability, trend and seasonality.
3. Configure the review period, safety stock, initial inventory and initial backlog.
4. Select a disruption scenario and define its start month, duration and severity.
5. Enter holding, backlog, ordering and inbound transport cost assumptions.
6. Click **Run supply chain simulation**.
7. Explore the six result tabs and download CSV/ZIP outputs.

## Core model
Expected demand in month t:

`Base demand × (1 + monthly growth)^(t − 1) × seasonal factor`

Inventory position:

`On hand + open pipeline − backlog`

Order-up-to target:

`Expected monthly demand × (review period + safety-stock months)`

Replenishment need:

`max(0, target stock − inventory position)`

Monthly cost:

`Procurement + transport + ordering + holding + backlog penalty`

Supplier allocation shares are normalized to sum to 100%. Requested quantities are capped by each supplier's configured capacity for the order cycle.

## Disruption scenarios
- **Baseline:** no imposed event window; ordinary supplier reliability failures can still occur.
- **Supplier-specific:** selected supplier is affected during the chosen window.
- **Regional:** all suppliers are affected during the chosen window.
- **Random:** each supplier order cycle is tested against its reliability.

Severity reduces the fraction shipped in the first shipment portion; the remainder is deferred further using the supplier's disruption delay.

## Visualizations
- Demand, fulfillment, ending inventory and backlog time series.
- Month-end inventory/backlog grouped bars.
- Monthly service level.
- Monthly cost composition area chart.
- Cumulative cost line and cumulative cost mix donut.
- Supplier requested, shipped and delayed quantities.
- Supplier unit-cost versus shipment-ratio scatter plot.
- Disrupted supplier order cycles.
- Service, inventory and backlog resilience charts.
- Order placement versus expected arrival scatter plot.
- Supplier-by-arrival-month pipeline heatmap.

## Assumptions and limitations
This is a simplified monthly planning simulation, not an ERP or production-grade advanced planning system. Demand is normally distributed around a trend/seasonality-adjusted mean and truncated at zero. Unfulfilled demand is carried as backlog; lost sales are not modeled. Sourcing shares are fixed inputs, not optimized. Unfilled allocations are not automatically redistributed. Capacity is a per-order-cycle cap. The model is single-echelon and does not include production, BOMs, time-phased capacity, minimum order quantities, discounts, perishability, cash constraints, or live supplier data. Results are conditional on assumptions and random seed, not guaranteed forecasts.

## Troubleshooting
- **Missing module:** activate the intended environment and reinstall requirements.
- **Invalid supplier data:** ensure numeric fields are numeric, non-negative where applicable, and reliability is between 0 and 1.
- **No replenishment orders:** opening stock and pipeline may already cover the target stock.
- **Empty supplier/pipeline charts:** a run may not have generated orders.
- **Port conflict:** `streamlit run app.py --server.port 8502`.

## Technology
Streamlit, pandas, NumPy and Plotly.

## Extension opportunities
Monte Carlo replications, confidence intervals, automatic sourcing optimization, multi-echelon supplier–plant–DC–retailer simulation, dynamic order reallocation, service-level targets, carbon emissions, production constraints and ERP integration.
