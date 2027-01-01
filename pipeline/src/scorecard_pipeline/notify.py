"""Per-subscriber feed-health email digests (the opt-in retention loop).

`alerts.py` builds the global list of feeds that need attention. This filters
that list to each opt-in subscriber's agencies and renders the email they
receive: an agency manager or a program liaison only hears from us when one of
the feeds they follow needs action, and an all-clear sends nothing.

Subscriptions live in `subscriptions.yaml` at the repo root. The build and the
send are kept separate (as alerts.py is): everything here is pure and testable
against fixture artifacts; the actual SES send is a thin, lazily-imported
function so the core needs no AWS dependency.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml

from .alerts import Digest, render_digest
from .config import repo_root
from .instance import BASE_URL
from .portfolio_digest import PortfolioDigest, render_portfolio_digest
from .user_agent import USER_AGENT

log = logging.getLogger(__name__)

# Enough to catch a typo without policing addresses, but restricted to the
# characters a real address uses, so a registered address can't smuggle URL or
# query syntax into the confirm/unsubscribe links built from it.
EMAIL_RE = re.compile(r"^[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

# The alert kinds a subscriber can opt into; mirrors AlertItem.kind in alerts.py.
ALERT_KINDS = frozenset({"expiry", "lapse_risk", "regression", "anomaly", "export_change"})


class SubscriptionError(ValueError):
    """subscriptions.yaml is malformed; the message says where."""


@dataclass(frozen=True)
class Subscriber:
    """One opt-in recipient: the agencies they follow, the alert kinds they want,
    and whether they have confirmed their address.

    `verified` is the consent gate. It defaults to false, and an unverified
    subscriber is never emailed (see build_emails), so nothing goes to an address
    that has not confirmed. `kinds` is the opt-in granularity (None means every
    kind), so an agency can ask for expiry warnings only. `rollup_ids` is a
    separate opt-in (ADR 0004 amendment): a liaison adds a cohort id to also
    receive that rollup's weekly portfolio digest. It rides the same verified
    gate — an unverified subscriber is never sent a rollup digest either."""

    email: str
    agency_ids: frozenset[str] | None  # None means "every tracked agency"
    verified: bool = False
    kinds: frozenset[str] | None = None  # None means "every alert kind"
    unsub_token: str = ""  # one-click unsubscribe; only set for stored subscribers
    rollup_ids: frozenset[str] | None = None  # rollups opted into for the weekly digest
    # An incoming-webhook URL (Slack, Teams, or a generic endpoint) that also
    # receives this subscriber's digest as a JSON POST. Optional and additive to
    # email: a liaison can set both, or a webhook alone. Empty means no webhook.
    webhook_url: str = ""

    def follows(self, agency_id: str) -> bool:
        return self.agency_ids is None or agency_id in self.agency_ids

    def follows_rollup(self, rollup_id: str) -> bool:
        return self.rollup_ids is not None and rollup_id in self.rollup_ids

    def wants(self, agency_id: str, kind: str) -> bool:
        """Whether this subscriber should hear about a given agency and kind."""
        in_kinds = self.kinds is None or kind in self.kinds
        return self.follows(agency_id) and in_kinds


@dataclass(frozen=True)
class Email:
    """A rendered digest email, ready for any transport."""

    to: str
    subject: str
    body: str
    # The subscriber's unsubscribe address. When set, the email also carries the
    # RFC 8058 one-click headers (List-Unsubscribe, List-Unsubscribe-Post), so a
    # mail provider can offer its own unsubscribe button; it POSTs to this
    # address, which the alerts API answers (infra/alerts/handler.py).
    unsubscribe_url: str = ""


def _parse_subscriber_agencies(entry: dict[str, object], label: str) -> frozenset[str] | None:
    if entry.get("all") is True:
        return None
    agencies = entry.get("agencies")
    if not isinstance(agencies, list) or not agencies:
        raise SubscriptionError(f"{label}: needs 'agencies: [...]' or 'all: true'")
    return frozenset(str(a) for a in agencies)


def _parse_subscriber_kinds(entry: dict[str, object], label: str) -> frozenset[str] | None:
    kinds_raw = entry.get("kinds")
    if kinds_raw is None:
        return None
    if isinstance(kinds_raw, list) and kinds_raw:
        unknown = {str(k) for k in kinds_raw} - ALERT_KINDS
        if unknown:
            raise SubscriptionError(
                f"{label}: unknown alert kind(s) {sorted(unknown)}; "
                f"expected from {sorted(ALERT_KINDS)}"
            )
        return frozenset(str(k) for k in kinds_raw)
    raise SubscriptionError(f"{label}: 'kinds' must be a non-empty list if present")


def _parse_subscriber_rollups(entry: dict[str, object], label: str) -> frozenset[str] | None:
    rollups_raw = entry.get("rollups")
    if rollups_raw is None:
        return None
    if isinstance(rollups_raw, list) and rollups_raw:
        return frozenset(str(r) for r in rollups_raw)
    raise SubscriptionError(f"{label}: 'rollups' must be a non-empty list if present")


def _parse_subscriber_webhook(entry: dict[str, object], label: str) -> str:
    webhook_raw = entry.get("webhook_url", "") or ""
    if not isinstance(webhook_raw, str):
        raise SubscriptionError(f"{label}: webhook_url must be a string")
    webhook_url = webhook_raw.strip()
    # Shape only, checked here so parsing stays pure and network-free (the
    # module's testability guarantee); reachability and SSRF safety are
    # checked again at send time in send_webhooks.
    if webhook_url and not webhook_url.startswith("https://"):
        raise SubscriptionError(f"{label}: webhook_url must be an https:// URL")
    return webhook_url


def _parse_subscriber_entry(entry: object, *, index: int, seen: set[str]) -> Subscriber:
    label = f"subscriber {index + 1}"
    if not isinstance(entry, dict):
        raise SubscriptionError(f"{label}: must be a mapping of fields")
    email = entry.get("email")
    if not isinstance(email, str) or not EMAIL_RE.match(email):
        raise SubscriptionError(f"{label}: a valid email is required, got {email!r}")
    if email in seen:
        raise SubscriptionError(f"{label}: duplicate email {email!r}")
    seen.add(email)
    return Subscriber(
        email=email,
        agency_ids=_parse_subscriber_agencies(entry, label),
        verified=bool(entry.get("verified", False)),
        kinds=_parse_subscriber_kinds(entry, label),
        rollup_ids=_parse_subscriber_rollups(entry, label),
        webhook_url=_parse_subscriber_webhook(entry, label),
    )


def parse_subscribers(raw: object) -> list[Subscriber]:
    """Validate parsed YAML into Subscriber records."""
    if not isinstance(raw, dict) or not isinstance(raw.get("subscribers"), list):
        raise SubscriptionError("subscriptions.yaml must have a top-level 'subscribers:' list")
    seen: set[str] = set()
    return [
        _parse_subscriber_entry(entry, index=i, seen=seen)
        for i, entry in enumerate(raw["subscribers"])
    ]


def load_subscribers(path: Path | None = None) -> list[Subscriber]:
    """Read subscriptions.yaml; an absent file means no subscribers (not an error)."""
    config_path = path or repo_root() / "subscriptions.yaml"
    if not config_path.exists():
        return []
    return parse_subscribers(yaml.safe_load(config_path.read_text()))


def subscriber_from_item(item: dict[str, Any]) -> Subscriber:
    """Map one DynamoDB item (boto3 resource form: native sets/bools) to a
    Subscriber. The dynamic store holds real opt-in addresses, which is why they
    live here and never in the committed YAML."""
    if item.get("all") is True:
        agency_ids: frozenset[str] | None = None
    else:
        agency_ids = frozenset(str(a) for a in (item.get("agencies") or []))
    kinds_raw = item.get("kinds")
    kinds = frozenset(str(k) for k in kinds_raw) if kinds_raw else None
    rollups_raw = item.get("rollups")
    rollup_ids = frozenset(str(r) for r in rollups_raw) if rollups_raw else None
    # No path stores a webhook_url in DynamoDB today (the public subscribe form
    # is email-only); read it defensively so a future self-serve field needs no
    # change here, but never trust an unexpected value: same https-only shape
    # check as the YAML path, silently dropped rather than raised since a
    # malformed stored row should not break the whole digest run.
    webhook_url = str(item.get("webhook_url", "") or "").strip()
    if not webhook_url.startswith("https://"):
        webhook_url = ""
    return Subscriber(
        email=str(item["email"]),
        agency_ids=agency_ids,
        verified=bool(item.get("verified", False)),
        kinds=kinds,
        unsub_token=str(item.get("unsub_token", "")),
        rollup_ids=rollup_ids,
        webhook_url=webhook_url,
    )


def load_subscribers_from_dynamo(table_name: str, region: str = "us-west-2") -> list[Subscriber]:
    """Read every subscriber from the DynamoDB store. boto3 is imported lazily so
    the core pipeline keeps no AWS dependency; only this path needs it."""
    import boto3  # type: ignore[import-not-found]

    table = boto3.resource("dynamodb", region_name=region).Table(table_name)
    items: list[dict[str, Any]] = []
    resp = table.scan()
    items.extend(resp.get("Items", []))
    while "LastEvaluatedKey" in resp:
        resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
        items.extend(resp.get("Items", []))
    return [subscriber_from_item(item) for item in items]


def personal_digest(subscriber: Subscriber, digest: Digest) -> Digest:
    """The digest narrowed to the agencies and alert kinds this subscriber wants."""
    items = [item for item in digest.items if subscriber.wants(item.agency_id, item.kind)]
    return Digest(as_of=digest.as_of, items=items)


def _subject(digest: Digest) -> str:
    agencies = len({item.agency_id for item in digest.items})
    noun = "feed needs" if agencies == 1 else "feeds need"
    return f"GTFS Scorecard: {agencies} {noun} attention ({digest.as_of.isoformat()})"


def _unsubscribe_link(subscriber: Subscriber, base: str | None) -> str:
    """The subscriber's unsubscribe address on the alerts API, or "" when
    there is no API base or no token to build one from."""
    if not base or not subscriber.unsub_token:
        return ""
    return (
        f"{base.rstrip('/')}/unsubscribe"
        f"?email={quote(subscriber.email, safe='')}"
        f"&token={quote(subscriber.unsub_token, safe='')}"
    )


def _unsubscribe_footer(subscriber: Subscriber, base: str | None) -> str:
    """An unsubscribe line for an alert email, if we can build one. The link
    opens a page with one button, so a mail scanner opening it changes nothing."""
    link = _unsubscribe_link(subscriber, base)
    if not link:
        return ""
    return f"\n\n---\nStop these alerts at any time:\n  {link}\n"


def build_emails(
    subscribers: list[Subscriber], digest: Digest, unsubscribe_base: str | None = None
) -> list[Email]:
    """One email per verified subscriber who has at least one item to act on.

    Two gates: an unverified subscriber is skipped entirely (consent), and a
    subscriber whose followed feeds are all healthy gets nothing (the all-clear
    is silence). Each email carries an unsubscribe link when unsubscribe_base is
    set (the alerts API base)."""
    emails: list[Email] = []
    for subscriber in subscribers:
        if not subscriber.verified:
            continue
        personal = personal_digest(subscriber, digest)
        if not personal.items:
            continue
        body = render_digest(personal) + _unsubscribe_footer(subscriber, unsubscribe_base)
        emails.append(
            Email(
                to=subscriber.email,
                subject=_subject(personal),
                body=body,
                unsubscribe_url=_unsubscribe_link(subscriber, unsubscribe_base),
            )
        )
    return emails


def build_portfolio_emails(
    subscribers: list[Subscriber],
    digests: dict[str, PortfolioDigest],
    unsubscribe_base: str | None = None,
) -> list[Email]:
    """One weekly portfolio-digest email per verified subscriber who opted into a
    rollup that has a digest this week.

    The same consent gate as the alert path applies: an unverified subscriber is
    skipped entirely. Unlike the alert digest, a scheduled cohort digest is sent
    on the regular cadence even when it is all-clear — that reassurance is the
    point of a weekly rollup, and the volume is low and opt-in. A subscriber's
    opted-in rollups are combined into one email. `digests` maps rollup id to the
    built PortfolioDigest for the week."""
    emails: list[Email] = []
    for subscriber in subscribers:
        if not subscriber.verified or not subscriber.rollup_ids:
            continue
        mine = [
            digests[rollup_id]
            for rollup_id in sorted(subscriber.rollup_ids)
            if rollup_id in digests
        ]
        if not mine:
            continue
        body = "\n\n".join(render_portfolio_digest(digest) for digest in mine)
        body += _unsubscribe_footer(subscriber, unsubscribe_base)
        as_of = mine[0].as_of
        subject = f"GTFS Scorecard: weekly portfolio digest ({as_of.isoformat()})"
        emails.append(
            Email(
                to=subscriber.email,
                subject=subject,
                body=body,
                unsubscribe_url=_unsubscribe_link(subscriber, unsubscribe_base),
            )
        )
    return emails


@dataclass(frozen=True)
class WebhookNotification:
    """A rendered digest, ready to POST to one subscriber's webhook."""

    url: str
    payload: dict[str, Any]


