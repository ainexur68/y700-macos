"""Official firmware preflight: verify the deployed source overlay and board policy."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

device = Path(os.environ['UNIXNU_DEVICE'])
uefi = Path(os.environ['UNIXNU_UEFI'])
ufs_variant = os.environ.get('UNIXNU_ENABLE_UFS') == '1'
lzma_variant = os.environ.get('UNIXNU_ENABLE_LZMA') == '1'
allowed_edit = Path('Platforms/Lenovo/tb321fuPkg/tb321fu.dsc')
overlay = device / 'firmware/overlay'
for source in overlay.rglob('*'):
    if not source.is_file() or '__pycache__' in source.parts:
        continue
    relative = source.relative_to(overlay)
    if (ufs_variant or lzma_variant) and relative == allowed_edit:
        continue
    target = uefi / relative
    if not target.is_file() or hashlib.sha256(source.read_bytes()).digest() != hashlib.sha256(target.read_bytes()).digest():
        raise SystemExit('Deployed UEFI overlay differs: ' + str(relative))
checker = overlay / 'Platforms/Lenovo/tb321fuPkg/Tools/check-board.py'
subprocess.run([sys.executable, str(checker), '--uefi-root', str(uefi)], check=True)
