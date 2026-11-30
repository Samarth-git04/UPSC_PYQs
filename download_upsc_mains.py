import json
import re
import time
import requests

from pathlib import Path


START_YEAR = 2016
END_YEAR = 2026

OUTPUT_DIR = Path("UPSC_PYQs") / "Mains"

SOURCES = [
    "https://www.upsc.gov.in/exam-documents/question-papers/",
    "https://www.upsc.gov.in/archived-exam-documents/question-papers/"
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
}

session = requests.Session()
session.headers.update(HEADERS)


def get_page_data(url):

    response = session.get(url, timeout=60)
    response.raise_for_status()

    html = response.text

    print(f"Received {len(html):,} characters")

    extracted_groups = []

    pattern = re.compile(
        r'self\.__next_f\.push\(\[1,("(?:\\.|[^"\\])*")\]\)',
        re.DOTALL
    )

    decoder = json.JSONDecoder()

    for match in pattern.finditer(html):

        try:
            flight_data = json.loads(match.group(1))

            marker = '"groups":'
            position = flight_data.find(marker)

            if position == -1:
                continue

            start = position + len(marker)

            groups, _ = decoder.raw_decode(flight_data, start)

            if isinstance(groups, list):
                extracted_groups.extend(groups)

        except (json.JSONDecodeError, ValueError):
            continue

    print(f"Examination records extracted: {len(extracted_groups)}")

    return extracted_groups


def extract_papers():

    papers = {}

    allowed_patterns = [
        r"essay",
        r"general studies paper\s*[-–—]?\s*[ivx]+",
        r"english",
        r"gujarati",
        r"philosophy",
        r"physics"
    ]

    for url in SOURCES:

        print("\n" + "=" * 65)
        print(f"Reading: {url}")

        try:
            groups = get_page_data(url)

        except requests.RequestException as e:
            print(f"Unable to access source: {e}")
            continue

        for group in groups:

            exam_name = group.get("examName", "")
            year = group.get("year", "")

            if not re.search(
                r"Civil Services\s*\(\s*Main\s*\)\s*Examination",
                exam_name,
                re.IGNORECASE
            ):
                continue

            try:
                year = int(year)
            except (ValueError, TypeError):
                continue

            if not START_YEAR <= year <= END_YEAR:
                continue

            for document in group.get("documents", []):

                title = document.get("title", "").strip()
                pdf_url = document.get("url", "").strip()

                if not title or not pdf_url:
                    continue

                if not pdf_url.lower().endswith(".pdf"):
                    continue

                if not any(
                    re.search(pattern, title, re.IGNORECASE)
                    for pattern in allowed_patterns
                ):
                    continue

                papers.setdefault(year, {})
                papers[year][title] = pdf_url

                print(f"FOUND: {year} - {title}")

    return papers

def safe_folder_name(title):

    title = re.sub(r'[<>:"/\\|?*]', "_", title)
    return title.strip().rstrip(".")


def download_pdf(url, destination):

    temporary = destination.with_suffix(".part")

    try:

        with session.get(
            url,
            timeout=120,
            stream=True
        ) as response:

            response.raise_for_status()

            with open(temporary, "wb") as file:

                first_chunk = True

                for chunk in response.iter_content(chunk_size=65536):

                    if not chunk:
                        continue

                    if first_chunk:

                        if not chunk.startswith(b"%PDF"):
                            raise ValueError(
                                "Downloaded content is not a PDF"
                            )

                        first_chunk = False

                    file.write(chunk)

        if first_chunk:
            raise ValueError("Empty PDF")

        temporary.replace(destination)

        return True

    except Exception as e:

        temporary.unlink(missing_ok=True)

        print(f"FAILED: {e}")

        return False


def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("\nSEARCHING UPSC MAINS ARCHIVES")

    papers = extract_papers()

    print("\n" + "=" * 65)
    print("PAPER DISCOVERY SUMMARY")

    for year in sorted(papers):

        print(f"\n{year}")

        for title in papers[year]:
            print(f"  {title}")

    print("\n" + "=" * 65)
    print("STARTING DOWNLOADS")

    successful = 0
    failed = []

    for year in range(START_YEAR, END_YEAR + 1):

        print(f"\nYEAR: {year}")

        year_papers = papers.get(year, {})

        if not year_papers:
            print("No Mains papers found for this year.")
            continue

        for title, url in year_papers.items():

            folder = OUTPUT_DIR / safe_folder_name(title)
            folder.mkdir(parents=True, exist_ok=True)

            destination = folder / f"{year}.pdf"

            if destination.exists() and destination.stat().st_size > 0:

                print(f"SKIPPED: {title} ({year}) already exists")
                successful += 1
                continue

            print(f"Downloading: {title}...")

            if download_pdf(url, destination):

                print(f"SUCCESS: {destination}")
                successful += 1

            else:

                failed.append((year, title))

            time.sleep(0.5)

    print("\n" + "=" * 65)
    print("FINAL SUMMARY")

    print(f"Successfully available: {successful}")
    print(f"Failed downloads: {len(failed)}")

    if failed:

        print("\nFailed papers:")

        for year, title in failed:
            print(f"{year} - {title}")

    print(f"\nSaved in: {OUTPUT_DIR.resolve()}")


if __name__ == "__main__":
    main()