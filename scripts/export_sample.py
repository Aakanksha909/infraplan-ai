"""Generate sample response and estimate from a real offline engine run."""
import json,tempfile
from pathlib import Path
from infraplan.models import PlanRequest
from infraplan.store import Store
from infraplan.service import create_run
from infraplan.reports import make_report

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        run=create_run(PlanRequest(),Store(Path(tmp)/'sample.sqlite'))
        Path('assets/example-response.json').write_text(json.dumps(run,indent=2,ensure_ascii=False)+'\n')
        Path('assets/sample-estimate.xlsx').write_bytes(make_report(run,'balanced'))
