# ADR-0021: Explicit UTC offsets for factory-calendar boundaries

**Status:** Accepted by the Project Owner (2026-12-22)  
**Decision ID:** DEC-CAL-02  
**Requirements:** FR-CAL-01  
**Related decisions:** DEC-CAL-01, DEC-TZ-01  
**Scope:** Explicit start_utc_offset / end_utc_offset on dated calendar exceptions and planned stops.

## Context

The factory calendar uses local wall-clock boundaries interpreted through the factory's required IANA timezone. During daylight-saving transitions, a local wall time may be unique, ambiguous (two actual instants), or nonexistent (no actual instant).

The existing calendar contract allows optional explicit offsets for selected exception and planned_stop boundaries. It prohibits them on weekly shift rows. Before this ADR, two details remained open: the behavior of an offset supplied for a unique local time, and the behavior of an offset that cannot identify a valid occurrence in the factory timezone.

## Decision

The Project Owner explicitly accepted the following contract:

1. **Unique local time:** an explicitly supplied offset is accepted only when it equals the IANA zone's actual UTC offset at that local time. A mismatch is rejected with INVALID_CALENDAR_UTC_OFFSET.
2. **Ambiguous local time:** an explicit offset resolves the boundary only when it matches one of the two valid occurrences of that local wall time in the factory zone. A mismatch is rejected with INVALID_CALENDAR_UTC_OFFSET. Without a valid explicit offset, the boundary remains unresolved.
3. **Nonexistent local time:** no numeric offset can turn a nonexistent wall-clock time into a valid instant. The boundary remains unresolved and produces CALENDAR_DST_UNRESOLVED; the calendar row is retained and no silent normalization or guessing is allowed.
4. **No fixed-zone substitution:** explicit offsets do not replace the factory's IANA timezone. They disambiguate only the corresponding exception/planned-stop boundary.
5. **Weekly shifts:** UTC-offset fields remain forbidden on shift rows.

The existing DEC-CAL-01 scope remains unchanged: only evaluation periods that actually require an unresolved boundary are unavailable. Unrelated periods and other calendar rows remain usable.

## Consequences

- Calendar definitions can be retained even when a recurring weekly boundary falls inside a DST gap or overlap.
- A dated exception/planned stop can explicitly resolve an ambiguous boundary without changing the IANA factory timezone.
- A mistyped or incompatible offset is rejected deterministically instead of being silently interpreted.
- A nonexistent local time remains a DST warning rather than an import/definition rejection.
- Calendar evaluation uses UTC half-open intervals, so durations reflect actual elapsed time across DST transitions.

## Verification obligations

The implementation must test:
- a valid offset at a unique local time and a mismatching offset;
- each valid offset for an ambiguous local time and an invalid offset;
- a nonexistent local time with and without an offset;
- weekly-shift offset prohibition;
- affected and unaffected evaluation periods around DST;
- overnight intervals, unions, overlap conflicts, and non-double-subtracted planned stops.

This ADR records the accepted semantic contract; it does not by itself claim that implementation or CI verification has passed.


## Implementation verification (2026-12-22)

The semantics above are implemented in the M1-D calendar domain, API, persistence layer, and bilingual UI. Run #272 passed all four CI jobs on commit `e810469f860f6f6a4ddaf4a7fa57970c5f428b4f`: 131 Python tests, 8 PostgreSQL integration tests, 13 Node tests, dependency audits, Ruff, and Compose/SBOM/Grype/report-upload/cleanup. Thirty-one Python tests specifically cover calendar behavior and access/API contracts. Downstream use in M3 KPIs and M4 simulation remains outside this ADR's M1 verification boundary.
