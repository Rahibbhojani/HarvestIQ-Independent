"""Pandera gate on the allow-listed analytics table. A violation aborts the build."""
import pandera.pandas as pa
from pandera import Column,Check
import pandas as pd
SCHEMA=pa.DataFrameSchema({
'lot_code':Column(str,Check.str_matches(r'^LOT\d{5}$'),unique=True),
'source_month':Column(str,Check.str_matches(r'^20\d\d-\d\d$')),
'dispatch_date':Column(str,Check.str_matches(r'^20\d\d-\d\d-\d\d$')),
'week_start':Column(str,Check.str_matches(r'^20\d\d-\d\d-\d\d$')),
'market':Column(str,Check.isin(['Azadpur','Parala','Bhattakufar','Chandigarh','CA store'])),
'variety':Column(str,Check.isin(['Royal Delicious','Gala','Royal Gala','Red Gold','Golden','Granny Smith'])),
'size':Column(str,Check.isin(['EL','XL','L','M','S','ES','Pittu'])),
'agent_code':Column(str,Check.str_matches(r'^AG\d{3}$'),nullable=True),
'quantity_kg':Column(float,Check.gt(0)),
'gross_value':Column(float,Check.gt(0)),
'commission':Column(float,Check.ge(0)),
'freight':Column(float,Check.ge(0)),
'labour':Column(float,Check.ge(0)),
'net_value':Column(float,Check.ge(0)),
'payment_days':Column(float,Check.ge(0),nullable=True),
'payment_status':Column(str,Check.isin(['date_missing_or_invalid','date_before_dispatch','date_reported_full_payment_unverified'])),
'amount_relative_error':Column(float,Check.in_range(0,0.01)),
},strict=True,checks=Check(lambda d: ((d.gross_value-d.commission-d.freight-d.labour-d.net_value).abs()<0.011).all(),error='Net algebra must reconcile'))
def validate(df):
    try: return SCHEMA.validate(df,lazy=True)
    except pa.errors.SchemaErrors as exc: raise ValueError('Clean table schema failed; inspect local logic without printing raw values') from None
