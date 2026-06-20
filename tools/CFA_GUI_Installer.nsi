; CFA_GUI_Installer.nsi - CFA GUI安装包脚本
; ==========================================
; 使用NSIS制作Windows安装包
;
; 使用方法:
;   1. 安装NSIS (https://nsis.sourceforge.io/Download)
;   2. 右键此文件 -> Compile NSIS Script
;   3. 生成安装包: dist\CFA-GUI-Setup.exe

!include "MUI2.nsh"

; 基本信息
Name "CFA GUI"
OutFile "dist\CFA-GUI-Setup.exe"
InstallDir "$PROGRAMFILES\CFA-GUI"
RequestExecutionLevel admin

; 界面设置
!define MUI_ABORTWARNING
!define MUI_ICON "${NSISDIR}\Contrib\Graphics\Icons\modern-install.ico"
!define MUI_UNICON "${NSISDIR}\Contrib\Graphics\Icons\modern-uninstall.ico"

; 页面
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

; 语言
!insertmacro MUI_LANGUAGE "SimpChinese"

; 安装部分
Section "安装CFA GUI" SecMain
    SetOutPath "$INSTDIR"
    
    ; 复制文件
    File "dist\CFA-GUI.exe"
    File "README.md"
    File "LICENSE"
    
    ; 创建开始菜单快捷方式
    CreateDirectory "$SMPROGRAMS\CFA GUI"
    CreateShortCut "$SMPROGRAMS\CFA GUI\CFA GUI.lnk" "$INSTDIR\CFA-GUI.exe"
    CreateShortCut "$SMPROGRAMS\CFA GUI\卸载CFA GUI.lnk" "$INSTDIR\uninstall.exe"
    
    ; 创建桌面快捷方式
    CreateShortCut "$DESKTOP\CFA GUI.lnk" "$INSTDIR\CFA-GUI.exe"
    
    ; 写入卸载信息
    WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\CFA-GUI" \
        "DisplayName" "CFA GUI"
    WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\CFA-GUI" \
        "UninstallString" "$INSTDIR\uninstall.exe"
    WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\CFA-GUI" \
        "DisplayIcon" "$INSTDIR\CFA-GUI.exe"
    WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\CFA-GUI" \
        "Publisher" "CFA Team"
    
    ; 创建卸载程序
    WriteUninstaller "$INSTDIR\uninstall.exe"
SectionEnd

; 卸载部分
Section "卸载CFA GUI" Uninstall
    ; 删除文件
    Delete "$INSTDIR\CFA-GUI.exe"
    Delete "$INSTDIR\README.md"
    Delete "$INSTDIR\LICENSE"
    Delete "$INSTDIR\uninstall.exe"
    
    ; 删除快捷方式
    Delete "$SMPROGRAMS\CFA GUI\CFA GUI.lnk"
    Delete "$SMPROGRAMS\CFA GUI\卸载CFA GUI.lnk"
    Delete "$DESKTOP\CFA GUI.lnk"
    RMDir "$SMPROGRAMS\CFA GUI"
    
    ; 删除注册表
    DeleteRegKey HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\CFA-GUI"
    
    ; 删除安装目录(如果为空)
    RMDir "$INSTDIR"
SectionEnd
