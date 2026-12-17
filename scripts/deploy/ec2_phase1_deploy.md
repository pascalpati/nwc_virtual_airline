# Phase 1: EC2 Deployment — Copy/Paste Commands

**Execute these commands ON YOUR EC2 INSTANCE**

---

## 🔗 Step 1: SSH into EC2

```bash
ssh -i /path/to/nwc-ec2.pem ec2-user@13.40.52.75
```

Or use AWS Console → EC2 → Instance Connect (easier, no key needed)

---

## 🚀 Step 2: Run Deployment Commands (Copy/Paste All)

Paste this entire block into EC2 terminal:

```bash
#!/bin/bash
set -e

echo "📝 Step 1: Pulling latest code..."
cd /app
git pull origin main

echo "📝 Step 2: Installing dependencies..."
pip install -q -r web/requirements.txt

echo "📝 Step 3: Stopping existing Flask..."
pkill -f "gunicorn" || true
sleep 2

echo "📝 Step 4: Starting Flask with Gunicorn..."
nohup gunicorn -w 4 -b 0.0.0.0:5000 web.app:app > /tmp/flask.log 2>&1 &
sleep 5

echo "📝 Step 5: Testing Flask..."
curl http://localhost:5000/api/health

echo "📝 Step 6: Getting EC2 public IP..."
PUBLIC_IP=$(curl -s http://169.254.169.254/latest/meta-data/public-ipv4)

echo ""
echo "✅ DEPLOYMENT COMPLETE"
echo "🌐 Access map at: http://$PUBLIC_IP:5000/"
echo ""
```

---

## ⚙️ Or Run Line-by-Line

If copy/paste doesn't work, run these one at a time:

```bash
cd /app
```

```bash
git pull origin main
```

```bash
pip install -r web/requirements.txt
```

```bash
pkill -f "gunicorn" || true
sleep 2
```

```bash
nohup gunicorn -w 4 -b 0.0.0.0:5000 web.app:app > /tmp/flask.log 2>&1 &
```

```bash
sleep 5
curl http://localhost:5000/api/health
```

```bash
curl -s http://169.254.169.254/latest/meta-data/public-ipv4
```

---

## ✅ Verify Deployment

Once commands complete, you should see:

```json
{"status": "ok", "airports": 45, "routes": 56}
```

And your EC2 public IP like: `13.40.52.75`

---

## 🌐 Test in Browser

Open in your browser:

```
http://13.40.52.75:5000/
```

You should see:
- ✅ Leaflet.js map
- ✅ 16 colored routes
- ✅ 🟢 Green routes
- ✅ 🟡 Yellow routes
- ✅ 🔴 Red routes
- ✅ Filter controls
- ✅ Legend

---

## 🔍 Troubleshooting

### Flask not starting?

```bash
# Check logs
tail /tmp/flask.log

# Test imports
python -c "from web.app import app; print('OK')"

# Check port 5000 is available
lsof -i :5000
```

### Health check failing?

```bash
# Wait longer for startup
sleep 10
curl http://localhost:5000/api/health

# Check process running
ps aux | grep gunicorn
```

### Can't reach from browser?

```bash
# Test locally on EC2
curl http://localhost:5000/

# Check EC2 security group allows port 5000
# In AWS Console: Security Groups → Inbound Rules → Port 5000
```

---

## 📋 Quick Reference

| Task | Command |
|------|---------|
| Pull code | `cd /app && git pull origin main` |
| Install deps | `pip install -r web/requirements.txt` |
| Stop Flask | `pkill -f gunicorn` |
| Start Flask | `nohup gunicorn -w 4 -b 0.0.0.0:5000 web.app:app > /tmp/flask.log 2>&1 &` |
| Check health | `curl http://localhost:5000/api/health` |
| View logs | `tail -f /tmp/flask.log` |
| Get public IP | `curl -s http://169.254.169.254/latest/meta-data/public-ipv4` |

---

## ✨ When Complete

After seeing the map at `http://<ec2-ip>:5000/`, message:

```
✅ Phase 1 Complete

Flask running on EC2
Map visible at http://13.40.52.75:5000/
Routes displaying correctly
Ready for Cloudflare setup

Next: Cloudflare configuration guide
```

Then I'll provide the Cloudflare setup steps!
