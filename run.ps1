param([Parameter(Mandatory=$true)][string]$ClientZip)
$ErrorActionPreference = "Stop"
python -m harvestiq.build --client-zip $ClientZip
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
python -m streamlit run app.py
