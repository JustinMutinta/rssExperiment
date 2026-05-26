# Army TM Publication Lookup

A Flask web app that searches armypubs.army.mil for Technical Manual publication dates.

## Setup

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

2. **Run the app**
   ```bash
   python app.py
   ```

3. **Open your browser**
   ```
   http://127.0.0.1:5000
   ```

## How it works

1. You enter a TM number (e.g. `TM 9-2320-272-10`) or partial number (e.g. `9-2320`)
2. The app POSTs a search to `armypubs.army.mil`
3. It parses the HTML results table using BeautifulSoup
4. Returns the publication number, title, date, status, and a link to the official page

## Notes

- **Active publications only** by default (set `ddlStatus` to `""` in `app.py` to see all)
- The Army Pubs site uses ASP.NET, so the app first fetches hidden form fields (`__VIEWSTATE`, etc.) before submitting the search
- If the site changes its HTML structure, update the table parsing logic in `search_army_pubs()`

## Troubleshooting

| Problem | Fix |
|---|---|
| "No results table found" | The site HTML may have changed — open DevTools on armypubs.army.mil and check the table's ID |
| Timeout errors | The .mil site can be slow — try again or increase `timeout=20` in `app.py` |
| No results for a known TM | Try a shorter/partial number; some TMs only show up without the "TM" prefix |
