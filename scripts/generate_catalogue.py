"""Rebuild the fictional December 2026 catalogue. No web prices or real suppliers."""
import csv, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
CITIES = {'Hyderabad': 0, 'Visakhapatnam': 700, 'Pune': 900, 'Chennai': 500, 'Bengaluru': 1200}
VENDORS = ['Deccan Office Systems (demo)', 'Coastal Devices (demo)', 'Meridian IT Supply (demo)']
SPECS = [('developer', 16, 512, 0, [53000, 56500, 63000], [5600, 4700, 4200]), ('data', 32, 1024, 8, [92000, 97000, 109000], [11200, 9400, 8500]), ('business', 8, 256, 0, [34000, 36500, 42000], [4100, 3600, 3200]), ('manager', 16, 512, 0, [49000, 51500, 61000], [5000, 4400, 4000])]

def generate():
    offers = []
    for city, extra in CITIES.items():
        for role, ram, ssd, gpu, prices, annual in SPECS:
            for i, vendor in enumerate(VENDORS):
                oid = f'{city[:3].upper()}-{role[:3].upper()}-{i + 1}'
                offers.append(dict(id=oid, supplier=vendor, role=role, name=f"{role.title()} {('Essential' if i == 0 else 'Plus' if i == 1 else 'Pro')}", ram=ram * (2 if i == 2 else 1), ssd=ssd * (2 if i == 2 else 1), gpu=gpu, price=prices[i] + extra, gst=18, stock=[65, 45, 35][i], days=[8, 12, 17][i], warranty=[24, 36, 36][i], annual_cost=annual[i], performance=[55, 68, 88][i], city=city, valid_until='2027-01-31', reference=f'DEMO-Q-{oid}/1'))
    bad = offers[0].copy()
    bad.update(id='HYD-DEV-LOW', name='Developer legacy', ram=8, price=30000, reference='DEMO-LEGACY/1')
    offers.append(bad)
    bad = offers[1].copy()
    bad.update(id='HYD-DEV-OLD', name='Expired developer quote', valid_until='2026-11-30', price=31000, reference='DEMO-EXPIRED/1')
    offers.append(bad)
    path = ROOT / 'infraplan/data/catalogue.json'
    path.write_text(json.dumps(offers, indent=2) + '\n')
    with (ROOT / 'assets/sample-quotes.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(offers[0]))
        w.writeheader()
        w.writerow(dict(offers[1], id='HYD-DEV-UPLOAD', reference='DEMO-UPLOAD/2', price=55750))
if __name__ == '__main__':
    generate()