def build_webhook_notifications(
    subscribers: list[Subscriber], digest: Digest
) -> list[WebhookNotification]:
    """One notification per verified subscriber with a webhook_url and at least
    one item to act on, mirroring build_emails. A single ``text`` field covers
    Slack, Microsoft Teams (via its incoming-webhook connector), and a generic
    endpoint alike, so one payload shape serves all three without per-service
    branching."""
    notifications: list[WebhookNotification] = []
    for subscriber in subscribers:
        if not subscriber.verified or not subscriber.webhook_url:
            continue
        personal = personal_digest(subscriber, digest)
        if not personal.items:
            continue
        notifications.append(
            WebhookNotification(
                url=subscriber.webhook_url, payload={"text": render_digest(personal)}
            )
        )
    return notifications


def send_webhooks(notifications: list[WebhookNotification], timeout: float = 10.0) -> int:
    """POST each notification's payload as JSON. Returns the count actually sent.

    webhook_url is operator-curated in subscriptions.yaml (or, in the future,
    validated at self-serve intake), but every send re-validates the URL is
    public (net.validate_public_url) rather than trusting a value that could
    have been repointed since it was reviewed. A redirect is not followed: a
    webhook target should answer directly, and following one risks landing on
    an address that was never reviewed. One bad or unreachable webhook is
    skipped rather than aborting the rest of the digest run's sends."""
    import requests

    from .net import UnsafeURLError, validate_public_url

    sent = 0
    for note in notifications:
        try:
            validate_public_url(note.url)
            requests.post(
                note.url,
                json=note.payload,
                headers={"User-Agent": USER_AGENT},
                timeout=timeout,
                allow_redirects=False,
            )
        except (UnsafeURLError, requests.exceptions.RequestException):
            continue
        sent += 1
    return sent


