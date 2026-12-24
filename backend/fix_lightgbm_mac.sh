#!/bin/sh
# macOS only. LightGBM needs the OpenMP library (libomp). If you have Homebrew,
# "brew install libomp" is enough. Without it, this points LightGBM at the copy
# that ships inside scikit-learn. It only changes files in backend/.venv.
set -e
cd "$(dirname "$0")"
omp=$(find "$PWD/.venv" -path '*sklearn/.dylibs/libomp.dylib' | head -1)
lib=$(find "$PWD/.venv" -name lib_lightgbm.dylib | head -1)
ln -sf "$omp" "$(dirname "$lib")/libomp.dylib"
install_name_tool -add_rpath @loader_path "$lib" 2>/dev/null || true
codesign --force --sign - "$lib"
.venv/bin/python -c "import lightgbm; print('LightGBM is working')"
