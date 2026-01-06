import asyncio
import yaml
from playwright.async_api import async_playwright


def load_config():
    """Load the config.yaml file."""
    with open('config.yaml', 'r') as f:
        return yaml.safe_load(f)


async def scrape_company(company_config):
    """
    Scrape a company's job page using Playwright.

    Args:
        company_config: Dict with 'name' and 'url' keys

    Returns:
        List of raw text content from each page scraped
    """
    company_name = company_config['name']
    url = company_config['url']

    print(f"Scraping {company_name}...")

    page_texts = []

    async with async_playwright() as p:
        # Launch browser in headless mode
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        try:
            # Navigate to the URL
            await page.goto(url)

            # Wait 5 seconds for network to settle
            await asyncio.sleep(5)

            # Check if this is a Workday URL
            is_workday = 'workday' in url.lower()

            if is_workday:
                print(f"  Detected Workday site for {company_name}, handling pagination...")

                # Pagination loop (max 5 pages)
                for page_num in range(1, 6):
                    print(f"  Scraping page {page_num}...")

                    # Extract the visible text from current page
                    text_content = await page.evaluate('() => document.body.innerText')
                    page_texts.append(text_content)

                    # Look for Next button
                    # Try multiple selectors for the Next button
                    next_button = None

                    # Try finding by aria-label
                    try:
                        next_button = await page.query_selector('[aria-label*="Next Page"]')
                    except:
                        pass

                    # If not found, try finding by text content
                    if not next_button:
                        try:
                            next_button = await page.query_selector('button:has-text("Next")')
                        except:
                            pass

                    # Check if button exists and is enabled
                    if next_button:
                        is_disabled = await next_button.is_disabled()
                        if not is_disabled:
                            print(f"  Found Next button, clicking...")
                            await next_button.click()

                            # Wait 3 seconds for new content to load
                            await asyncio.sleep(3)
                        else:
                            print(f"  Next button is disabled, stopping pagination.")
                            break
                    else:
                        print(f"  No Next button found, stopping pagination.")
                        break
            else:
                # Not Workday - just scrape the current page
                print(f"  Scraping single page for {company_name}...")
                text_content = await page.evaluate('() => document.body.innerText')
                page_texts.append(text_content)

            print(f"  Successfully scraped {len(page_texts)} page(s) from {company_name}")

        except Exception as e:
            print(f"  Error scraping {company_name}: {e}")
        finally:
            await browser.close()

    return page_texts


async def main():
    """Main function to orchestrate scraping."""
    config = load_config()
    companies = config.get('companies', [])

    print(f"Found {len(companies)} companies to scrape\n")

    all_results = {}

    for company in companies:
        page_texts = await scrape_company(company)
        all_results[company['name']] = page_texts

    print(f"\nScraping complete!")
    print(f"Total companies processed: {len(all_results)}")

    return all_results


if __name__ == "__main__":
    results = asyncio.run(main())
