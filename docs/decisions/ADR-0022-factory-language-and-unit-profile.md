# ADR-0022: Factory language and display-unit profile

**Status:** Proposed; implementation is pending Project Owner confirmation (2026-12-22).  
**Decision ID:** DEC-ORG-02  
**Requirements:** FR-ORG-01, DEC-FND-01  
**Related decisions:** ADR-0005, DEC-IAM-01

## Context

Each factory needs an explicit language and measurement-unit profile. The application already provides an Arabic/English interface toggle per user. A factory default must not silently override that user preference. Likewise, a display-unit preference must not rewrite or convert canonical stored values.

The authorization baseline separates organization administration from factory-data access. Organization Admin can manage organization and factory settings, but does not receive implicit access to a factory's model, calendar, imports, or analytics.

## Proposed decision

1. The supported factory language profile is \`ar\` or \`en\`.
2. The supported display-unit profile is \`metric\` or \`imperial\`.
3. These values are factory defaults for future factory-specific labels, reports, and unit presentation. The active interface language remains user-controlled.
4. Updating a factory language or unit profile never rewrites or converts stored values. Canonical values and calculations remain independent of presentation preferences. Explicit conversion belongs in the relevant M2 ingestion and M3 KPI/report contracts.
5. Organization Admin alone may list factory configuration metadata and update the language/unit profile. Every list/update is scoped by the authenticated \`organization_id\`. These endpoints do not grant access to the factory model or other factory data.
6. Factory members can read these two profile fields through the existing factory read model, subject to their existing \`view_analytics\` permission.
7. New API-created factories must supply language and unit profile explicitly. Migration 0008 assigns \`ar\` and \`metric\` to existing factories as compatibility values; the migration does not infer user or market preferences.
8. \`is_demo\` remains monotonic and is not mutable through the settings endpoint. The IANA timezone remains required at factory creation and is not changed by this endpoint.
9. Currency selection is not added in this increment. No current monetary KPI/report consumes a factory currency; define a currency code before the first monetary feature is implemented.

## Consequences

- Different factories in the same organization can use different default language/unit profiles.
- Users can still select Arabic or English independently for the current UI session.
- This increment stores configuration only. It does not claim that all data-entry controls, import adapters, KPIs, or reports already convert between metric and imperial values.
- Organization Admin can manage factory metadata without gaining implicit model/data access.

## Verification obligations

- Factory creation requires explicit \`ar/en\` and \`metric/imperial\` values.
- Migration 0008 handles both fresh metadata-precreated installs and upgrades from 0007.
- Database CHECK constraints reject unsupported language/unit codes.
- Org Admin can list and update only factories in their organization.
- Factory members can read the profile but cannot use the organization settings endpoints.
- An actual change emits an audit event; a no-op does not emit a redundant event.
- Updating language/units does not change timezone or \`is_demo\`.
- The bilingual factory creation and settings forms expose only the supported values.
- M2/M3 consumers must implement and test quantity-specific conversions before claiming unit-system conversion support.
