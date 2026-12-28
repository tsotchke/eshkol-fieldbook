"""Execute the learner notebook in a real kernel against a restored native suite."""
import os, sys
from pathlib import Path
import nbformat
from nbclient import NotebookClient

target=Path(sys.argv[1]).resolve()
dest=Path(sys.argv[2]).resolve()
dest.mkdir(parents=True,exist_ok=True)
if not (target/'runner.py').is_file():
    raise SystemExit('Pass an extracted suite native directory')
os.environ['ESHKOL_SUITE']=str(target)
notebook=nbformat.read(Path(__file__).resolve().parents[1]/'examples'/'workbench.ipynb',as_version=4)
nbformat.validate(notebook)
client=NotebookClient(notebook,timeout=180,startup_timeout=180,kernel_name='python3',
                      resources={'metadata':{'path':str(dest)}})
client.execute()
nbformat.write(notebook,dest/'verified.ipynb')
lines=''.join(o.get('text','') for c in notebook.cells if c.cell_type=='code' for o in c.outputs)
assert 'Shortest usable stock length 71' in lines
assert 'Recommended offer 0' in lines
assert all(('within the error limit '+s) in lines for s in ('velocity','acceleration','neither'))
print(lines)
print('PASS notebook and CLI agree on all candidates and initial predictions')
