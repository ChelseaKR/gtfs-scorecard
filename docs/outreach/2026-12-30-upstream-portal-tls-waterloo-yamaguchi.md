# Outreach draft: Constructive upstream TLS configuration notices (Region of Waterloo and Yamaguchi Prefecture)

- **Prepared date:** `2026-12-30`
- **Destination:** Region of Waterloo Open Data / Grand River Transit web operations (`opendata@regionofwaterloo.ca` / regional IT contact form) and Yamaguchi Prefecture Digital Promotion Division open-data portal desk (`yamaguchi-opendata.jp` contact form)
- **Status:** Draft (one-click-ready; awaiting human maintainer sign-off)
- **Approved by:** PENDING human maintainer review (replace with `<name>, YYYY-MM-DD` before sending)

## Context

Documented in [`docs/follow-ups.md`](../follow-ups.md#feed-sources-blocked-by-the-pipelines-http-client-not-by-policy): both hosts publish open-licensed, up-to-date municipal GTFS Schedule archives, and both fail standard automated HTTPS fetches on modern Linux distributions running OpenSSL 3.x at default `SECLEVEL=2`. Rather than weakening TLS verification across 2,600+ fetches in GTFS Scorecard, the constructive fix is a brief, actionable note to each portal's operations team so every modern TLS client benefits.

## Text as prepared

### Message A: Region of Waterloo (`webapps.regionofwaterloo.ca`)

Subject: TLS Diffie-Hellman key size notice on `webapps.regionofwaterloo.ca` (Grand River Transit GTFS)

Hello Region of Waterloo Open Data and IT Operations team,

Thank you for publishing Grand River Transit's GTFS Schedule feed as open data.

We maintain GTFS Scorecard (https://gtfsscorecard.org), an open-source public transit data quality monitor. Automated HTTPS clients running modern OpenSSL 3.x defaults (`SECLEVEL=2`, standard on Ubuntu 22.04+/24.04, Debian 12+, and Python 3.11+ images) currently fail the TLS handshake against `webapps.regionofwaterloo.ca` with `SSL: DH_KEY_TOO_SMALL`.

What we observed during TLS 1.2 negotiation (verified with OpenSSL 3.5.7):

- `webapps.regionofwaterloo.ca` selects `DHE-RSA-AES256-GCM-SHA384` with Diffie-Hellman (`FFDHE`) parameters smaller than 2048 bits.
- OpenSSL 3.x rejects finite-field Diffie-Hellman parameters under 2048 bits at default security level 2, causing standard Python, curl, and Node clients to abort before downloading the GTFS zip.

Two standard server-side configuration adjustments resolve this without breaking older clients:

1. Prefer elliptic-curve ephemeral key exchange (`ECDHE-RSA-AES128-GCM-SHA256` and `ECDHE-RSA-AES256-GCM-SHA384`, or TLS 1.3) ahead of `DHE-RSA-*` cipher suites; and/or
2. Replace the server's `dhparam` file with standard 2048-bit (or 3072-bit RFC 7919 `ffdhe2048` / `ffdhe3072`) Diffie-Hellman parameters.

Once updated, modern automated transit data consumers and validators will be able to fetch Grand River Transit's GTFS archive over standard TLS settings. Please let us know if reproducing `openssl s_client` handshake output would be helpful.

Best regards,
<Maintainer signature added upon human approval>

---

### Message B: Yamaguchi Prefecture Open Data Portal (`yamaguchi-opendata.jp`)

Subject: TLS forward-secrecy cipher configuration notice for `yamaguchi-opendata.jp` (Iwakuni City and Hikari City GTFS)

Hello Yamaguchi Prefecture Open Data Portal operations team,

Thank you for hosting municipal GTFS Schedule datasets, including Iwakuni City and Hikari City, under open CC BY terms on `yamaguchi-opendata.jp`.

We maintain GTFS Scorecard (https://gtfsscorecard.org), an open-source public transit data quality service. Standard HTTPS clients running OpenSSL 3.x at default `SECLEVEL=2` (default on current Ubuntu, Debian, and Python 3.11+ runtimes) currently receive `TLSV1_ALERT_INSUFFICIENT_SECURITY` when connecting to `yamaguchi-opendata.jp`.

What we observed during TLS negotiation (verified with OpenSSL 3.5.7):

- At lowered `DEFAULT@SECLEVEL=1`, `yamaguchi-opendata.jp` negotiates TLS 1.2 with `AES256-SHA256` (static-RSA key exchange without ephemeral ECDHE forward secrecy).
- Modern OpenSSL 3.x clients require ephemeral key exchange (`ECDHE`) or TLS 1.3 at default security level 2 and abort static-RSA handshakes.

Enabling TLS 1.2 `ECDHE` cipher suites (`ECDHE-RSA-AES128-GCM-SHA256`, `ECDHE-RSA-AES256-GCM-SHA384`) or TLS 1.3 on the load balancer or reverse proxy fronting `yamaguchi-opendata.jp` will allow standard automated GTFS consumers and validators to fetch Iwakuni City and Hikari City datasets without custom TLS downgrades.

We are glad to share exact `openssl s_client` diagnostic output or re-verify as soon as cipher settings are updated.

Best regards,
<Maintainer signature added upon human approval>
