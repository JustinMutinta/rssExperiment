"""
Army Publications Lookup - Flask App
Searches armypubs.army.mil index pages for Technical Manuals and retrieves
publication dates from the Details page (Details.aspx?PUB_ID=...).

Strategy:
  1. Scrape the TM category index pages (simple HTML tables, no ASP.NET form tricks)
  2. Find rows matching the user's query by number or title
  3. Extract PUB_ID from the Details.aspx link in each row
  4. Hit Details.aspx?PUB_ID=... to get the most accurate publication date
"""

from flask import Flask, render_template, request
import requests
from bs4 import BeautifulSoup
import re

app = Flask(__name__)

BASE_URL = "https://armypubs.army.mil"
DETAILS_URL = BASE_URL + "/ProductMaps/PubForm/Details.aspx"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

# All TM index pages — plain HTML tables, no login required
TM_INDEX_PAGES = [
    "/ProductMaps/PubForm/TM_1_8.aspx",
    "/ProductMaps/PubForm/TM_9.aspx",
    "/ProductMaps/PubForm/TM_10.aspx",
    "/ProductMaps/PubForm/TM_11_4.aspx",
    "/ProductMaps/PubForm/TM_11_5.aspx",
    "/ProductMaps/PubForm/TM_11_6_7.aspx",
    "/ProductMaps/PubForm/TM_14_750.aspx",
    "/ProductMaps/PubForm/TM_Admin.aspx",
    "/ProductMaps/PubForm/TM_Cal.aspx",
]


def parse_index_page(html, query):
    """
    Parse a TM index page and return rows that match the query.
    Each row is a dict: {number, title, date, status, pub_id, url}
    """
    soup = BeautifulSoup(html, "html.parser")
    results = []
    q = query.strip().lower()

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue

        # Identify the header row
        header_cells = rows[0].find_all(["th", "td"])
        headers = [c.get_text(strip=True).lower() for c in header_cells]

        # Must look like a publications table
        if not any("number" in h or "title" in h for h in headers):
            continue

        # Map column names → indices
        col = {}
        for i, h in enumerate(headers):
            if ("number" in h) and "number" not in col:
                col["number"] = i
            if "title" in h and "title" not in col:
                col["title"] = i
            if "date" in h and "date" not in col:
                col["date"] = i
            if "status" in h and "status" not in col:
                col["status"] = i

        for row in rows[1:]:
            cells = row.find_all("td")
            if not cells:
                continue

            def cell_text(key, fallback=0):
                idx = col.get(key, fallback)
                if idx >= len(cells):
                    return ""
                return cells[idx].get_text(strip=True)

            number = cell_text("number", 0)
            title  = cell_text("title",  1)
            date   = cell_text("date",   2)
            status = cell_text("status", 3)

            if not number:
                continue

            # Filter: query must appear in number or title
            if q not in number.lower() and q not in title.lower():
                continue

            # Pull PUB_ID from any Details.aspx link in the row
            pub_id = None
            details_url = ""
            for a in row.find_all("a", href=True):
                href = a["href"]
                if "Details.aspx" in href:
                    m = re.search(r"PUB_ID=(\d+)", href, re.IGNORECASE)
                    if m:
                        pub_id = m.group(1)
                        details_url = (
                            href if href.startswith("http")
                            else BASE_URL + "/ProductMaps/PubForm/" + href.lstrip("/")
                        )
                    break

            results.append({
                "number":    number,
                "title":     title,
                "date":      date,
                "status":    status,
                "pub_id":    pub_id,
                "url":       details_url,
                "proponent": "",
            })

    return results


def get_details(session, pub_id):
    """
    Fetch Details.aspx?PUB_ID=<id> and extract labeled fields.
    Returns a dict with keys like 'date', 'title', 'status', 'proponent'.
    """
    try:
        resp = session.get(
            DETAILS_URL,
            params={"PUB_ID": pub_id},
            headers=HEADERS,
            timeout=15,
        )
        resp.raise_for_status()
    except Exception:
        return {}

    soup = BeautifulSoup(resp.text, "html.parser")
    details = {}

    # Pattern 1: <td>Label:</td><td>Value</td> pairs
    for row in soup.find_all("tr"):
        cells = row.find_all("td")
        if len(cells) >= 2:
            label = cells[0].get_text(strip=True).rstrip(":").lower()
            value = cells[1].get_text(strip=True)
            if not value:
                continue
            if "date" in label:
                details["date"] = value
            elif "title" in label and "title" not in details:
                details["title"] = value
            elif "status" in label:
                details["status"] = value
            elif "proponent" in label:
                details["proponent"] = value

    # Pattern 2: <label> or <span> followed by a value sibling
    for tag in soup.find_all(["label", "dt"]):
        label = tag.get_text(strip=True).rstrip(":").lower()
        sibling = tag.find_next_sibling()
        if sibling and "date" in label and "date" not in details:
            details["date"] = sibling.get_text(strip=True)

    return details


def search_army_pubs(query):
    """
    Search all TM index pages for matching publications.
    Enrich top results with Details page data for accurate dates.
    Returns (list_of_results, error_or_None).
    """
    session = requests.Session()
    all_results = []
    errors = []

    for page_path in TM_INDEX_PAGES:
        try:
            resp = session.get(
                BASE_URL + page_path,
                headers=HEADERS,
                timeout=15,
            )
            resp.raise_for_status()
            matches = parse_index_page(resp.text, query)
            all_results.extend(matches)
        except requests.exceptions.Timeout:
            errors.append(page_path)
            continue
        except Exception:
            continue

        # Stop early if we already have plenty of results
        if len(all_results) >= 30:
            break

    if not all_results:
        return [], (
            f'No TM publications found matching "{query}". '
            "Try a partial number like \"9-2320\" or a title keyword."
        )

    # Sort: exact number match first, then partial number, then title match
    q_upper = query.strip().upper()

    def sort_key(r):
        num = r["number"].upper()
        if num == q_upper:
            return 0
        if q_upper in num:
            return 1
        return 2

    all_results.sort(key=sort_key)
    all_results = all_results[:20]  # cap display at 20

    # Enrich top 5 with Details page (most accurate date)
    for r in all_results[:5]:
        if r.get("pub_id"):
            extra = get_details(session, r["pub_id"])
            if extra.get("date"):
                r["date"] = extra["date"]
            if extra.get("proponent"):
                r["proponent"] = extra["proponent"]
            if extra.get("status"):
                r["status"] = extra["status"]

    return all_results, None


@app.route("/", methods=["GET", "POST"])
def index():
    query = ""
    results = []
    error = None
    searched = False

    if request.method == "POST":
        query = request.form.get("query", "").strip()
        searched = True
        if query:
            try:
                results, error = search_army_pubs(query)
            except requests.exceptions.ConnectionError:
                error = "Could not connect to armypubs.army.mil. Check your internet connection."
            except requests.exceptions.Timeout:
                error = "The Army Pubs site took too long to respond. Try again."
            except Exception as exc:
                error = f"Unexpected error: {exc}"
        else:
            error = "Please enter a TM number or title to search."

    return render_template(
        "index.html",
        query=query,
        results=results,
        error=error,
        searched=searched,
    )


if __name__ == "__main__":
    app.run(debug=True)
