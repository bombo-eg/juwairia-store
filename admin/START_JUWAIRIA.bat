
@echo off
title JUWAIRIA Accessories Manager
cd /d "%~dp0"

echo Starting JUWAIRIA Manager...
echo Please wait...

start "" http://127.0.0.1:5000

python -c "from dotenv import load_dotenv; load_dotenv('.env',override=True); import app; app.init_db(); app.backup_db(); app.app.run(host='127.0.0.1',port=5000,debug=False)"

pause
