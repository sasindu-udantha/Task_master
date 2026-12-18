"""Writes build/version_info.txt (Windows file properties for TaskMaster.exe)."""
import sys
v = sys.argv[1]
n = [int(x) for x in v.split(".")] + [0] * 4
t = tuple(n[:4])
open("build/version_info.txt", "w", encoding="utf-8").write(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={t}, prodvers={t}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Sasindu Udantha'),
      StringStruct('FileDescription', 'Task Master'),
      StringStruct('FileVersion', '{v}'),
      StringStruct('InternalName', 'TaskMaster'),
      StringStruct('LegalCopyright', 'Sasindu Udantha'),
      StringStruct('OriginalFilename', 'TaskMaster.exe'),
      StringStruct('ProductName', 'Task Master'),
      StringStruct('ProductVersion', '{v}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""")
