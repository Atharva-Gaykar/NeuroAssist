
# import httpx
# import xml.etree.ElementTree as ET
# from urllib.parse import urlsplit, parse_qs

# API = "http://127.0.0.1:8000"

# FILENAME = "test.txt"
# CONTENT_TYPE = "text/plain"
# DATA = b"hello neuroassist"

# TIMEOUT = 60


# def print_url_details(url: str):
#     """Print URL metadata without exposing signatures or credentials."""
#     parsed = urlsplit(url)
#     params = parse_qs(parsed.query)

#     credential = params.get("X-Amz-Credential", [""])[0]
#     credential_parts = credential.split("/")

#     print("Host:", parsed.netloc)
#     print("Path:", parsed.path)
#     print("Query parameter names:", list(params.keys()))
#     print("Signature version:", params.get("X-Amz-Algorithm", ["Legacy/unknown"])[0])
#     print(
#         "Signed headers:",
#         params.get("X-Amz-SignedHeaders", ["Not found"])[0],
#     )
#     print(
#         "Region:",
#         credential_parts[2] if len(credential_parts) > 2 else "Not found",
#     )


# def print_error_details(response: httpx.Response):
#     print("\n========== ERROR DETAILS ==========")
#     print("Status:", response.status_code)
#     print("Headers:")

#     for key, value in response.headers.items():
#         print(f"{key}: {value}")

#     print("\nResponse body:")
#     print(response.text)

#     try:
#         root = ET.fromstring(response.text)

#         print("\nParsed error fields:")

#         for tag in (
#             "Code",
#             "Message",
#             "Resource",
#             "RequestId",
#             "HostId",
#             "Region",
#             "StringToSign",
#             "AWSAccessKeyId",
#         ):
#             element = root.find(f".//{{*}}{tag}")

#             if element is not None and element.text:
#                 print(f"{tag}: {element.text}")

#     except ET.ParseError:
#         print("Response is not XML.")


# def main():
#     with httpx.Client(timeout=TIMEOUT) as client:

#         # 1. Generate upload URL
#         print("\n========== REQUEST UPLOAD URL ==========")

#         response = client.post(
#             f"{API}/presigned-url",
#             json={
#                 "filename": FILENAME,
#                 "content_type": CONTENT_TYPE,
#             },
#         )

#         print("Status:", response.status_code)
#         print("Body:", response.text)

#         response.raise_for_status()
#         upload_info = response.json()

#         upload_url = upload_info["upload_url"]
#         file_key = upload_info["file_key"]

#         print("File key:", file_key)
#         print_url_details(upload_url)

#         # 2. Upload file
#         print("\n========== UPLOAD FILE ==========")

#         upload_response = client.put(
#             upload_url,
#             content=DATA,
#             headers={"Content-Type": CONTENT_TYPE},
#         )

#         print("Status:", upload_response.status_code)

#         if upload_response.status_code >= 400:
#             print_error_details(upload_response)
#             return

#         print("Upload successful!")
#         print("Response:", upload_response.text[:500])

#         # 3. Generate download URL
#         print("\n========== REQUEST DOWNLOAD URL ==========")

#         response = client.get(
#             f"{API}/presigned-download-url",
#             params={"file_key": file_key},
#         )

#         print("Status:", response.status_code)
#         print("Body:", response.text)

#         response.raise_for_status()
#         download_info = response.json()

#         download_url = download_info["download_url"]
#         print_url_details(download_url)

#         # 4. Download uploaded file
#         print("\n========== DOWNLOAD FILE ==========")

#         download_response = client.get(download_url)

#         print("Status:", download_response.status_code)

#         if download_response.status_code >= 400:
#             print_error_details(download_response)
#             return

#         downloaded_data = download_response.content

#         print("Downloaded bytes:", len(downloaded_data))
#         print("Downloaded content:", downloaded_data)

#         # 5. Verify file contents
#         print("\n========== VERIFICATION ==========")

#         if downloaded_data == DATA:
#             print("PASS: Downloaded content matches uploaded content.")
#         else:
#             print("FAIL: Downloaded content does not match uploaded content.")


# if __name__ == "__main__":
#     main()
