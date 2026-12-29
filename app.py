"""Streamlit client analytics. Local/private use until data approvals are received."""
from pathlib import Path
import json
import pandas as pd
import streamlit as st
import plotly.express as px
from harvestiq.ogd_prices import load_quotes, compare_lots
from harvestiq.ogd_arrivals import load_arrivals

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'outputs'
st.set_page_config(page_title='HarvestIQ | Market Analytics',page_icon='🍎',layout='wide')
st.markdown("""
<style>
[data-testid="stAppViewContainer"] {background:#f5f7f3}
[data-testid="stHeader"] {background:transparent}
[data-testid="stSidebar"] {background:#e9efe6}
[data-testid="stMetric"] {background:#fff;border:1px solid #d9e4d4;padding:1rem;border-radius:12px}
h1,h2,h3 {letter-spacing:-.025em;color:#203b2c}
.block-container {padding-top:2rem}
</style>
""",unsafe_allow_html=True)
st.title('HarvestIQ')
st.caption('APPLE SALES REALISATION  •  DEC 2025 – NOV 2026')
if not (OUT/'quality_report.json').exists():
    st.warning('No local build found. Run the pipeline with the original private client ZIP, then reload.')
    st.code('python -m harvestiq.build --client-zip data/raw/KHAGS_apple_pattis_Dec25_Nov26.zip')
    st.stop()
@st.cache_data
def read_data(name,mtime):
    return pd.read_parquet(OUT/f'{name}.parquet')
def data(name):
    p=OUT/f'{name}.parquet'
    return read_data(name,p.stat().st_mtime_ns)
report=json.loads((OUT/'quality_report.json').read_text())
if report.get('freight_rule_version')!='column_then_remarks_v1' or report.get('design_rule_version')!='net_el_xl_v2':
    st.warning('The existing build uses older design rules. Rebuild with the original private client ZIP before reviewing figures.')
    st.code('python -m harvestiq.build --client-zip data/raw/KHAGS_apple_pattis_Dec25_Nov26.zip')
    st.stop()

st.warning('PROVISIONAL ANALYSIS — excludes rows awaiting business-rule confirmation; not a complete year or accepted release.')
lots=data('lot_measures')
weekly=data('weekly_metrics')
matched=data('matched_markets')

delays=data('agent_delays')
st.sidebar.title('Filter analysis')
markets=st.sidebar.multiselect('Market',sorted(lots.market.unique()),default=sorted(lots.market.unique()))
varieties=st.sidebar.multiselect('Variety',sorted(lots.variety.unique()),default=sorted(lots.variety.unique()))
sizes=st.sidebar.multiselect('Size',sorted(lots['size'].unique()),default=sorted(lots['size'].unique()))
ds=pd.to_datetime(lots.dispatch_date)
interval=st.sidebar.date_input('Dispatch period',(ds.min().date(),ds.max().date()))
def select(f,date_col,market=True):
    result=f[f.variety.isin(varieties)&f['size'].isin(sizes)].copy()
    if market: result=result[result.market.isin(markets)]
    if len(interval)==2: result=result[pd.to_datetime(result[date_col]).dt.date.between(*interval)]
    return result
f=select(lots,'dispatch_date')
if f.empty:
    st.info('No lots match these filters.')
    st.stop()
