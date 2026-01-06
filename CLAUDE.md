# Job Agent - Project Context for Claude

## Project Overview
An automated job scraping agent that monitors multiple company career pages daily, extracts relevant job listings using AI, and sends Discord notifications for new opportunities.

## Tech Stack
- **Python 3.12**
- **Playwright** (headless browser automation)
- **Anthropic Claude API** (job parsing with AI)
- **Discord Webhooks** (notifications)
- **GitHub Actions** (daily automation)

## Architecture

### Component Flow
```
config.yaml → scraper.py → raw HTML text → parser.py (Claude API) →
structured jobs → main.py (deduplication) → Discord webhook + jobs.db
```

### File Structure
```
job-agent/
├── .github/workflows/
│   └── daily_job_hunt.yml     # GitHub Actions workflow (runs daily at 9 AM EST)
├── config.yaml                 # Company URLs and search keywords
├── scraper.py                  # Playwright web scraping logic
├── parser.py                   # Claude API job extraction
├── main.py                     # Orchestration & deduplication
├── jobs.db                     # JSON database of seen jobs (git-ignored)
├── .env                        # Environment variables (git-ignored)
├── requirements.txt            # Python dependencies
└── CLAUDE.md                   # This file
```

## Component Details

### 1. config.yaml
Defines companies to scrape and keywords to filter jobs.

**Structure:**
```yaml
companies:
  - name: "Company Name"
    url: "https://careers.company.com/jobs"
keywords:
  - "Data Scientist"
  - "Product Manager"
```

### 2. scraper.py
**Key Function:** `scrape_company(company_config)`

**Logic:**
- Launches Playwright Chromium in headless mode
- Navigates to company career page
- Waits 5 seconds for network to settle
- **Pagination Handling:**
  - If URL contains "workday": implements pagination loop
    - Scrapes visible text from each page
    - Looks for Next button (`aria-label*="Next Page"` or text "Next")
    - Clicks and waits 3 seconds for content load
    - Max 5 pages to prevent infinite loops
  - If not Workday: scrapes single page only
- Extracts `document.body.innerText` (raw text, no HTML parsing)
- Returns list of raw text strings (one per page)

### 3. parser.py
**Key Function:** `parse_jobs(raw_text_list, keywords)`

**Logic:**
- Combines all page texts with `---PAGE BREAK---` separator
- Sends to Claude API with prompt:
  ```
  You are a recruiter. Here is raw text from a career page.
  Extract all job listings that match these keywords: {keywords}.
  Return strictly a JSON object:
  { "jobs": [ { "title": "...", "url": "...", "location": "..." } ] }.
  If a URL is missing, assume it is the base career page URL.
  ```
- Uses model: `claude-sonnet-4-5-20250929`
- Handles markdown code blocks in response
- Returns list of job dictionaries

### 4. main.py
**Main orchestration script.**

**Key Functions:**
- `load_jobs_db()` / `save_jobs_db()` - Manages jobs.db JSON file
- `create_job_key(job, company)` - Creates unique key: `company|title|location`
- `deduplicate_jobs(new_jobs, company, jobs_db)` - Filters out previously seen jobs
- `format_discord_message(new_jobs)` - Creates Discord embed with:
  - Max 10 jobs per company (prevents field overflow)
  - Truncates long URLs (100 chars), titles (80 chars), locations (50 chars)
  - Shows "...and X more jobs" if truncated
  - Respects Discord's 1024 char limit per field
- `send_discord_notification(message)` - Posts to Discord webhook
- `main()` - Orchestrates entire pipeline

**Pipeline:**
1. Load config.yaml
2. Load jobs.db (seen jobs database)
3. For each company:
   - Scrape career page → raw text
   - Parse with Claude → structured jobs
   - Deduplicate against jobs.db
   - Track new jobs
4. If new jobs found → send Discord notification
5. Save updated jobs.db

### 5. jobs.db
**JSON file storing seen jobs for deduplication.**

**Structure:**
```json
{
  "nvidia|senior data scientist|santa clara, ca": {
    "company": "Nvidia",
    "title": "Senior Data Scientist",
    "url": "https://...",
    "location": "Santa Clara, CA",
    "first_seen": "2026-01-06T10:30:00"
  }
}
```

**Key:** Lowercase `company|title|location` for consistent matching

### 6. GitHub Actions Workflow
**File:** `.github/workflows/daily_job_hunt.yml`

**Trigger:** Daily at 9 AM EST (13:00 UTC) + manual dispatch

**Features:**
- Uses Ubuntu runner
- Caches pip dependencies
- Installs Playwright Chromium + system deps
- Loads/saves jobs.db from GitHub Actions cache
- Uploads jobs.db as artifact (30-day retention)
- Injects secrets as environment variables

