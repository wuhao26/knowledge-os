# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：文件夹版（onedir）。

    .venv\\Scripts\\python.exe -m PyInstaller knowledge_os.spec -y

产物在 dist/knowledge_os/；config.toml 与 data/ 都在 exe 旁边（见 config.APP_ROOT），
不手改设置就不会生成 config.toml，程序直接按默认值跑。
"""

a = Analysis(
    ["run.py"],
    pathex=["src"],
    binaries=[],
    # 应用图标与启动卡片都从 assets/ 取，打包后落在 _MEIPASS/assets
    # 许可证文本必须随产物分发：Qt 走 LGPL（要附正文与版本说明），
    # Send2Trash / tomli 走 BSD / MIT（要保留版权声明原文），PyInstaller 的
    # bootloader 会编进 exe（GPL + Bootloader Exception，附正文即可）
    datas=[
        ("assets", "assets"),
        ("LICENSE", "."),
        ("NOTICE", "."),
        ("licenses", "licenses"),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        # 界面已改 Qt 原生：皮肤库与它顺带拖进来的 PIL（磨砂效果）都不会再出现，
        # 这里留着排除项，防止将来有人把这类依赖引回来时悄悄涨体积
        "qfluentwidgets",
        "qframelesswindow",
        "darkdetect",
        "PIL",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.Qt3DAnimation",
        "PySide6.Qt3DExtras",
        "PySide6.Qt3DInput",
        "PySide6.Qt3DLogic",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
        "PySide6.QtQuick",
        "PySide6.QtQml",
        "PySide6.QtQuickWidgets",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick",
        "PySide6.QtWebChannel",
        "PySide6.QtBluetooth",
        "PySide6.QtNfc",
        "PySide6.QtPositioning",
        "PySide6.QtSensors",
        "PySide6.QtSerialPort",
        "PySide6.QtSql",
        "PySide6.QtTest",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

# PySide6 的 hook 会顺着 DLL 依赖把 Qt6Quick / Qt6Qml 系列扫进来（本项目不用 QML，
# 界面全是 Widgets），以及一大堆用不到的语言翻译。这两处不靠 excludes 生效
# （它们是二进制与数据文件，不是 import），只能在这里过滤。
_QML_PREFIXES = ("Qt6Quick", "Qt6Qml", "Qt6LabsQmlModels", "Qt6LabsAnimation",
                 "Qt6LabsFolderListModel", "Qt6LabsPlatform", "Qt6LabsSettings",
                 "Qt6LabsSharedImage", "Qt6LabsWavefrontMesh")
a.binaries = TOC([b for b in a.binaries
                  if not any(b[0].startswith(p) for p in _QML_PREFIXES)])

# 翻译只留中文与英文（界面只有这两种），其余语言整目录删掉
_KEEP_LOCALES = ("zh_CN", "zh_TW", "en")
a.datas = TOC([d for d in a.datas
               if "translations" not in d[0]
               or any(code in d[0] for code in _KEEP_LOCALES)])

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="knowledge_os",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon="assets/app.ico",
    version=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="knowledge_os",
)
