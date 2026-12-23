"""Dump type/field/method names from the MelonLoader-generated IL2CPP interop assembly.

Usage: python inspect_asm.py <substring> [<substring> ...]
Set MUSEDASH_ASM to override the MelonLoader Assembly-CSharp.dll path.
"""
import os
import sys

import dnfile

ASM = os.environ.get(
    "MUSEDASH_ASM",
    r"E:\Steam\steamapps\common\Muse Dash\MelonLoader\Il2CppAssemblies\Assembly-CSharp.dll")

pe = dnfile.dnPE(ASM)
md = pe.net.mdtables
needles = [s.lower() for s in sys.argv[1:]]

seen = 0
for row in md.TypeDef:
    name = str(row.TypeName)
    ns = str(row.TypeNamespace)
    full = f"{ns}.{name}" if ns else name
    if needles and not any(n in full.lower() for n in needles):
        continue
    seen += 1
    print(f"\n=== {full}")
    fields = [str(f.row.Name) for f in row.FieldList]
    if fields:
        print("  fields:", ", ".join(fields[:60]))
    methods = [str(m.row.Name) for m in row.MethodList]
    if methods:
        print("  methods:", ", ".join(methods[:60]))

print(f"\nmatched {seen} types")
