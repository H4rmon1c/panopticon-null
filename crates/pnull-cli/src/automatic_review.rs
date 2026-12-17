//! Automated, auditable source-policy checks.
//!
//! This module deliberately does not impersonate a human reviewer. It accepts
//! only official HTTPS endpoints, requires a freshly preserved robots.txt
//! response, relies on the same digest and receipt checks as a manual review,
//! and records the authority as `automated`. It is a technical eligibility
//! check, not a human legal review or a finding about the substance of a source.

use anyhow::{Context, Result, bail};
use pnull_core::{SourceReview, Store};
use time::format_description::well_known::Rfc3339;
use time::{Duration, OffsetDateTime};
use url::Url;

use crate::{
    SourceConfig, latest_robots_capture, require_preserved_robots_capture, reviewed_host,
    source_config_digest,
};

const POLICY_ID: &str = "automated-source-policy-v1";

/// Refuse source scopes that the unattended policy cannot safely authorize.
pub(crate) fn precheck(source: &SourceConfig) -> Result<()> {
    let parsed = Url::parse(&source.url).context("source URL is not a valid URL")?;
    if parsed.scheme() != "https"
        || parsed.host_str().is_none()
        || !parsed.username().is_empty()
        || parsed.password().is_some()
    {
        bail!("automated source policy requires an uncredentialed HTTPS source URL");
    }
    let host = parsed.host_str().unwrap_or_default().to_ascii_lowercase();
    let official = Url::parse(&source.official_discovery_url)
        .context("official discovery URL is not a valid URL")?;
    if official.scheme() != "https" {
        bail!("automated source policy requires an HTTPS official discovery URL");
    }
    let official_host = official.host_str().unwrap_or_default().to_ascii_lowercase();
    let bare_host = host.strip_prefix("www.").unwrap_or(&host);
    let bare_official = official_host.strip_prefix("www.").unwrap_or(&official_host);
    let same_site = host == official_host
        || bare_host == bare_official
        || format!("www.{host}") == official_host
        || host == format!("www.{official_host}");
    let official_domain = host.ends_with(".gov") || host.ends_with(".us") || host.ends_with(".edu");
    if !same_site && !official_domain {
        bail!(
            "automated source policy requires the source host to match the official discovery host or end in .gov, .us, or .edu"
        );
    }
    if source.minimum_interval_seconds == 0 {
        bail!("automated source policy requires a positive minimum request interval");
    }
    if source.maximum_bytes == 0 || source.maximum_bytes > 20 * 1024 * 1024 {
        bail!("automated source policy requires maximum_bytes between 1 and 20 MiB");
    }
    let lower = source.url.to_ascii_lowercase();
    for needle in ["token=", "password=", "secret=", "session=", "auth="] {
        if lower.contains(needle) {
            bail!("automated source policy refuses URLs with credential-like query parameters");
        }
    }
    Ok(())
}

fn parse_expiry(raw: &str) -> Result<OffsetDateTime> {
    let normalized = if raw.len() == 10 {
        format!("{raw}T23:59:59Z")
    } else {
        raw.to_owned()
    };
    OffsetDateTime::parse(&normalized, &Rfc3339).context("invalid source review expiry")
}

fn policy_note(source: &SourceConfig, robots_status: u16) -> String {
    let robots = if robots_status == 404 {
        "robots.txt was absent (HTTP 404); no robots restriction was available"
    } else {
        "preserved robots.txt allows the reviewed endpoint"
    };
    format!(
        "Automated source-policy check {POLICY_ID}: official HTTPS source, {robots}, digest-bound robots capture, bounded interval and byte limits. No human terms review was performed and this record is not a human attestation. {restriction}",
        restriction = source.terms_note.chars().take(200).collect::<String>()
    )
}

