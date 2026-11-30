Unicode True
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
Name "MyFonts"
OutFile "output\MyFonts-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\MyFonts"
RequestExecutionLevel user
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"
Section
  SetOutPath "$INSTDIR"
  File /r /x "*.log" /x "smoke*" "dist\MyFontsDesktop\*"
  ExecWait '"$SYSDIR\icacls.exe" "$INSTDIR" /grant "*S-1-15-2-1:(OI)(CI)(RX)"'
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/TEST" $R1
  ${IfNot} ${Errors}
    Goto installation_complete
  ${EndIf}
  CreateDirectory "$SMPROGRAMS\MyFonts"
  CreateShortcut "$SMPROGRAMS\MyFonts\MyFonts.lnk" "$INSTDIR\MyFonts.exe"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MyFonts" "DisplayName" "MyFonts"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MyFonts" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
  installation_complete:
SectionEnd
Section "Uninstall"
  !include "output\uninstall-files.nsh"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\MyFonts\MyFonts.lnk"
  RMDir "$SMPROGRAMS\MyFonts"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MyFonts"
SectionEnd
