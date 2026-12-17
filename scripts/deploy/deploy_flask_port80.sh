#!/bin/bash
# Deploy Flask to port 80 on EC2 (behind Cloudflare)
# Run on EC2: bash scripts/deploy/deploy_flask_port80.sh

set -e

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║       NWC Flask Deployment — Port 80 (Behind Cloudflare)       ║"
echo "║                 https://routes.nwc.newwave-va.uk                 ║"
echo "╚════════════════════════════════════════════════════════════════╝"

echo ""
echo "📝 STEP 1: Navigate to app directory..."
cd /app
echo "✓ In /app directory"

echo ""
echo "📝 STEP 2: Pull latest code..."
git pull origin main
echo "✓ Code pulled"

echo ""
echo "📝 STEP 3: Install Python dependencies..."
pip install -q -r web/requirements.txt
echo "✓ Dependencies installed"

echo ""
echo "📝 STEP 4: Stop any existing Flask process..."
pkill -f "gunicorn" 2>/dev/null || echo "  (no existing process)"
sleep 2
echo "✓ Clean slate"

echo ""
echo "📝 STEP 5: Starting Flask on port 80..."
sudo nohup gunicorn -w 4 -b 0.0.0.0:80 web.app:app > /tmp/flask.log 2>&1 &
FLASK_PID=$!
echo "✓ Flask started (PID: $FLASK_PID)"

echo ""
echo "📝 STEP 6: Waiting for Flask to start (5 seconds)..."
sleep 5

echo ""
echo "📝 STEP 7: Testing health endpoint..."
if curl -s http://localhost/api/health | grep -q "status"; then
    echo "✓ Health check passed:"
    curl -s http://localhost/api/health
else
    echo "✗ Health check failed"
    echo "   Checking logs..."
    tail -20 /tmp/flask.log
    exit 1
fi

echo ""
echo "📝 STEP 8: Testing routes endpoint..."
ROUTE_COUNT=$(curl -s http://localhost/api/routes | grep -o '"frm"' | wc -l)
echo "✓ Found $ROUTE_COUNT routes in database"

echo ""
echo "╔════════════════════════════════════════════════════════════════╗"
echo "✅ FLASK DEPLOYMENT COMPLETE"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""
echo "🌐 Your map is now live at:"
echo "   https://routes.nwc.newwave-va.uk/"
echo ""
echo "✅ You should see:"
echo "   • Green lock icon (HTTPS)"
echo "   • Leaflet.js interactive map"
echo "   • 16 color-coded routes (🟢 green, 🟡 yellow, 🔴 red)"
echo "   • Filter controls"
echo "   • Click routes for cost breakdown"
echo ""
echo "📊 Useful commands:"
echo "   Check status:  ps aux | grep gunicorn"
echo "   View logs:     tail -f /tmp/flask.log"
echo "   Test health:   curl http://localhost/api/health"
echo "   Stop Flask:    pkill -f gunicorn"
echo ""
echo "✅ Deployment complete! Map is live at https://routes.nwc.newwave-va.uk/"
echo ""
