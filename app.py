from __future__ import annotations
import io, math, zipfile
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Resilient Supply Chain Control Tower", page_icon="🏭", layout="wide")

DEFAULT_SUPPLIERS = pd.DataFrame([
    {"supplier":"Supplier A","unit_cost":10.0,"lead_time":1,"capacity":900,"allocation_share":0.50,"reliability":0.96,"disruption_delay":2},
    {"supplier":"Supplier B","unit_cost":10.8,"lead_time":2,"capacity":800,"allocation_share":0.30,"reliability":0.92,"disruption_delay":3},
    {"supplier":"Supplier C","unit_cost":9.5,"lead_time":3,"capacity":700,"allocation_share":0.20,"reliability":0.88,"disruption_delay":4},
])
SCENARIOS = ["Baseline — no imposed disruption","Supplier A disruption","Supplier B disruption","Supplier C disruption","Regional disruption — all suppliers","Random disruptions"]

def normalize_shares(df):
    df=df.copy()
    total=df["allocation_share"].clip(lower=0).sum()
    df["allocation_share"] = (df["allocation_share"].clip(lower=0)/total) if total>0 else 1/len(df)
    return df

def validate_suppliers(df):
    required=["supplier","unit_cost","lead_time","capacity","allocation_share","reliability","disruption_delay"]
    if len(df)<1 or any(c not in df.columns for c in required): return False,"Supplier table is incomplete."
    if df["supplier"].isna().any() or df["supplier"].astype(str).str.strip().eq("").any(): return False,"Supplier names cannot be blank."
    for c in required[1:]:
        df[c]=pd.to_numeric(df[c],errors="coerce")
        if df[c].isna().any(): return False,f"{c} must be numeric."
    if (df[["unit_cost","lead_time","capacity","allocation_share","disruption_delay"]]<0).any().any(): return False,"Costs, lead times, capacities, shares and delays must be non-negative."
    if not df["reliability"].between(0,1).all(): return False,"Reliability must be between 0 and 1."
    return True,""

def simulate(suppliers, horizon, base_demand, cv, growth, seasonality, review, safety_months,
             opening_stock, opening_backlog, holding_rate, shortage_rate, fixed_order_cost,
             transport_rate, scenario, disruption_start, disruption_duration, severity, seed):
    rng=np.random.default_rng(seed)
    suppliers=normalize_shares(suppliers)
    stock=float(opening_stock); backlog=float(opening_backlog); pipeline=[]
    monthly=[]; orders=[]; pipe_log=[]
    end_disruption=disruption_start+disruption_duration-1
    for month in range(1,horizon+1):
        due=[x for x in pipeline if x["arrival"]<=month]
        pipeline=[x for x in pipeline if x["arrival"]>month]
        received=sum(x["qty"] for x in due); stock+=received
        seasonal=1+seasonality*math.sin(2*math.pi*(month-1)/12)
        expected=base_demand*((1+growth)**(month-1))*seasonal
        demand=max(0,int(round(rng.normal(expected,max(1,expected*cv)))))
        need=demand+backlog
        fulfilled=min(stock,need); stock-=fulfilled; backlog=need-fulfilled
        target=expected*max(1,review+safety_months)
        open_pipeline=sum(x["qty"] for x in pipeline)
        position=stock+open_pipeline-backlog
        order_need=max(0,target-position)
        placed=0.0; procurement=0.0; order_events=0
        for _,s in suppliers.iterrows():
            requested=min(order_need*float(s.allocation_share),float(s.capacity))
            if requested<=0: continue
            in_window=disruption_start<=month<=end_disruption
            imposed=(scenario=="Regional disruption — all suppliers" and in_window)
            if scenario.startswith("Supplier ") and scenario.endswith(" disruption") and in_window:
                imposed = str(s.supplier)==scenario.replace(" disruption","")
            if scenario=="Random disruptions":
                imposed = rng.random()>float(s.reliability)
            elif not imposed:
                imposed = rng.random()>float(s.reliability)
            delayed_fraction=severity if imposed else 0.0
            normal_delay=max(1,int(s.lead_time))
            shipped=requested*(1-delayed_fraction); delayed=requested-shipped
            if shipped>0: pipeline.append({"supplier":s.supplier,"qty":shipped,"arrival":month+normal_delay,"placed":month})
            if delayed>0: pipeline.append({"supplier":s.supplier,"qty":delayed,"arrival":month+normal_delay+max(1,int(s.disruption_delay)),"placed":month})
            placed+=requested; procurement+=requested*float(s.unit_cost); order_events+=1
            orders.append({"Month":month,"Supplier":s.supplier,"Requested":requested,"Shipped":shipped,
                           "Delayed":delayed,"Unit cost":float(s.unit_cost),"Disrupted":bool(imposed),
                           "Expected lead time":normal_delay+(max(1,int(s.disruption_delay)) if imposed else 0)})
        transport=placed*transport_rate; ordering=order_events*fixed_order_cost
        holding=stock*holding_rate; shortage=backlog*shortage_rate
        total=procurement+transport+ordering+holding+shortage
        monthly.append({"Month":month,"Demand":demand,"Expected demand":expected,"Received":received,
                        "Fulfilled":fulfilled,"Ending inventory":stock,"Backlog":backlog,
                        "Pipeline inventory":sum(x["qty"] for x in pipeline),"Order quantity":placed,
                        "Procurement cost":procurement,"Transport cost":transport,"Ordering cost":ordering,
                        "Holding cost":holding,"Shortage cost":shortage,"Total cost":total,
                        "Service level":fulfilled/need*100 if need else 100,
                        "Disrupted suppliers":sum(1 for x in orders if x["Month"]==month and x["Disrupted"])})
        for x in pipeline:
            pipe_log.append({"Snapshot month":month,"Supplier":x["supplier"],"Placed month":x["placed"],
                             "Arrival month":x["arrival"],"Quantity":x["qty"]})
    return pd.DataFrame(monthly),pd.DataFrame(orders),pd.DataFrame(pipe_log)

