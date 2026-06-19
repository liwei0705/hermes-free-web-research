#!/bin/bash
# Hermes Web Research — one-command install
set -e

SKILL_DIR="$HOME/.hermes/skills/research/web-research"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "Installing Hermes Web Research..."

# 1. Copy files to Hermes skills directory
if [ "$SCRIPT_DIR" != "$SKILL_DIR" ]; then
    echo "  Copying to $SKILL_DIR ..."
    mkdir -p "$SKILL_DIR"
    cp -r "$SCRIPT_DIR"/* "$SKILL_DIR/"
fi

# 2. Make MCP server executable
chmod +x "$SKILL_DIR/hermes-search-mcp.py"

# 3. Check if MCP server is in config.yaml
CONFIG="$HOME/.hermes/config.yaml"
if [ -f "$CONFIG" ]; then
    if grep -q "hermes-search" "$CONFIG"; then
        echo "  ✓ MCP server already in config.yaml"
    else
        echo ""
        echo "  ⚠ Add this to ~/.hermes/config.yaml under mcp_servers:"
        echo ""
        echo "    hermes-search:"
        echo "      command: python3"
        echo "      args:"
        echo "      - $SKILL_DIR/hermes-search-mcp.py"
        echo "      timeout: 30"
        echo ""
        echo "  Then run: hermes gateway restart"
    fi
else
    echo "  ⚠ ~/.hermes/config.yaml not found. Add the MCP server manually."
fi

echo ""
echo "Done! Restart Hermes gateway to load tools:"
echo "  hermes gateway restart"
echo ""
echo "Tools will appear as: mcp_hermes_search_*"
