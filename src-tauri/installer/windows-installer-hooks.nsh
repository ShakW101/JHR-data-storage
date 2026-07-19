!macro NSIS_HOOK_POSTINSTALL
  DetailPrint "Preparing Lepto Research Manager runtime..."
  nsExec::ExecToLog '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\resources\release\install-release-runtime.ps1" -AppInstallDirectory "$INSTDIR" -PostgreSqlInstaller "$INSTDIR\resources\release\postgresql\postgresql-16.14-2-windows-x64.exe"'
  Pop $0
  StrCmp $0 0 runtime_install_done
  MessageBox MB_ICONSTOP|MB_OK "Lepto Research Manager could not prepare its local PostgreSQL database. The installation log contains the detailed error. Exit code: $0"
  Abort
  runtime_install_done:
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  DetailPrint "Stopping Lepto Research Manager runtime services..."
  nsExec::ExecToLog '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\resources\release\uninstall-release-runtime.ps1"'
!macroend
