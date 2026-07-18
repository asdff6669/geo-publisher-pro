#!/bin/bash
echo "GEO Publisher Pro - Setup"

python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" || {
    echo "Need Python 3.9+"
    exit 1
}

echo "Creating virtual environment..."
python3 -m venv venv
source venv/bin/activate

echo "Installing dependencies..."
pip install -r requirements.txt

echo "Installing browsers..."
playwright install chromium

echo "Creating directories..."
mkdir -p data/{knowledge,contents,records,cookies}
mkdir -p config/templates
mkdir -p web/static

echo "Done!"
echo "Set API key: export DEEPSEEK_API_KEY=your-key"
echo "Start: python app.py"
echo "Open: http://localhost:8000"