def summarize(m):
    d=m["Demand"].sum(); f=m["Fulfilled"].sum()
    return {"Total cost":m["Total cost"].sum(),"Average service":m["Service level"].mean(),
            "Demand fill rate":f/d*100 if d else 100,"Ending backlog":m.iloc[-1]["Backlog"],
            "Average inventory":m["Ending inventory"].mean(),"Peak backlog":m["Backlog"].max(),
            "Total replenishment":m["Order quantity"].sum()}

st.title("🏭 Resilient Supply Chain Control Tower")
st.caption("Scenario-based multi-supplier inventory, replenishment, cost and disruption analysis.")
with st.sidebar:
    st.header("Simulation horizon")
    horizon=st.slider("Planning horizon (months)",6,36,18)
    seed=st.number_input("Random seed",1,999999,42)
    st.divider(); st.subheader("Demand assumptions")
    base_demand=st.number_input("Average monthly demand (units)",1,100000,500,25)
    cv=st.slider("Demand coefficient of variation",0.0,0.8,0.15,0.05)
    growth=st.slider("Monthly demand growth (%)",-5.0,10.0,1.0,0.5)/100
    seasonality=st.slider("Seasonality amplitude (%)",0.0,60.0,20.0,5.0)/100
    st.divider(); st.subheader("Inventory policy")
    review=st.slider("Review period (months)",1,4,1)
    safety_months=st.slider("Safety stock (months of demand)",0.0,4.0,1.0,0.25)
    opening_stock=st.number_input("Initial on-hand inventory",0,100000,800,50)
    opening_backlog=st.number_input("Initial backlog",0,100000,0,25)
    st.divider(); st.subheader("Disruption scenario")
    scenario=st.selectbox("Scenario",SCENARIOS)
    disruption_start=st.slider("Disruption starts in month",1,horizon,min(5,horizon))
    disruption_duration=st.slider("Disruption duration (months)",1,min(12,horizon),min(3,horizon))
    severity=st.slider("Supply reduction / delay severity (%)",0,100,50,5)/100
    st.divider(); st.subheader("Cost assumptions")
    holding_rate=st.number_input("Holding cost / unit / month",0.0,100000.0,0.40,0.05)
    shortage_rate=st.number_input("Backlog penalty / unit / month",0.0,100000.0,3.00,0.25)
    fixed_order_cost=st.number_input("Fixed ordering cost / order",0.0,1000000.0,150.0,25.0)
    transport_rate=st.number_input("Inbound transport / unit",0.0,100000.0,0.25,0.05)

