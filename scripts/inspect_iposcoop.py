from bs4 import BeautifulSoup
import requests

html = requests.get("https://www.iposcoop.com/ipo-calendar/", timeout=30).text
soup = BeautifulSoup(html, "html.parser")
tables = soup.find_all("table")
print("tables", len(tables))
for idx, table in enumerate(tables):
    headers = [th.get_text(strip=True) for th in table.find_all("th")]
    print(idx, headers[:10])
    rows = table.find_all("tr")
    rows_with_td = [row for row in rows if row.find_all("td")]
    print("rows", len(rows_with_td))
    if rows_with_td:
        first_row = [td.get_text(strip=True) for td in rows_with_td[0].find_all("td")]
        print("first row:", first_row)
