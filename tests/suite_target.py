"""Check package naming independent of the host running Python."""
import struct
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import suite

def header(system,arch):
    x64=arch=='x64'
    if system=='linux':
        return b'\x7fELF\x02\x01'+bytes(12)+struct.pack('<H',62 if x64 else 183)
    if system=='macos':
        return b'\xcf\xfa\xed\xfe'+struct.pack('<I',0x01000007 if x64 else 0x0100000c)
    return b'MZ'+bytes(58)+struct.pack('<I',64)+b'PE\x00\x00'+struct.pack('<H',0x8664 if x64 else 0xaa64)

def check(system,arch):
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)
        (folder/'native').mkdir()
        ext='.exe' if system=='windows' else ''
        for name in ('fieldbook-compare','fieldbook-engine','motion','linkage','forecast','measured'):
            path=folder/'native'/(name+ext)
            path.write_bytes(header(system,arch))
        assert suite.target(folder,folder)==system+'-'+arch
        path.write_bytes(header(system,'arm64' if arch=='x64' else 'x64'))
        try:suite.target(folder,folder)
        except ValueError as err:assert 'Cannot combine' in str(err)
        else:raise AssertionError('Mixed targets must stop packaging')

if __name__=='__main__':
    for system in ('macos','linux','windows'):
        for arch in ('x64','arm64'):check(system,arch)
    print('PASS six executable header fixtures and six mixed-target rejections')
