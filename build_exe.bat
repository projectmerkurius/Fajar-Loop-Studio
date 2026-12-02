@echo off
setlocal
cd /d "%~dp0"
py -m pip install pyinstaller
if errorlevel 1 goto failed
py -m PyInstaller --noconfirm --clean --onefile --windowed --icon logo.ico --add-data "logo.png;." --name FajarLoopStudio --distpath dist main.py
if errorlevel 1 goto failed
if exist "ffmpeg.exe" copy /Y "ffmpeg.exe" "dist\ffmpeg.exe" >nul
if not exist "dist\ffmpeg.exe" if exist "ffmpeg\bin\ffmpeg.exe" copy /Y "ffmpeg\bin\ffmpeg.exe" "dist\ffmpeg.exe" >nul
if not exist "dist\ffmpeg.exe" echo PERINGATAN: Salin ffmpeg.exe ke folder dist sebelum menjalankan aplikasi.
echo SELESAI: folder dist berisi FajarLoopStudio.exe dan ffmpeg.exe jika FFmpeg tersedia.
pause
exit /b 0
:failed
echo BUILD GAGAL. Periksa pesan kesalahan di atas.
pause
exit /b 1
