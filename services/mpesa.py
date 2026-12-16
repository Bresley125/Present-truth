
import os
import base64
from datetime import datetime
from zoneinfo import ZoneInfo

import requests


# We are using the Safaricom sandbox for testing.
# M-Pesa environment
MPESA_ENV = os.getenv("MPESA_ENV", "sandbox").lower()

if MPESA_ENV == "production":
    BASE_URL = "https://api.safaricom.co.ke"
else:
    BASE_URL = "https://sandbox.safaricom.co.ke"


def get_access_token():

    consumer_key = os.getenv("MPESA_CONSUMER_KEY")
    consumer_secret = os.getenv("MPESA_CONSUMER_SECRET")

    if not consumer_key or not consumer_secret:
        raise ValueError("M-Pesa API credentials are missing.")

    url = f"{BASE_URL}/oauth/v1/generate?grant_type=client_credentials"

    response = requests.get(
        url,
        auth=(consumer_key, consumer_secret),
        timeout=20
    )

    response.raise_for_status()

    return response.json()["access_token"]


def generate_password(shortcode, passkey, timestamp):

    password_string = f"{shortcode}{passkey}{timestamp}"

    return base64.b64encode(
        password_string.encode("utf-8")
    ).decode("utf-8")


def get_timestamp():

    return datetime.now(
        ZoneInfo("Africa/Nairobi")
    ).strftime("%Y%m%d%H%M%S")


def normalize_phone(phone):

    phone = str(phone).replace("+", "").replace(" ", "")

    if phone.startswith("0"):
        phone = "254" + phone[1:]

    if len(phone) != 12 or not phone.startswith("254"):
        raise ValueError("Enter a valid Kenyan phone number.")

    return phone


def initiate_stk_push(phone, amount, account_reference):

    shortcode = os.getenv("MPESA_SHORTCODE")
    passkey = os.getenv("MPESA_PASSKEY")
    callback_url = os.getenv("MPESA_CALLBACK_URL")

    if not shortcode or not passkey:
        raise ValueError("M-Pesa shortcode or passkey is missing.")

    if not callback_url or not callback_url.startswith("https://"):
        raise ValueError("A public HTTPS callback URL is required.")

    phone = normalize_phone(phone)

    timestamp = get_timestamp()

    password = generate_password(
        shortcode,
        passkey,
        timestamp
    )

    token = get_access_token()

    url = f"{BASE_URL}/mpesa/stkpush/v1/processrequest"

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    payload = {
        "BusinessShortCode": shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": "CustomerPayBillOnline",
        "Amount": int(amount),
        "PartyA": phone,
        "PartyB": shortcode,
        "PhoneNumber": phone,
        "CallBackURL": callback_url,
        "AccountReference": account_reference[:12],
        "TransactionDesc": "Present Truth Lesson"
    }

    response = requests.post(
        url,
        json=payload,
        headers=headers,
        timeout=30
    )

    response.raise_for_status()

    return response.json()


def query_stk_status(checkout_request_id):

    shortcode = os.getenv("MPESA_SHORTCODE")
    passkey = os.getenv("MPESA_PASSKEY")

    if not shortcode or not passkey:
        raise ValueError("M-Pesa configuration is missing.")

    timestamp = get_timestamp()

    password = generate_password(
        shortcode,
        passkey,
        timestamp
    )

    token = get_access_token()

    url = f"{BASE_URL}/mpesa/stkpushquery/v1/query"

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    payload = {
        "BusinessShortCode": shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "CheckoutRequestID": checkout_request_id
    }

    response = requests.post(
        url,
        json=payload,
        headers=headers,
        timeout=30
    )

    response.raise_for_status()

    return response.json()


