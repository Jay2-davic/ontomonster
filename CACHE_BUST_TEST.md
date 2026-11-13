# Cache Busting Fix - Test Instructions

## Problem
The browser was caching old JavaScript code, preventing the corrected import routing from working.

## What Was Fixed

### 1. Server-Side Cache Headers (app.py)
- Added aggressive `Cache-Control`, `Pragma`, and `Expires` headers to the HTML response
- Forces the server to tell browsers: "Do NOT cache this page"

### 2. HTML Meta Tags (index.html)
- Added three cache-busting meta tags in the HTML `<head>`:
  ```html
  <meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
  <meta http-equiv="Pragma" content="no-cache">
  <meta http-equiv="Expires" content="0">
  ```

### 3. Killed All Running Processes
- All Python processes were terminated to ensure clean restart

## Testing Steps

### Step 1: COMPLETELY CLEAR BROWSER CACHE

**Option A - Hard Refresh (Recommended First):**
1. In your browser, with OntoMonster open, press:
   - **Windows/Linux**: `Ctrl + Shift + R` or `Ctrl + F5`
   - **Mac**: `Cmd + Shift + R`

**Option B - Clear All Cache (If hard refresh doesn't work):**
1. Open browser settings
2. Find "Clear browsing data" or "Clear cache"
3. Select "Cached images and files"
4. Clear for "All time"
5. Confirm

**Option C - Use Incognito/Private Window (Nuclear option):**
1. Close all OntoMonster tabs
2. Open a new incognito/private window
3. Navigate to OntoMonster

### Step 2: Start Fresh Server

```bash
cd /c/Users/jimenez45/Documents/Git/ontomonster

# Kill any lingering processes (already done, but just in case)
taskkill /F /IM python.exe 2>nul

# Start the server
uvicorn ontomonster.app:app --reload
```

### Step 3: Open Browser Developer Console

1. Open browser DevTools (F12)
2. Go to the "Console" tab
3. Keep it open - you'll see diagnostic messages

### Step 4: Test Import

1. Click the "Import Ontology" button (📖 Import Ontology)
2. Select a .ttl or .owl file
3. **Check the Console** - you should see:
   ```
   Import Ontology: routing to workspace via importViaBackend
   importViaBackend: importing [filename] into workspace via /api/import
   importViaBackend: successfully created workspace [filename] with X terms
   ```

4. **Verify** the workspace appears in the workspace selector (top of page)

### Step 5: If Still Not Working

If it STILL hangs after all of this:

1. Check the browser's Network tab in DevTools
   - Look for the request to `/api/import`
   - Is it pending/stuck?
   - Any error messages?

2. Check the Python server console
   - Any errors or warnings?
   - Does the import request reach the server?

3. Try a different browser entirely
   - Sometimes one browser's cache is stubborn

## What To Report

If it still doesn't work, provide:
1. Which browser and version?
2. Did you use hard refresh, clear cache, or incognito?
3. Console log messages (copy from DevTools Console)
4. Network tab status (is `/api/import` pending?)
5. Any errors in the Python server output?

## Expected Behavior

✅ **Working correctly:**
- Console shows routing messages
- File imports within 1-2 seconds
- New workspace appears in selector
- No hanging or infinite loading

❌ **Still broken:**
- No console messages
- Browser hangs/freezes
- Request to `/api/import` never completes
- Old error messages in console

## Nuclear Option: Add Timestamp Cache Bust

If NOTHING else works, we can add a timestamp query parameter to force cache bust on every load.
Let me know and I'll implement that as a last resort.