## Environment Variables

**Required in `.env` (local) or GitHub Secrets (Actions):**
```env
ANTHROPIC_API_KEY=sk-ant-xxxxxxxxxxxxx
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/xxxxx
```

## Dependencies (requirements.txt)
```
playwright
pyyaml
anthropic
python-dotenv
httpx
```

## Key Design Decisions

### Why Raw Text Extraction?
- Avoids brittle CSS selector maintenance across different career page designs
- Claude API is excellent at extracting structured data from unstructured text
- More resilient to website changes

### Why jobs.db Instead of Database?
- Simple JSON file sufficient for this use case
- Easy to inspect and debug
- Works seamlessly with GitHub Actions cache
- No database hosting required

### Why Workday-Specific Pagination?
- Workday is a common ATS (Applicant Tracking System) used by many companies
- Other career pages often use infinite scroll or load all jobs on one page
- Can be extended for other ATS platforms in the future

### Character Limit Handling
- Discord has strict limits: 1024 chars per field, 6000 total per embed
- Agent limits to 10 jobs per company to prevent overflow
- Truncates long text with "..." to stay within bounds
- Shows "...and X more jobs" for transparency

## Windows Console Encoding Fix
**Issue:** Windows console (cp1252) can't display Unicode emojis.

**Solution:** Replaced emojis in Python `print()` statements with ASCII tags:
- `🤖` → `[BOT]`
- `✅` → `[OK]`
- `⚠️` → `[WARN]`
- etc.

**Note:** Discord embeds still use emojis (they render fine in Discord).

## How to Run

### Local Execution
```bash
cd job-agent
python main.py
```

### First Run
- Creates empty jobs.db
- All jobs will be "new"
- Sends Discord notification with all findings

### Subsequent Runs
- Loads jobs.db
- Only notifies about truly new jobs
- Updates jobs.db with new entries

### Manual Testing
```bash
# Delete database to simulate fresh run
rm jobs.db
python main.py
```

## GitHub Setup Checklist

1. **Initialize Git Repository:**
   ```bash
   git init
   git add .
   git commit -m "Initial commit"
   ```

2. **Create .gitignore:**
   ```
   .env
   jobs.db
   __pycache__/
   *.pyc
   ```

3. **Push to GitHub:**
   ```bash
   git remote add origin https://github.com/USERNAME/job-agent.git
   git push -u origin main
   ```

4. **Add GitHub Secrets:**
   - Repository → Settings → Secrets and variables → Actions
   - Add `ANTHROPIC_API_KEY`
   - Add `DISCORD_WEBHOOK_URL`

5. **Enable Actions:**
   - Go to Actions tab
   - Enable workflows if prompted
   - Workflow runs automatically at 9 AM EST daily

## Common Issues & Solutions

### Issue: Playwright not found
**Solution:** Run `playwright install chromium`

### Issue: Unicode encoding error on Windows
**Solution:** Already fixed in main.py (uses ASCII tags instead of emojis)

### Issue: Discord webhook 400 error
**Solution:** Already fixed in main.py (character limit handling)

### Issue: No jobs found
**Possible causes:**
- Keywords don't match job titles
- Career page structure changed
- Network timeout (increase wait times in scraper.py)

### Issue: GitHub Actions jobs.db not persisting
**Solution:** Uses cache + artifacts for redundancy:
- Cache: Fast access between runs
- Artifacts: 30-day backup if cache expires

## Future Enhancements (Ideas)

- [ ] Add more ATS pagination patterns (Greenhouse, Lever, etc.)
- [ ] Support multiple Discord channels (different keywords → different channels)
- [ ] Add email notifications as alternative to Discord
- [ ] Implement job expiry (remove jobs not seen in 30 days)
- [ ] Add location filtering
- [ ] Generate weekly summary reports
- [ ] Web dashboard for viewing all tracked jobs

## Notes for Claude

When resuming this project:
1. Check if config.yaml has been updated with new companies/keywords
2. Verify .env has required API keys
3. If making changes to scraping logic, test locally before deploying
4. If modifying Discord message format, respect 1024 char limit per field
5. jobs.db structure should remain consistent for backward compatibility
6. Any new dependencies must be added to requirements.txt
7. Console output should use ASCII tags (no emojis) for Windows compatibility

## Project Status
✅ **Fully Operational**
- Scraping: Working
- Parsing: Working (Claude API)
- Deduplication: Working (jobs.db)
- Discord Notifications: Working (with char limits)
- GitHub Actions: Configured (needs secrets added)
- Windows Compatible: Yes

Last Updated: 2026-01-06
