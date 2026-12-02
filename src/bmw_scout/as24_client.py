"""AutoScout24 search and detail client using the site's embedded page data."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

import httpx

from .bmw_client import RawVehicle, Snapshot
from .config import AutoScout24Config
from .util import as_float, as_int, get_path

_NEXT_DATA_RE = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
    re.DOTALL,
)


def extract_next_data(html: str) -> dict[str, Any]:
    """Return the ``__NEXT_DATA__`` payload embedded in an AutoScout24 page."""
    match = _NEXT_DATA_RE.search(html)
    if match is None:
        return {}
    try:
        payload: Any = json.loads(match.group(1))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def page_props(html: str) -> dict[str, Any]:
    """Return the Next.js page properties from an AutoScout24 page."""
    props = extract_next_data(html).get("props")
    if not isinstance(props, Mapping):
        return {}
    result = props.get("pageProps")
    return dict(result) if isinstance(result, Mapping) else {}


def parse_search_page(html: str) -> tuple[list[dict[str, Any]], int]:
    """Extract listings and the total result count from a search page."""
    props = page_props(html)
    listings = props.get("listings")
    items: list[dict[str, Any]] = []
    if isinstance(listings, list):
        items = [
            dict(item) for item in listings if isinstance(item, Mapping)
        ]
    return items, as_int(props.get("numberOfResults"), 0)


def parse_detail_page(html: str) -> dict[str, Any]:
    """Extract the listing detail document from a detail page."""
    details = page_props(html).get("listingDetails")
    return dict(details) if isinstance(details, Mapping) else {}


def build_search_params(config: AutoScout24Config, page: int) -> dict[str, str]:
    """Build query parameters for one search results page."""
    params = dict(config.search_params)
    params[config.page_param] = str(page)
    return params


def detail_url(config: AutoScout24Config, listing: Mapping[str, Any]) -> str:
    """Build the public detail-page URL for one search listing."""
    path = str(listing.get("url") or "")
    if not path:
        return ""
    if path.startswith("http://") or path.startswith("https://"):
        return path
    return config.detail_base_url.rstrip("/") + "/" + path.lstrip("/")


def dedupe_listings(
    listings: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Return unique listings by listing id, preserving first-seen order."""
    unique: dict[str, dict[str, Any]] = {}
    for listing in listings:
        key = str(listing.get("id") or listing.get("url") or "")
        if key:
            unique.setdefault(key, dict(listing))
    return list(unique.values())


def listing_is_eligible(
    config: AutoScout24Config, listing: Mapping[str, Any]
) -> bool:
    """Return whether a search listing satisfies the locally enforced filters."""
    seller_type = str(get_path(listing, "seller.type") or "")
    if config.required_seller_type and (
        seller_type.casefold() != config.required_seller_type.casefold()
    ):
        return False
    price = get_path(listing, "price.priceRaw")
    if price is not None and as_float(price) > config.max_price_eur:
        return False
    return True


def _short_error(exc: Exception) -> str:
    return type(exc).__name__


class AutoScout24Client:
    """HTTP client for AutoScout24 search pages and listing detail pages."""

    def __init__(self, config: AutoScout24Config) -> None:
        self.config = config
        self._client: httpx.Client | None = None

    def __enter__(self) -> AutoScout24Client:
        self._client = httpx.Client(
            timeout=self.config.request_timeout_seconds,
            headers={
                "User-Agent": self.config.user_agent,
                "Accept-Language": self.config.accept_language,
            },
            follow_redirects=True,
        )
        return self

    def __exit__(self, *_args: object) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def _get(self, url: str, params: Mapping[str, str]) -> str:
        client = self._client
        if client is None:
            raise RuntimeError("HTTP client is not initialized")
        last_error: Exception | None = None
        for attempt in range(max(1, self.config.max_retries)):
            try:
                response = client.get(url, params=dict(params))
                response.raise_for_status()
                return response.text
            except Exception as exc:  # retried below; re-raised when exhausted
                last_error = exc
                if attempt < self.config.max_retries - 1:
                    time.sleep(2**attempt)
        if last_error is not None:
            raise last_error
        raise RuntimeError(f"Request to {url} failed")

    def fetch_snapshot(self) -> Snapshot:
        """Fetch every search page and each listing's detail document."""
        config = self.config
        all_listings: list[dict[str, Any]] = []
        total_count = 0
        page = config.first_page

        while page <= config.max_pages:
            html = self._get(
                config.search_url, build_search_params(config, page)
            )
            listings, total_count = parse_search_page(html)
            if not listings:
                break
            all_listings.extend(
                listing
                for listing in listings
                if listing_is_eligible(config, listing)
            )
            if total_count and len(all_listings) >= total_count:
                break
            page += 1
            if config.throttle_seconds:
                time.sleep(config.throttle_seconds)

        all_listings = dedupe_listings(all_listings)
        vehicles: list[RawVehicle] = []
        for listing in all_listings:
            status = "ok"
            detail: dict[str, Any] | None = None
            url = detail_url(config, listing)
            if url:
                try:
                    detail = parse_detail_page(self._get(url, {}))
                    if not detail:
                        status = "detail_failed:empty_response"
                except Exception as exc:
                    status = f"detail_failed:{_short_error(exc)}"
            else:
                status = "detail_failed:no_url"
            vehicles.append(
                RawVehicle(
                    vss_id=str(listing.get("id") or ""),
                    vin17=None,
                    listing=listing,
                    detail=detail,
                    detail_status=status,
                )
            )
            if config.throttle_seconds:
                time.sleep(config.throttle_seconds)

        return Snapshot(
            fetched_at=(
                datetime.now(UTC)
                .replace(microsecond=0)
                .isoformat()
                .replace("+00:00", "Z")
            ),
            total_count=len(all_listings),
            vehicles=tuple(vehicles),
        )
