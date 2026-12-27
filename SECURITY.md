# Security policy

Nabd runs only on your own computer: the server listens on `127.0.0.1` (not reachable from other devices), serves only the files in `web/`, and only downloads public price data.

"Open on your phone" is the one exception, and it is off until you press the button. It then starts a second server on your home network address that shows the same prices, only to a device that has the random key in the code, until you turn it off or close Nabd. The key changes every time. The connection is plain HTTP, so use it only on a network you trust.

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Email **[ahmedosama181@outlook.com](mailto:ahmedosama181@outlook.com)** with:

- what the problem is and how to reproduce it,
- what an attacker could do with it,
- your operating system and Nabd version.

You will get a reply as soon as possible. Once fixed, the fix is released and you are credited if you wish.

## Supported versions

Only the latest version on the `main` branch is supported.
