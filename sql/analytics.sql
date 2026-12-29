-- Inputs: pattis and public_prices views over Parquet. All unit-price measures are centralised here.
CREATE OR REPLACE VIEW lot_measures AS
SELECT *, gross_value/quantity_kg AS gross_per_kg, commission/quantity_kg AS commission_per_kg,
freight/quantity_kg AS freight_per_kg, labour/quantity_kg AS labour_per_kg,
net_value/quantity_kg AS net_per_kg, (gross_value-net_value)/gross_value AS deduction_ratio
FROM pattis;
CREATE OR REPLACE VIEW weekly_metrics AS
SELECT market,variety,size,week_start,count(*) AS lots,sum(quantity_kg) AS kg,
sum(gross_value) AS gross_value,sum(commission) AS commission,sum(freight) AS freight,
sum(labour) AS labour,sum(net_value) AS net_value,
sum(gross_value)/sum(quantity_kg) AS gross_per_kg,
sum(net_value)/sum(quantity_kg) AS net_per_kg
FROM lot_measures GROUP BY market,variety,size,week_start;
CREATE OR REPLACE VIEW matched_markets AS
SELECT a.variety,a.size,a.week_start,a.kg AS azadpur_kg,b.kg AS parala_kg,
a.net_per_kg AS azadpur_net_per_kg,b.net_per_kg AS parala_net_per_kg,
a.net_per_kg-b.net_per_kg AS azadpur_minus_parala
FROM weekly_metrics a JOIN weekly_metrics b USING(variety,size,week_start)
WHERE a.market='Azadpur' AND b.market='Parala';
CREATE OR REPLACE VIEW gross_vs_public AS
SELECT a.market,a.variety,a.size,a.dispatch_date,sum(a.quantity_kg) AS kg,
sum(a.gross_value)/sum(a.quantity_kg) AS gross_per_kg,
sum(a.net_value)/sum(a.quantity_kg) AS net_per_kg,p.modal_rs_qtl/100 AS public_modal_per_kg,
sum(a.net_value)/sum(a.quantity_kg)-p.modal_rs_qtl/100 AS net_gap_per_kg,
sum(a.gross_value)/sum(a.quantity_kg)-p.modal_rs_qtl/100 AS gross_gap_per_kg,
CASE WHEN p.modal_rs_qtl IS NULL THEN 'No verified matching quote' ELSE 'Matched by exact market, variety and day' END AS match_status
FROM lot_measures a LEFT JOIN public_prices p ON a.market=p.market AND lower(a.variety)=lower(p.variety)
AND a.dispatch_date=p.date GROUP BY a.market,a.variety,a.size,a.dispatch_date,p.modal_rs_qtl;
CREATE OR REPLACE VIEW agent_delays AS
SELECT agent_code,count(*) AS lots,count(payment_days) AS dated_lots,
avg(payment_days) AS mean_reported_days,median(payment_days) AS median_reported_days,
count(*) FILTER (WHERE payment_days IS NULL) AS unverified_or_missing_date
FROM lot_measures GROUP BY agent_code;
CREATE OR REPLACE VIEW variety_size_share AS
SELECT variety,size,sum(quantity_kg) AS kg, sum(quantity_kg)/sum(sum(quantity_kg)) OVER(PARTITION BY variety) AS volume_share
FROM lot_measures GROUP BY variety,size;
