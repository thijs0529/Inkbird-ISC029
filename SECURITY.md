# Security policy

## Supported versions

Only the latest release gets fixes. Update through HACS to stay current.

## Reporting a vulnerability

Please **don't** open a public issue for security problems.

Report it privately via GitHub: **Security → Report a vulnerability** on this repository
(<https://github.com/thijs0529/Inkbird-Smoker-Controller/security/advisories/new>).
You'll get an answer within a week.

Useful to include: the version, what an attacker could do, and how to reproduce it.

## What this integration does with your secrets

- The Tuya **local key** and **device ID** are stored in Home Assistant's config entry, like any
  integration's credentials, and only used to talk to your controller on your own network.
- The **Smart Life QR login** and **Tuya IoT keys** are used once during setup to read the local
  key; the login and keys themselves are not stored.
- **Diagnostics** downloads remove the local key, device ID, IP address, Bluetooth address and
  notify targets automatically.
