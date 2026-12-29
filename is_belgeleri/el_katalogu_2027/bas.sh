#!/bin/bash
# bas.sh PYTHON : katalog.html → PDF'ler (Microsoft Edge)
K=$(cygpath -w "$(pwd)"); "/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" --headless=new --disable-gpu --allow-file-access-from-files --user-data-dir="$TEMP/edge_kat" --no-pdf-header-footer --print-to-pdf="$K\\ham.pdf" "file:///$(cygpath -m "$(pwd)")/katalog.html" 2>/dev/null
"$1" pdf_kutu.py ham.pdf && rm ham.pdf
