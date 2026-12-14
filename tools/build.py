"""Build the three standalone plugins, their combined bundle and sample notebooks."""
import ast
import hashlib
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist'
PACKAGES = {'HoverEdit': 'HeadingDemo', 'ZimFold': 'Demo', 'ZimSlides': 'TeachingDemo'}


def version(value):
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?(?:-(?:alpha|beta|rc)\.[0-9]+)?',value):
        raise ValueError(f'Unsupported version {value!r}')
    return value


def plugin_files(name):
    folder = ROOT/name
    slug = name.lower()
    code = folder/slug
    files = {f'{slug}/{p.name}':p for p in code.glob('*.py')}
    for leaf in code.iterdir():
        if leaf.name != '__pycache__' and leaf.suffix != '.py':
            raise ValueError(f'Unreviewed plugin file {leaf.name}')
    for file in files.values():
        compile(file.read_bytes(), str(file), 'exec')
    init = ast.parse((code/'__init__.py').read_bytes())
    vals = [ast.literal_eval(node.value) for node in init.body if isinstance(node,ast.Assign)
            and any(getattr(t,'id',None)=='__version__' for t in node.targets)]
    number, = vals
    for doc in ('LICENSE','README.md'):
        files[slug+'/'+doc]=folder/doc
    return version(number),files


def package(label, entries):
    target=OUT/(label+'.zip')
    with zipfile.ZipFile(target,'w') as archive:
        for path,src in sorted(entries.items()):
            if (src.is_symlink() or not src.resolve().is_relative_to(ROOT)
                    or path.startswith('/') or '..' in path.split('/') or chr(92) in path):
                raise ValueError('Unsafe archive entry '+path)
            item = zipfile.ZipInfo(path, date_time=(2026,1,1,0,0,0))
            item.create_system=3
            item.external_attr=0o100644 << 16
            archive.writestr(item,src.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() or set(archive.namelist())!=set(entries):
            raise ValueError(f'Archive verification failed for {target}')
        for path,src in entries.items():
            if archive.read(path)!=src.read_bytes():
                raise ValueError(f'Incorrect bytes for {path}')
    return target


def main():
    release=version((ROOT/'VERSION').read_text().strip())
    OUT.mkdir(exist_ok=True)
    combined, demos, files = {}, {}, []
    for name,demo in PACKAGES.items():
        number,code = plugin_files(name)
        files.append(package(f'{name}-{number}-plugin-only',code))
        combined.update(code)
        base = ROOT/name/demo
        if not (base/'notebook.zim').is_file():
            raise ValueError(f'Missing sample for {name}')
        for file in base.rglob('*'):
            rel = file.relative_to(base)
            if not file.is_file() or any(part.startswith('.') for part in rel.parts):
                continue
            if file.suffix not in {'.png','.tex','.txt','.zim'}:
                raise ValueError('Unexpected demo asset '+str(rel))
            demos[f'{demo}/{rel.as_posix()}']=file
    # Only the reviewed, offline lesson assets belong in the download.
    for rel in ('notebook.zim', 'Home.txt', 'Web examples.txt', 'Home/photons.pptx',
                'Home/counts.csv', 'Home/lesson.pdf', 'Home/noise.png'):
        demos['LectureLab/'+rel] = ROOT/'HoverEdit'/'LectureLab'/rel
    files.append(package('ZimTeachingPlugins-'+release,combined))
    files.append(package('ZimTeachingDemos-'+release,demos))
    checks = ''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+chr(10) for p in files)
    (OUT/'SHA256SUMS.txt').write_bytes(checks.encode('ascii'))
    print(checks,end='')


if __name__=='__main__':
    main()
