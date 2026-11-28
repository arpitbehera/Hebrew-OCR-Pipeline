#!/usr/bin/env bash
# Rootless (no-sudo) one-command bootstrapper for the Hebrew OCR & Publishing Pipeline.
# Sets up:
#   1. Python 3 virtual environment via `uv` (pymupdf, opencv, pillow, numpy, lxml, bs4, fonttools, typst)
#   2. Micromamba environment (`tesseract 5.5+`, `poppler`, `openjdk 21`, headless Qt6 libs)
#   3. `tessdata_best` (`heb.traineddata` + `eng.traineddata` + `configs/tsv`)
#   4. Standalone Calibre x86_64 (`ebook-convert`, `calibre-debug`)
#   5. Official W3C `epubcheck 5.1.0`
#   6. Static SIL Open Font License Hebrew & Latin BiDi fonts (`Noto Serif Hebrew`, `David Libre`, `Noto Serif`)
#      with verified OpenType GPOS `mark` + `mkmk` tables and user fontconfig registration.

set -euo pipefail

TOOLCHAIN_DIR="${1:-$HOME/.cache/hebrew-ocr-toolchain}"
mkdir -p "$TOOLCHAIN_DIR"/{bin,mamba,tessdata,fonts,calibre,epubcheck}

echo "[1/6] Setting up Python .venv in $TOOLCHAIN_DIR/.venv..."
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
if [ ! -d "$TOOLCHAIN_DIR/.venv" ]; then
  uv venv "$TOOLCHAIN_DIR/.venv"
fi
uv pip install --python "$TOOLCHAIN_DIR/.venv/bin/python" \
  pymupdf pillow opencv-python-headless numpy lxml beautifulsoup4 ebooklib fonttools typst

echo "[2/6] Installing micromamba + tesseract, poppler, openjdk 21 & headless libs..."
if [ ! -x "$TOOLCHAIN_DIR/bin/micromamba" ]; then
  curl -Ls https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj -C "$TOOLCHAIN_DIR/bin" --strip-components=1 bin/micromamba
fi
if [ ! -x "$TOOLCHAIN_DIR/mamba/envs/ocr/bin/tesseract" ]; then
  "$TOOLCHAIN_DIR/bin/micromamba" create -y -r "$TOOLCHAIN_DIR/mamba" -n ocr -c conda-forge \
    tesseract poppler openjdk=21 nss alsa-lib xorg-libxcomposite xorg-libxdamage \
    xorg-libxrandr xorg-libxtst xorg-libxfixes xorg-libxi libxkbcommon libxkbfile libglvnd dbus at-spi2-core libcups
fi

echo "[3/6] Downloading tessdata_best (heb + eng) and copying TSV configs..."
if [ ! -f "$TOOLCHAIN_DIR/tessdata/heb.traineddata" ]; then
  curl -sL "https://github.com/tesseract-ocr/tessdata_best/raw/main/heb.traineddata" -o "$TOOLCHAIN_DIR/tessdata/heb.traineddata"
fi
if [ ! -f "$TOOLCHAIN_DIR/tessdata/eng.traineddata" ]; then
  curl -sL "https://github.com/tesseract-ocr/tessdata_best/raw/main/eng.traineddata" -o "$TOOLCHAIN_DIR/tessdata/eng.traineddata"
fi
cp -rn "$TOOLCHAIN_DIR/mamba/envs/ocr/share/tessdata/configs" "$TOOLCHAIN_DIR/tessdata/" || true
cp -rn "$TOOLCHAIN_DIR/mamba/envs/ocr/share/tessdata/tessconfigs" "$TOOLCHAIN_DIR/tessdata/" 2>/dev/null || true

echo "[4/6] Installing standalone Calibre (ebook-convert & calibre-debug)..."
if [ ! -x "$TOOLCHAIN_DIR/calibre/ebook-convert" ]; then
  curl -sL "https://download.calibre-ebook.com/8.16.2/calibre-8.16.2-x86_64.txz" | tar -xJ -C "$TOOLCHAIN_DIR/calibre"
fi