/// Create and persist the automatic review after a current robots capture.
/// The caller must invoke this only after `precheck` and a fresh capture.
pub(crate) fn record_automatic_review(
    store: &Store,
    source: &SourceConfig,
    expires: Option<&str>,
) -> Result<(SourceReview, bool)> {
    precheck(source)?;
    let now = OffsetDateTime::now_utc();
    let reviewed_at = now.format(&Rfc3339)?;
    let host = reviewed_host(source);
    let robots_url = format!("https://{host}/robots.txt");
    let previous = store.current_source_review(&source.id)?;
    if let Some(current) = previous.as_ref() {
        let expiry = parse_expiry(&current.expires_at)?;
        if current.reviewer_kind == "human" && expiry >= now {
            bail!(
                "a current human source review remains in effect for {}; automatic review will not replace it before expiry",
                source.id
            );
        }
    }
    let (digest, provenance, robots_status) =
        latest_robots_capture(store, &source.id, &robots_url, previous.as_ref(), now)?;
    let expires_at = match expires {
        Some(value) => {
            let parsed = parse_expiry(value)?;
            if parsed <= now {
                bail!("automatic source review expiry must be in the future");
            }
            value.to_owned()
        }
        None => {
            let default = now + Duration::days(7);
            default.format(&Rfc3339)?[..10].to_owned()
        }
    };
    let review = SourceReview {
        id: SourceReview::id_for(&source.id, &reviewed_at),
        source_id: source.id.clone(),
        source_config_digest: source_config_digest(source),
        reviewed_hosts: vec![host.clone()],
        endpoint_patterns: vec![Url::parse(&source.url)?.path().to_owned()],
        robots_url,
        robots_snapshot_digest: digest,
        robots_provenance: Some(provenance),
        terms_urls: Vec::new(),
        terms_snapshot_digests: Vec::new(),
        reviewer_kind: "automated".to_owned(),
        reviewer: POLICY_ID.to_owned(),
        note: policy_note(source, robots_status),
        reviewed_at,
        expires_at,
        minimum_interval_seconds: source.minimum_interval_seconds,
        restrictions: Vec::new(),
        supersedes: previous.map(|item| item.id),
    };
    require_preserved_robots_capture(store, &source.id, &review)?;
    let inserted = store.insert_source_review(&review)?;
    Ok((review, inserted))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn source(url: &str, official: &str) -> SourceConfig {
        SourceConfig {
            id: "test-source".to_owned(),
            name: "Test source".to_owned(),
            url: url.to_owned(),
            source_type: "html_page".to_owned(),
            documented_at: official.to_owned(),
            official_discovery_url: official.to_owned(),
            minimum_interval_seconds: 60,
            maximum_bytes: 2_000_000,
            robots_status: "test".to_owned(),
            terms_note: "test".to_owned(),
        }
    }

    #[test]
    fn accepts_same_official_host_and_public_sector_domains() {
        precheck(&source(
            "https://city.gov/agendas",
            "https://city.gov/agendas",
        ))
        .unwrap();
        precheck(&source("https://www.city.gov/agendas", "https://city.gov/")).unwrap();
        precheck(&source(
            "https://school.org/board",
            "https://school.org/board",
        ))
        .unwrap();
        precheck(&source(
            "https://www.example.edu/board",
            "https://www.example.edu/board",
        ))
        .unwrap();
    }

    #[test]
    fn rejects_vendors_credentials_and_unbounded_settings() {
        let vendor = source("https://vendor.example/agenda", "https://city.gov/agenda");
        let vendor_result = precheck(&vendor);
        assert!(
            vendor_result.is_err(),
            "vendor precheck unexpectedly passed"
        );
        assert!(
            vendor_result
                .unwrap_err()
                .to_string()
                .contains("official discovery host")
        );
        let credentials = source(
            "https://city.gov/agenda?token=secret",
            "https://city.gov/agenda",
        );
        let credential_result = precheck(&credentials);
        assert!(
            credential_result.is_err(),
            "credential precheck unexpectedly passed"
        );
        assert!(
            credential_result
                .unwrap_err()
                .to_string()
                .contains("credential-like")
        );
        let mut huge = source("https://city.gov/agenda", "https://city.gov/agenda");
        huge.maximum_bytes = 21 * 1024 * 1024;
        let huge_result = precheck(&huge);
        assert!(
            huge_result.is_err(),
            "oversized precheck unexpectedly passed"
        );
        assert!(huge_result.unwrap_err().to_string().contains("20 MiB"));
        let mut zero = source("https://city.gov/agenda", "https://city.gov/agenda");
        zero.minimum_interval_seconds = 0;
        let zero_result = precheck(&zero);
        assert!(
            zero_result.is_err(),
            "zero-interval precheck unexpectedly passed"
        );
        assert!(
            zero_result
                .unwrap_err()
                .to_string()
                .contains("positive minimum")
        );
    }

    #[test]
    fn policy_note_never_claims_a_human_review_and_acknowledges_404() {
        let parsed = source("https://city.gov/agenda", "https://city.gov/agenda");
        let absent = policy_note(&parsed, 404);
        assert!(absent.contains("HTTP 404"));
        assert!(absent.contains("No human terms review was performed"));
        let present = policy_note(&parsed, 200);
        assert!(present.contains("preserved robots.txt"));
        assert!(present.contains(POLICY_ID));
    }

    #[test]
    fn expiry_accepts_dates_and_rejects_malformed_values() {
        assert!(parse_expiry("2099-01-01").is_ok());
        assert!(parse_expiry("2099-01-01T00:00:00Z").is_ok());
        assert!(parse_expiry("tomorrow").is_err());
    }
}
