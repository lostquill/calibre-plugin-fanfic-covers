@echo off
rem Installs (or updates) the Fanfic Covers plugin in Calibre from this folder.
rem Double-click it with Calibre closed. Rebuilds FanficCovers.zip from the sources first.
setlocal
set "CAL=%ProgramFiles%\Calibre2"
if not exist "%CAL%\calibre-debug.exe" (
  echo Calibre est introuvable dans "%CAL%". Installez Calibre, puis relancez ce fichier.
  echo.
  pause
  exit /b 1
)
tasklist /FI "IMAGENAME eq calibre.exe" 2>nul | find /I "calibre.exe" >nul && (
  echo Calibre est ouvert. Fermez-le, puis relancez ce fichier.
  echo.
  pause
  exit /b 1
)
"%CAL%\calibre-debug.exe" -e "%~dp0tools\build_zip.py" || goto :error
"%CAL%\calibre-customize.exe" -a "%~dp0FanficCovers.zip" || goto :error
echo.
echo Module installe. Ouvrez Calibre : si le bouton Fanfic Covers n'est pas dans la barre d'outils,
echo ajoutez-le par Preferences, Barres d'outils et menus, La barre d'outils principale.
echo.
pause
exit /b 0
:error
echo.
echo L'installation a echoue (voir le message ci-dessus).
echo.
pause
exit /b 1