kg=f.quantity_kg.sum(); grossval=f.gross_value.sum(); net=f.net_value.sum()
a,b,c,d=st.columns(4)
a.metric('Included lots',f'{len(f):,}')
b.metric('Volume (kg)',f'{kg:,.0f}')
c.metric('Deductions / kg',f'₹{(grossval-net)/kg:,.2f}')
d.metric('Net / kg',f'₹{net/kg:,.2f}')
tabs=st.tabs(['Market performance','Matched markets','Public benchmark','Payment timing','Data quality','Market arrivals'])
green='#34734c'
with tabs[0]:
    st.subheader('Realisation after deductions')
    g=f.groupby('market',as_index=False)[['quantity_kg','gross_value','net_value','commission','freight','labour']].sum()
    g['Net / kg']=g.net_value/g.quantity_kg
    for c in ['commission','freight','labour']:
        g[c+' / kg']=g[c]/g.quantity_kg
    fig=px.bar(g.sort_values('Net / kg',ascending=False),x='market',y='Net / kg',color_discrete_sequence=[green])
    st.plotly_chart(fig,width="stretch")
    st.caption('Volume-weighted figures, not an unweighted average of lots. Markets may have different variety/size/week mixes; use Matched markets for a fair comparison.')
    st.dataframe(g[['market','quantity_kg','Net / kg','commission / kg','freight / kg','labour / kg','commission','freight','labour']],hide_index=True,width="stretch")
    st.subheader('Weekly market volume')
    f2=f.groupby(['week_start','market'],as_index=False).quantity_kg.sum()
    st.plotly_chart(px.line(f2,x='week_start',y='quantity_kg',color='market',markers=True,labels={'week_start':'Week beginning','quantity_kg':'kg'}),width="stretch")
    size_mix=f.groupby(['variety','size'],as_index=False).quantity_kg.sum()
    size_mix['share']=size_mix.quantity_kg/size_mix.groupby('variety').quantity_kg.transform('sum')
    st.subheader('Size share by variety')
    st.plotly_chart(px.bar(size_mix,x='variety',y='share',color='size',labels={'share':'Share by weight'}),width="stretch")
with tabs[1]:
    st.subheader('Comparable mandi groups')
    comp=f[f.market!='CA store'].groupby(
        ['variety','size','week_start','market'],as_index=False)[
        ['quantity_kg','net_value','commission','freight','labour']].sum()
    keys=['variety','size','week_start']
    comp=comp[comp.groupby(keys).market.transform('nunique').ge(2)].copy()
    comp['Net / kg']=comp.net_value/comp.quantity_kg
    for c in ['commission','freight','labour']:
        comp[c+' / kg']=comp[c]/comp.quantity_kg
    if comp.empty: st.info('No comparable mandi groups in this selection.')
    else: st.dataframe(comp,hide_index=True,width='stretch')
    st.subheader('Azadpur versus Parala')
    st.caption('Exact variety, size and Monday-start week matches; both markets must have eligible lots. Date filter is applied to week start.')
    m=select(matched,'week_start',market=False)
    if not {'Azadpur','Parala'}.issubset(markets): st.info('Select both Azadpur and Parala in the market filters.')
    elif m.empty: st.info('No matched market pair for selection.')
    else:
        st.dataframe(m,hide_index=True,width="stretch")
        m2=m.copy();m2['stratum']=m2['variety']+' · '+m2['size']+' · '+m2['week_start']
        st.plotly_chart(px.bar(m2,x='stratum',y='azadpur_minus_parala',color='azadpur_minus_parala',color_continuous_scale=['#b56b4a','#e7e7e7',green],labels={'azadpur_minus_parala':'Azadpur less Parala (₹/kg)','stratum':'Matched group'}),width="stretch")
    st.caption('EL and XL are grouped as XL for comparison. No causal or comparative claim outside matched groups.')