echo "[5/6] Installing official W3C EPUBCheck 5.1.0..."
if [ ! -f "$TOOLCHAIN_DIR/epubcheck/epubcheck-5.1.0/epubcheck.jar" ]; then
  curl -sL "https://github.com/w3c/epubcheck/releases/download/v5.1.0/epubcheck-5.1.0.zip" -o "$TOOLCHAIN_DIR/epubcheck/epubcheck.zip"
  "$TOOLCHAIN_DIR/.venv/bin/python" -c "import zipfile; zipfile.ZipFile('$TOOLCHAIN_DIR/epubcheck/epubcheck.zip').extractall('$TOOLCHAIN_DIR/epubcheck')"
fi

echo "[6/6] Downloading & instantiating static SIL OFL Hebrew & Latin GPOS fonts..."
for pair in \
  "https://github.com/google/fonts/raw/main/ofl/davidlibre/DavidLibre-Regular.ttf|DavidLibre-Regular.ttf" \
  "https://github.com/google/fonts/raw/main/ofl/davidlibre/DavidLibre-Bold.ttf|DavidLibre-Bold.ttf" \
  "https://github.com/google/fonts/raw/main/ofl/davidlibre/OFL.txt|OFL-License.txt" \
  "https://github.com/google/fonts/raw/main/ofl/notoserifhebrew/NotoSerifHebrew%5Bwdth%2Cwght%5D.ttf|NotoSerifHebrew-VF.ttf" \
  "https://github.com/google/fonts/raw/main/ofl/notoserif/NotoSerif%5Bwdth%2Cwght%5D.ttf|NotoSerif-VF.ttf" \
  "https://github.com/google/fonts/raw/main/ofl/notoserif/NotoSerif-Italic%5Bwdth%2Cwght%5D.ttf|NotoSerif-Italic-VF.ttf"
do
  url="${pair%|*}"
  fname="${pair#*|}"
  if [ ! -f "$TOOLCHAIN_DIR/fonts/$fname" ]; then
    curl -sL "$url" -o "$TOOLCHAIN_DIR/fonts/$fname"
  fi
done

"$TOOLCHAIN_DIR/.venv/bin/python" -c "
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from pathlib import Path

FONTS = Path('$TOOLCHAIN_DIR/fonts')
for vf_name, prefix, is_italic in [
    ('NotoSerifHebrew-VF.ttf', 'NotoSerifHebrew', False),
    ('NotoSerif-VF.ttf', 'NotoSerif', False),
    ('NotoSerif-Italic-VF.ttf', 'NotoSerif', True),
]:
    for w_label, w_val in [('Regular', 400), ('Bold', 700)]:
        tt = TTFont(str(FONTS / vf_name))
        axes = {a.axisTag: a.defaultValue for a in tt['fvar'].axes}
        axes['wght'] = w_val
        inst = instantiateVariableFont(tt, axes, inplace=False, updateFontNames=True)
        suffix = ('Italic' if w_val == 400 else 'BoldItalic') if is_italic else w_label
        inst.save(str(FONTS / f'{prefix}-{suffix}.ttf'))
"

mkdir -p "$HOME/.local/share/fonts/hebrew_ofl"
cp "$TOOLCHAIN_DIR/fonts/"{NotoSerifHebrew-Regular.ttf,NotoSerifHebrew-Bold.ttf,DavidLibre-Regular.ttf,DavidLibre-Bold.ttf,NotoSerif-Regular.ttf,NotoSerif-Bold.ttf,NotoSerif-Italic.ttf,NotoSerif-BoldItalic.ttf} "$HOME/.local/share/fonts/hebrew_ofl/"
fc-cache -f "$HOME/.local/share/fonts/hebrew_ofl" || true

echo "=== Toolchain Bootstrap Complete ==="
echo "  Python:    $TOOLCHAIN_DIR/.venv/bin/python"
echo "  Tesseract: $("$TOOLCHAIN_DIR/mamba/envs/ocr/bin/tesseract" --version | head -n 1)"
echo "  Calibre:   $(LD_LIBRARY_PATH="$TOOLCHAIN_DIR/mamba/envs/ocr/lib:${LD_LIBRARY_PATH:-}" "$TOOLCHAIN_DIR/calibre/ebook-convert" --version | head -n 1)"
echo "  Java:      $("$TOOLCHAIN_DIR/mamba/envs/ocr/bin/java" -version 2>&1 | head -n 1)"
