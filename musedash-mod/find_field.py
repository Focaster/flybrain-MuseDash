"""Find types whose fields or methods mention a substring.

Usage: python find_field.py <substring> [...]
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
    for f in row.FieldList:
        n = str(f.row.Name)
        if "Native" in n:
            continue
        if any(x in n.lower() for x in needles):
            hits.append("F:" + n)
    for m in row.MethodList:
        n = str(m.row.Name)
        if any(x in n.lower() for x in needles):
            hits.append("M:" + n)
    if hits:
        ns = str(row.TypeNamespace)
        name = str(row.TypeName)
        print(f"{ns}.{name}: " + ", ".join(hits[:12]))
