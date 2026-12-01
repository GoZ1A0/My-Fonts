Unicode True
!ifndef APP_STAGE
!define APP_STAGE "dist\MyFontsDesktop"
!endif
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!define MUI_ICON "ui\assets\brand\app.ico"
!define MUI_UNICON "ui\assets\brand\app.ico"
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
  File /r /x "*.log" /x "smoke*" "${APP_STAGE}\*"
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/TEST" $R1
  ${IfNot} ${Errors}
    Goto installation_complete
  ${EndIf}
  CreateDirectory "$SMPROGRAMS\MyFonts"
  CreateShortcut "$SMPROGRAMS\MyFonts\MyFonts.lnk" "$INSTDIR\MyFonts.exe" "" "$INSTDIR\resources\ui\assets\brand\app.ico"
  CreateShortcut "$DESKTOP\MyFonts.lnk" "$INSTDIR\MyFonts.exe" "" "$INSTDIR\resources\ui\assets\brand\app.ico"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MyFonts" "DisplayName" "MyFonts"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MyFonts" "DisplayVersion" "1.5.0"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MyFonts" "DisplayIcon" "$INSTDIR\MyFonts.exe,0"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MyFonts" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
  installation_complete:
SectionEnd
Section "Uninstall"
  !include "output\uninstall-files.nsh"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\MyFonts\MyFonts.lnk"
  Delete "$DESKTOP\MyFonts.lnk"
  RMDir "$SMPROGRAMS\MyFonts"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MyFonts"
SectionEnd
