#!/usr/bin/env bash
# Render runs this on every deploy (see render.yaml), from the repository root.
# It installs everything, builds the React UI, and prepares Django.
set -o errexit   # stop at the first failing command, so a broken build never goes live

echo "--- Python packages"
pip install -r backend/requirements.txt

echo "--- React UI (writes frontend/dist/)"
cd frontend
npm ci            # install exactly what package-lock.json lists
npm run build
cd ..

echo "--- Django"
cd backend
python manage.py collectstatic --no-input   # admin CSS/JS -> backend/staticfiles/
python manage.py migrate --no-input         # create/update tables in the hosted database
