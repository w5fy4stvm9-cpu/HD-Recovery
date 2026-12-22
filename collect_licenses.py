from pathlib import Path
import importlib.metadata as md
import shutil, sys, re
out=Path('dist/third-party-licenses');out.mkdir(parents=True,exist_ok=True)
for d in md.distributions():
    n=re.sub(r'[^a-zA-Z0-9_.-]','_',d.metadata.get('Name','unknown'))
    root=out/n;root.mkdir(exist_ok=True)
    (root/'METADATA.txt').write_text(d.read_text('METADATA') or '',encoding='utf-8')
    for f in d.files or ():
        if any('license' in x.lower() or 'copying' in x.lower() or 'notice' in x.lower() for x in f.parts):
            src=Path(d.locate_file(f))
            if src.is_file():shutil.copy2(src,root/('__'.join(f.parts[-3:])))
for n in ('LICENSE.txt','LICENSE','COPYING'):
    p=Path(sys.base_prefix)/n
    if p.is_file():shutil.copy2(p,out/('Python-'+n))
# The licence texts the notices name by path: the payload carries one GPL-2.0 program, and
# the installer has to carry its licence and the note that says where its source is.
src=Path('LICENSES')
if src.is_dir():
    for f in sorted(src.glob('*.txt')):shutil.copy2(f,out/('GPL-' + f.name if f.name.startswith('GPL') else f.name))
