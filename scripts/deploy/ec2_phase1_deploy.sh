#!/bin/bash
# EC2 Phase 1 Deployment Script
# Run this on EC2: bash scripts/deploy/ec2_phase1_deploy.sh

set -e  # Exit on any error

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║  NWC Flask Web Interface — EC2 Phase 1 Deployment              ║"
echo "║  Run this on EC2: bash scripts/deploy/ec2_phase1_deploy.sh     ║"
echo "╚════════════════════════════════════════════════════════════════╝"

# Step 1: Pull latest code
echo ""
echo "📝 STEP 1: Pulling latest code from Git..."
cd /app
git pull origin main
echo "✓ Code pulled"

# Step 2: Install dependencies
echo ""
echo "📝 STEP 2: Installing Python dependencies..."
pip install -q -r web/requirements.txt
echo "✓ Dependencies installed:"
pip list | grep -E "Flask|gunicorn|flask-cors|python-dotenv" || echo "  (packages installed)"

# Step 3: Kill existing Flask process
echo ""
echo "📝 STEP 3: Stopping any existing Flask process..."
pkill -f "gunicorn" || echo "  (no existing process)"
sleep 1
echo "✓ Cleaned up"

# Step 4: Create logs directory
mkdir -p /var/log/nwc-flask/ || true
chmod 755 /var/log/nwc-flask/ 2>/dev/null || true

# Step 5: Start Flask with Gunicorn
echo ""
echo "📝 STEP 4: Starting Flask with Gunicorn..."
nohup gunicorn -w 4 -b 0.0.0.0:5000 web.app:app > /tmp/flask.log 2>&1 &
FLASK_PID=$!
echo "✓ Flask started (PID: $FLASK_PID)"

# Step 6: Wait for server to start
echo ""
echo "📝 STEP 5: Waiting for Flask to start (5 seconds)..."
sleep 5

# Step 7: Verify health endpoint
echo ""
echo "📝 STEP 6: Testing Flask health endpoint..."
if curl -s http://localhost:5000/api/health | grep -q "status"; then
    echo "✓ Health check passed"
    curl -s http://localhost:5000/api/health
else
    echo "⚠ Health check failed. Checking logs..."
    tail -20 /tmp/flask.log
fi

# Step 8: Check routes
echo ""
echo "📝 STEP 7: Testing routes endpoint..."
ROUTE_COUNT=$(curl -s http://localhost:5000/api/routes | grep -o '"frm"' | wc -l)
echo "✓ Found $ROUTE_COUNT routes"

# Step 9: Get EC2 public IP
echo ""
echo "📝 STEP 8: Getting EC2 public IP..."
PUBLIC_IP=$(curl -s http://169.254.169.254/latest/meta-data/public-ipv4)
echo "✓ Public IP: $PUBLIC_IP"

# Final summary
echo ""
echo "╔════════════════════════════════════════════════════════════════╗"
echo "✅ PHASE 1 DEPLOYMENT COMPLETE"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""
echo "🌐 Access your map at:"
echo ""
echo "   http://$PUBLIC_IP:5000/"
echo ""
echo "✅ You should see:"
echo "   - Leaflet.js map"
echo "   - 16 colored routes"
echo "   - 🟢 Green (profitable)"
echo "   - 🟡 Yellow (marginal)"
echo "   - 🔴 Red (losses)"
echo "   - Filter controls"
echo ""
echo "📋 Useful commands:"
echo "   Check status:  ps aux | grep gunicorn"
echo "   View logs:     tail -f /tmp/flask.log"
echo "   Test health:   curl http://localhost:5000/api/health"
echo "   Stop Flask:    pkill -f gunicorn"
echo ""
echo "📧 When you can see the map at http://$PUBLIC_IP:5000/"
echo "   message: 'Phase 1 complete, map visible, ready for Cloudflare'"
echo ""