st.subheader("1. Supplier network")
supplier_input=st.data_editor(DEFAULT_SUPPLIERS,num_rows="dynamic",use_container_width=True,key="supplier_editor",
    column_config={
        "unit_cost":st.column_config.NumberColumn("Unit cost",min_value=0.0),
        "lead_time":st.column_config.NumberColumn("Lead time (months)",min_value=0,step=1),
        "capacity":st.column_config.NumberColumn("Monthly capacity",min_value=0,step=50),
        "allocation_share":st.column_config.NumberColumn("Sourcing share",min_value=0.0,max_value=1.0),
        "reliability":st.column_config.NumberColumn("Reliability",min_value=0.0,max_value=1.0),
        "disruption_delay":st.column_config.NumberColumn("Extra delay (months)",min_value=0,step=1)})
ok,msg=validate_suppliers(supplier_input)
if not ok: st.error(msg); st.stop()
supplier_input=normalize_shares(supplier_input)
st.caption("Allocation shares are automatically normalized to total 100%. Capacity is a per-supplier, per-order-cycle limit.")

st.subheader("2. Run simulation")
c1,c2=st.columns([1,3])
with c1: run=st.button("▶ Run supply chain simulation",type="primary",use_container_width=True)
with c2: st.write("The model tracks monthly demand, inventory, backorders, supplier orders, inbound pipeline and operating costs.")
if run:
    m,o,p=simulate(supplier_input,int(horizon),base_demand,cv,growth,seasonality,review,safety_months,
                   opening_stock,opening_backlog,holding_rate,shortage_rate,fixed_order_cost,transport_rate,
                   scenario,int(disruption_start),int(disruption_duration),severity,int(seed))
    st.session_state["sc_result"]={"monthly":m,"orders":o,"pipeline":p,"scenario":scenario}
