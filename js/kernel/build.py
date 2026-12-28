"""Apple clang emits a reloc-free SIMD object. Set the imported shared-memory limits."""
from pathlib import Path
import subprocess
root=Path(__file__).resolve().parent.parent
def leb(n):
    return bytes([n]) if n<128 else bytes([128+(n&127)])+leb(n>>7)
def leb5(n):
    return bytes(128+((n>>i)&127) for i in (0,7,14,21))+bytes([n>>28])
for stem,target in [('matvec','shared'),('index','index')]:
    obj=subprocess.check_output(['clang','--target=wasm32','-msimd128','-ffreestanding','-O3','-c',str(root/'kernel'/(stem+'.c')),'-o','-'])
    tag=b'__linear_memory\x02'
    pos=obj.index(tag)+len(tag)
    assert obj[pos:pos+2]==b'\0\0'
    start=obj.index(b'\x02',8+6+sum((obj[9+i]&127)<<(7*i) for i in range(5)))+1
    size=sum((obj[start+i]&127)<<(7*i) for i in range(5))
    assert start+5<pos<start+5+size
    for shared in [True,False]:
        limits=b'\x03\0'+leb(32768) if shared else b'\0\0'
        data=obj[:start]+leb5(size+len(limits)-2)+obj[start+5:pos]+limits+obj[pos+2:]
        name=target if shared else stem+('-solo' if stem=='index' else '')
        (root/'src'/(name+'.wasm')).write_bytes(data)