with tabs[2]:
    st.subheader('Net realisation versus public mandi benchmark')
    if (OUT/'ogd_price_quality.json').is_file():
        try:
            q, oq = load_quotes(OUT)
            st.warning('Public grade is not equivalent to society size. Comparisons are indicative, not like-for-like grade matches. Market-day all-grade arrivals are separate from variety-level prices.')
            st.caption('Source: data.gov.in — Variety-wise Daily Market Prices Data of Commodity. Agmarknet standard INR/quintal converted to INR/kg; this export has no unit column.')
            st.markdown('[Government price data source](https://www.data.gov.in/resource/variety-wise-daily-market-prices-data-commodity)')
            qf=q[q.market.isin(set(markets)|({'Azadpur'} if 'CA store' in markets else set()))&q.variety.str.casefold().isin([v.casefold() for v in varieties])].copy()
            if len(interval)==2:
                qf=qf[pd.to_datetime(qf.date).dt.date.between(*interval)]
            p=compare_lots(f,q)
            available=p[p.public_modal_per_kg.notna()]
            a,b,c=st.columns(3)
            a.metric('Public quotes in selection',f'{len(qf):,}')
            b.metric('Matched eligible lots',f'{len(available):,}')
            c.metric('Unmatched eligible lots',f'{len(p)-len(available):,}')
            if not qf.empty:
                st.subheader('Reported modal prices')
                qf['Modal INR/kg']=qf.modal_rs_qtl/100
                qf['Series']=qf.market+' · '+qf.variety+' · '+qf.grade
                # Mark reported days, not interpolated data or missing-day zeroes.
                st.plotly_chart(px.scatter(qf,x='date',y='Modal INR/kg',color='Series',hover_data=['market','variety','grade']),width='stretch')
            if available.empty:
                st.info('No unique quote matches the selected eligible lots.')
            else:
                st.subheader('Society net versus public modal')
                st.plotly_chart(px.scatter(available,x='public_modal_per_kg',y='net_per_kg',color='market',hover_data=['variety','size','public_grade','dispatch_date'],labels={'public_modal_per_kg':'Public modal INR/kg','net_per_kg':'Society net INR/kg'}),width='stretch')
            st.dataframe(p,hide_index=True,width='stretch')
            st.caption('CA store uses the sale-month mean of unique Azadpur daily quotes for the same variety (provisional). Chandigarh lots remain unmatched unless an exact public Chandigarh quote exists. Missing prices are never imputed. Public modal is not grower net; the gap is indicative.')
            st.subheader('Public source coverage')
            st.dataframe(pd.DataFrame([{'Market':m,'Unique quotes':v['valid_unique_rows'],'Days reported':v['days_present'],'Days without records':v['days_missing']} for m,v in oq['coverage'].items()]),hide_index=True,width='stretch')
        except (OSError,ValueError,KeyError) as exc:
            st.error('OGD price import is missing or invalid. Rerun the documented import command.')
    else:
        q=data('public_prices')
        q['grade']='Unspecified'
        p=compare_lots(f,q)
        st.info('No verified separate OGD price import. Available legacy mapped quotes are used, otherwise lots are unmatched.')
        st.dataframe(p,hide_index=True,width='stretch')

with tabs[3]:
    st.subheader('Agent payment timing')
    st.info('Recorded payment date is not proof of full receipt. Missing or negative delays are not guessed.')
    d2=f.groupby('agent_code',dropna=False).agg(lots=('lot_code','count'),dated_lots=('payment_days','count'),median_days=('payment_days','median'),mean_days=('payment_days','mean')).reset_index()
    d2['agent_code']=d2.agent_code.fillna('Unassigned')
    st.dataframe(d2,hide_index=True,width="stretch")
    d3=d2.dropna(subset=['median_days']).sort_values('median_days',ascending=False)
    if not d3.empty: st.plotly_chart(px.bar(d3.head(20),x='agent_code',y='median_days',labels={'agent_code':'Agent alias','median_days':'Median recorded days'}),width="stretch")
