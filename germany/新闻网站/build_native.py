"""Build in place. GX_RUST=off forces C++ only, GX_RUST=on requires rustc."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig

from Cython.Build import cythonize
from setuptools import Extension, setup

import gx_marks
import gx_runtime

root = Path(__file__).resolve().parent
os.chdir(root)
if not gx_marks.build_ready(root):
    raise SystemExit('gx source profile incomplete')
doc_epoch = gx_runtime.expected_doc_token(root)
if not doc_epoch:
    raise SystemExit('gx source profile incomplete')
build = root / 'build'
build.mkdir(exist_ok=True)
rustc = os.getenv('RUSTC') or shutil.which('rustc')
mode = os.getenv('GX_RUST', 'auto').lower()
if mode not in {'auto', 'on', 'off'}:
    raise SystemExit('GX_RUST must be auto, on or off')
if mode == 'on' and not rustc:
    raise SystemExit('GX_RUST=on requires rustc')
objects, macros = [], list(gx_marks.build_macros()) + [('GX_DOC_EPOCH', f'0x{doc_epoch:016x}ULL')]
if rustc and mode != 'off':
    obj = build / ('gx_tokens.obj' if os.name == 'nt' else 'gx_tokens.o')
    subprocess.run([rustc, '--edition=2021', '--crate-type=lib', '--emit=obj', '-O',
                    '-C', 'panic=abort', '-C', 'relocation-model=pic', '-o', obj, 'gx_tokens.rs'], check=True)
    objects.append(str(obj))
    macros.append(('GX_RUST', '1'))

# Optional Zig path for Windows x64 installations without Visual Studio.
zig = os.getenv('GX_ZIG')
if zig:
    if sys.platform != 'win32' or sysconfig.get_platform() != 'win-amd64':
        raise SystemExit('GX_ZIG is supported on Windows x64 only')
    cpp = build / 'gx_native.cpp'
    subprocess.run([sys.executable, '-m', 'cython', '--cplus', '-3', '-o', cpp,
                    'gx_native.pyx'], check=True)
    lib = Path(sys.base_prefix) / 'libs' / f'python{sys.version_info.major}{sys.version_info.minor}.lib'
    subprocess.run([zig, 'c++', '-shared', '-O2', '-g0', '-s', '-ffp-contract=off',
                    '-fno-rtti', '-DNDEBUG', '-U_DEBUG', '-target', 'x86_64-windows-gnu',
                    '-mcpu=baseline', '-std=c++17', '-I' + sysconfig.get_path('include'),
                    '-I' + str(root), cpp, *objects, *['-D' + k + '=' + str(v) for k, v in macros],
                    lib, '-o', build / 'gx_native.pyd'], check=True)
    shutil.copyfile(build / 'gx_native.pyd', root / ('gx_native' + sysconfig.get_config_var('EXT_SUFFIX')))
else:
    flags = ['/std:c++17', '/fp:precise'] if os.name == 'nt' else ['-std=c++17', '-ffp-contract=off']
    extension = Extension('gx_native', ['gx_native.pyx'], depends=[p.name for p in root.glob('gx_*.hpp')] + ['gx_marks.py', 'gx_runtime.py'],
                          language='c++', extra_compile_args=flags, define_macros=macros, extra_objects=objects)
    # Rebuild when the language selection changes, even without a .pyx edit.
    if 'build_ext' in sys.argv and '--force' not in sys.argv:
        sys.argv.append('--force')
    setup(name='guanxun-native', ext_modules=cythonize([extension], language_level=3))