def verification_email(email: str, token: str, base_url: str = BASE_URL) -> Email:
    """The double opt-in confirmation email. Sending this, and only marking a
    subscriber verified when the link is followed, is what lets us promise that
    no agency receives mail it did not ask for."""
    link = f"{base_url}/confirm?token={token}"
    body = (
        "You (or someone using this address) asked for GTFS Scorecard feed-health "
        "alerts.\n\n"
        f"Confirm to start receiving them:\n  {link}\n\n"
        "If you did not request this, ignore this email and nothing will be sent.\n"
    )
    return Email(to=email, subject="Confirm your GTFS Scorecard alerts", body=body)


@dataclass(frozen=True)
class SendReport:
    """What a batch of sends did, without naming a single recipient."""

    sent: int
    failed: int


def mask_lines(subscribers: Iterable[Subscriber], sender: str = "") -> list[str]:
    """One ``::add-mask::`` workflow command per value in a digest run that must
    never reach a public Actions log: every subscriber's address, webhook URL and
    unsubscribe token, and the sender.

    This repository is public, so its run logs are a publication. The digest step
    handles the only real personal data any scheduled job here touches, and a
    library that raises with a recipient in its message (SES does, for an address
    it will not send to) would otherwise print it. Registering the masks before
    the first send means a message that quotes a value is redacted whatever wrote
    it. A value holding a line break cannot be a single command and is skipped;
    none of the loaders accept one as a valid address."""
    values: set[str] = {sender.strip()}
    for sub in subscribers:
        values.update((sub.email.strip(), sub.webhook_url.strip(), sub.unsub_token.strip()))
    return [
        f"::add-mask::{value}"
        for value in sorted(values, key=lambda v: (-len(v), v))
        if value and "\n" not in value and "\r" not in value
    ]