res=st.session_state.get("sc_result")
if res:
    m,o,p=res["monthly"],res["orders"],res["pipeline"]; k=summarize(m)
    st.divider(); st.subheader("3. Executive performance dashboard")
    cols=st.columns(4)
    cols[0].metric("Total modeled cost",f"{k['Total cost']:,.0f}")
    cols[1].metric("Average monthly service",f"{k['Average service']:.1f}%")
    cols[2].metric("Demand fill rate",f"{k['Demand fill rate']:.1f}%")
    cols[3].metric("Ending backlog",f"{k['Ending backlog']:,.0f} units")
    cols=st.columns(4)
    cols[0].metric("Average inventory",f"{k['Average inventory']:,.0f} units")
    cols[1].metric("Peak backlog",f"{k['Peak backlog']:,.0f} units")
    cols[2].metric("Total replenishment",f"{k['Total replenishment']:,.0f} units")
    cols[3].metric("Scenario",res["scenario"])
    tabs=st.tabs(["📈 Demand & inventory","💰 Cost analytics","🏭 Supplier performance","🚦 Resilience","📦 Pipeline","🧾 Data & exports"])
    with tabs[0]:
        fig=go.Figure()
        for col in ["Demand","Fulfilled","Ending inventory","Backlog"]:
            fig.add_trace(go.Scatter(x=m.Month,y=m[col],mode="lines+markers",name=col))
        fig.update_layout(title="Demand, fulfillment and inventory position",xaxis_title="Month",yaxis_title="Units",hovermode="x unified")
        st.plotly_chart(fig,use_container_width=True)
        st.plotly_chart(px.bar(m,x="Month",y=["Ending inventory","Backlog"],barmode="group",title="Month-end inventory and backlog"),use_container_width=True)
        st.plotly_chart(px.line(m,x="Month",y="Service level",markers=True,title="Monthly service level (%)"),use_container_width=True)
    with tabs[1]:
        costcols=["Procurement cost","Transport cost","Ordering cost","Holding cost","Shortage cost"]
        st.plotly_chart(px.area(m,x="Month",y=costcols,title="Monthly cost composition"),use_container_width=True)
        mix=m[costcols].sum().rename_axis("Cost category").reset_index(name="Cost")
        st.plotly_chart(px.pie(mix,names="Cost category",values="Cost",hole=.45,title="Cumulative cost composition"),use_container_width=True)
        cum=m[["Month","Total cost"]].copy(); cum["Cumulative cost"]=cum["Total cost"].cumsum()
        st.plotly_chart(px.line(cum,x="Month",y="Cumulative cost",markers=True,title="Cumulative modeled cost"),use_container_width=True)
    with tabs[2]:
        if not o.empty:
            s=o.groupby("Supplier",as_index=False).agg(Ordered=("Requested","sum"),Shipped=("Shipped","sum"),Delayed=("Delayed","sum"),
                Average_unit_cost=("Unit cost","mean"),Disrupted_cycles=("Disrupted","sum"))
            s["Shipment ratio (%)"]=np.where(s.Ordered>0,s.Shipped/s.Ordered*100,0)
            st.dataframe(s.round(2),use_container_width=True,hide_index=True)
            st.plotly_chart(px.bar(s,x="Supplier",y=["Ordered","Shipped","Delayed"],barmode="group",title="Supplier fulfillment and delays"),use_container_width=True)
            st.plotly_chart(px.scatter(s,x="Average_unit_cost",y="Shipment ratio (%)",size="Ordered",color="Supplier",title="Supplier cost versus shipment ratio"),use_container_width=True)
            st.plotly_chart(px.bar(s,x="Supplier",y="Disrupted_cycles",title="Disrupted supplier order cycles"),use_container_width=True)
        else: st.info("No replenishment orders were placed.")
    with tabs[3]:
        st.plotly_chart(px.line(m,x="Month",y="Service level",markers=True,title="Service level through the disruption window"),use_container_width=True)
        st.plotly_chart(px.bar(m,x="Month",y="Disrupted suppliers",title="Disrupted suppliers by month"),use_container_width=True)
        st.plotly_chart(px.line(m,x="Month",y=["Backlog","Ending inventory"],title="Inventory and backlog resilience"),use_container_width=True)
        st.info("Assess resilience through service deterioration, backlog accumulation and post-event recovery.")
    with tabs[4]:
        if not p.empty:
            st.plotly_chart(px.scatter(p,x="Placed month",y="Arrival month",size="Quantity",color="Supplier",
                hover_data=["Quantity"],title="Order placement versus expected arrival"),use_container_width=True)
            heat=p.pivot_table(index="Supplier",columns="Arrival month",values="Quantity",aggfunc="sum",fill_value=0)
            st.plotly_chart(px.imshow(heat,aspect="auto",title="Inbound pipeline heatmap by supplier and arrival month"),use_container_width=True)
            st.dataframe(p.round(2),use_container_width=True,hide_index=True)
        else: st.info("No pipeline orders were generated.")
    with tabs[5]:
        st.dataframe(m.round(2),use_container_width=True,hide_index=True)
        st.download_button("⬇ Monthly results CSV",m.to_csv(index=False).encode(), "monthly_supply_chain_results.csv","text/csv")
        st.download_button("⬇ Supplier order log CSV",o.to_csv(index=False).encode(), "supplier_order_log.csv","text/csv")
        st.download_button("⬇ Pipeline CSV",p.to_csv(index=False).encode(), "replenishment_pipeline.csv","text/csv")
        bundle=io.BytesIO()
        with zipfile.ZipFile(bundle,"w",zipfile.ZIP_DEFLATED) as z:
            z.writestr("monthly_results.csv",m.to_csv(index=False)); z.writestr("supplier_orders.csv",o.to_csv(index=False)); z.writestr("pipeline.csv",p.to_csv(index=False))
        st.download_button("📦 Download all outputs (ZIP)",bundle.getvalue(),"supply_chain_outputs.zip","application/zip")
    st.subheader("4. Scenario interpretation")
    st.markdown(f"- **Scenario:** {res['scenario']}  \n- **Average service:** {k['Average service']:.1f}%  \n- **Demand fill rate:** {k['Demand fill rate']:.1f}%  \n- **Peak backlog:** {k['Peak backlog']:,.0f} units  \n- **Total modeled cost:** {k['Total cost']:,.2f}")
with st.expander("Model assumptions and equations"):
    st.markdown("""
    **Inventory position** = on-hand inventory + open pipeline − backlog.

    **Target stock** = expected monthly demand × (review period + safety-stock months).

    **Replenishment need** = max(0, target stock − inventory position).

    **Total cost** = procurement + inbound transport + fixed ordering + holding + backlog penalty.

    Demand is trend- and seasonality-adjusted with seeded normal random variation. Unfulfilled demand is backordered. Supplier allocations are fixed shares normalized to 100%, and each supplier's capacity limits its allocation in an order cycle. An affected order is split into an immediate shipment portion and a delayed portion.

    This is a monthly planning simulation, not an ERP system. It does not optimize sourcing shares automatically and does not model lost sales, production, multi-echelon flows, or real-time transactions.
    """)
st.caption("Resilient Supply Chain Control Tower · Scenario-based planning and inventory resilience simulation")
