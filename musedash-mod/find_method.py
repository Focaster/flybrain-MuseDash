"""Find which types declare methods matching a name, and dump those types.

Usage: python find_method.py <method-substring> [...]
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

for row in md.TypeDef:
    hits = []
    for m in row.MethodList:
        n = str(m.row.Name)
        if any(x in n.lower() for x in needles):
            hits.append(n)
    if hits:
        ns = str(row.TypeNamespace)
        name = str(row.TypeName)
        print(f"\n=== {ns}.{name}")
        print("  matching methods:", ", ".join(hits[:20]))
        fields = [str(f.row.Name) for f in row.FieldList if not str(f.row.Name).startswith("Native")]
        if fields:
            print("  fields:", ", ".join(fields[:30]))
