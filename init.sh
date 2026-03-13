#!/bin/bash

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
source venv/bin/activate

# Install requirements
if [ -f "requirements.txt" ]; then
    echo "Installing requirements..."
    pip install --upgrade pip
    pip install -r requirements.txt
else
    echo "requirements.txt not found, skipping installation."
fi

echo "Initialization complete."

# Check if the script is being sourced
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo ""
    echo "⚠️  Note: The virtual environment was activated in a subshell."
    echo "To use it in your current terminal, please run:"
    echo "    source venv/bin/activate"
    echo "Or run the script using: source init.sh"
fi
