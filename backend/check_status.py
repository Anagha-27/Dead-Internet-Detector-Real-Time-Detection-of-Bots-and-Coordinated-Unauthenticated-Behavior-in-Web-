import urllib.request
import json
import sys

def main():
    try:
        req = urllib.request.urlopen("http://127.0.0.1:8000/v1/stats", timeout=3)
        data = json.loads(req.read().decode("utf-8"))
        print("\n[ONLINE] Backend is RUNNING on http://127.0.0.1:8000")
        print(f"Total Analyzed Items: {data.get('total_analyzed', 0)}")
        print(f"By Platform: {data.get('platform_counts', {})}")
        print(f"By Label: {data.get('label_counts', {})}\n")
    except Exception as e:
        print("\n[OFFLINE] Backend service is NOT reachable on port 8000.")
        print("Run start_service.bat to start it in the background.\n")

if __name__ == "__main__":
    main()
