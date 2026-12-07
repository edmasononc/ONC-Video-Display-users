#!/bin/bash
# ===================================================================
#  Mac: makes sure this folder's Python environment (.venv) is set up
#  and has the packages in requirements.txt. Used by the live_view and
#  analog_view .command files (the Mac twin of setup_python_windows.bat). The first time (and after
#  a software update) it installs what's needed, which takes a few
#  minutes. Exits with 1 if it couldn't.
# ===================================================================
cd "$(dirname "$0")" || exit 1

VENV_PY=".venv/bin/python3"

if [ -x "$VENV_PY" ] && cmp -s requirements.txt .venv/requirements.installed; then
    exit 0
fi

fail() {
    echo
    echo "  Setup did not finish. Please take a photo of this window and"
    echo "  email it to Ed Mason."
    echo
    read -r -p "  Press Return to close this window. "
    exit 1
}

echo
echo "  Setting up the BMSC Display (first run or after an update)."
echo "  This can take a few minutes. Please leave this window open..."
echo

if [ ! -x "$VENV_PY" ]; then
    # Python 3.10 or newer, preferring the python.org install
    BASE_PY=""
    for candidate in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
        if command -v "$candidate" >/dev/null 2>&1 && \
           "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
            BASE_PY="$candidate"
            break
        fi
    done
    if [ -z "$BASE_PY" ]; then
        echo "  Python 3.10 or newer is not installed on this Mac."
        echo "  Install it from https://www.python.org/downloads/ then try again."
        echo
        read -r -p "  Press Return to close this window. "
        exit 1
    fi
    "$BASE_PY" -m venv .venv || fail
fi

"$VENV_PY" -m pip install --disable-pip-version-check -r requirements.txt || fail
cp requirements.txt .venv/requirements.installed
exit 0
