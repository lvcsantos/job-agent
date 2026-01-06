import asyncio
import json
import os
from datetime import datetime
from dotenv import load_dotenv
import httpx

from scraper import scrape_company, load_config
from parser import parse_jobs

# Load environment variables
load_dotenv()

# Database file path
DB_FILE = 'jobs.db'


def load_jobs_db():
    """Load the jobs database (JSON file)."""
    if not os.path.exists(DB_FILE):
        print(f"No existing {DB_FILE} found, creating new database")
        return {}

    try:
        with open(DB_FILE, 'r') as f:
            db = json.load(f)
            print(f"Loaded {len(db)} existing jobs from database")
            return db
    except Exception as e:
        print(f"Error loading {DB_FILE}: {e}")
        return {}


def save_jobs_db(db):
    """Save the jobs database to JSON file."""
    try:
        with open(DB_FILE, 'w') as f:
            json.dump(db, f, indent=2)
        print(f"Saved {len(db)} jobs to database")
    except Exception as e:
        print(f"Error saving {DB_FILE}: {e}")


def create_job_key(job, company_name):
    """Create a unique key for a job to detect duplicates."""
    # Use title + company + location as the unique identifier
    title = job.get('title', '').strip().lower()
    location = job.get('location', '').strip().lower()
    return f"{company_name}|{title}|{location}"


def deduplicate_jobs(new_jobs, company_name, jobs_db):
    """
    Compare new jobs against the database and return only new ones.

    Args:
        new_jobs: List of job dicts from parser
        company_name: Name of the company
        jobs_db: Existing jobs database

    Returns:
        List of truly new jobs not in database
    """
    truly_new = []

    for job in new_jobs:
        job_key = create_job_key(job, company_name)

        if job_key not in jobs_db:
            truly_new.append(job)
            # Add to database with metadata
            jobs_db[job_key] = {
                'company': company_name,
                'title': job['title'],
                'url': job['url'],
                'location': job['location'],
                'first_seen': datetime.now().isoformat()
            }

    return truly_new


def format_discord_message(new_jobs_by_company):
    """
    Format a Discord message with new jobs.

    Args:
        new_jobs_by_company: Dict mapping company name to list of new jobs

    Returns:
        Dict representing Discord embed message
    """
    total_new = sum(len(jobs) for jobs in new_jobs_by_company.values())

    if total_new == 0:
        return None

    # Build the message
    embed = {
        "embeds": [{
            "title": f"🎯 {total_new} New Job{'s' if total_new != 1 else ''} Found!",
            "color": 3447003,  # Blue color
            "timestamp": datetime.now().isoformat(),
            "fields": []
        }]
    }

    MAX_FIELD_VALUE_LENGTH = 1024  # Discord's limit
    MAX_JOBS_PER_COMPANY = 10  # Limit jobs shown per company

    for company_name, jobs in new_jobs_by_company.items():
        if jobs:
            # Limit number of jobs shown
            jobs_to_show = jobs[:MAX_JOBS_PER_COMPANY]
            remaining = len(jobs) - len(jobs_to_show)

            job_lines = []
            for job in jobs_to_show:
                # Truncate long URLs
                url = job['url']
                if len(url) > 100:
                    url = url[:97] + "..."

                # Truncate long titles
                title = job['title']
                if len(title) > 80:
                    title = title[:77] + "..."

                # Truncate long locations
                location = job['location']
                if len(location) > 50:
                    location = location[:47] + "..."

                job_lines.append(f"**{title}**\n📍 {location}\n🔗 {url}")

            # Join job lines
            field_value = "\n\n".join(job_lines)

            # Add "and X more" if we truncated
            if remaining > 0:
                field_value += f"\n\n_...and {remaining} more job{'s' if remaining != 1 else ''}_"

            # Final safety check - truncate if still too long
            if len(field_value) > MAX_FIELD_VALUE_LENGTH:
                field_value = field_value[:MAX_FIELD_VALUE_LENGTH - 20] + "\n\n_[truncated]_"

            embed["embeds"][0]["fields"].append({
                "name": f"{company_name} ({len(jobs)} new)",
                "value": field_value,
                "inline": False
            })

    return embed


async def send_discord_notification(message):
    """Send notification to Discord webhook."""
    webhook_url = os.getenv('DISCORD_WEBHOOK_URL')

    if not webhook_url:
        print("  [WARN] DISCORD_WEBHOOK_URL not found in .env, skipping notification")
        return

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(webhook_url, json=message, timeout=10.0)
            if response.status_code == 204:
                print("  [OK] Discord notification sent successfully")
            else:
                print(f"  [WARN] Discord webhook returned status {response.status_code}")
    except Exception as e:
        print(f"  [ERROR] Error sending Discord notification: {e}")


async def main():
    """Main orchestration function."""
    print("=" * 60)
    print("[BOT] Job Agent Starting")
    print("=" * 60)
    print()

    # Load configuration
    config = load_config()
    companies = config.get('companies', [])
    keywords = config.get('keywords', [])

    print(f"[CONFIG] Configuration:")
    print(f"   Companies: {len(companies)}")
    print(f"   Keywords: {', '.join(keywords)}")
    print()

    # Load jobs database
    jobs_db = load_jobs_db()
    print()

    # Track new jobs by company
    new_jobs_by_company = {}

    # Process each company
    for company in companies:
        company_name = company['name']
        print(f"[COMPANY] Processing {company_name}...")

        # Step 1: Scrape the company career page
        raw_text_list = await scrape_company(company)

        if not raw_text_list:
            print(f"  [WARN] No data scraped from {company_name}, skipping")
            print()
            continue

        # Step 2: Parse jobs from raw text
        print(f"  [PARSE] Parsing jobs with keywords: {', '.join(keywords)}")
        parsed_jobs = parse_jobs(raw_text_list, keywords)

        if not parsed_jobs:
            print(f"  [INFO] No matching jobs found for {company_name}")
            print()
            continue

        # Step 3: Deduplicate against database
        print(f"  [CHECK] Checking for new jobs...")
        new_jobs = deduplicate_jobs(parsed_jobs, company_name, jobs_db)

        if new_jobs:
            new_jobs_by_company[company_name] = new_jobs
            print(f"  [NEW] Found {len(new_jobs)} NEW job(s)!")
        else:
            print(f"  [INFO] All {len(parsed_jobs)} jobs already in database")

        print()

    # Step 4: Send notification if there are new jobs
    total_new = sum(len(jobs) for jobs in new_jobs_by_company.values())

    if total_new > 0:
        print(f"[NOTIFY] Preparing notification for {total_new} new job(s)...")
        message = format_discord_message(new_jobs_by_company)
        if message:
            await send_discord_notification(message)
    else:
        print("[INFO] No new jobs found today")

    # Step 5: Save updated database
    print()
    save_jobs_db(jobs_db)

    print()
    print("=" * 60)
    print("[OK] Job Agent Complete")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
