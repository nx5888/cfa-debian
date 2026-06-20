# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['_gui_server.py'],
    pathex=['../deps_tools/_site'],
    binaries=[],
    datas=[('D:\\workspace\\_memory_\\deps_tools\\_site', 'deps_tools/_site'), ('D:\\workspace\\_memory_\\tools\\dist\\gui', 'gui'), ('D:\\workspace\\_memory_\\tools\\_sync_documents.py', '.'), ('D:\\workspace\\_memory_\\tools\\cnx_chroma.py', '.'), ('D:\\workspace\\_memory_\\tools\\_auto_index.py', '.')],
    hiddenimports=['fastapi', 'uvicorn', 'websockets', 'jinja2', 'pydantic', 'starlette', 'click', 'h11', 'httpcore', 'httpx', 'anyio', 'sniffio', 'pystray', 'PIL', 'PIL.Image', 'PIL.ImageDraw', 'pystray._win32', 'chromadb', 'chromadb.config', 'chromadb.api', 'chromadb.db', 'chromadb.api.models', 'chromadb.api.types', 'chromadb.telemetry', 'chromadb.telemetry.product', 'chromadb.telemetry.product.posthog', 'chromadb.telemetry.product.events', 'chromadb.utils', 'chromadb.errors', 'chromadb.api.default', 'chromadb.api.rust', '_chroma_concurrent', '_cfa_lock', '_config_manager', '_wild_architect', '_gate_checker', '_cfa_monitor', '_lazy_sync', '_sync_documents'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['pkg_resources', 'setuptools'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='CFA-GUI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='NONE',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='CFA-GUI',
)
