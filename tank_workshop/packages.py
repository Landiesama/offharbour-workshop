"""Package inspection/extraction with traversal and decompression limits."""
from pathlib import Path, PurePosixPath
import zipfile

MAX_TOTAL=4*1024**3
MAX_MEMBER=1024**3

def inspect_package(path):
    with zipfile.ZipFile(path) as z:
        return [{'name':i.filename,'size':i.file_size,'compressed':i.compress_size,'directory':i.is_dir()} for i in z.infolist()]

def extract_package(path,output,names=None):
    output=Path(output).resolve()
    if output.exists() and any(output.iterdir()):raise ValueError('输出目录必须为空，避免覆盖现有资源。')
    selected=set(names) if names is not None else None
    with zipfile.ZipFile(path) as z:
        infos=[i for i in z.infolist() if selected is None or i.filename in selected]
        if sum(i.file_size for i in infos)>MAX_TOTAL:raise ValueError('本次解包超过4 GiB，请分批选择资源。')
        seen=set()
        for i in infos:
            name=i.filename.replace('\\','/');p=PurePosixPath(name)
            if p.is_absolute() or '..' in p.parts or any(':' in part for part in p.parts):raise ValueError('不安全的包路径：'+name)
            dest=(output/Path(*p.parts)).resolve()
            if not dest.is_relative_to(output):raise ValueError('资源路径超出输出目录。')
            key=str(dest).casefold()
            if key in seen:raise ValueError('包内重复路径：'+name)
            seen.add(key)
            if i.file_size>MAX_MEMBER:raise ValueError('单资源超过1 GiB：'+name)
            if (i.external_attr>>16)&0o170000==0o120000:raise ValueError('包内符号链接不被接受。')
        output.mkdir(parents=True,exist_ok=True)
        for i in infos:
            dest=output/Path(*PurePosixPath(i.filename.replace('\\','/')).parts)
            if i.is_dir():dest.mkdir(parents=True,exist_ok=True);continue
            dest.parent.mkdir(parents=True,exist_ok=True)
            with z.open(i) as src,dest.open('xb') as dst:
                count=0
                while True:
                    chunk=src.read(1024*1024)
                    if not chunk:break
                    count+=len(chunk)
                    if count>i.file_size or count>MAX_MEMBER:raise ValueError('解包大小超出声明。')
                    dst.write(chunk)
    return len(infos)
