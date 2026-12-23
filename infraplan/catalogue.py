from dataclasses import dataclass, asdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from collections import Counter
import json
from .models import Offer, PlanRequest, SPECS, ROLES
DATA = Path(__file__).parent / 'data' / 'catalogue.json'

def money(price, gst=0, increase=0):
    """Return tax-inclusive integer paise. Round once at the unit level."""
    return int((Decimal(price) * 100 * (1 + Decimal(increase) / 100) * (1 + Decimal(gst) / 100)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))

@dataclass(frozen=True)
class Item:
    id: str
    role: str
    name: str
    supplier: str
    action: str
    unit: int
    tco: int
    stock: int
    days: int
    performance: int
    source: str
    specs: str
    pool: str = ''

    def row(self, qty):
        return {**asdict(self), 'qty': qty, 'amount': qty * self.unit, 'ownership': qty * self.tco}

def catalogue(req):
    records = [Offer.model_validate(x) for x in json.loads(DATA.read_text())]
    known = {x.id for x in records}
    if known.intersection((x.id for x in req.quotes)) or any((x.id.upper().startswith(('INV-', 'SH-', 'POL-')) for x in req.quotes)):
        raise ValueError('Uploaded quote ID conflicts with a catalogue or reserved ID')
    references = {(x.supplier.strip().casefold(), x.reference.strip().casefold(), x.role, x.city) for x in records}
    for quote in req.quotes:
        key = (quote.supplier.strip().casefold(), quote.reference.strip().casefold(), quote.role, quote.city)
        if key in references:
            raise ValueError('Repeated supplier quotation reference')
        references.add(key)
    return [x for x in records + req.quotes if x.city == req.requirements.city]

def reason(o, r, scenario):
    ram, ssd, gpu = SPECS[o.role]
    if o.valid_until < r.as_of:
        return 'Quotation expired'
    if o.supplier == scenario.unavailable:
        return 'Supplier unavailable in scenario'
    if o.stock == 0:
        return 'No stock'
    if o.days + scenario.delay > r.deadline:
        return 'Misses delivery deadline'
    if o.warranty < r.min_warranty:
        return 'Warranty below policy minimum'
    if o.ram < ram or o.ssd < ssd or o.gpu < gpu:
        return 'Mandatory workload specification not met'
    return ''

def options(req: PlanRequest):
    r, s = (req.requirements, req.scenario)
    items = []
    rejected = []
    for o in catalogue(req):
        why = reason(o, r, s)
        if why:
            rejected.append({'id': o.id, 'name': o.name, 'source': o.reference, 'reason': why})
            continue
        unit = money(o.price, o.gst, s.price_increase)
        items.append(Item(o.id, o.role, o.name, o.supplier, 'buy', unit, unit + o.annual_cost * 300, o.stock, o.days + s.delay, o.performance, o.reference, f'{o.ram} GB RAM / {o.ssd} GB SSD / {o.gpu} GB GPU / {o.warranty}m warranty'))
    # Distinct inspected demo assets; reuse and upgrade cannot double-count a device.
    if r.allow_reuse:
        if r.city == 'Hyderabad' and r.min_warranty <= 24:
            for role, n, rate, action, stock, days, perf in [('business', 'Existing office laptop', 0, 'reuse', 6, 1, 50), ('developer', 'Existing developer laptop + RAM/SSD upgrade', 10500, 'upgrade', 4, 5, 59)]:
                if days <= r.deadline:
                    unit = money(rate, 18)
                    items.append(Item(f'INV-{role}', role, n, 'Internal inventory', action, unit, unit + 3 * 6000 * 100, stock, days, perf, f'DEMO-ASSET-{role}/inspection', 'Inspected compatible after action / 24m internal support'))
    return (items, rejected)

def shared_lines(r):
    # Ancillary allowances are fixed estimates, not a complete network design.
    count = r.headcount
    shared = [('SH-DOCK', 'Keyboard / mouse kit', count, 1200, 200), ('SH-NET', 'Shared network allowance', (count + 15) // 16, 18500, 1500), ('SH-SETUP', 'Deployment and onboarding', count, 1500, 0)]
    return [Item(id, 'shared', name, 'Shared allowance', 'allowance', money(price, 18), money(price, 18) + annual * 300, qty, 0, 0, 'DEMO-SHARED/' + id, 'Planning allowance; obtain a separate quotation').row(qty) for id, name, qty, price, annual in shared]

def documents(req):
    docs = []
    for o in catalogue(req):
        docs.append({'id': o.id, 'role': o.role, 'source': o.reference, 'text': f'{o.name} {o.supplier} {o.city} {o.role} laptop {o.ram} GB RAM {o.ssd} GB SSD {o.gpu} GB GPU warranty {o.warranty} months price INR {o.price} stock {o.stock} delivery {o.days} days valid until {o.valid_until}'})
    for role, (ram, ssd, gpu) in SPECS.items():
        docs.append({'id': 'POL-' + role, 'role': role, 'source': 'DEMO-POLICY/' + role, 'text': f'Internal workload policy for {role}: minimum {ram} GB RAM, {ssd} GB SSD, {gpu} GB GPU. Mandatory specifications.'})
    for line in shared_lines(req.requirements):
        docs.append({'id': line['id'], 'role': 'shared', 'source': line['source'], 'text': line['name'] + ' synthetic regional planning allowance'})
    for item in options(req)[0]:
        if item.action != 'buy':
            docs.append({'id': item.id, 'role': item.role, 'source': item.source, 'text': item.name + ' ' + item.specs})
    return docs
