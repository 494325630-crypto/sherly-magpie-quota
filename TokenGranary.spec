from pathlib import Path

root = Path(SPECPATH)
assets = root / 'assets'
a = Analysis(
    [str(root / 'sherly_quota.pyw')],
    datas=[(str(assets / name), 'assets') for name in ('squirrel.png', 'pixel.ttf', 'granary.ico')],
    excludes=['PySide6.QtNetwork'],
)

# Raster QWidget rendering only needs the Windows platform, style and icon reader.
plugins = {
    'platforms/qwindows.dll',
    'styles/qmodernwindowsstyle.dll',
    'imageformats/qico.dll',
}

def required(name):
    path = Path(name).as_posix()
    if path.startswith('PySide6/plugins/'):
        return path.removeprefix('PySide6/plugins/') in plugins
    if path.startswith('PySide6/Qt6') and path.endswith('.dll'):
        return Path(name).name in {'Qt6Core.dll', 'Qt6Gui.dll', 'Qt6Widgets.dll'}
    return path != 'PySide6/opengl32sw.dll'

a.binaries = [entry for entry in a.binaries if required(entry[0])]
a.datas = [entry for entry in a.datas if not Path(entry[0]).as_posix().startswith('PySide6/translations/')]

exe = EXE(
    PYZ(a.pure), a.scripts, a.binaries, a.datas, [],
    name='TokenGranary', icon=str(assets / 'granary.ico'), console=False, upx=False,
)
