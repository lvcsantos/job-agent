import os
import json
from anthropic import Anthropic
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


def parse_jobs(raw_text_list, keywords):
    """
    Parse job listings from raw text using Claude API.

    Args:
        raw_text_list: List of raw text strings from scraped pages
        keywords: List of keywords to filter jobs

    Returns:
        List of job dictionaries with title, url, and location
    """
    # Initialize Anthropic client
    api_key = os.getenv('ANTHROPIC_API_KEY')
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY not found in environment variables")

    client = Anthropic(api_key=api_key)

    # Combine all raw text into one string
    combined_text = "\n\n---PAGE BREAK---\n\n".join(raw_text_list)

    # Format keywords for the prompt
    keywords_str = ", ".join(keywords)

    # Construct the prompt
    prompt = f"""You are a recruiter. Here is raw text from a career page. Extract all job listings that match these keywords: {keywords_str}. Return strictly a JSON object: {{ "jobs": [ {{ "title": "...", "url": "...", "location": "..." }} ] }}. If a URL is missing in the text, assume it is the base career page URL.

Raw text from career page:

{combined_text}"""

    print(f"  Sending {len(combined_text)} characters to Claude for parsing...")

    try:
        # Send request to Claude
        message = client.messages.create(
            model="claude-sonnet-4-5-20250929",
            max_tokens=4096,
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        # Extract the response text
        response_text = message.content[0].text

        print(f"  Received response from Claude")

        # Parse the JSON response
        # Claude might wrap the JSON in markdown code blocks, so let's handle that
        response_text = response_text.strip()

        # Remove markdown code blocks if present
        if response_text.startswith("```json"):
            response_text = response_text[7:]
        elif response_text.startswith("```"):
            response_text = response_text[3:]

        if response_text.endswith("```"):
            response_text = response_text[:-3]

        response_text = response_text.strip()

        # Parse JSON
        parsed_data = json.loads(response_text)

        # Extract jobs list
        jobs = parsed_data.get('jobs', [])

        print(f"  Extracted {len(jobs)} jobs matching keywords")

        return jobs

    except json.JSONDecodeError as e:
        print(f"  Error parsing JSON response: {e}")
        print(f"  Response text: {response_text[:500]}...")
        return []

    except Exception as e:
        print(f"  Error calling Claude API: {e}")
        return []


if __name__ == "__main__":
    # Test the parser with sample data
    sample_text = [
        """
        Software Engineer - Machine Learning
        Location: Santa Clara, CA
        Apply at: https://example.com/jobs/ml-engineer

        Senior Data Scientist
        Location: Remote
        Apply at: https://example.com/jobs/data-scientist

        Marketing Manager
        Location: New York, NY
        Apply at: https://example.com/jobs/marketing
        """
    ]

    test_keywords = ["engineer", "data", "scientist"]

    print("Testing parser...")
    jobs = parse_jobs(sample_text, test_keywords)

    print(f"\nFound {len(jobs)} jobs:")
    for job in jobs:
        print(f"  - {job['title']} ({job['location']})")
