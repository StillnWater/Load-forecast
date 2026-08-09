# Render Deployment Guide

## Changes Made for Render Compatibility

### 1. **Updated Dependencies** (`backend/requirements.txt`)
- Upgraded `pandas` (2.2.2 → 2.2.3) and `numpy` (1.26.4 → 2.1.3) to fix metadata generation issues
- Added `gunicorn` for production WSGI server
- Added `python-dotenv` for environment variable management

### 2. **Updated Flask Configuration** (`backend/app.py`)
- **Dynamic Port**: Changed from hardcoded port 5000 to reading `PORT` environment variable (Render requirement)
- **Production Server**: Changed from Flask development server to production-ready setup
- **Ephemeral Filesystem**: Moved upload cache and temporary files to system temp directory instead of app directory (persists across requests within same dyno)
- **Environment Variables**: Added support for `FLASK_ENV` variable (production/development)
- **Bind Address**: Set to `0.0.0.0` to accept connections from all interfaces

### 3. **Created Procfile**
```
web: cd backend && gunicorn -w 4 -b 0.0.0.0:$PORT --timeout 120 app:app
```
- Tells Render how to start your application
- Uses 4 worker processes for better concurrency
- 120-second timeout handles long-running model training

### 4. **Created render.yaml** (Optional but Recommended)
- Alternative to connecting via Render UI
- Defines the service, build command, and start command
- Includes environment variables

### 5. **Created .env.example**
- Template for environment variables
- Copy to `.env` locally (not committed to git)

## Deployment Steps

### Option A: Using Render Dashboard (Recommended for First Deployment)

1. **Push code to GitHub**
   ```bash
   git add .
   git commit -m "Prepare backend for Render deployment"
   git push origin main
   ```

2. **Go to [render.com](https://render.com)**
   - Sign up/login with GitHub

3. **Create New Web Service**
   - Click "New +" → "Web Service"
   - Connect your GitHub repository
   - Select the branch (main/master)

4. **Configure Settings**
   - **Name**: `load-forecast-backend` (or your choice)
   - **Environment**: Python
   - **Build Command**: `pip install -r backend/requirements.txt`
   - **Start Command**: `cd backend && gunicorn -w 4 -b 0.0.0.0:$PORT --timeout 120 app:app`
   - **Instance Type**: Free (or paid as needed)

5. **Add Environment Variables** (Settings tab)
   - `FLASK_ENV`: `production`
   - `PYTHON_VERSION`: `3.11`

6. **Deploy**
   - Click "Create Web Service"
   - Render automatically deploys when you push to GitHub

### Option B: Using render.yaml (Infrastructure as Code)

1. **Push the render.yaml file**
   ```bash
   git add render.yaml
   git commit -m "Add render.yaml for deployment"
   git push origin main
   ```

2. **On Render Dashboard**
   - Click "New +" → "Blueprint"
   - Connect your GitHub repository
   - Render reads and deploys from `render.yaml` automatically

## Important Notes

### File Uploads
- Uploaded CSV files are saved to the system temp directory
- They persist for the lifetime of the web process but are cleared when the dyno restarts
- For persistent storage, you would need to:
  - Use Render's PostgreSQL or MongoDB
  - Use AWS S3 or similar cloud storage
  - Implement your own persistence layer

### Cold Starts
- Free tier dynos go to sleep after 15 minutes of inactivity
- First request after sleep takes longer (cold start)
- Upgrade to paid tier for always-on service

### Model Training
- Model training is cached in temp directory
- Same model is used across requests until new CSV is uploaded
- Training happens on-demand when CSV is uploaded (can take time)

### Limits
- Free tier: 0.5 GB memory, 750 build minutes/month
- For production, upgrade to paid instance

## Monitoring & Logs

After deployment:
1. Go to your service on Render Dashboard
2. Click "Logs" tab to see real-time logs
3. Check "Events" tab for deployment history
4. Use "Metrics" tab to monitor performance

## Troubleshooting

### Build Fails
- Check build logs in Render Dashboard
- Ensure `backend/requirements.txt` is in the correct location
- Try clearing Render build cache: Service Settings → Advanced → Clear build cache

### Port/Connection Issues
- Ensure `PORT` env var is being read correctly
- Check that app binds to `0.0.0.0` not `localhost`

### Module Not Found
- Verify all imports in `model_pipeline.py` and `app.py`
- Check that dependencies in `requirements.txt` match your local environment

## Local Development

To test locally with the same setup as Render:

```bash
cd backend
pip install -r requirements.txt
gunicorn -w 1 -b 127.0.0.1:5000 app:app
```

Or with auto-reload during development:
```bash
flask run --port 5000
```

## Next Steps

1. Update frontend API calls if needed (ensure CORS headers are correct)
2. Test file upload functionality on Render
3. Monitor logs for any runtime errors
4. Upgrade instance type if needed based on usage

---

For more help, see [Render Documentation](https://render.com/docs)
