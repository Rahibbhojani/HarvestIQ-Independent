#!/usr/bin/env sh
set -eu
python -m harvestiq.build --client-zip "$1"
python -m streamlit run app.py
