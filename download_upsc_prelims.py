import json
import re
import time
import requests

from pathlib import Path


START_YEAR = 2015
END_YEAR = 2026

OUTPUT_DIR = Path("UPSC_PYQs")

SOURCES = [
    "https://www.upsc.gov.in/exam-documents/question-papers/",
    "https://www.upsc.gov.in/archived-exam-documents/question-papers/"
]

FOLDERS = {
    "GS1": OUTPUT_DIR / "General Studies Paper I",
    "CSAT": OUTPUT_DIR / "CSAT"
}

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

    groups_found = 0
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

                groups_found += len(groups)
                extracted_groups.extend(groups)

        except (json.JSONDecodeError, ValueError):
            continue

    print(f"Examination records extracted: {groups_found}")

    return extracted_groups


def extract_papers():

    papers = {}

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

            match = re.search(
                r"Civil Services\s*\(\s*Preliminary\s*\)\s*Examination",
                exam_name,
                re.IGNORECASE
            )

            if not match:
                continue

            try:
                year = int(year)
            except (ValueError, TypeError):
                continue

            if not START_YEAR <= year <= END_YEAR:
                continue

            documents = group.get("documents", [])

            for document in documents:

                title = document.get("title", "").lower()

                pdf_url = document.get("url", "")

                if not pdf_url:
                    continue

                if "general studies paper" not in title:
                    continue

                paper_type = None

                if re.search(
                    r"general studies paper\s*[-–—]?\s*i\b",
                    title
                ):
                    paper_type = "GS1"

                elif re.search(
                    r"general studies paper\s*[-–—]?\s*ii\b",
                    title
                ):
                    paper_type = "CSAT"

                if paper_type:

                    papers.setdefault(year, {})

                    papers[year][paper_type] = pdf_url

                    print(f"FOUND: {year} - {paper_type}")

    return papers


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

                for chunk in response.iter_content(
                    chunk_size=65536
                ):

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

    for folder in FOLDERS.values():
        folder.mkdir(parents=True, exist_ok=True)

    print("\nSEARCHING UPSC ARCHIVES")

    papers = extract_papers()

    print("\n" + "=" * 65)
    print("PAPER DISCOVERY SUMMARY")

    for year in sorted(papers):

        print(f"\n{year}")

        for paper, url in papers[year].items():
            print(f"  {paper}: {url}")

    print("\n" + "=" * 65)
    print("STARTING DOWNLOADS")

    successful = 0
    failed = []

    for year in range(START_YEAR, END_YEAR + 1):

        print(f"\nYEAR: {year}")

        for paper_type, folder in FOLDERS.items():

            destination = folder / f"{year}.pdf"

            if destination.exists() and destination.stat().st_size > 0:

                print(f"{paper_type}: Already downloaded")
                successful += 1
                continue

            url = papers.get(year, {}).get(paper_type)

            if not url:

                print(f"{paper_type}: URL not found")
                failed.append((year, paper_type))
                continue

            print(f"Downloading {paper_type}...")

            if download_pdf(url, destination):

                print(f"SUCCESS: {destination}")
                successful += 1

            else:

                failed.append((year, paper_type))

            time.sleep(0.5)

    print("\n" + "=" * 65)
    print("FINAL SUMMARY")

    print(f"Successfully available: {successful}")
    print(f"Failed or missing: {len(failed)}")

    if failed:

        print("\nMissing papers:")

        for year, paper in failed:
            print(f"{year} - {paper}")

    print(f"\nSaved in: {OUTPUT_DIR.resolve()}")


if __name__ == "__main__":
    main()