with tabs[4]:
    st.subheader('Reconciliation and source status')
    a,b,c=st.columns(3)
    a.metric('Source rows',f'{report["source_rows"]:,}')
    b.metric('Loaded with rules',f'{report["measures"]["lots"]:,}')
    c.metric('Set aside',f'{report["status_counts"].get("set_aside",0):,}')
    st.dataframe(pd.read_csv(OUT/'monthly_reconciliation.csv'),hide_index=True,width="stretch")
    reasons=pd.DataFrame(report['reason_counts'].items(),columns=['Issue or rule','Count']).sort_values('Count',ascending=False)
    st.dataframe(reasons,hide_index=True,width="stretch")
    st.caption('Reason counts overlap; row statuses reconcile exactly.')
    coverage=report['market_quality']['coverage']
    st.caption('Full price + arrivals pipeline coverage (separate from the price-only OGD import):')
    if coverage: st.dataframe(pd.DataFrame([{'Market':m,'Days present':v['days_present'],'Days missing':v['days_missing']} for m,v in coverage.items()]),hide_index=True,width="stretch")
    if (OUT/'ogd_price_quality.json').is_file():
        try:
            _, quality = load_quotes(OUT)
            st.subheader('OGD price-only source coverage')
            st.dataframe(pd.DataFrame([{'Market':m,'Unique quotes':v['valid_unique_rows'],'Days reported':v['days_present'],'Days without records':v['days_missing']} for m,v in quality['coverage'].items()]),hide_index=True,width='stretch')
            st.caption('Variety-price export does not contain arrivals. The separate Market arrivals tab uses all-grade market-day totals, when imported. Full public-data acceptance is pending.')
        except (OSError,ValueError,KeyError):
            st.warning('Price-only import could not be verified.')
    st.caption('Member-specific view unavailable until source member identifier and access control are agreed; no farmer names or phone numbers are included.')

with tabs[5]:
    st.subheader('Daily public market arrivals')
    st.caption('All apple grades and varieties combined. Market and date filters apply; society variety/size selections do not filter these market totals.')
    st.markdown('[Official Agmarknet all-grades report](https://agmarknet.gov.in/alltypeofreports)')
    if not (OUT/'ogd_arrivals_quality.json').is_file():
        st.info('No verified arrivals import available. Follow docs/AGMARKNET_ARRIVALS.md.')
    else:
        try:
            av, aq=load_arrivals(OUT)
            av=av[av.market.isin(markets)].copy()
            if len(interval)==2:
                av=av[pd.to_datetime(av.date).dt.date.between(*interval)]
            if av.empty:
                st.info('No reported market-day arrivals in this selection.')
            else:
                av['weighted_modal_inr_kg']=av.weighted_modal_rs_qtl/100
                a,b,c=st.columns(3)
                a.metric('Reported market-days',f'{len(av):,}')
                b.metric('Reported arrivals (tonnes)',f'{av.arrival_tonnes.sum():,.2f}')
                c.metric('Markets with reports',f'{av.market.nunique()}')
                st.plotly_chart(px.scatter(av,x='date',y='arrival_tonnes',color='market',
                    labels={'date':'Report date','arrival_tonnes':'Arrivals (metric tonnes)'}),width='stretch')
                st.subheader('All-grades weighted modal price')
                st.plotly_chart(px.scatter(av,x='date',y='weighted_modal_inr_kg',color='market',
                    labels={'date':'Report date','weighted_modal_inr_kg':'Weighted modal price (INR/kg)'}),width='stretch')
                av['month']=pd.to_datetime(av.date).dt.strftime('%Y-%m')
                monthly=av.groupby(['month','market'],as_index=False).arrival_tonnes.sum()
                st.subheader('Monthly reported arrivals')
                st.plotly_chart(px.bar(monthly,x='month',y='arrival_tonnes',color='market',barmode='group',
                    labels={'month':'Month','arrival_tonnes':'Reported tonnes'}),width='stretch')
                st.dataframe(av.drop(columns=['month']),hide_index=True,width='stretch')
            st.subheader('Coverage across the requested year')
            st.dataframe(pd.DataFrame([{'Market':m,'Days reported':v['days_reported'],
                'Days without records':v['days_missing'],'Reported tonnes':float(v['reported_arrival_tonnes'])}
                for m,v in aq['coverage'].items()]),hide_index=True,width='stretch')
            st.caption('Missing dates are not treated as zero. Monthly totals reflect reported days only; source quantities are not independently audited. All-grades totals are never allocated to individual varieties or society sizes.')
        except (OSError,ValueError,KeyError):
            st.error('Arrival import missing or invalid. Rerun the documented import command.')
