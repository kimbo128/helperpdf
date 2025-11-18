# 🚀 Quick Deployment Guide

## Step 1: Push to GitHub

```bash
# Navigate to your repo
cd /path/to/helperpdf

# Copy all files from this folder to your repo
cp /home/claude/pdf-helper/* .

# Add and commit
git add .
git commit -m "Add PDF to Images helper service"
git push origin main
```

## Step 2: Deploy to Railway

1. Go to [railway.app](https://railway.app)
2. Click **"New Project"**
3. Select **"Deploy from GitHub repo"**
4. Choose `kimbo128/helperpdf`
5. Railway automatically detects `Dockerfile` and deploys!
6. Wait 2-3 minutes for deployment

## Step 3: Get Your URL

After deployment:
1. Click on your project in Railway
2. Go to **"Settings"** → **"Domains"**
3. Click **"Generate Domain"**
4. You'll get something like: `https://helperpdf-production-abc123.up.railway.app`

## Step 4: Update n8n Workflow

1. Open the workflow JSON file: `n8n-workflow-example.json`
2. Replace `YOUR-APP.railway.app` with your actual Railway URL
3. Import into n8n
4. Update your LinkedIn credentials
5. Test it!

## Step 5: Test the API

```bash
# Test if it's working
curl https://YOUR-APP.railway.app/

# Test PDF conversion
curl -X POST https://YOUR-APP.railway.app/convert-pdf \
  -H "Content-Type: application/json" \
  -d '{
    "pdf_url": "https://www.arturmarkus.com/the-rise-of-machine-unlearning-balancing-data-privacy-and-model-performance-in-2025/?pdf=3103",
    "dpi": 200
  }'
```

## Done! 🎉

Your PDF helper service is now live and ready to use with n8n!

## Troubleshooting

### Deployment fails
- Check Railway logs
- Verify Dockerfile is in repo root

### API returns errors
- Check Railway deployment logs
- Verify PDF URL is accessible

### Need help?
Check the main README.md for detailed documentation.