def _failure_code(exc: Exception) -> str:
    """A short, recipient-free name for why a send failed: the SES error code
    when the exception carries one, else the exception's class."""
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        code = (response.get("Error") or {}).get("Code")
        if isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9._-]{1,64}", code):
            return code
    return type(exc).__name__


def _raw_message(email: Email, sender: str) -> bytes:
    """The email as MIME bytes with the RFC 8058 one-click unsubscribe headers.

    SES's simple send cannot set headers, so an email with an unsubscribe
    address goes out raw. The line limit is raised to RFC 5322's 998 so the
    long unsubscribe address stays one unfolded, unencoded header line, which is
    the form mail providers parse."""
    from email.message import EmailMessage
    from email.policy import SMTP

    message = EmailMessage(policy=SMTP.clone(max_line_length=998))
    message["From"] = sender
    message["To"] = email.to
    message["Subject"] = email.subject
    message["List-Unsubscribe"] = f"<{email.unsubscribe_url}>"
    message["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    message.set_content(email.body)
    return message.as_bytes()


def send_via_ses(emails: list[Email], sender: str, region: str = "us-west-2") -> SendReport:
    """Send each email through Amazon SES. boto3 is imported lazily so the core
    pipeline has no AWS dependency; only the send path needs it.

    One address SES will not send to must not stop the rest, and must not be
    named. SES's own error text quotes the recipient ("Email address is not
    verified. The following identities failed the check ...: someone@example.org"),
    so a failure is reported by position and error code only, and the exception's
    message is never logged. The caller decides what a non-zero ``failed`` means."""
    import boto3

    ses = boto3.client("ses", region_name=region)
    sent = 0
    failed = 0
    for index, email in enumerate(emails, start=1):
        try:
            if email.unsubscribe_url:
                ses.send_raw_email(
                    Source=sender,
                    Destinations=[email.to],
                    RawMessage={"Data": _raw_message(email, sender)},
                )
            else:
                ses.send_email(
                    Source=sender,
                    Destination={"ToAddresses": [email.to]},
                    Message={
                        "Subject": {"Data": email.subject},
                        "Body": {"Text": {"Data": email.body}},
                    },
                )
        except Exception as exc:  # the docstring says why: its text can name the recipient
            failed += 1
            log.warning(
                "digest email %d of %d was not sent (%s); the recipient is not logged",
                index,
                len(emails),
                _failure_code(exc),
            )
        else:
            sent += 1
    return SendReport(sent=sent, failed=failed)
