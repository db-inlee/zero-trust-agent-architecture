#!/usr/bin/env bash
# Zero-Trust 프록시 서비스 시작
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_DIR"

echo "Starting Zero-Trust Proxy Gateway System (4 Agents + 1 Gateway)..."
echo ""

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m'

# Track PIDs for cleanup
PIDS=()

cleanup() {
    echo ""
    echo "Shutting down all proxy services..."
    for pid in "${PIDS[@]}"; do
        kill "$pid" 2>/dev/null || true
    done
    wait 2>/dev/null
    echo "Done."
}
trap cleanup EXIT INT TERM

# 1. Proxy Gateway
echo -e "${BLUE}[1/5]${NC} Starting Proxy Gateway (port 8300)..."
python -m uvicorn mcp_gateway_proxy.main:app --host 0.0.0.0 --port 8300 --log-level info &
PIDS+=($!)
sleep 1

# 2. Requester Proxy Agent
echo -e "${BLUE}[2/5]${NC} Starting Requester Proxy Agent (port 8301)..."
python -m uvicorn agents.requester_proxy.agent:app --host 0.0.0.0 --port 8301 --log-level info &
PIDS+=($!)
sleep 0.5

# 3. Approver Proxy Agent
echo -e "${BLUE}[3/5]${NC} Starting Approver Proxy Agent (port 8302)..."
python -m uvicorn agents.approver_proxy.agent:app --host 0.0.0.0 --port 8302 --log-level info &
PIDS+=($!)
sleep 0.5

# 4. Vendor Proxy Agent
echo -e "${BLUE}[4/5]${NC} Starting Vendor Proxy Agent (port 8303)..."
python -m uvicorn agents.vendor_proxy.agent:app --host 0.0.0.0 --port 8303 --log-level info &
PIDS+=($!)
sleep 1

echo ""
echo -e "${GREEN}All 5 proxy services started!${NC}"
echo ""
echo "  Proxy Gateway (REST):  http://localhost:8300"
echo "  Proxy Gateway (MCP):   http://localhost:8300/mcp"
echo "  Requester Proxy Agent: http://localhost:8301"
echo "  Approver Proxy Agent:  http://localhost:8302"
echo "  Vendor Proxy Agent:    http://localhost:8303"
echo ""
echo "To run the demo:"
echo "  python scripts/run_proxy_zt_demo.py"
echo ""
echo "Press Ctrl+C to stop all services."

# Wait for all background processes
wait
