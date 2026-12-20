import os
import time 
import json 
import requests

from mock_api import MockTicketAPI

def fetch_all(api, per_page=50, sleep=time.sleep):
    token = os.environ.get("CARE_API_TOKEN", "demo-key")
    headers = {"Authorization": "Bearer " + token}
    page = 1
    all_tickets = []

    failures = 0
    stats = {
        "raw_rows_fetched": 0,
        "unique_tickets": 0,
        "duplicates_removed": 0,
        "api_calls": 0,
        "pages_with_data": 0,
        "rate_limited_429": 0,
        "timeouts": 0,
        "simulated_wait_seconds": 0,
        "auth_failure_status": None,
        "auth_failure_retried": False
    }    
   
    while True:
        stats["api_calls"] += 1
        try:
            response = api.get(page=page, per_page=per_page, headers=headers)

        except requests.exceptions.Timeout:
            stats["timeouts"] += 1
            failures += 1

            if failures >= 5:
                raise RuntimeError("Maximum retries reached")

            wait_time = 2 ** (failures - 1)
            stats["simulated_wait_seconds"] += wait_time
            sleep(wait_time)
            continue
            
            
        if response.status_code == 429:
            stats["rate_limited_429"] += 1
            failures += 1

            if failures >= 5:
                raise RuntimeError("Maximum retries reached")

            retry_after = response.headers.get("Retry-After")

            if retry_after is not None:
                wait_time = int(retry_after)
            else:
                wait_time = 2 ** (failures - 1)

            stats["simulated_wait_seconds"] += wait_time
            sleep(wait_time)
            continue
            
        if response.status_code != 200:
            raise RuntimeError(f"API Error: {response.status_code}")

        failures = 0
        tickets = response.json()
        if not tickets:
            break
        stats["pages_with_data"] += 1
        stats["raw_rows_fetched"] += len(tickets)
        for ticket in tickets:
            all_tickets.append(ticket)
        print("page:", page, "tickets:", len(tickets))
        page += 1
    seen = set()
    unique_tickets = []

    for ticket in all_tickets:
        ticket_id = ticket["ticket_id"]

        if ticket_id not in seen:
            seen.add(ticket_id)
            unique_tickets.append(ticket)
    stats["unique_tickets"] = len(unique_tickets)
    stats["duplicates_removed"] = stats["raw_rows_fetched"] - len(unique_tickets)

    return unique_tickets,stats
class NoHeaderAPI(MockTicketAPI):
    def get(self, page, per_page, headers):
        return super().get(page=page, per_page=per_page)
if __name__ == "__main__":
    api = MockTicketAPI()
    results, stats = fetch_all(api, sleep=lambda s: None)

    test_api = NoHeaderAPI()

    try:
        fetch_all(test_api, sleep=lambda s: None)

    except RuntimeError as error:
        stats["auth_failure_status"] = int(str(error).split()[-1])
        stats["auth_failure_retried"] = test_api.calls > 1

    print("Total tickets:", len(results))
    print(stats)
    os.makedirs("outputs", exist_ok=True)

    with open("outputs/ingest_report.json", "w", encoding="utf-8") as file:
        json.dump(stats, file, indent=4)