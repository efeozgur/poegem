@echo off
cd /d "%~dp0"
if not exist data\gems.json (
  echo Gem verisi hazirlaniyor, bu yalnizca ilk seferde yapilir...
  python -I tools\build_data.py || (pause & exit /b 1)
)
if not exist data\tree.json python -I tools\build_tree.py
if not exist data\anoints.json python -I tools\build_anoints.py
if not exist data\keywords.json python -I tools\build_keywords.py
if not exist data\lineage.json python -I tools\build_lineage.py
if not exist data\icons.json python -I tools\build_icons.py
if not exist data\item_art.json python -I tools\build_item_art.py
if not exist data\items.json python -I tools\build_items.py
if not exist data\uniques.json python -I tools\build_uniques.py
if not exist data\catalog.json python -I tools\build_catalog.py
if not exist data\craft.json python -I tools\build_craft.py
python -I server.py
if errorlevel 1 pause
