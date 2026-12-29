"""Pure calculations for independently testing the agreed rules, using synthetic data.
Not an approved transaction normaliser. Ambiguous inputs must be resolved upstream.
"""
from decimal import Decimal as D, ROUND_HALF_UP


def number(value):
    v=D(str(value));
    if not v.is_finite() or v<0: raise ValueError('Expected finite nonnegative number')
    return v


def kilograms(qty, unit):
    weights={'kg':D(1),'boxes':D(24),'crates':D(20)}
    if unit.lower() not in weights: raise ValueError('Unknown weight unit')
    q=number(qty)
    if q<=0: raise ValueError('Quantity must be positive')
    return q*weights[unit.lower()]


def gross_per_kg(rate):
    r=number(rate)
    if not 0<r<=5000: raise ValueError('Rate requires review')
    return r if r<300 else r/D(24)


def net_realisation(kg, gross_kg, commission_percent, freight_kg, labour_kg):
    q,g,c,f,l=map(number,(kg,gross_kg,commission_percent,freight_kg,labour_kg))
    if q<=0 or g<=0 or c>100: raise ValueError('Invalid quantity, price or commission')
    money=lambda v: v.quantize(D("0.01"), rounding=ROUND_HALF_UP)
    gross=money(q*g); commission=money(gross*c/100); freight=money(q*f); labour=money(q*l)
    net=gross-commission-freight-labour
    return {'kg':q,'gross':gross,'commission':commission,'freight':freight,'labour':labour,'net':net,'net_per_kg':net/q}


def weighted_net(rows):
    q=sum((r['kg'] for r in rows),D(0))
    return sum((r['net'] for r in rows),D(0))/q if q else None


def modal_per_kg(price_quintal):
    result=number(price_quintal)/100
    if result<=0: raise ValueError('Modal price must be positive')
    return result
