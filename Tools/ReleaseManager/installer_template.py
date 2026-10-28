"""管理员安装包：只选择程序目录，数据库随程序保存，卸载保留数据。"""
TEMPLATE = r'''
Unicode true
ManifestDPIAware true
RequestExecutionLevel user
SetCompressor /SOLID lzma
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
Name "@@TITLE@@（测试版）"
OutFile "@@OUTPUT@@"
InstallDir "$LOCALAPPDATA\Programs\CanHostComputer\Test\@@PRODUCT@@"
ShowInstDetails show
VIProductVersion "@@VERSION@@.0"
VIAddVersionKey /LANG=2052 "ProductName" "@@TITLE@@测试安装包"
VIAddVersionKey /LANG=2052 "ProductVersion" "@@VERSION@@"
VIAddVersionKey /LANG=2052 "FileVersion" "@@VERSION@@"
VIAddVersionKey /LANG=2052 "FileDescription" "@@TITLE@@测试安装包"
VIAddVersionKey /LANG=2052 "CompanyName" "Zeng_weibo"
VIAddVersionKey /LANG=2052 "Author" "Zeng_weibo"
VIAddVersionKey /LANG=2052 "Comments" "Test installer; Git @@GIT_SHA@@"
VIAddVersionKey /LANG=2052 "LegalCopyright" "Zeng_weibo"
Var TestRoot
Var TestMode
!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!define MUI_DIRECTORYPAGE_TEXT_TOP "请选择程序安装目录。SQLCipher加密数据库将自动保存在该目录的 issued_authorizations.db，无需单独选择数据库位置。升级和卸载会保留数据库及备份。请选择当前Windows用户有写入权限的目录。"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"

Function .onInit
  StrCpy $TestMode "0"
  ${GetParameters} $0
  ${GetOptions} $0 "/TESTROOT=" $TestRoot
  StrCmp $TestRoot "" normal
  StrCpy $TestMode "1"
  StrCpy $INSTDIR "$TestRoot\@@PRODUCT@@"
  normal:
FunctionEnd

Function FindLegacy
  ReadRegStr $3 HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CanHostComputer.Test.@@PRODUCT@@" "InstallLocation"
  StrCmp $3 "" scan_source
  FileOpen $2 "$INSTDIR\legacy-issuance-path.txt" w
  FileWriteUTF16LE /BOM $2 "$3\issued_authorizations.db"
  FileClose $2
  Goto find_done
  scan_source:
  StrCpy $0 $EXEDIR
  StrCpy $1 0
  find_next:
  IntCmp $1 7 find_done
  IfFileExists "$0\Local\LocalAuthAdmin\data\issued_authorizations.db" 0 next_parent
  FileOpen $2 "$INSTDIR\legacy-issuance-path.txt" w
  FileWriteUTF16LE /BOM $2 "$0\Local\LocalAuthAdmin\data\issued_authorizations.db"
  FileClose $2
  Goto find_done
  next_parent:
  ${GetParent} $0 $0
  IntOp $1 $1 + 1
  StrCmp $0 "" find_done find_next
  find_done:
FunctionEnd

Section "安装"
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  File /oname=@@EXE@@ "@@SOURCE@@"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  ${If} $TestMode == "1"
    FileOpen $0 "$INSTDIR\test-install.marker" w
    FileWrite $0 "@@PRODUCT@@"
    FileClose $0
  ${Else}
    Call FindLegacy
    CreateDirectory "$SMPROGRAMS\CanHostComputer 测试版"
    CreateShortcut "$SMPROGRAMS\CanHostComputer 测试版\@@TITLE@@.lnk" "$INSTDIR\@@EXE@@"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CanHostComputer.Test.@@PRODUCT@@" "DisplayName" "@@TITLE@@测试版"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CanHostComputer.Test.@@PRODUCT@@" "DisplayVersion" "@@VERSION@@"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CanHostComputer.Test.@@PRODUCT@@" "Publisher" "Zeng_weibo"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CanHostComputer.Test.@@PRODUCT@@" "UninstallString" '$"$INSTDIR\Uninstall.exe$"'
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CanHostComputer.Test.@@PRODUCT@@" "InstallLocation" "$INSTDIR"
    WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CanHostComputer.Test.@@PRODUCT@@" "NoModify" 1
    WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CanHostComputer.Test.@@PRODUCT@@" "NoRepair" 1
  ${EndIf}
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  IfFileExists "$INSTDIR\test-install.marker" testing normal_uninstall
  normal_uninstall:
  Delete "$SMPROGRAMS\CanHostComputer 测试版\@@TITLE@@.lnk"
  RMDir "$SMPROGRAMS\CanHostComputer 测试版"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CanHostComputer.Test.@@PRODUCT@@"
  testing:
  Delete "$INSTDIR\@@EXE@@"
  Delete "$INSTDIR\legacy-issuance-path.txt"
  Delete "$INSTDIR\test-install.marker"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
'''
