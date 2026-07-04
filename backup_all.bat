@echo off

cd /d C:\Users\organizer\Documents\kandang_ayam\kandang_ayam_iot\main_system

(
echo ======================================
echo %date% %time% START BACKUP

C:\Users\organizer\Documents\kandang_ayam\kandang_ayam_iot\venv-main\Scripts\python.exe backup.py

C:\Users\organizer\Documents\kandang_ayam\kandang_ayam_iot\venv-main\Scripts\python.exe backup_actuator.py

echo %date% %time% FINISH BACKUP
echo ======================================
) >> backup_log.txt 2>&1