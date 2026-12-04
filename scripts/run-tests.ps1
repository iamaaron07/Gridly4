# Runs every automated suite on Windows. Requires PostgreSQL database gridly4_test (owner gridly).
Push-Location backend;    & .\.venv\Scripts\python.exe -m pytest; Pop-Location
Push-Location blockchain; npx hardhat test; Pop-Location
Push-Location frontend;   npx vitest run; npm run build; Pop-Location
if ($env:RUN_E2E -eq "1") { Push-Location frontend; npx playwright test; Pop-Location }
